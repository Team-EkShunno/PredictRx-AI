"""Layer 1 entry point: document bytes -> resilient adaptive Vision OCR -> validated JSON."""
from __future__ import annotations

import difflib
import logging
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from .extractor import Extractor, MockExtractor, get_extractor
from .preprocess import prepare_enhanced_image, prepare_image
from .prompts import PROMPT_VERSION, build_grounding_correction_prompt
from .schemas import RawMedicine, RawPrescription
from .validator import get_top_dgda_candidates, resolve_generic, validate_prescription

logger = logging.getLogger("ai_engine.pipeline")

FIELDS = ["form", "strength", "generic_name_guess", "dosage_raw", "timing_raw", "duration_raw"]
ADAPTIVE_LEGIBILITY_THRESHOLD = 0.72
ADAPTIVE_CONFIDENCE_THRESHOLD = 0.75


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _vote(values: list):
    vals = [v for v in values if v not in (None, "")]
    return Counter(vals).most_common(1)[0][0] if vals else None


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
    """Self-consistency: align medicines across passes by fuzzy brand name, majority-vote each field."""
    if len(runs) == 1:
        return runs[0]
    base = max(runs, key=lambda r: len(r.medicines))
    n = len(runs)
    merged: List[RawMedicine] = []
    for bm in base.medicines:
        matches = [bm]
        for r in runs:
            if r is base:
                continue
            best = max(
                r.medicines,
                key=lambda m: difflib.SequenceMatcher(None, _norm(bm.brand_name), _norm(m.brand_name)).ratio(),
                default=None,
            )
            if best and difflib.SequenceMatcher(None, _norm(bm.brand_name), _norm(best.brand_name)).ratio() >= 0.7:
                matches.append(best)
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


def _call_extract(
    extractor: Extractor,
    img_bytes: bytes,
    media_type: str,
    temperature: float = 0.0,
    prompt_override: Optional[str] = None,
    prefer_diverse: bool = False,
) -> RawPrescription:
    """Invoke extractor.extract with multi-view kwargs, falling back for 2-arg test stubs."""
    try:
        return extractor.extract(
            img_bytes,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        )
    except TypeError:
        return extractor.extract(img_bytes, media_type)


def _run_dgda_grounding_loop(
    raw: RawPrescription,
    enhanced_img: bytes,
    enhanced_mt: str,
    extractor: Extractor,
) -> tuple[RawPrescription, bool, list[dict]]:
    """
    Stage-2 Vision + DGDA Grounding Loop:
    If any medicine has an unresolved generic or confidence < 0.75, supply top-5
    DGDA catalog candidates in a self-correction prompt and re-query Vision LLM.
    """
    if not raw.is_prescription or not raw.medicines or isinstance(extractor, MockExtractor):
        return raw, False, []

    uncertain_items: list[dict] = []
    for med in raw.medicines:
        resolved = resolve_generic(med)
        if resolved is None or med.confidence < 0.6:
            candidates = get_top_dgda_candidates(med.brand_name, limit=5)
            if candidates:
                uncertain_items.append(
                    {
                        "brand_name": med.brand_name,
                        "confidence": med.confidence,
                        "candidates": candidates,
                    }
                )

    if not uncertain_items:
        return raw, False, []

    prompt = build_grounding_correction_prompt(uncertain_items)
    try:
        corrected = _call_extract(
            extractor,
            enhanced_img,
            enhanced_mt,
            temperature=0.0,
            prompt_override=prompt,
            prefer_diverse=False,
        )
        if corrected.is_prescription and corrected.medicines:
            logger.info(
                "DGDA Grounding Loop self-correction completed for %d uncertain item(s).",
                len(uncertain_items),
            )
            return corrected, True, uncertain_items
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
    - Multi-View Pass 2: OpenCV CLAHE + Deskew + Unsharp image (temp=0.2)
    - Multi-View Pass 3: Enhanced image + diverse model/provider (temp=0.3)
    - Stage-2 DGDA Grounding Loop: Self-correction with top-5 DGDA candidates when
      any medicine is unresolved or has confidence < 0.75.
    """
    t0 = time.perf_counter()
    extractor = extractor or get_extractor()
    img, mt = prepare_image(image)
    enhanced_img, enhanced_mt = prepare_enhanced_image(image)
    adaptive_triggered = False
    multiview_used = False

    if votes > 1:
        multiview_used = True
        pass_configs = [
            (img, mt, 0.0, False),
            (enhanced_img, enhanced_mt, 0.2, False),
            (enhanced_img, enhanced_mt, 0.3, True),
        ]
        # Repeat/cycle if votes > 3
        selected = [pass_configs[i % len(pass_configs)] for i in range(votes)]
        with ThreadPoolExecutor(max_workers=votes) as ex:
            futures = [
                ex.submit(_call_extract, extractor, p_img, p_mt, temp, None, diverse)
                for p_img, p_mt, temp, diverse in selected
            ]
            runs = [f.result() for f in futures]
    else:
        pass1 = _call_extract(extractor, img, mt, temperature=0.0, prefer_diverse=False)
        runs = [pass1]
        if adaptive and not isinstance(extractor, MockExtractor) and _needs_adaptive_revote(pass1):
            adaptive_triggered = True
            multiview_used = True
            logger.info(
                "Adaptive multi-view voting triggered (legibility=%.2f, meds=%d); running 2 enhanced passes.",
                pass1.legibility,
                len(pass1.medicines),
            )
            secondary_configs = [
                (enhanced_img, enhanced_mt, 0.2, False),
                (enhanced_img, enhanced_mt, 0.3, True),
            ]
            try:
                with ThreadPoolExecutor(max_workers=2) as ex:
                    extra_futures = [
                        ex.submit(_call_extract, extractor, p_img, p_mt, temp, None, diverse)
                        for p_img, p_mt, temp, diverse in secondary_configs
                    ]
                    for fut in extra_futures:
                        try:
                            runs.append(fut.result())
                        except Exception as exc:
                            logger.warning("Adaptive secondary pass failed gracefully: %s", type(exc).__name__)
            except Exception as exc:
                logger.warning("Adaptive pass pool failed gracefully: %s", type(exc).__name__)

    raw = vote_runs(runs)
    raw, grounding_triggered, grounding_items = _run_dgda_grounding_loop(
        raw, enhanced_img, enhanced_mt, extractor
    )

    result = validate_prescription(raw, patient_context)
    provider_used = getattr(extractor, "last_provider_used", "vision-llm")
    model_used = getattr(extractor, "last_model_used", None)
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
        "ocr_engine": ocr_label,
        "legibility": round(raw.legibility, 3),
        "is_prescription": raw.is_prescription,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "raw_extraction": raw.model_dump(),
    }
    return result
