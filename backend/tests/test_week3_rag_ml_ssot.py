"""Week 3 tests: SSOT BRAND_SEED alignment, Hybrid Clinical RAG, and Multi-Output XGBoost + SHAP."""

import json
from pathlib import Path

from app.ml.risk_predictor import FEATURE_NAMES, ClinicalRiskPredictor
from app.schemas.analysis import DrugInteractionSchema, PatientContextSchema, ValidatedMedicineSchema
from app.services.clinical_rag_service import clinical_rag_service
from app.services.drug_normalization_service import BRAND_SEED as BACKEND_BRAND_SEED


def test_ssot_brand_seed_alignment():
    """Backend and AI Engine share the exact same SSOT shared_brand_seed.json without conflicts."""
    ssot_path = Path(__file__).resolve().parents[2] / "ai_engine" / "app" / "shared_brand_seed.json"
    assert ssot_path.exists()
    ssot = json.loads(ssot_path.read_text(encoding="utf-8"))
    assert len(ssot) >= 50
    for brand, generic in ssot.items():
        assert brand in BACKEND_BRAND_SEED
        assert BACKEND_BRAND_SEED[brand] == generic


def test_hybrid_clinical_rag_retrieves_case_specific_citations():
    """Hybrid RAG returns pediatric Reye citation for pediatric aspirin, and KDIGO/CMAJ for CKD+NSAID."""
    ped_patient = PatientContextSchema(name="Master Ayan", age=8, gender="Male", conditions=["Fever"])
    ped_meds = [
        ValidatedMedicineSchema(
            brand_name="Ecospirin 75",
            generic_name="Aspirin",
            dosage_syntax="1+0+0",
            duration_days=5,
        )
    ]
    ped_cites = clinical_rag_service.retrieve(ped_patient, ped_meds, [], top_k=3)
    assert len(ped_cites) == 3
    assert any("Reye" in c.title or "Aspirin" in c.title for c in ped_cites)
    assert all(c.quote and len(c.quote) > 20 for c in ped_cites)

    ckd_patient = PatientContextSchema(name="Rokeya", age=62, gender="Female", egfr=34.0, conditions=["CKD Stage 3b"])
    ckd_meds = [
        ValidatedMedicineSchema(brand_name="Rolac 10", generic_name="Ketorolac Tromethamine", duration_days=14),
        ValidatedMedicineSchema(brand_name="Angilock 50", generic_name="Losartan", duration_days=30),
        ValidatedMedicineSchema(brand_name="Lasix 40", generic_name="Furosemide", duration_days=30),
    ]
    ckd_cites = clinical_rag_service.retrieve(ckd_patient, ckd_meds, [], top_k=4)
    sources_joined = " ".join(c.source for c in ckd_cites)
    assert "KDIGO" in sources_joined or "CMAJ" in sources_joined or "DGDA" in sources_joined


def test_multi_output_xgboost_and_new_features():
    """Multi-Output XGBoost loads all 3 heads (aki, gi_bleed, cardio) and responds to new features."""
    predictor = ClinicalRiskPredictor()
    assert "aki" in predictor.models
    assert "gi_bleed" in predictor.models
    assert "cardio" in predictor.models
    assert len(FEATURE_NAMES) == 21

    baseline_patient = PatientContextSchema(name="Baseline", age=35, gender="Male", egfr=95.0, systolic_bp=118)
    baseline_meds = [ValidatedMedicineSchema(brand_name="Napa", generic_name="Paracetamol", duration_days=3)]
    baseline_res = predictor.predict(baseline_patient, baseline_meds, [])

    high_gi_cv_patient = PatientContextSchema(
        name="High Risk",
        age=70,
        gender="Male",
        egfr=75.0,
        systolic_bp=168,
        conditions=["Hypertension", "Chronic Liver Disease"],
    )
    high_gi_cv_meds = [
        ValidatedMedicineSchema(brand_name="Rolac 10", generic_name="Ketorolac Tromethamine", duration_days=14),
        ValidatedMedicineSchema(brand_name="Warf 5", generic_name="Warfarin", duration_days=30),
        ValidatedMedicineSchema(brand_name="Deltasone 10", generic_name="Prednisolone", duration_days=14),
        ValidatedMedicineSchema(brand_name="Zimax 500", generic_name="Azithromycin", duration_days=5),
        ValidatedMedicineSchema(brand_name="Motigut 10", generic_name="Domperidone", duration_days=7),
    ]
    feats = predictor.extract_features(high_gi_cv_patient, high_gi_cv_meds, [])
    assert int(feats["anticoagulant_prescribed"].iloc[0]) == 1
    assert int(feats["steroid_prescribed"].iloc[0]) == 1
    assert int(feats["hepatic_impairment"].iloc[0]) == 1
    assert int(feats["qt_prolonging_count"].iloc[0]) == 2

    high_res = predictor.predict(high_gi_cv_patient, high_gi_cv_meds, [])
    assert high_res.gi_bleed_risk_percentage > baseline_res.gi_bleed_risk_percentage + 25.0
    assert high_res.cardiovascular_risk_percentage > baseline_res.cardiovascular_risk_percentage + 20.0
    assert len(high_res.shap_features) > 0
