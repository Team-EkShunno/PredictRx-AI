import { PrescriptionAnalysisResult } from '@/types';
import { maskPatientId, maskPatientName } from '@/utils/privacyMask';

export interface FhirExportOptions {
  anonymize?: boolean;
  lang?: string;
}

function mapSeverity(severity?: string): 'high' | 'moderate' | 'low' {
  const s = (severity || '').toUpperCase();
  if (s === 'CRITICAL' || s === 'HIGH') return 'high';
  if (s === 'WARNING' || s === 'MODERATE') return 'moderate';
  return 'low';
}

function mapGender(gender?: string): 'male' | 'female' | 'other' | 'unknown' {
  const g = (gender || '').trim().toLowerCase();
  if (g.startsWith('m')) return 'male';
  if (g.startsWith('f')) return 'female';
  if (g === 'other') return 'other';
  return 'unknown';
}

export function buildFhirR4Bundle(
  result: PrescriptionAnalysisResult,
  options?: FhirExportOptions
) {
  const anonymize = Boolean(options?.anonymize);
  const rawPatientId =
    result.patient_context?.patient_id ||
    result.patient_context?.id ||
    `pat-${result.prescription_id || 'unknown'}`;
  const patientId = anonymize ? maskPatientId(rawPatientId, result.patient_context?.name || 'ANON') : rawPatientId;
  const patientName = anonymize
    ? maskPatientName(result.patient_context?.name, rawPatientId, options?.lang)
    : result.patient_context?.name || 'Unnamed Patient';
  const patientRef = `Patient/${patientId}`;
  const timestamp = result.timestamp || new Date().toISOString();

  const entries: Array<{ fullUrl: string; resource: Record<string, unknown> }> = [
    {
      fullUrl: `urn:uuid:${patientId}`,
      resource: {
        resourceType: 'Patient',
        id: String(patientId),
        identifier: [{ system: 'https://predictrx.bd/mrn', value: String(patientId) }],
        name: [{ text: patientName }],
        gender: mapGender(result.patient_context?.gender),
        extension: [
          {
            url: 'https://predictrx.bd/fhir/StructureDefinition/patient-age-years',
            valueInteger: Number(result.patient_context?.age || 0),
          },
        ],
      },
    },
  ];

  (result.extracted_prescription || []).forEach((med, idx) => {
    const id = `medreq-${idx + 1}`;
    const coding: Array<Record<string, string>> = [
      { system: 'https://dgda.gov.bd/brand', display: med.brand_name },
    ];
    if (med.generic_name) {
      coding.push({
        system: 'http://www.nlm.nih.gov/research/umls/rxnorm',
        display: med.generic_name,
      });
    }

    const dosage: Record<string, unknown> = {
      text: [med.dosage_syntax || 'As directed', med.timing || ''].filter(Boolean).join(' '),
    };
    if (med.frequency_per_day && med.frequency_per_day > 0) {
      const freq = med.frequency_per_day;
      if (Number.isInteger(freq)) {
        dosage.timing = {
          repeat: { frequency: freq, period: 1, periodUnit: 'd' },
        };
      } else if (Math.abs(freq * 2 - Math.round(freq * 2)) < 1e-6) {
        dosage.timing = {
          repeat: { frequency: Math.max(1, Math.round(freq * 2)), period: 2, periodUnit: 'd' },
        };
      } else {
        dosage.timing = {
          repeat: { frequency: Math.max(1, Math.round(freq)), period: 1, periodUnit: 'd' },
        };
      }
    }

    const medResource: Record<string, unknown> = {
      resourceType: 'MedicationRequest',
      id,
      status: med.syntax_valid ? 'active' : 'on-hold',
      intent: 'order',
      medicationCodeableConcept: {
        coding,
        text: `${med.brand_name} (${med.generic_name || 'Unmapped'}) ${med.strength || ''}`.trim(),
      },
      subject: { reference: patientRef },
      authoredOn: timestamp,
      dosageInstruction: [dosage],
    };

    if (med.duration_days) {
      medResource.dispenseRequest = {
        expectedSupplyDuration: {
          value: med.duration_days,
          unit: 'days',
          system: 'http://unitsofmeasure.org',
          code: 'd',
        },
      };
    }

    entries.push({ fullUrl: `urn:uuid:${id}`, resource: medResource });
  });

  let issueIdx = 1;
  (result.drug_interactions || []).forEach((inter) => {
    const id = `issue-${issueIdx++}`;
    entries.push({
      fullUrl: `urn:uuid:${id}`,
      resource: {
        resourceType: 'DetectedIssue',
        id,
        status: 'final',
        code: {
          coding: [
            {
              system: 'http://terminology.hl7.org/CodeSystem/v3-ActCode',
              code: 'DRG',
              display: 'Drug Interaction Alert',
            },
          ],
        },
        severity: mapSeverity(inter.severity),
        patient: { reference: patientRef },
        identifiedDateTime: timestamp,
        detail: `${inter.drug_a} + ${inter.drug_b}: ${inter.clinical_significance}`,
        mitigation: [{ action: { text: inter.recommended_action } }],
      },
    });
  });

  (result.prescription_level_alerts || [])
    .filter((a) => a.severity === 'CRITICAL' || a.severity === 'WARNING')
    .forEach((alert) => {
      const id = `issue-${issueIdx++}`;
      entries.push({
        fullUrl: `urn:uuid:${id}`,
        resource: {
          resourceType: 'DetectedIssue',
          id,
          status: 'final',
          code: { text: alert.code },
          severity: mapSeverity(alert.severity),
          patient: { reference: patientRef },
          identifiedDateTime: timestamp,
          detail: alert.message,
        },
      });
    });

  if (result.clinical_risk) {
    const predictions: Array<Record<string, unknown>> = [
      {
        outcome: { text: 'Overall Pharmacotherapy Adverse Event Risk' },
        probabilityDecimal: Number(
          Math.min(1, Math.max(0, result.clinical_risk.risk_score / 100)).toFixed(3)
        ),
        qualitativeRisk: { text: result.clinical_risk.risk_classification },
        rationale: result.clinical_risk.calibrated_probability_note,
      },
    ];
    if (typeof result.clinical_risk.aki_risk_percentage === 'number') {
      predictions.push({
        outcome: { text: 'Acute Kidney Injury (AKI)' },
        probabilityDecimal: Number(
          Math.min(1, Math.max(0, result.clinical_risk.aki_risk_percentage / 100)).toFixed(3)
        ),
      });
    }
    if (typeof result.clinical_risk.gi_bleed_risk_percentage === 'number') {
      predictions.push({
        outcome: { text: 'Gastrointestinal Bleeding' },
        probabilityDecimal: Number(
          Math.min(1, Math.max(0, result.clinical_risk.gi_bleed_risk_percentage / 100)).toFixed(3)
        ),
      });
    }

    entries.push({
      fullUrl: 'urn:uuid:risk-assessment-1',
      resource: {
        resourceType: 'RiskAssessment',
        id: 'risk-assessment-1',
        status: 'final',
        subject: { reference: patientRef },
        occurrenceDateTime: timestamp,
        prediction: predictions,
      },
    });
  }

  const meta: Record<string, unknown> = {
    source: 'https://predictrx.bd/cdss',
    tag: [
      {
        system: 'https://predictrx.bd/fhir/tag',
        code: 'HL7-FHIR-R4',
        display: 'PredictRx-AI Clinical Decision Support Export',
      },
    ],
  };

  if (anonymize) {
    meta.security = [
      {
        system: 'http://terminology.hl7.org/CodeSystem/v3-Confidentiality',
        code: 'R',
        display: 'restricted',
      },
      {
        system: 'http://terminology.hl7.org/CodeSystem/v3-ActCode',
        code: 'MASKED',
        display: 'masked',
      },
    ];
  }

  return {
    resourceType: 'Bundle',
    id: `predictrx-${result.prescription_id || 'export'}`,
    type: 'collection',
    timestamp,
    meta,
    entry: entries,
  };
}

export function downloadFhirR4Bundle(
  result: PrescriptionAnalysisResult,
  options?: FhirExportOptions
): void {
  const bundle = buildFhirR4Bundle(result, options);
  const blob = new Blob([JSON.stringify(bundle, null, 2)], {
    type: 'application/fhir+json;charset=utf-8',
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `${result.prescription_id || 'predictrx'}-fhir-r4.json`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}