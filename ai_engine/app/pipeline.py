"""Layer 1 entry point: document bytes -> resilient adaptive Vision OCR -> validated JSON."""
from __future__ import annotations

import difflib
import logging
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Optional, Tuple

from .extractor import ExtractionResult, Extractor, MockExtractor, get_extractor
from .preprocess import prepare_enhanced_image, prepare_image, prepare_image_for_vision
from .prompts import PROMPT_VERSION, build_grounding_correction_prompt
from .schemas import RawMedicine, RawPrescription
from .validator import get_top_dgda_candidates, resolve_generic_with_source, validate_prescription

logger = logging.getLogger("ai_engine.pipeline")

FIELDS = ["form", "strength", "generic_name_guess", "dosage_raw", "timing_raw", "duration_raw"]
ADAPTIVE_LEGIBILITY_THRESHOLD = 0.72
ADAPTIVE_CONFIDENCE_THRESHOLD = 0.75
GROUNDING_CONFIDENCE_THRESHOLD = 0.60
DEFAULT_VISION_TOTAL_BUDGET_SECONDS = 55.0


def _get_total_budget_seconds() -> float:
    raw = os.getenv("VISION_TOTAL_BUDGET_SECONDS")
    if raw:
        try:
            return max(5.0, float(raw))
        except ValueError:
            pass
    return DEFAULT_VISION_TOTAL_BUDGET_SECONDS


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _sanitize_brand_for_prompt(brand: str) -> str:
    """Strip control chars/newlines and prompt-injection payloads before Stage-2 grounding."""
    cleaned = re.sub(r"[\r\n\t]+", " ", str(brand or ""))
    cleaned = re.sub(r"[^A-Za-z0-9\s\-\.+()/]", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:64]


def _vote(values: list):
    vals = [v for v in values if v not in (None, "")]
    return Counter(vals).most_common(1)[0][0] if vals else None


def _merge_bboxes(bboxes: List[Optional[List[int]]]) -> Optional[List[int]]:
    valid = [b for b in bboxes if b and len(b) == 4]
    if not valid:
        return None
    merged = [int(round(sum(b[i] for b in valid) / len(valid))) for i in range(4)]
    return merged if (merged[0] < merged[2] and merged[1] < merged[3]) else valid[0]


def _needs_adaptive_revote(raw: RawPrescription) -> bool:
    """Trigger self-consistency multi-pass voting when image or medicine confidence is low."""
    if not raw.is_prescription:
        return False
    if raw.legibility < ADAPTIVE_LEGIBILITY_THRESHOLD:
        return True
    if any(m.confidence < ADAPTIVE_CONFIDENCE_THRESHOLD for m in raw.medicines):
        return True
    if len(raw.medicines) == 0 and raw.legibility >= 0.2:
        return True
    return False


def vote_runs(runs: List[RawPrescription]) -> RawPrescription:
    """Self-consistency: 1-to-1 align medicines across passes by fuzzy brand name, majority-vote each field."""
    if len(runs) == 1:
        return runs[0]
    base = max(runs, key=lambda r: len(r.medicines))
    n = len(runs)
    used_per_run: dict[int, set[int]] = {id(r): set() for r in runs if r is not base}
    merged: List[RawMedicine] = []
    for bm in base.medicines:
        matches = [bm]
        bm_norm = _norm(bm.brand_name)
        for r in runs:
            if r is base:
                continue
            used = used_per_run[id(r)]
            best_idx: Optional[int] = None
            best_ratio = 0.0
            for idx, cand in enumerate(r.medicines):
                if idx in used:
                    continue
                ratio = difflib.SequenceMatcher(None, bm_norm, _norm(cand.brand_name)).ratio()
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_idx = idx
            if best_idx is not None and best_ratio >= 0.7:
                used.add(best_idx)
                matches.append(r.medicines[best_idx])

        data = {f: _vote([getattr(m, f) for m in matches]) for f in FIELDS}
        agree = []
        for f in FIELDS + ["brand_name"]:
            vals = [getattr(m, f) for m in matches]
            win = _vote(vals)
            agree.append(sum(v == win for v in vals) / len(vals) if win is not None else 1.0)
        presence = len(matches) / n
        merged.append(
            RawMedicine(
                brand_name=_vote([m.brand_name for m in matches]) or bm.brand_name,
                instructions_raw=_vote([m.instructions_raw for m in matches]) or bm.instructions_raw,
                bbox=_merge_bboxes([m.bbox for m in matches]),
                confidence=sum(m.confidence for m in matches) / len(matches),
                agreement=round(min(presence, sum(agree) / len(agree)), 3),
                **data,
            )
        )
    out = base.model_copy(deep=True)
    out.medicines = merged
    out.legibility = sum(r.legibility for r in runs) / n
    out.is_prescription = sum(r.is_prescription for r in runs) > n / 2
    for f in (
        "patient_name",
        "patient_age_years",
        "patient_gender",
        "patient_weight_kg",
        "systolic_bp",
        "diastolic_bp",
        "creatinine_mg_dl",
        "egfr",
        "hba1c",
        "diagnosis_or_cc",
    ):
        setattr(out, f, _vote([getattr(r, f, None) for r in runs]))
    merged_allergies: List[str] = []
    seen_allergy = set()
    for r in runs:
        for a in getattr(r, "allergies", []) or []:
            key = a.strip().lower()
            if key and key not in seen_allergy:
                seen_allergy.add(key)
                merged_allergies.append(a.strip())
    out.allergies = merged_allergies
    return out


def _call_extract_with_meta(
    extractor: Extractor,
    img_bytes: bytes,
    media_type: str,
    temperature: float = 0.0,
    prompt_override: Optional[str] = None,
    prefer_diverse: bool = False,
) -> ExtractionResult:
    """Thread-safe invocation returning immutable ExtractionResult, falling back for legacy/test stubs."""
    if hasattr(extractor, "extract_with_meta"):
        return extractor.extract_with_meta(
            img_bytes,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        )
    t0 = time.perf_counter()
    try:
        rx = extractor.extract(
            img_bytes,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        )
    except TypeError:
        rx = extractor.extract(img_bytes, media_type)
    return ExtractionResult(
        prescription=rx,
        provider=getattr(extractor, "last_provider_used", "vision-llm") or "vision-llm",
        model=getattr(extractor, "last_model_used", None),
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )


def _merge_grounding_corrections(
    base: RawPrescription,
    corrected: RawPrescription,
    uncertain_indices: List[int],
) -> RawPrescription:
    """
    Surgically merge Stage-2 corrected medicines into only the uncertain indices of `base`,
    preserving high-confidence Pass-1 medicines and Pass-1 agreement scores.
    """
    merged = base.model_copy(deep=True)
    if not corrected.medicines:
        return merged

    used_corr: set[int] = set()
    for idx in uncertain_indices:
        orig = merged.medicines[idx]
        orig_norm = _norm(orig.brand_name)

        chosen_idx: Optional[int] = None
        if len(corrected.medicines) == len(merged.medicines) and idx not in used_corr:
            chosen_idx = idx
        else:
            best_score = -1.0
            for c_idx, c_med in enumerate(corrected.medicines):
                if c_idx in used_corr:
                    continue
                score = difflib.SequenceMatcher(None, orig_norm, _norm(c_med.brand_name)).ratio()
                if score > best_score:
                    best_score = score
                    chosen_idx = c_idx

        if chosen_idx is None:
            continue
        used_corr.add(chosen_idx)
        c_med = corrected.medicines[chosen_idx]
        merged.medicines[idx] = RawMedicine(
            brand_name=c_med.brand_name or orig.brand_name,
            form=c_med.form or orig.form,
            strength=c_med.strength or orig.strength,
            generic_name_guess=c_med.generic_name_guess or orig.generic_name_guess,
            dosage_raw=c_med.dosage_raw or orig.dosage_raw,
            timing_raw=c_med.timing_raw or orig.timing_raw,
            duration_raw=c_med.duration_raw or orig.duration_raw,
            instructions_raw=c_med.instructions_raw or orig.instructions_raw,
            bbox=c_med.bbox or orig.bbox,
            confidence=c_med.confidence,
            agreement=orig.agreement,
        )

    return merged


def _run_dgda_grounding_loop(
    raw: RawPrescription,
    get_enhanced: Callable[[], Tuple[bytes, str]],
    extractor: Extractor,
) -> tuple[RawPrescription, bool, list[dict]]:
    """
    Stage-2 Vision + DGDA Grounding Loop:
    If any medicine is not DGDA-verified or has confidence < 0.75, supply top-5
    DGDA catalog candidates in a sanitized self-correction prompt and surgically merge results.
    """
    if not raw.is_prescription or not raw.medicines or isinstance(extractor, MockExtractor):
        return raw, False, []

    uncertain_items: list[dict] = []
    uncertain_indices: list[int] = []
    for idx, med in enumerate(raw.medicines):
        _, source = resolve_generic_with_source(med)
        if source != "dgda" or med.confidence < GROUNDING_CONFIDENCE_THRESHOLD:
            safe_brand = _sanitize_brand_for_prompt(med.brand_name)
            candidates = get_top_dgda_candidates(safe_brand, limit=5)
            if candidates:
                uncertain_items.append(
                    {
                        "brand_name": safe_brand,
                        "confidence": med.confidence,
                        "candidates": candidates,
                    }
                )
                uncertain_indices.append(idx)

    if not uncertain_items:
        return raw, False, []

    prompt = build_grounding_correction_prompt(uncertain_items)
    enhanced_img, enhanced_mt = get_enhanced()
    try:
        res = _call_extract_with_meta(
            extractor,
            enhanced_img,
            enhanced_mt,
            temperature=0.0,
            prompt_override=prompt,
            prefer_diverse=False,
        )
        corrected = res.prescription
        if corrected.is_prescription and corrected.medicines:
            merged = _merge_grounding_corrections(raw, corrected, uncertain_indices)
            logger.info(
                "DGDA Grounding Loop self-correction merged for %d uncertain item(s).",
                len(uncertain_items),
            )
            return merged, True, uncertain_items
    except Exception as exc:
        logger.warning("DGDA Grounding Loop failed gracefully: %s", type(exc).__name__)

    return raw, False, uncertain_items


def analyze_prescription_image(
    image: bytes,
    patient_context: Optional[dict] = None,
    extractor: Optional[Extractor] = None,
    votes: int = 1,
    adaptive: bool = True,
) -> dict:
    """
    Execute Vision OCR + deterministic validation.
- Pass 1: standard autocontrast image (temp=0.0)
- Multi-View Pass 2: OpenCV CLAHE + Deskew + Unsharp image (temp=0.2, lazy)
- Multi-View Pass 3: Enhanced image + diverse model/provider (temp=0.3, lazy)
- Stage-2 DGDA Grounding Loop: Sanitized self-correction with top-5 DGDA candidates when
      any medicine is not DGDA-verified or has confidence < 0.75.
    """
    t0 = time.perf_counter()
    budget_seconds = _get_total_budget_seconds()
    extractor = extractor or get_extractor()
    img, mt = prepare_image(image)
    img, mt = prepare_image_for_vision(img, mt)

    enhanced_cache: Optional[Tuple[bytes, str]] = None

    def _get_enhanced() -> Tuple[bytes, str]:
        nonlocal enhanced_cache
        if enhanced_cache is None:
            enh_bytes, enh_mt = prepare_enhanced_image(image)
            enhanced_cache = prepare_image_for_vision(enh_bytes, enh_mt)
        return enhanced_cache

    adaptive_triggered = False
    multiview_used = False
    results: List[ExtractionResult] = []

    if votes > 1:
        multiview_used = True
        enhanced_img, enhanced_mt = _get_enhanced()
        pass_configs = [
            (img, mt, 0.0, False),
            (enhanced_img, enhanced_mt, 0.2, False),
            (enhanced_img, enhanced_mt, 0.3, True),
        ]
        selected = [pass_configs[i % len(pass_configs)] for i in range(votes)]
        with ThreadPoolExecutor(max_workers=votes) as ex:
            futures = [
                ex.submit(_call_extract_with_meta, extractor, p_img, p_mt, temp, None, diverse)
                for p_img, p_mt, temp, diverse in selected
            ]
            results = [f.result() for f in futures]
    else:
        pass1_res = _call_extract_with_meta(extractor, img, mt, temperature=0.0, prefer_diverse=False)
        results = [pass1_res]
        elapsed_after_pass1 = time.perf_counter() - t0
        if (
            adaptive
            and not isinstance(extractor, MockExtractor)
            and _needs_adaptive_revote(pass1_res.prescription)
        ):
            if elapsed_after_pass1 >= budget_seconds * 0.7:
                logger.warning(
                    "Skipping adaptive multi-view passes: elapsed %.1fs near total budget %.1fs.",
                    elapsed_after_pass1,
                    budget_seconds,
                )
            else:
                adaptive_triggered = True
                multiview_used = True
                enhanced_img, enhanced_mt = _get_enhanced()
                logger.info(
                    "Adaptive multi-view voting triggered (legibility=%.2f, meds=%d); running 2 enhanced passes.",
                    pass1_res.prescription.legibility,
                    len(pass1_res.prescription.medicines),
                )
                secondary_configs = [
                    (enhanced_img, enhanced_mt, 0.2, False),
                    (enhanced_img, enhanced_mt, 0.3, True),
                ]
                try:
                    with ThreadPoolExecutor(max_workers=2) as ex:
                        extra_futures = [
                            ex.submit(_call_extract_with_meta, extractor, p_img, p_mt, temp, None, diverse)
                            for p_img, p_mt, temp, diverse in secondary_configs
                        ]
                        remaining = max(1.0, budget_seconds - (time.perf_counter() - t0))
                        for fut in extra_futures:
                            try:
                                results.append(fut.result(timeout=remaining))
                            except Exception as exc:
                                logger.warning("Adaptive secondary pass skipped/failed gracefully: %s", type(exc).__name__)
                except Exception as exc:
                    logger.warning("Adaptive pass pool failed gracefully: %s", type(exc).__name__)

    runs = [r.prescription for r in results]
    raw = vote_runs(runs)
    elapsed_before_grounding = time.perf_counter() - t0
    if elapsed_before_grounding >= budget_seconds * 0.85:
        logger.warning(
            "Skipping Stage-2 DGDA grounding loop: elapsed %.1fs near total budget %.1fs.",
            elapsed_before_grounding,
            budget_seconds,
        )
        grounding_triggered, grounding_items = False, []
    else:
        raw, grounding_triggered, grounding_items = _run_dgda_grounding_loop(
            raw, _get_enhanced, extractor
        )

    result = validate_prescription(raw, patient_context)
    provider_used = results[-1].provider if results else getattr(extractor, "last_provider_used", "vision-llm")
    model_used = results[-1].model if results else getattr(extractor, "last_model_used", None)
    ocr_label = f"{provider_used.title()} Vision ({model_used})" if model_used else f"{provider_used.title()} Vision"
    if (adaptive_triggered or multiview_used) and len(runs) > 1:
        ocr_label += f" [Multi-View {len(runs)}-Pass Vote]"
    if grounding_triggered:
        ocr_label += " + DGDA Grounding"

    result["meta"] = {
        "votes": len(runs),
        "votes_executed": len(runs),
        "adaptive_triggered": adaptive_triggered,
        "multiview_used": multiview_used,
        "grounding_loop_triggered": grounding_triggered,
        "grounding_candidates_count": len(grounding_items),
        "prompt_version": PROMPT_VERSION,
        "provider": provider_used,
        "model": model_used,
        "model_used": model_used,
        "ocr_engine": ocr_label,
        "legibility": round(raw.legibility, 3),
        "is_prescription": raw.is_prescription,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "raw_extraction": raw.model_dump(),
    }
    return result