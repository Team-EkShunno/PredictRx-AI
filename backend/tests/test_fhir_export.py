"""Tests for HL7 FHIR R4 Bundle export."""
from app.schemas.analysis import (
    AnalysisMetaSchema,
    AnalysisSummarySchema,
    BanglaPatientCompanionSchema,
    ClinicalRiskAnalysisSchema,
    ClinicianReviewStateSchema,
    DrugInteractionSchema,
    PatientContextSchema,
    PrescriptionAlertSchema,
    PrescriptionAnalysisResult,
    ValidatedMedicineSchema,
)
from app.services.fhir_export_service import build_fhir_r4_bundle


def test_build_fhir_r4_bundle_contains_all_core_resources():
    sample = PrescriptionAnalysisResult(
        analysis_id="an-101",
        prescription_id="RX-2026-0001",
        timestamp="2026-12-07T06:00:00Z",
        meta=AnalysisMetaSchema(),
        patient_context=PatientContextSchema(
            patient_id="PRX-BD-001",
            name="Rahim Uddin",
            age=62,
            gender="Male",
            egfr=34.5,
        ),
        extracted_prescription=[
            ValidatedMedicineSchema(
                brand_name="Rolac 10",
                generic_name="Ketorolac",
                strength="10 mg",
                dosage_syntax="1+0+1",
                frequency_per_day=2.0,
                timing="After Meal",
                duration_days=14,
                syntax_valid=False,
            )
        ],
        prescription_level_alerts=[
            PrescriptionAlertSchema(
                code="RENAL_NSAID_AKI_CONTRAINDICATION",
                severity="CRITICAL",
                message="Ketorolac contraindicated in CKD Stage 3.",
            )
        ],
        drug_interactions=[
            DrugInteractionSchema(
                id="int-1",
                drug_a="Ketorolac",
                drug_b="Olmesartan",
                severity="CRITICAL",
                clinical_significance="High AKI risk.",
                evidence_source="KDIGO 2024",
                recommended_action="Discontinue NSAID.",
            )
        ],
        clinical_risk=ClinicalRiskAnalysisSchema(
            risk_score=88.5,
            risk_classification="CRITICAL",
            calibrated_probability_note="Severe renal toxicity hazard.",
            aki_risk_percentage=42.0,
            gi_bleed_risk_percentage=19.0,
        ),
        bangla_companion=BanglaPatientCompanionSchema(
            patient_id="PRX-BD-001",
            date_bengali="০৭ ডিসেম্বর ২০২৬",
            overview_bengali="সতর্কতা প্রয়োজন।",
            critical_safety_notice_bengali="কিডনির ঝুঁকি রয়েছে।",
            emergency_instructions_bengali="চিকিৎসকের সাথে যোগাযোগ করুন।",
        ),
        summary=AnalysisSummarySchema(
            medicine_count=1,
            syntax_errors_count=1,
            critical_issues_count=2,
            needs_review_count=1,
            legibility=0.95,
            overall_safety_rating="HIGH_RISK_INTERVENTION_NEEDED",
        ),
        clinician_review=ClinicianReviewStateSchema(),
    )

    bundle = build_fhir_r4_bundle(sample)
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"

    resource_types = [e["resource"]["resourceType"] for e in bundle["entry"]]
    assert "Patient" in resource_types
    assert "MedicationRequest" in resource_types
    assert "DetectedIssue" in resource_types
    assert "RiskAssessment" in resource_types

    med_req = next(e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == "MedicationRequest")
    assert med_req["status"] == "on-hold"
    assert med_req["dispenseRequest"]["expectedSupplyDuration"]["value"] == 14