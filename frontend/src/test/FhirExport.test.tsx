import { describe, expect, it } from 'vitest';
import { buildFhirR4Bundle } from '@/utils/fhirExport';
import { PrescriptionAnalysisResult } from '@/types';

function makeMockResult(frequencies: Array<number | null>): PrescriptionAnalysisResult {
  return {
    analysis_id: 'test-1',
    prescription_id: 'RX-TEST-001',
    timestamp: '2026-12-13T00:00:00Z',
    file_name: 'rx.jpg',
    status: 'COMPLETED',
    meta: {
      votes: 1,
      latency_ms: 120,
      ocr_engine: 'Gemini Vision (gemini-2.5-flash)',
      legibility: 0.95,
      is_prescription: true,
    },
    patient_context: {
      name: 'Test Patient',
      age: 45,
      gender: 'Male',
      conditions: [],
      current_medications: [],
      allergies: [],
    },
    extracted_prescription: frequencies.map((freq, idx) => ({
      brand_name: `Med-${idx + 1}`,
      generic_name: 'Paracetamol',
      form: 'Tablet',
      strength: '500mg',
      dosage_syntax: '1+0+1',
      frequency_per_day: freq,
      timing: 'After Meal',
      duration_days: 5,
      syntax_valid: true,
      syntax_note: 'Valid',
      issues: [],
      confidence: 0.95,
      needs_review: false,
    })),
    prescription_level_alerts: [],
    drug_interactions: [],
    clinical_risk: {
      risk_score: 15,
      risk_classification: 'LOW',
      calibrated_probability_note: 'Low risk',
      shap_features: [],
      patient_specific_factors: [],
    },
    safer_alternatives: [],
    bangla_companion: {
      overview_bengali: 'নিরাপদ',
      medicines: [],
    },
    summary: {
      medicine_count: frequencies.length,
      syntax_errors_count: 0,
      critical_issues_count: 0,
      needs_review_count: 0,
      legibility: 0.95,
      overall_safety_rating: 'SAFE',
    },
    clinician_review: {
      reviewed: false,
    },
  };
}

describe('buildFhirR4Bundle', () => {
  it('emits valid positiveInt Timing.repeat.frequency for integer and fractional doses', () => {
    const bundle = buildFhirR4Bundle(makeMockResult([2, 0.5, 1.5, 1.33]));
    const medRequests = bundle.entry
      .map((e) => e.resource as Record<string, any>)
      .filter((r) => r.resourceType === 'MedicationRequest');

    expect(medRequests).toHaveLength(4);

    // Integer 2/day -> frequency 2, period 1
    expect(medRequests[0].dosageInstruction[0].timing.repeat).toEqual({
      frequency: 2,
      period: 1,
      periodUnit: 'd',
    });

    // Fractional 0.5/day -> frequency 1, period 2
    expect(medRequests[1].dosageInstruction[0].timing.repeat).toEqual({
      frequency: 1,
      period: 2,
      periodUnit: 'd',
    });

    // Fractional 1.5/day -> frequency 3, period 2
    expect(medRequests[2].dosageInstruction[0].timing.repeat).toEqual({
      frequency: 3,
      period: 2,
      periodUnit: 'd',
    });

    // Arbitrary fractional 1.33/day -> positiveInt fallback frequency 1, period 1
    expect(medRequests[3].dosageInstruction[0].timing.repeat).toEqual({
      frequency: 1,
      period: 1,
      periodUnit: 'd',
    });

    for (const mr of medRequests) {
      const freq = mr.dosageInstruction[0].timing.repeat.frequency;
      expect(Number.isInteger(freq)).toBe(true);
      expect(freq).toBeGreaterThanOrEqual(1);
    }
  });
});
