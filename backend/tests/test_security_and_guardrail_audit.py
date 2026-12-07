"""Regression tests for Phase-2 Backend Security & Clinical Guardrail Audit."""
from app.core.security_middleware import _resolve_rate_policy, _sanitize_request_id
from app.schemas.analysis import PatientContextSchema, ValidatedMedicineSchema
from app.services.clinical_guardrail_service import ClinicalGuardrailService


def test_age_zero_unknown_does_not_trigger_pediatric_false_positives():
    svc = ClinicalGuardrailService()
    patient = PatientContextSchema(age=0, gender="Male")
    meds = [
        ValidatedMedicineSchema(brand_name="Ecospirin 75", generic_name="Aspirin", strength="75 mg", frequency_per_day=1),
        ValidatedMedicineSchema(brand_name="Ciprocin 500", generic_name="Ciprofloxacin", strength="500 mg", frequency_per_day=2),
        ValidatedMedicineSchema(brand_name="Doxycap 100", generic_name="Doxycycline", strength="100 mg", frequency_per_day=2),
    ]
    report = svc.evaluate(patient, meds)
    codes = {a.code for a in report.prescription_alerts}
    assert "PEDIATRIC_REYES_SYNDROME" not in codes
    assert "PEDIATRIC_FLUOROQUINOLONE_CONTRAINDICATION" not in codes
    assert "PEDIATRIC_TETRACYCLINE_CONTRAINDICATION" not in codes


def test_potassium_salt_forms_safe_in_severe_ckd_while_supplements_flagged():
    svc = ClinicalGuardrailService()
    ckd_patient = PatientContextSchema(age=65, gender="Male", egfr=22.0, conditions=["CKD Stage 4"])
    meds = [
        ValidatedMedicineSchema(brand_name="Moxaclav 625", generic_name="Amoxicillin + Potassium Clavulanate", strength="625 mg"),
        ValidatedMedicineSchema(brand_name="Angilock 50", generic_name="Losartan Potassium", strength="50 mg"),
        ValidatedMedicineSchema(brand_name="K-Lite", generic_name="Potassium Chloride", strength="600 mg"),
    ]
    report = svc.evaluate(ckd_patient, meds)
    hyperkalemia_drugs = [
        c["drug"] for c in report.contraindications if c["code"] == "RENAL_HYPERKALEMIA_CONTRAINDICATION"
    ]
    assert "Moxaclav 625" not in hyperkalemia_drugs
    assert "Angilock 50" not in hyperkalemia_drugs
    assert "K-Lite" in hyperkalemia_drugs


def test_allergy_placeholders_ignored_and_word_boundary_enforced():
    svc = ClinicalGuardrailService()
    patient = PatientContextSchema(age=40, gender="Female", allergies=["None", "No", "NKDA"])
    meds = [
        ValidatedMedicineSchema(brand_name="Tenoloc 50", generic_name="Atenolol", strength="50 mg"),
    ]
    report = svc.evaluate(patient, meds)
    assert report.critical_count == 0
    assert report.prescription_alerts == []


def test_request_id_sanitization_and_recheck_rate_policy(client):
    # Malicious CRLF / log-injection Request-ID must be replaced with a clean UUID
    bad_id = "abc\r\nFAKE_LOG_ENTRY"
    sanitized = _sanitize_request_id(bad_id)
    assert "\r" not in sanitized and "\n" not in sanitized and sanitized != bad_id
    assert _sanitize_request_id("req-trace_123.ok") == "req-trace_123.ok"

    # Rate policy covers /recheck and trailing slashes
    assert _resolve_rate_policy("/api/v1/predict-rx/recheck/")[0] == "ai_cdss"

    # PHI endpoints must return Cache-Control: no-store
    resp = client.get("/api/v1/patients", headers={"X-Request-ID": "valid-req-01"})
    assert resp.headers.get("X-Request-ID") == "valid-req-01"
    assert resp.headers.get("Cache-Control") == "no-store"