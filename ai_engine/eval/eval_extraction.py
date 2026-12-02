"""
Measure prescription extraction accuracy against validated benchmark dataset.
  python eval/eval_extraction.py eval/ground_truth.json --votes 3
ground_truth.json = [{"image": "samples/rx01.jpg", "age": 62, "gender": "Male",
   "medicines": [{"brand_name": "Rolac 10", "dosage_syntax": "1+1+1", "duration_days": 14, "timing": "After Meal"}]}]
"""
import argparse
import difflib
import json
import pathlib
import sys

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
    a = ap.parse_args()

    gt_path = pathlib.Path(a.gt)
    cases = json.loads(gt_path.read_text(encoding="utf-8"))
    if a.limit > 0:
        cases = cases[: a.limit]

    tot = dict(gt=0, found=0, pred=0, name=0, dose=0, dur=0, timing=0)
    json_ok = 0

    for c in cases:
        ctx = {k: c[k] for k in ("age", "gender", "weight_kg") if k in c}
        img_path = resolve_image_path(c["image"], gt_path)
        try:
            out = analyze_prescription_image(img_path.read_bytes(), ctx, votes=a.votes)
            json_ok += 1
        except Exception as e:
            print(f"[FAIL] {c['image']}: {e}")
            tot["gt"] += len(c["medicines"])
            continue

        pred = out["extracted_prescription"]
        tot["pred"] += len(pred)
        for g in c["medicines"]:
            tot["gt"] += 1
            best = max(pred, key=lambda p: sim(g["brand_name"], p["brand_name"]), default=None)
            if not best or sim(g["brand_name"], best["brand_name"]) < 0.75:
                print(f"  missed: {c['image']} -> {g['brand_name']}")
                continue
            tot["found"] += 1
            tot["name"] += 1
            tot["dose"] += int(best["dosage_syntax"] == g.get("dosage_syntax"))
            tot["dur"] += int(best["duration_days"] == g.get("duration_days"))
            tot["timing"] += int(best["timing"] == g.get("timing"))
            for f in ("dosage_syntax", "duration_days"):
                if best[f] != g.get(f):
                    print(f"  {c['image']} {g['brand_name']} {f}: got {best[f]} expected {g.get(f)}")

    n = max(tot["gt"], 1)
    recall = tot["found"] / n
    precision = tot["found"] / max(tot["pred"], 1)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    print("\n=== RESULTS ===")
    print(f"Cases evaluated        : {len(cases)}")
    print(f"Valid JSON rate        : {json_ok}/{len(cases)} = {json_ok / max(len(cases), 1):.1%}")
    print(f"Medicine recall        : {recall:.1%}")
    print(f"Medicine precision     : {precision:.1%}")
    print(f"Medicine F1 score      : {f1:.1%}")
    print(f"Dosage syntax accuracy : {tot['dose'] / n:.1%}")
    print(f"Duration accuracy      : {tot['dur'] / n:.1%}")
    print(f"Timing accuracy        : {tot['timing'] / n:.1%}")


if __name__ == "__main__":
    main()
