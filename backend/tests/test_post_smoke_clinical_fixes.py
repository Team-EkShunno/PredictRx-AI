"""Regression tests for post-live smoke test clinical accuracy & UX fixes."""
from __future__ import annotations

from app.ml.risk_predictor import ClinicalRiskPredictor
from app.schemas.analysis import PatientContextSchema, ValidatedMedicineSchema
from app.services.bangla_companion_service import BanglaCompanionService
from app.services.interaction_service import InteractionService


def test_naproxen_shap_never_outputs_ketorolac_and_blank_egfr_never_outputs_lt60():
    predictor = ClinicalRiskPredictor()
    patient = PatientContextSchema(
        name="Smoke Test Patient",
        age=52,
        gender="Male",
        egfr=None,
        creatinine=None,
        conditions=[],
    )
    meds = [
        ValidatedMedicineSchema(
            brand_name="Ecosprin 75mg",
            generic_name="Aspirin",
            dosage_syntax="0+1+0",
            duration_days=30,
            syntax_valid=True,
            syntax_note="Valid",
        ),
        ValidatedMedicineSchema(
            brand_name="Clopid 75mg",
            generic_name="Clopidogrel",
            dosage_syntax="0+1+0",
            duration_days=30,
            syntax_valid=True,
            syntax_note="Valid",
        ),
        ValidatedMedicineSchema(
            brand_name="Seclo 20mg",
            generic_name="Omeprazole",
            dosage_syntax="1+0+1",
            duration_days=30,
            syntax_valid=True,
            syntax_note="Valid",
        ),
        ValidatedMedicineSchema(
            brand_name="Naprox 500mg",
            generic_name="Naproxen",
            dosage_syntax="1+0+1",
            duration_days=7,
            syntax_valid=True,
            syntax_note="Valid",
        ),
    ]

    result = predictor.predict(patient, meds, interactions=[])

    # 1. No Ketorolac hallucination in SHAP features
    for feat in result.shap_features:
        assert "ketorolac" not in feat.feature.lower()
        assert "ketorolac" not in feat.clinical_explanation.lower()

    # Check direct mapper for Naproxen 7 days
    nsaid_driver = predictor._map_shap_feature(
        "nsaid_duration_days", 7.0, 14.0, patient, nsaid_name="Naproxen"
    )
    assert nsaid_driver is not None
    assert "Naproxen" in nsaid_driver.feature
    assert "Ketorolac" not in nsaid_driver.feature

    # 2. Blank eGFR / has_ckd=0 protective driver must NOT output "<60 mL/min" as impaired
    ckd_driver = predictor._map_shap_feature("has_ckd", 0, -6.0, patient)
    assert ckd_driver is not None
    assert "Preserved" in ckd_driver.feature
    assert ckd_driver.value == "Not provided"
    assert not ckd_driver.feature.startswith("Reduced Baseline eGFR")


def test_naproxen_antiplatelet_ddi_surfaced_alongside_clopidogrel_omeprazole(client, db_session):
    svc = InteractionService(db_session)
    hits = svc.evaluate_interactions(["Aspirin", "Clopidogrel", "Omeprazole", "Naproxen"])

    # Should surface both CYP2C19 Clopidogrel+Omeprazole AND NSAID+ANTIPLATELET
    assert any("clopidogrel" in f"{h.drug_a} {h.drug_b}".lower() and "omeprazole" in f"{h.drug_a} {h.drug_b}".lower() for h in hits)
    assert any(h.id == "CLASS-NSAID-ANTIPLATELET" and h.severity == "HIGH" for h in hits)


def test_bangla_companion_maps_naproxen_purpose():
    svc = BanglaCompanionService()
    patient = PatientContextSchema(name="Test", age=40, gender="Male")
    meds = [
        ValidatedMedicineSchema(
            brand_name="Naprox 500mg",
            generic_name="Naproxen",
            dosage_syntax="1+0+1",
            timing="After Meal",
            duration_days=7,
            syntax_valid=True,
            syntax_note="Valid",
        )
    ]
    companion = svc.generate(patient, meds)
    assert companion.medicines[0].purpose_bengali == "ব্যথা ও প্রদাহ কমাতে"


def test_comet_850_preserves_ocr_strength_and_amoxicillin_purpose(client, db_session):
    from app.services.analysis_orchestrator import AnalysisOrchestrator

    orchestrator = AnalysisOrchestrator(db_session)
    res = orchestrator.analyze(
        raw_medications=[
            {
                "brand_name": "Comet 850mg",
                "dosage_raw": "1+0+1",
                "duration_raw": "30 days",
                "timing_raw": "After Meal",
            },
            {
                "brand_name": "Moxacil 500mg",
                "dosage_raw": "1+1+1",
                "duration_raw": "7 days",
                "timing_raw": "After Meal",
            },
        ],
        patient_context=PatientContextSchema(name="Stress Test", age=55, gender="Male", egfr=28.0),
    )

    comet = res.extracted_prescription[0]
    assert comet.generic_name and "metformin" in comet.generic_name.lower()
    assert "850" in (comet.strength or "")
    assert "500" not in (comet.strength or "")

    moxacil_bn = res.bangla_companion.medicines[1]
    assert moxacil_bn.purpose_bengali == "ব্যাকটেরিয়াল সংক্রমণ (ইনফেকশন) নিরাময়ে"


def test_clopidogrel_esomeprazole_mechanism_names_esomeprazole(client, db_session):
    svc = InteractionService(db_session)
    hits = svc.evaluate_interactions(["Clopidogrel", "Esomeprazole"])
    assert len(hits) >= 1
    ppi_hit = next(h for h in hits if "cyp2c19" in (h.mechanism or "").lower())
    assert "esomeprazole" in (ppi_hit.mechanism or "").lower()
    assert "esesomeprazole" not in (ppi_hit.mechanism or "").lower()


def test_clopidogrel_warfarin_never_mentions_nsaid(client, db_session):
    svc = InteractionService(db_session)
    hits = svc.evaluate_interactions(["Clopidogrel", "Warfarin"])
    assert len(hits) >= 1
    for h in hits:
        assert "nsaid" not in (h.mechanism or "").lower()
        assert "nsaid" not in (h.recommended_action or "").lower()


def test_bangla_companion_morning_and_night_timings():
    svc = BanglaCompanionService()
    patient = PatientContextSchema(name="Test", age=60, gender="Male")
    meds = [
        ValidatedMedicineSchema(
            brand_name="Lasix 40mg",
            generic_name="Furosemide",
            dosage_syntax="1+0+0",
            timing="Morning",
            duration_days=30,
            syntax_valid=True,
            syntax_note="Valid",
        ),
        ValidatedMedicineSchema(
            brand_name="Warfarin 5mg",
            generic_name="Warfarin",
            dosage_syntax="0+0+1/2",
            timing="Bedtime",
            duration_days=30,
            syntax_valid=True,
            syntax_note="Valid",
        ),
    ]
    companion = svc.generate(patient, meds)
    assert companion.medicines[0].timing_bengali == "সকালে খাবেন"
    assert companion.medicines[1].timing_bengali == "রাতে ঘুমানোর আগে খাবেন"


def test_known_dgda_brands_suppress_stale_llm_guessed_generic(client, db_session):
    from app.services.analysis_orchestrator import AnalysisOrchestrator

    orchestrator = AnalysisOrchestrator(db_session)
    res = orchestrator.analyze(
        raw_medications=[
            {
                "brand_name": "Angilock 50mg",
                "dosage_raw": "1+0+0",
                "duration_raw": "30 days",
                "timing_raw": "p/c",
                "issues": [{"code": "LLM_GUESSED_GENERIC", "severity": "INFO", "message": "stale"}],
            },
            {
                "brand_name": "Lasix 40mg",
                "dosage_raw": "1+0+0",
                "duration_raw": "30 days",
                "timing_raw": "morning",
                "issues": [{"code": "LLM_GUESSED_GENERIC", "severity": "INFO", "message": "stale"}],
            },
            {
                "brand_name": "Moxacil 500mg",
                "dosage_raw": "1+1+1",
                "duration_raw": "7 days",
                "timing_raw": "p/c",
                "issues": [{"code": "LLM_GUESSED_GENERIC", "severity": "INFO", "message": "stale"}],
            },
        ],
        patient_context=PatientContextSchema(name="Stress Test", age=60, gender="Male"),
    )
    for med in res.extracted_prescription:
        assert med.generic_name is not None
        assert not any(i.code in ("LLM_GUESSED_GENERIC", "UNVERIFIED_DRUG_MANUAL_REVIEW") for i in med.issues)
