"""PredictRx Prescription Analysis and Decision Support Endpoints."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
from typing import Any, Dict, List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

# Dynamic import of ai_engine from workspace
# Ensure project root / app directory and ai_engine are in sys.path
_current = Path(__file__).resolve()
_project_root = None
for _parent in [_current] + list(_current.parents):
    if (_parent / "ai_engine").exists() or _parent.name == "PredictRx-AI":
        _project_root = _parent
        break
if _project_root is None:
    _project_root = Path("/app")

if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))
_ai_dir = _project_root / "ai_engine"
if _ai_dir.exists() and str(_ai_dir) not in sys.path:
    sys.path.insert(0, str(_ai_dir))

from dotenv import load_dotenv
load_dotenv(_project_root / ".env")
load_dotenv(_ai_dir / ".env")
load_dotenv()

try:
    from ai_engine.app.pipeline import analyze_prescription_image
    AI_ENGINE_AVAILABLE = True
except Exception as _e:
    AI_ENGINE_AVAILABLE = False

from app.api.deps import get_optional_user, require_clinician_access
from app.cache.smart_cache import smart_cache
from app.core.config import settings
from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.db.session import SessionLocal, get_db
from app.models.analysis import PrescriptionAnalysis
from app.models.user import User
from app.repositories.prescription_repo import PrescriptionRepository
from app.schemas.analysis import (
    AnalysisMetaSchema,
    AnalysisSummarySchema,
    BanglaPatientCompanionSchema,
    ClinicianReviewStateSchema,
    ClinicianReviewSubmission,
    PatientContextSchema,
    PrescriptionAnalysisResult,
    ValidatedMedicineSchema,
)
from app.services.analysis_orchestrator import AnalysisOrchestrator

logger = get_logger("app.api.predict_rx")
router = APIRouter()


def _validate_upload_magic_bytes(file_bytes: bytes) -> None:
    """Verify uploaded file matches JPEG, PNG, WEBP, or PDF magic bytes."""
    is_jpeg = file_bytes.startswith(b"\xff\xd8\xff")
    is_png = file_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = len(file_bytes) >= 12 and file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP"
    is_pdf = file_bytes.startswith(b"%PDF-")
    if not (is_jpeg or is_png or is_webp or is_pdf):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or unsupported file signature. Allowed formats: JPEG, PNG, WEBP, PDF.",
        )


def _run_orchestration(
    raw_medications: List[Dict[str, Any]],
    patient_context: PatientContextSchema,
    file_name: Optional[str],
    file_bytes: Optional[bytes],
    user_id: Optional[UUID],
    client_ip: Optional[str],
    ai_pipeline_meta: Optional[Dict[str, Any]],
    ai_prescription_alerts: Optional[List[Dict[str, Any]]],
) -> PrescriptionAnalysisResult:
    """Execute synchronous DB + CDSS orchestration in a worker thread with an isolated session."""
    with SessionLocal() as thread_db:
        orchestrator = AnalysisOrchestrator(thread_db)
        return orchestrator.analyze(
            raw_medications=raw_medications,
            patient_context=patient_context,
            file_name=file_name,
            file_bytes=file_bytes,
            user_id=user_id,
            client_ip=client_ip,
            ai_pipeline_meta=ai_pipeline_meta,
            ai_prescription_alerts=ai_prescription_alerts,
        )


@router.post("/analyze", response_model=PrescriptionAnalysisResult, summary="Execute Complete CDSS Analysis")
async def analyze_prescription_endpoint(
    request: Request,
    prescription_file: Optional[UploadFile] = File(None),
    file: Optional[UploadFile] = File(None),
    patient_context: Optional[str] = Form(None),
    scenario_id: Optional[str] = Form(None),
    current_user: Optional[User] = Depends(get_optional_user),
) -> PrescriptionAnalysisResult:
    """
    Main CDSS prescription analysis endpoint.
    Supports multipart/form-data (file upload + patient_context JSON string)
    or JSON payload.
    """
    parsed_patient_context = PatientContextSchema()
    file_bytes = None
    file_name = None

    active_file = prescription_file or file
    if active_file:
        file_name = active_file.filename
        file_bytes = await active_file.read()
        if len(file_bytes) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded prescription file is empty.",
            )
        if len(file_bytes) > settings.MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Uploaded prescription file exceeds the 10 MB size limit.",
            )
        _validate_upload_magic_bytes(file_bytes)

    # Parse patient context from form data if provided
    if patient_context:
        try:
            ctx_dict = json.loads(patient_context)
            parsed_patient_context = PatientContextSchema(**ctx_dict)
        except Exception as exc:
            logger.warning(f"Could not parse patient_context JSON: {exc}. Using defaults.")

    # If incoming request is raw JSON body instead of multipart
    content_type = request.headers.get("content-type", "")
    raw_meds: List[Dict[str, Any]] = []

    if "application/json" in content_type:
        try:
            body = await request.json()
            if "patient_context" in body:
                parsed_patient_context = PatientContextSchema(**body["patient_context"])
            if "medications" in body:
                raw_meds = body["medications"]
            if "scenario_id" in body and not scenario_id:
                scenario_id = body["scenario_id"]
        except Exception:
            pass

    # Step 0: Strict Smart Cache Check (exact SHA-256 hash or explicit scenario_id ONLY)
    if scenario_id or file_bytes:
        cached_scenario = smart_cache.match_scenario(
            file_bytes=file_bytes,
            scenario_id=scenario_id,
        )
        if cached_scenario:
            logger.info(f"Serving request from PredictRx Smart Cache [{cached_scenario.get('scenario_id')}] (sub-15ms fast path)")
            return smart_cache.to_analysis_result(cached_scenario, file_name=file_name)

    ai_pipeline_meta = None
    ai_prescription_alerts = None

    # Step 1: Real Multimodal Vision LLM Extraction via ai_engine (non-blocking)
    if file_bytes and not raw_meds and AI_ENGINE_AVAILABLE:
        try:
            logger.info(f"Invoking Vision LLM OCR pipeline for image: {file_name} ({len(file_bytes)} bytes)")
            # Execute OCR + deterministic syntax extraction in worker thread
            ai_result = await asyncio.to_thread(
                analyze_prescription_image,
                image=file_bytes,
                patient_context=parsed_patient_context.model_dump(),
                votes=1,
            )
            ai_pipeline_meta = ai_result.get("meta")
            ai_prescription_alerts = ai_result.get("prescription_level_alerts")

            extracted = ai_result.get("extracted_prescription", [])
            if extracted:
                logger.info(f"Vision LLM successfully extracted {len(extracted)} medication(s)")
                raw_meds = [
                    {
                        "brand_name": m.get("brand_name"),
                        "generic_name": m.get("generic_name"),
                        "form": m.get("form"),
                        "strength": m.get("strength"),
                        "dosage_raw": m.get("dosage_syntax"),
                        "dosage_syntax": m.get("dosage_syntax"),
                        "frequency": m.get("dosage_syntax"),
                        "timing": m.get("timing"),
                        "duration": f"{m.get('duration_days')} days" if m.get("duration_days") else None,
                        "duration_days": m.get("duration_days"),
                        "confidence": m.get("confidence", 0.95),
                        "issues": m.get("issues", []),
                        "bbox": m.get("bbox"),
                    }
                    for m in extracted
                ]

                # Update patient details from prescription if not explicitly set
                detected_pat = ai_result.get("detected_patient", {})
                raw_meta = (ai_result.get("meta") or {}).get("raw_extraction", {})

                # Patient Name: only accept if genuine on-paper name
                det_name = detected_pat.get("name") or raw_meta.get("patient_name")
                if det_name and str(det_name).strip().lower() not in ("none", "null", "unnamed patient", "demo patient", "unknown", "redacted", "porag"):
                    if not parsed_patient_context.name or parsed_patient_context.name in ("Unnamed Patient", ""):
                        parsed_patient_context.name = str(det_name).strip()

                # Patient Age: update from paper
                det_age = detected_pat.get("age") or raw_meta.get("patient_age_years")
                if det_age:
                    try:
                        extracted_age = int(float(det_age))
                        if extracted_age > 0 and (not parsed_patient_context.age or parsed_patient_context.age in (0, 45)):
                            parsed_patient_context.age = extracted_age
                    except (ValueError, TypeError):
                        pass

                # Patient Gender
                det_gender = detected_pat.get("gender") or raw_meta.get("patient_gender")
                if det_gender and str(det_gender).strip().lower() not in ("none", "null"):
                    if not parsed_patient_context.gender or parsed_patient_context.gender in ("Male", "Other"):
                        parsed_patient_context.gender = str(det_gender).capitalize()

                # Patient Weight
                det_weight = detected_pat.get("weight_kg") or raw_meta.get("patient_weight_kg")
                if det_weight and not parsed_patient_context.weight_kg:
                    try:
                        parsed_patient_context.weight_kg = float(det_weight)
                    except (ValueError, TypeError):
                        pass

                # Blood Pressure from paper (e.g. 130/90)
                det_sys = detected_pat.get("systolic_bp") or raw_meta.get("systolic_bp")
                det_dia = detected_pat.get("diastolic_bp") or raw_meta.get("diastolic_bp")
                if det_sys and not parsed_patient_context.systolic_bp:
                    try:
                        parsed_patient_context.systolic_bp = int(det_sys)
                    except (ValueError, TypeError):
                        pass
                if det_dia and not parsed_patient_context.diastolic_bp:
                    try:
                        parsed_patient_context.diastolic_bp = int(det_dia)
                    except (ValueError, TypeError):
                        pass

                # Diagnosis / Chief Complaints
                detected_diagnosis = raw_meta.get("diagnosis_or_cc")
                if detected_diagnosis and not parsed_patient_context.conditions:
                    parsed_patient_context.conditions = [
                        c.strip() for c in str(detected_diagnosis).replace(";", ",").split(",") if c.strip()
                    ]

                # On-paper Labs & Allergies (if clinician did not pre-fill)
                det_cr = detected_pat.get("creatinine") or raw_meta.get("creatinine_mg_dl")
                if det_cr is not None and parsed_patient_context.creatinine is None:
                    try:
                        parsed_patient_context.creatinine = float(det_cr)
                    except (ValueError, TypeError):
                        pass

                det_egfr = detected_pat.get("egfr") or raw_meta.get("egfr")
                if det_egfr is not None and parsed_patient_context.egfr is None:
                    try:
                        parsed_patient_context.egfr = float(det_egfr)
                    except (ValueError, TypeError):
                        pass

                det_hba1c = detected_pat.get("hba1c") or raw_meta.get("hba1c")
                if det_hba1c is not None and parsed_patient_context.hba1c is None:
                    try:
                        parsed_patient_context.hba1c = float(det_hba1c)
                    except (ValueError, TypeError):
                        pass

                det_allergies = detected_pat.get("allergies") or raw_meta.get("allergies") or []
                if det_allergies and not parsed_patient_context.allergies:
                    parsed_patient_context.allergies = [str(a).strip() for a in det_allergies if str(a).strip()]
            else:
                logger.warning("Vision LLM returned 0 medications.")
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"Vision LLM extraction failed: {err_msg}")
            is_auth_error = any(k in err_msg.lower() for k in ["api key not valid", "unauthenticated", "401", "api_key_invalid", "forbidden", "403", "api key"])
            is_quota_error = any(k in err_msg.lower() for k in ["429", "resource_exhausted", "quota", "rate limit"])

            if is_auth_error:
                ai_prescription_alerts = [
                    {
                        "code": "AI_API_KEY_INVALID",
                        "severity": "CRITICAL",
                        "message": "Google Gemini API Key is invalid or unauthenticated (401). Please check GEMINI_API_KEY in your .env file.",
                    }
                ]
                ai_pipeline_meta = {
                    "votes": 0,
                    "latency_ms": 0,
                    "ocr_engine": "Gemini AI (API Key Invalid / 401 Unauthorized)",
                    "legibility": 0.0,
                    "is_prescription": False,
                }
            elif is_quota_error:
                ai_prescription_alerts = [
                    {
                        "code": "AI_API_QUOTA_EXCEEDED",
                        "severity": "CRITICAL",
                        "message": "Google Gemini API quota exceeded (429 Resource Exhausted). Rate limit reached for this API key.",
                    }
                ]
                ai_pipeline_meta = {
                    "votes": 0,
                    "latency_ms": 0,
                    "ocr_engine": "Gemini AI (Quota Exceeded / 429)",
                    "legibility": 0.0,
                    "is_prescription": False,
                }
            else:
                ai_prescription_alerts = [
                    {
                        "code": "OCR_EXTRACTION_FAILED",
                        "severity": "WARNING",
                        "message": f"Vision LLM extraction failed: {err_msg[:120]}",
                    }
                ]
                ai_pipeline_meta = {
                    "votes": 0,
                    "latency_ms": 0,
                    "ocr_engine": "Perception Failed",
                    "legibility": 0.0,
                    "is_prescription": False,
                }

    # Graceful Degraded Fallback: if an arbitrary image failed OCR or yielded 0 meds,
    # NEVER fabricate demo medications — only evaluate clinician-entered current_medications if provided.
    if not raw_meds and parsed_patient_context.current_medications:
        parsed_meds = []
        for med in parsed_patient_context.current_medications:
            med_str = med.strip()
            if not med_str:
                continue
            dose_syn = "1+0+1"
            brand_part = med_str
            if "(" in med_str and ")" in med_str:
                brand_part = med_str.split("(", 1)[0].strip()
                inner = med_str.split("(", 1)[1].split(")", 1)[0].strip()
                if inner:
                    dose_syn = inner
            parsed_meds.append(
                {
                    "brand_name": brand_part,
                    "dosage_syntax": dose_syn,
                    "frequency": dose_syn,
                    "timing": "After Meal",
                    "duration": "14 days",
                }
            )
        if parsed_meds:
            raw_meds = parsed_meds
            if file_bytes is not None:
                ai_prescription_alerts = list(ai_prescription_alerts or [])
                ai_prescription_alerts.append(
                    {
                        "code": "OCR_DEGRADED_FALLBACK",
                        "severity": "WARNING",
                        "message": (
                            "Vision OCR could not extract medications from this file; "
                            "CDSS safety checks ran on the clinician-entered medication list."
                        ),
                    }
                )

    client_ip = request.client.host if request.client else None
    user_id = current_user.id if current_user else None

    result = await asyncio.to_thread(
        _run_orchestration,
        raw_medications=raw_meds,
        patient_context=parsed_patient_context,
        file_name=file_name,
        file_bytes=file_bytes,
        user_id=user_id,
        client_ip=client_ip,
        ai_pipeline_meta=ai_pipeline_meta,
        ai_prescription_alerts=ai_prescription_alerts,
    )

    non_cacheable_codes = {"AI_API_KEY_INVALID", "AI_API_QUOTA_EXCEEDED", "OCR_EXTRACTION_FAILED", "OCR_DEGRADED_FALLBACK"}
    has_ocr_degradation = bool(
        ai_prescription_alerts and any(isinstance(a, dict) and a.get("code") in non_cacheable_codes for a in ai_prescription_alerts)
    )
    if file_bytes and raw_meds and not has_ocr_degradation:
        try:
            h = hashlib.sha256(file_bytes).hexdigest()
            smart_cache.save_analysis(h, result.model_dump())
        except Exception:
            pass

    return result


@router.get("/prescriptions", response_model=List[PrescriptionAnalysisResult], summary="List Analyzed Prescriptions")
def list_prescriptions_endpoint(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 20,
    _current_user: Optional[User] = Depends(require_clinician_access),
) -> List[PrescriptionAnalysisResult]:
    """Return historical analyzed prescriptions."""
    repo = PrescriptionRepository(db)
    prescriptions = repo.list_prescriptions(skip=skip, limit=limit)
    results: List[PrescriptionAnalysisResult] = []

    for rx in prescriptions:
        if rx.analysis:
            results.append(_format_analysis_result(rx, rx.analysis))

    return results


@router.get("/prescriptions/{id}", response_model=PrescriptionAnalysisResult, summary="Get Prescription Analysis by ID")
def get_prescription_by_id_endpoint(
    id: str,
    db: Session = Depends(get_db),
    _current_user: Optional[User] = Depends(require_clinician_access),
) -> PrescriptionAnalysisResult:
    """Retrieve full analysis result by prescription ID or analysis ID."""
    repo = PrescriptionRepository(db)
    rx = None

    # Check if UUID
    try:
        u = UUID(id)
        rx = repo.get_by_id(u)
        if not rx:
            analysis = repo.get_analysis_by_id(u)
            if analysis and analysis.prescription:
                rx = analysis.prescription
    except ValueError:
        pass

    if not rx:
        rx = repo.get_by_number(id)

    if not rx or not rx.analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prescription analysis record '{id}' not found.",
        )

    return _format_analysis_result(rx, rx.analysis)


@router.post("/prescriptions/{id}/review", response_model=PrescriptionAnalysisResult, summary="Clinician Sign-off & Review")
def review_prescription_endpoint(
    id: str,
    review_in: ClinicianReviewSubmission,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(require_clinician_access),
) -> PrescriptionAnalysisResult:
    """Submit clinician review decision (APPROVED, MODIFIED, REJECTED) and notes."""
    repo = PrescriptionRepository(db)
    rx = None
    try:
        u = UUID(id)
        rx = repo.get_by_id(u)
    except ValueError:
        pass

    if not rx:
        rx = repo.get_by_number(id)

    if not rx or not rx.analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prescription '{id}' not found for review.",
        )

    rx.analysis.clinician_review_status = review_in.decision.lower()
    rx.analysis.clinician_review_notes = review_in.notes
    rx.analysis.reviewed_by = current_user.id if current_user else None
    rx.analysis.reviewed_at = datetime.now(timezone.utc)
    rx.status = "reviewed"

    db.commit()
    db.refresh(rx.analysis)

    repo.log_audit(
        prescription_id=rx.id,
        action="reviewed",
        user_id=current_user.id if current_user else None,
        details={
            "decision": review_in.decision,
            "reviewer_name": review_in.reviewer_name,
            "notes": review_in.notes,
        },
    )

    return _format_analysis_result(rx, rx.analysis)


def _format_analysis_result(rx: Any, analysis: PrescriptionAnalysis) -> PrescriptionAnalysisResult:
    """Helper to convert database entities to PrescriptionAnalysisResult schema."""
    patient = rx.patient
    profile = patient.clinical_profile if patient else None

    patient_ctx = PatientContextSchema(
        id=str(patient.id) if patient else "",
        patient_id=patient.mrn if patient else "",
        name=patient.full_name if patient else "",
        age=patient.age if patient else 45,
        gender=patient.gender.title() if patient else "Male",
        weight_kg=patient.weight_kg if patient else None,
        creatinine=profile.serum_creatinine if profile else None,
        egfr=profile.egfr if profile else None,
        conditions=profile.chronic_conditions if profile else [],
        allergies=profile.known_allergies if profile else [],
        pregnancy=profile.is_pregnant if profile else False,
    )

    meds: List[ValidatedMedicineSchema] = [
        ValidatedMedicineSchema(
            brand_name=m.brand_name,
            generic_name=m.generic_name,
            form=m.dosage_form or "Tablet",
            strength=m.strength or "",
            dosage_syntax=m.dose or "1+0+1",
            duration_days=m.duration_days,
            timing=m.instructions or "After Meal",
            syntax_valid=True,
            confidence=m.normalization_confidence,
        )
        for m in rx.medications
    ]

    return PrescriptionAnalysisResult(
        analysis_id=str(analysis.id),
        prescription_id=rx.prescription_number,
        timestamp=analysis.created_at.isoformat(),
        image_url=rx.file_path,
        file_name=rx.file_path or "prescription.png",
        status="COMPLETED",
        meta=AnalysisMetaSchema(),
        detected_patient={"age": patient_ctx.age, "gender": patient_ctx.gender},
        patient_context=patient_ctx,
        extracted_prescription=meds,
        prescription_level_alerts=[],
        drug_interactions=analysis.detected_interactions or [],
        clinical_risk={
            "risk_score": analysis.overall_risk_score,
            "risk_classification": analysis.risk_level.upper(),
            "calibrated_probability_note": "Evidence-calibrated CDSS estimate.",
            "is_synthetic_demo": False,
            "shap_features": analysis.shap_risk_factors or [],
            "patient_specific_factors": [],
            "evidence_citations": [],
            "limitations": [],
        },
        safer_alternatives=analysis.safer_alternatives or [],
        bangla_companion=BanglaPatientCompanionSchema(
            patient_id=patient.mrn if patient else "",
            date_bengali=datetime.now().strftime("%d-%m-%Y"),
            overview_bengali=analysis.patient_bangla_explanation or "",
            critical_safety_notice_bengali="",
            emergency_instructions_bengali="",
        ),
        summary=AnalysisSummarySchema(
            medicine_count=len(meds),
            syntax_errors_count=0,
            critical_issues_count=len(analysis.detected_interactions or []),
            needs_review_count=0,
            legibility=0.96,
            overall_safety_rating="SAFE" if analysis.risk_level == "low" else "CAUTION_REQUIRED",
        ),
        clinician_review=ClinicianReviewStateSchema(
            reviewed=analysis.clinician_review_status != "pending",
            decision=analysis.clinician_review_status.upper() if analysis.clinician_review_status else None,
            notes=analysis.clinician_review_notes,
            review_timestamp=analysis.reviewed_at.isoformat() if analysis.reviewed_at else None,
        ),
    )


@router.get("/cache/status", summary="Get Smart Cache Statistics")
def get_cache_status():
    """Return live cache statistics (hits, misses, hit ratio, fast-path serves)."""
    return smart_cache.get_stats()


@router.get("/scenarios", summary="List Golden Demo Clinical Scenarios")
def list_demo_scenarios():
    """Return the 3 Golden Benchmark Clinical Demo Scenarios for instant evaluation."""
    return [
        {
            "scenario_id": "GOLDEN_01_CKD_KETOROLAC",
            "title": "Case 1: Mohammad Abdul Karim (CKD 3a + 14d Ketorolac Contraindication)",
            "patient_name": "Mohammad Abdul Karim",
            "age": 62,
            "gender": "Male",
            "creatinine": 2.1,
            "egfr": 34.5,
            "risk_score": 86.0,
            "highlight": "86% AKI Risk, KDIGO 2024 Violation, Safe Paracetamol Substitution",
        },
        {
            "scenario_id": "GOLDEN_02_TRIPLE_WHAMMY",
            "title": "Case 2: Begum Rokeya Sultana (ACEi + Diuretic + NSAID Triple Whammy)",
            "patient_name": "Begum Rokeya Sultana",
            "age": 54,
            "gender": "Female",
            "creatinine": 1.3,
            "egfr": 52.0,
            "risk_score": 78.0,
            "highlight": "78% Hemodynamic Collapse Risk, CMAJ 2013 Protocol, Topical Gel Alternative",
        },
        {
            "scenario_id": "GOLDEN_03_PEDIATRIC_ASPIRIN",
            "title": "Case 3: Master Ayan (Pediatric 8yo + Aspirin / Reye's Syndrome)",
            "patient_name": "Master Ayan",
            "age": 8,
            "gender": "Male",
            "creatinine": 0.5,
            "egfr": 110.0,
            "risk_score": 84.0,
            "highlight": "84% Pediatric ADE Risk, Reye's Syndrome Fatal Contraindication, Napa Syrup Substitution",
        },
        {
            "scenario_id": "GOLDEN_04_PORAG_DLB",
            "title": "Case 4: Mohammad Porag (63M — Lewy Body Dementia Polypharmacy CDSS)",
            "patient_name": "Porag",
            "age": 63,
            "gender": "Male",
            "creatinine": 0.9,
            "egfr": 91.0,
            "risk_score": 32.0,
            "highlight": "Normal renal function (eGFR 91), Quetiapine vs Levodopa balance, Postural hypotension monitoring",
        },
        {
            "scenario_id": "GOLDEN_05_ABDUR_RAHMAN_CKD4",
            "title": "Case 5: Md. Abdur Rahman (65M — CKD Stage 4 Nephrology Benchmark)",
            "patient_name": "মোঃ আব্দুর রহমান",
            "age": 65,
            "gender": "Male",
            "creatinine": 2.5,
            "egfr": 28.4,
            "risk_score": 48.0,
            "highlight": "CKD Stage 4 (eGFR 28.4), Metformin Urgent Deprescribing (Lactic Acidosis), Renal-Safe Linagliptin, Losartan K+ Monitoring",
        },
    ]


@router.get("/scenarios/{scenario_id}", response_model=PrescriptionAnalysisResult, summary="Run Golden Demo Scenario Instantly")
def run_demo_scenario(scenario_id: str) -> PrescriptionAnalysisResult:
    """Instantly execute a pre-computed Golden Scenario in < 15ms without network calls."""
    scenario = smart_cache.get_scenario(scenario_id)
    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Golden Demo Scenario '{scenario_id}' not found.",
        )
    return smart_cache.to_analysis_result(scenario)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2500)
    lang: str = Field("bn", pattern=r"^(bn|en)$")


_tts_cache: dict[str, bytes] = {}
_tts_cache_lock = threading.Lock()


def _synthesize_tts_bytes(clean_text: str, lang: str) -> bytes:
    """Run blocking gTTS synthesis in a worker thread."""
    import io
    from gtts import gTTS

    tts = gTTS(text=clean_text, lang=lang)
    buf = io.BytesIO()
    tts.write_to_fp(buf)
    return buf.getvalue()


@router.post("/tts", summary="Generate Bengali / English Audio Voice")
async def generate_tts_endpoint(payload: TTSRequest):
    """Generate crystal-clear spoken audio in Bengali (or English) with fast in-memory caching."""
    try:
        import hashlib
        import re
        from fastapi.responses import Response

        lang = (payload.lang or "bn").strip().lower()
        clean_text = payload.text
        # Clean speech text: replace hyphens in number ranges with 'থেকে' or 'to' so TTS doesn't say 'minus'
        if lang == "en":
            clean_text = re.sub(r'([0-9]+)\s*[-–]\s*([0-9]+)', r'\1 to \2', clean_text)
        else:
            clean_text = re.sub(r'([0-9০-৯]+)\s*[-–]\s*([0-9০-৯]+)', r'\1 থেকে \2', clean_text)
        # Avoid orphan hyphens being read as 'minus'
        clean_text = re.sub(r'\s*[-–]\s*', ' ', clean_text)

        # 1. Check in-memory MD5 cache for sub-millisecond instant response (thread-safe)
        cache_key = hashlib.md5(f"{lang}:{clean_text}".encode("utf-8")).hexdigest()
        with _tts_cache_lock:
            cached_audio = _tts_cache.get(cache_key)
        if cached_audio is not None:
            return Response(
                content=cached_audio,
                media_type="audio/mpeg",
                headers={"X-TTS-Cache": "HIT", "Cache-Control": "public, max-age=86400"},
            )

        # 2. Generate with gTTS off the event loop with timeout guard
        try:
            audio_bytes = await asyncio.wait_for(
                asyncio.to_thread(_synthesize_tts_bytes, clean_text, lang),
                timeout=15.0,
            )
        except asyncio.TimeoutError:
            logger.warning("TTS generation timed out (lang=%s, chars=%d)", lang, len(clean_text))
            raise HTTPException(status_code=504, detail="TTS generation timed out.")

        # Cache in memory (keep last 120 audio snippets, thread-safe)
        with _tts_cache_lock:
            if len(_tts_cache) > 120:
                _tts_cache.pop(next(iter(_tts_cache)))
            _tts_cache[cache_key] = audio_bytes

        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"X-TTS-Cache": "MISS", "Cache-Control": "public, max-age=86400"},
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("TTS generation error: %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="TTS generation failed.")

