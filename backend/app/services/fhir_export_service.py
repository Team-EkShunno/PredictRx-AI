"""HL7 FHIR R4 Bundle exporter for EHR interoperability (OpenMRS / Bahmni / DHIS2)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List
import uuid

from app.schemas.analysis import PrescriptionAnalysisResult


def _map_fhir_severity(severity: str) -> str:
    sev = (severity or "").upper()
    if sev in ("CRITICAL", "HIGH"):
        return "high"
    if sev in ("WARNING", "MODERATE"):
        return "moderate"
    return "low"


def _map_fhir_gender(gender: str | None) -> str:
    g = (gender or "").strip().lower()
    if g.startswith("m"):
        return "male"
    if g.startswith("f"):
        return "female"
    if g == "other":
        return "other"
    return "unknown"


def build_fhir_r4_bundle(result: PrescriptionAnalysisResult) -> Dict[str, Any]:
    """Convert a PrescriptionAnalysisResult into a standards-compliant HL7 FHIR R4 Bundle."""
    bundle_id = f"predictrx-{result.prescription_id or uuid.uuid4().hex[:8]}"
    patient_id = result.patient_context.patient_id or result.patient_context.id or f"pat-{uuid.uuid4().hex[:8]}"
    patient_ref = f"Patient/{patient_id}"
    timestamp = result.timestamp or datetime.now(timezone.utc).isoformat()

    entries: List[Dict[str, Any]] = []

    # 1. Patient Resource
    patient_resource: Dict[str, Any] = {
        "resourceType": "Patient",
        "id": str(patient_id),
        "identifier": [
            {
                "system": "https://predictrx.bd/mrn",
                "value": str(patient_id),
            }
        ],
        "name": [{"text": result.patient_context.name or "Unnamed Patient"}],
        "gender": _map_fhir_gender(result.patient_context.gender),
        "extension": [
            {
                "url": "https://predictrx.bd/fhir/StructureDefinition/patient-age-years",
                "valueInteger": int(result.patient_context.age),
            }
        ],
    }
    entries.append({"fullUrl": f"urn:uuid:{patient_id}", "resource": patient_resource})

    # 2. MedicationRequest Resources (one per extracted medicine)
    for idx, med in enumerate(result.extracted_prescription, start=1):
        med_req_id = f"medreq-{idx}"
        coding = [
            {
                "system": "https://dgda.gov.bd/brand",
                "display": med.brand_name,
            }
        ]
        if med.generic_name:
            coding.append(
                {
                    "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                    "display": med.generic_name,
                }
            )

        dosage_entry: Dict[str, Any] = {
            "text": " ".join(
                part
                for part in [med.dosage_syntax or "As directed", med.timing or ""]
                if part
            ).strip(),
        }
        if med.frequency_per_day:
            dosage_entry["timing"] = {
                "repeat": {
                    "frequency": med.frequency_per_day,
                    "period": 1,
                    "periodUnit": "d",
                }
            }

        med_request: Dict[str, Any] = {
            "resourceType": "MedicationRequest",
            "id": med_req_id,
            "status": "active" if med.syntax_valid else "on-hold",
            "intent": "order",
            "medicationCodeableConcept": {
                "coding": coding,
                "text": f"{med.brand_name} ({med.generic_name or 'Unmapped'}) {med.strength or ''}".strip(),
            },
            "subject": {"reference": patient_ref},
            "authoredOn": timestamp,
            "dosageInstruction": [dosage_entry],
        }
        if med.duration_days:
            med_request["dispenseRequest"] = {
                "expectedSupplyDuration": {
                    "value": med.duration_days,
                    "unit": "days",
                    "system": "http://unitsofmeasure.org",
                    "code": "d",
                }
            }
        entries.append({"fullUrl": f"urn:uuid:{med_req_id}", "resource": med_request})

    # 3. DetectedIssue Resources (Drug Interactions & Clinical Guardrail Alerts)
    issue_idx = 1
    for inter in result.drug_interactions:
        detected_issue: Dict[str, Any] = {
            "resourceType": "DetectedIssue",
            "id": f"issue-{issue_idx}",
            "status": "final",
            "code": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "code": "DRG",
                        "display": "Drug Interaction Alert",
                    }
                ]
            },
            "severity": _map_fhir_severity(inter.severity),
            "patient": {"reference": patient_ref},
            "identifiedDateTime": timestamp,
            "detail": f"{inter.drug_a} + {inter.drug_b}: {inter.clinical_significance}",
            "mitigation": [
                {
                    "action": {
                        "text": inter.recommended_action,
                    }
                }
            ],
        }
        entries.append({"fullUrl": f"urn:uuid:issue-{issue_idx}", "resource": detected_issue})
        issue_idx += 1

    for alert in result.prescription_level_alerts:
        if alert.severity not in ("CRITICAL", "WARNING"):
            continue
        detected_issue = {
            "resourceType": "DetectedIssue",
            "id": f"issue-{issue_idx}",
            "status": "final",
            "code": {"text": alert.code},
            "severity": _map_fhir_severity(alert.severity),
            "patient": {"reference": patient_ref},
            "identifiedDateTime": timestamp,
            "detail": alert.message,
        }
        entries.append({"fullUrl": f"urn:uuid:issue-{issue_idx}", "resource": detected_issue})
        issue_idx += 1

    # 4. RiskAssessment Resource (ML Clinical Risk Score)
    predictions: List[Dict[str, Any]] = [
        {
            "outcome": {"text": "Overall Pharmacotherapy Adverse Event Risk"},
            "probabilityDecimal": round(min(1.0, max(0.0, result.clinical_risk.risk_score / 100.0)), 3),
            "qualitativeRisk": {"text": result.clinical_risk.risk_classification},
            "rationale": result.clinical_risk.calibrated_probability_note,
        }
    ]
    if result.clinical_risk.aki_risk_percentage is not None:
        predictions.append(
            {
                "outcome": {"text": "Acute Kidney Injury (AKI)"},
                "probabilityDecimal": round(min(1.0, max(0.0, result.clinical_risk.aki_risk_percentage / 100.0)), 3),
            }
        )
    if result.clinical_risk.gi_bleed_risk_percentage is not None:
        predictions.append(
            {
                "outcome": {"text": "Gastrointestinal Bleeding"},
                "probabilityDecimal": round(min(1.0, max(0.0, result.clinical_risk.gi_bleed_risk_percentage / 100.0)), 3),
            }
        )

    risk_resource: Dict[str, Any] = {
        "resourceType": "RiskAssessment",
        "id": "risk-assessment-1",
        "status": "final",
        "subject": {"reference": patient_ref},
        "occurrenceDateTime": timestamp,
        "prediction": predictions,
    }
    entries.append({"fullUrl": "urn:uuid:risk-assessment-1", "resource": risk_resource})

    return {
        "resourceType": "Bundle",
        "id": bundle_id,
        "type": "collection",
        "timestamp": timestamp,
        "meta": {
            "source": "https://predictrx.bd/cdss",
            "tag": [
                {
                    "system": "https://predictrx.bd/fhir/tag",
                    "code": "HL7-FHIR-R4",
                    "display": "PredictRx-AI Clinical Decision Support Export",
                }
            ],
        },
        "entry": entries,
    }