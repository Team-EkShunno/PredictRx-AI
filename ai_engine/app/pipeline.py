"""Layer 1 entry point: document bytes -> resilient adaptive Vision OCR -> validated JSON."""
from __future__ import annotations

import difflib
import inspect
import logging
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from .extractor import ExtractionResult, Extractor, MockExtractor, get_extractor
from .preprocess import prepare_enhanced_image, prepare_image
from .prompts import PROMPT_VERSION, build_grounding_correction_prompt
from .schemas import RawMedicine, RawPrescription
from .validator import get_top_dgda_candidates, resolve_generic_with_source, validate_prescription

logger = logging.getLogger("ai_engine.pipeline")

FIELDS = ["form", "strength", "generic_name_guess", "dosage_raw", "timing_raw", "duration_raw"]
ADAPTIVE_LEGIBILITY_THRESHOLD = 0.72
ADAPTIVE_CONFIDENCE_THRESHOLD = 0.75
GROUNDING_CONFIDENCE_THRESHOLD = 0.75


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _vote(values: list):
    vals = [v for v in values if v not in (None, "")]
    return Counter(vals).most_common(1)[0][0] if vals else None


def _sanitize_brand_for_prompt(brand: str) -> str:
    """
    Sanitize untrusted OCR brand text before interpolating into Stage-2 grounding prompts.
    Discards injected subsequent lines, strips control characters, removes characters outside
    [A-Za-z0-9\\s\\-.+()/], collapses whitespace, and truncates to 64 characters.
    """
    if not brand:
        return ""
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", str(brand)) if ln.strip()]
    first_line = lines[0] if lines else ""
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", first_line)
    cleaned = re.sub(r"[^A-Za-z0-9\s\-\.+()/]", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:64].strip()


def _supports_prompt_override(extractor: Extractor) -> bool:
    """Return True if the extractor accepts `prompt_override` for Stage-2 grounding."""
    fn = getattr(extractor, "extract_with_meta", None) or getattr(extractor, "extract", None)
    if fn is None:
        return False
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return True
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD or param.name == "prompt_override":
            return True
    return False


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


def _call_extract_with_meta(
    extractor: Extractor,
    img_bytes: bytes,
    media_type: str,
    temperature: float = 0.0,
    prompt_override: Optional[str] = None,
    prefer_diverse: bool = False,
) -> ExtractionResult:
    """Invoke extractor.extract_with_meta when available, falling back cleanly for 2-arg/legacy stubs."""
    if hasattr(extractor, "extract_with_meta"):
        try:
            return extractor.extract_with_meta(  # type: ignore[attr-defined]
                img_bytes,
                media_type,
                temperature=temperature,
                prompt_override=prompt_override,
                prefer_diverse=prefer_diverse,
            )
        except TypeError:
            return extractor.extract_with_meta(img_bytes, media_type)  # type: ignore[attr-defined]

    t0 = time.perf_counter()
    try:
        raw = extractor.extract(
            img_bytes,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        )
    except TypeError:
        raw = extractor.extract(img_bytes, media_type)
    return ExtractionResult(
        prescription=raw,
        provider=getattr(extractor, "last_provider_used", None) or "vision-llm",
        model=getattr(extractor, "last_model_used", None),
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )


def _call_extract(
    extractor: Extractor,
    img_bytes: bytes,
    media_type: str,
    temperature: float = 0.0,
    prompt_override: Optional[str] = None,
    prefer_diverse: bool = False,
) -> RawPrescription:
    """Invoke extractor with multi-view kwargs, falling back for 2-arg test stubs."""
    return _call_extract_with_meta(
        extractor,
        img_bytes,
        media_type,
        temperature=temperature,
        prompt_override=prompt_override,
        prefer_diverse=prefer_diverse,
    ).prescription


def _surgical_merge_grounding(
    raw: RawPrescription,
    corrected: RawPrescription,
    uncertain_indices: list[int],
    uncertain_items: list[dict],
) -> RawPrescription:
    """
    Surgically merge Stage-2 corrected medicines back into Pass-1 raw prescription:
    - High-confidence DGDA-verified medicines remain untouched (preserving agreement & metadata).
    - Only uncertain indices are updated with Stage-2 fields, preserving their original agreement.
    - Pass-1 patient vitals/demographics are preserved when Stage-2 returns nulls.
    """
    merged = raw.model_copy(deep=True)
    corr_meds = corrected.medicines
    if not corr_meds:
        return merged

    uncertain_set = set(uncertain_indices)
    high_conf_norms = {
        _norm(raw.medicines[i].brand_name)
        for i in range(len(raw.medicines))
        if i not in uncertain_set
    }
    used_corr: set[int] = set()

    for pos, u_idx in enumerate(uncertain_indices):
        orig = merged.medicines[u_idx]
        matched_corr: Optional[RawMedicine] = None

        if len(corr_meds) == len(raw.medicines) and u_idx not in used_corr:
            matched_corr = corr_meds[u_idx]
            used_corr.add(u_idx)
        elif len(corr_meds) == len(uncertain_indices) and pos not in used_corr:
            matched_corr = corr_meds[pos]
            used_corr.add(pos)
        else:
            target_norms = [_norm(orig.brand_name)] + [
                _norm(brand) for brand, _generic, _score in uncertain_items[pos].get("candidates", [])
            ]
            best_j: Optional[int] = None
            best_score = -1.0
            for j, cm in enumerate(corr_meds):
                if j in used_corr:
                    continue
                cn = _norm(cm.brand_name)
                if cn in high_conf_norms and cn not in target_norms:
                    continue
                score = max(
                    (difflib.SequenceMatcher(None, cn, tn).ratio() for tn in target_norms if tn),
                    default=0.0,
                )
                if score > best_score:
                    best_score = score
                    best_j = j
            if best_j is not None and best_score >= 0.45:
                matched_corr = corr_meds[best_j]
                used_corr.add(best_j)

        if matched_corr is None:
            continue

        merged.medicines[u_idx] = RawMedicine(
            brand_name=matched_corr.brand_name or orig.brand_name,
            generic_name_guess=matched_corr.generic_name_guess,
            form=matched_corr.form if matched_corr.form is not None else orig.form,
            strength=matched_corr.strength if matched_corr.strength is not None else orig.strength,
            dosage_raw=matched_corr.dosage_raw if matched_corr.dosage_raw is not None else orig.dosage_raw,
            timing_raw=matched_corr.timing_raw if matched_corr.timing_raw is not None else orig.timing_raw,
            duration_raw=matched_corr.duration_raw if matched_corr.duration_raw is not None else orig.duration_raw,
            instructions_raw=(
                matched_corr.instructions_raw
                if matched_corr.instructions_raw is not None
                else orig.instructions_raw
            ),
            confidence=matched_corr.confidence,
            agreement=orig.agreement,
        )

    for field in (
        "doctor_name",
        "prescription_date",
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
        if getattr(merged, field, None) is None and getattr(corrected, field, None) is not None:
            setattr(merged, field, getattr(corrected, field))

    if not merged.allergies and corrected.allergies:
        merged.allergies = list(corrected.allergies)

    return merged


def _run_dgda_grounding_loop(
    raw: RawPrescription,
    enhanced_img: bytes,
    enhanced_mt: str,
    extractor: Extractor,
) -> tuple[RawPrescription, bool, list[dict]]:
    """
    Stage-2 Vision + DGDA Grounding Loop:
    If any medicine has a non-DGDA generic (unresolved or LLM-guessed) or confidence < 0.75,
    supply top-5 DGDA catalog candidates in a sanitized self-correction prompt and surgically
    merge corrected uncertain entries back into Pass-1 results.
    """
    if (
        not raw.is_prescription
        or not raw.medicines
        or isinstance(extractor, MockExtractor)
        or not _supports_prompt_override(extractor)
    ):
        return raw, False, []

    uncertain_indices: list[int] = []
    uncertain_items: list[dict] = []
    for idx, med in enumerate(raw.medicines):
        _resolved, source = resolve_generic_with_source(med)
        if source != "dgda" or med.confidence < GROUNDING_CONFIDENCE_THRESHOLD:
            sanitized_brand = _sanitize_brand_for_prompt(med.brand_name)
            candidates = get_top_dgda_candidates(sanitized_brand, limit=5)
            if candidates:
                uncertain_indices.append(idx)
                uncertain_items.append(
                    {
                        "brand_name": sanitized_brand,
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
            merged = _surgical_merge_grounding(raw, corrected, uncertain_indices, uncertain_items)
            logger.info(
                "DGDA Grounding Loop surgical self-correction completed for %d uncertain item(s).",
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
    - Multi-View Pass 2: OpenCV CLAHE + Deskew + Unsharp image (temp=0.2)
    - Multi-View Pass 3: Enhanced image + diverse model/provider (temp=0.3)
    - Stage-2 DGDA Grounding Loop: Self-correction with top-5 DGDA candidates when
      any medicine is unresolved/LLM-guessed or has confidence < 0.75.
    """
    t0 = time.perf_counter()
    extractor = extractor or get_extractor()
    img, mt = prepare_image(image)
    enhanced_img, enhanced_mt = prepare_enhanced_image(image)
    adaptive_triggered = False
    multiview_used = False
    run_results: List[ExtractionResult] = []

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
                ex.submit(_call_extract_with_meta, extractor, p_img, p_mt, temp, None, diverse)
                for p_img, p_mt, temp, diverse in selected
            ]
            run_results = [f.result() for f in futures]
    else:
        pass1_res = _call_extract_with_meta(extractor, img, mt, temperature=0.0, prefer_diverse=False)
        run_results = [pass1_res]
        if adaptive and not isinstance(extractor, MockExtractor) and _needs_adaptive_revote(pass1_res.prescription):
            adaptive_triggered = True
            multiview_used = True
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
                    for fut in extra_futures:
                        try:
                            run_results.append(fut.result())
                        except Exception as exc:
                            logger.warning("Adaptive secondary pass failed gracefully: %s", type(exc).__name__)
            except Exception as exc:
                logger.warning("Adaptive pass pool failed gracefully: %s", type(exc).__name__)

    runs = [r.prescription for r in run_results]
    raw = vote_runs(runs)
    raw, grounding_triggered, grounding_items = _run_dgda_grounding_loop(
        raw, enhanced_img, enhanced_mt, extractor
    )

    result = validate_prescription(raw, patient_context)
    primary_meta = run_results[0] if run_results else None
    provider_used = (primary_meta.provider if primary_meta else None) or getattr(extractor, "last_provider_used", None) or "vision-llm"
    model_used = (primary_meta.model if primary_meta else None) or getattr(extractor, "last_model_used", None)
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
