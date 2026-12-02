"""
Measure prescription extraction accuracy against validated benchmark dataset.
  python eval/eval_extraction.py eval/ground_truth.json --votes 3
ground_truth.json = [{"image": "samples/rx01.jpg", "age": 62, "gender": "Male",
   "medicines": [{"brand_name": "Rolac 10", "dosage_syntax": "1+1+1", "duration_days": 14, "timing": "After Meal"}]}]
"""
import argparse
from datetime import datetime, timezone
import difflib
import json
import pathlib
import sys
import time

AI_ENGINE_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ENGINE_DIR))
from dotenv import load_dotenv

load_dotenv()
from app.pipeline import analyze_prescription_image


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(
        None,
        "".join(c for c in a.lower() if c.isalnum()),
        "".join(c for c in b.lower() if c.isalnum()),
    ).ratio()


def resolve_image_path(image_ref: str, gt_path: pathlib.Path) -> pathlib.Path:
    p = pathlib.Path(image_ref)
    if p.exists():
        return p
    if (AI_ENGINE_DIR / p).exists():
        return AI_ENGINE_DIR / p
    return gt_path.parent / p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("gt", help="Path to ground_truth JSON file")
    ap.add_argument("--votes", type=int, default=1, help="Number of multi-view passes (1 or 3)")
    ap.add_argument("--limit", type=int, default=0, help="Optional max cases to evaluate (0 = all)")
    ap.add_argument("--report-json", default="", help="Optional path to save structured JSON benchmark report")
    ap.add_argument("--report-md", default="", help="Optional path to save structured Markdown benchmark report")
    a = ap.parse_args()

    gt_path = pathlib.Path(a.gt)
    cases = json.loads(gt_path.read_text(encoding="utf-8"))
    if a.limit > 0:
        cases = cases[: a.limit]

    tot = dict(gt=0, found=0, pred=0, name=0, dose=0, dur=0, timing=0)
    json_ok = 0
    latencies_ms: list[int] = []
    adaptive_triggers = 0
    grounding_triggers = 0
    case_logs: list[dict] = []

    for c in cases:
        ctx = {k: c[k] for k in ("age", "gender", "weight_kg") if k in c}
        img_path = resolve_image_path(c["image"], gt_path)
        t0 = time.perf_counter()
        try:
            out = analyze_prescription_image(img_path.read_bytes(), ctx, votes=a.votes)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            meta = out.get("meta") or {}
            latencies_ms.append(int(meta.get("latency_ms", elapsed_ms)))
            if meta.get("adaptive_triggered"):
                adaptive_triggers += 1
            if meta.get("grounding_loop_triggered"):
                grounding_triggers += 1
            json_ok += 1
        except Exception as e:
            print(f"[FAIL] {c['image']}: {e}")
            tot["gt"] += len(c["medicines"])
            case_logs.append({"image": c["image"], "status": "failed", "error": str(e)})
            continue

        pred = out["extracted_prescription"]
        tot["pred"] += len(pred)
        case_found = 0
        for g in c["medicines"]:
            tot["gt"] += 1
            best = max(pred, key=lambda p: sim(g["brand_name"], p["brand_name"]), default=None)
            if not best or sim(g["brand_name"], best["brand_name"]) < 0.75:
                print(f"  missed: {c['image']} -> {g['brand_name']}")
                continue
            tot["found"] += 1
            tot["name"] += 1
            case_found += 1
            tot["dose"] += int(best["dosage_syntax"] == g.get("dosage_syntax"))
            tot["dur"] += int(best["duration_days"] == g.get("duration_days"))
            tot["timing"] += int(best["timing"] == g.get("timing"))
            for f in ("dosage_syntax", "duration_days"):
                if best[f] != g.get(f):
                    print(f"  {c['image']} {g['brand_name']} {f}: got {best[f]} expected {g.get(f)}")
        case_logs.append(
            {
                "image": c["image"],
                "status": "ok",
                "expected_meds": len(c["medicines"]),
                "matched_meds": case_found,
                "predicted_meds": len(pred),
                "latency_ms": latencies_ms[-1] if latencies_ms else 0,
                "adaptive_triggered": bool((out.get("meta") or {}).get("adaptive_triggered")),
                "grounding_triggered": bool((out.get("meta") or {}).get("grounding_loop_triggered")),
            }
        )

    n = max(tot["gt"], 1)
    n_cases = max(len(cases), 1)
    recall = tot["found"] / n
    precision = tot["found"] / max(tot["pred"], 1)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    dosage_acc = tot["dose"] / n
    duration_acc = tot["dur"] / n
    timing_acc = tot["timing"] / n
    avg_latency_ms = round(sum(latencies_ms) / max(len(latencies_ms), 1), 1)
    adaptive_rate = adaptive_triggers / n_cases
    grounding_rate = grounding_triggers / n_cases
    valid_json_rate = json_ok / n_cases

    print("\n=== RESULTS ===")
    print(f"Cases evaluated        : {len(cases)}")
    print(f"Valid JSON rate        : {json_ok}/{len(cases)} = {valid_json_rate:.1%}")
    print(f"Medicine recall        : {recall:.1%}")
    print(f"Medicine precision     : {precision:.1%}")
    print(f"Medicine F1 score      : {f1:.1%}")
    print(f"Dosage syntax accuracy : {dosage_acc:.1%}")
    print(f"Duration accuracy      : {duration_acc:.1%}")
    print(f"Timing accuracy        : {timing_acc:.1%}")
    print(f"Avg latency            : {avg_latency_ms:.1f} ms")
    print(f"Adaptive multi-view    : {adaptive_triggers}/{len(cases)} = {adaptive_rate:.1%}")
    print(f"DGDA grounding loop    : {grounding_triggers}/{len(cases)} = {grounding_rate:.1%}")

    report_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ground_truth_file": str(gt_path),
        "votes": a.votes,
        "cases_evaluated": len(cases),
        "metrics": {
            "valid_json_rate": round(valid_json_rate, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "dosage_accuracy": round(dosage_acc, 4),
            "duration_accuracy": round(duration_acc, 4),
            "timing_accuracy": round(timing_acc, 4),
            "avg_latency_ms": avg_latency_ms,
            "adaptive_multiview_trigger_rate": round(adaptive_rate, 4),
            "dgda_grounding_trigger_rate": round(grounding_rate, 4),
        },
        "cases": case_logs,
    }

    if a.report_json:
        rp = pathlib.Path(a.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
        print(f"Saved JSON report      : {rp}")

    if a.report_md:
        mp = pathlib.Path(a.report_md)
        mp.parent.mkdir(parents=True, exist_ok=True)
        md_lines = [
            "# PredictRx-AI Extraction Benchmark Report",
            "",
            f"- **Generated:** `{report_payload['generated_at']}`",
            f"- **Dataset:** `{gt_path}` (`{len(cases)}` cases, `votes={a.votes}`)",
            "",
            "| Metric | Value |",
            "| :--- | ---: |",
            f"| Valid JSON Rate | {valid_json_rate:.1%} |",
            f"| Medicine Precision | {precision:.1%} |",
            f"| Medicine Recall | {recall:.1%} |",
            f"| Medicine F1 Score | {f1:.1%} |",
            f"| Dosage Syntax Accuracy | {dosage_acc:.1%} |",
            f"| Duration Accuracy | {duration_acc:.1%} |",
            f"| Timing Accuracy | {timing_acc:.1%} |",
            f"| Avg Latency | {avg_latency_ms:.1f} ms |",
            f"| Adaptive Multi-View Trigger Rate | {adaptive_rate:.1%} |",
            f"| DGDA Grounding Trigger Rate | {grounding_rate:.1%} |",
            "",
        ]
        mp.write_text("\n".join(md_lines), encoding="utf-8")
        print(f"Saved Markdown report  : {mp}")


if __name__ == "__main__":
    main()
