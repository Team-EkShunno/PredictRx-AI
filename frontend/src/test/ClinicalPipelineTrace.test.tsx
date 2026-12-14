import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { ClinicalPipelineTrace } from '@/components/clinical/ClinicalPipelineTrace';
import { setLanguage } from '@/i18n';
import { PrescriptionAnalysisResult } from '@/types';

function makeResult(overrides?: Partial<PrescriptionAnalysisResult>): PrescriptionAnalysisResult {
  return {
    analysis_id: 'trace-1',
    prescription_id: 'RX-TRACE-001',
    timestamp: '2026-12-14T00:00:00Z',
    file_name: 'rx.jpg',
    status: 'COMPLETED',
    meta: {
      votes: 1,
      latency_ms: 142,
      ocr_engine: 'gemini_primary',
      legibility: 0.95,
      is_prescription: true,
    },
    detected_patient: {
      name: 'Abdul Karim',
      age: 62,
      gender: 'Male',
    },
    patient_context: {
      name: 'Abdul Karim',
      age: 62,
      gender: 'Male',
      egfr: 28,
      conditions: ['CKD Stage 4'],
      current_medications: [],
      allergies: ['Penicillin'],
    },
    extracted_prescription: [
      {
        brand_name: 'Rolac 10mg',
        generic_name: 'Ketorolac',
        dosage_syntax: '1+0+1',
        duration_days: 10,
        syntax_valid: true,
        syntax_note: 'Valid',
        issues: [
          {
            code: 'KETOROLAC_DURATION_EXCEEDED',
            severity: 'CRITICAL',
            message: 'Ketorolac prescribed for 10 days exceeds 5-day ceiling.',
          },
        ],
        confidence: 0.98,
        needs_review: true,
      },
      {
        brand_name: 'Angilock 50mg',
        generic_name: 'Losartan',
        dosage_syntax: '1+0+0',
        duration_days: 30,
        syntax_valid: true,
        syntax_note: 'Valid',
        issues: [],
        confidence: 0.97,
        needs_review: false,
      },
    ],
    prescription_level_alerts: [
      {
        code: 'TRIPLE_WHAMMY',
        severity: 'CRITICAL',
        message: 'Triple Whammy nephrotoxicity risk.',
      },
    ],
    drug_interactions: [
      {
        id: 'ddi-1',
        drug_a: 'Ketorolac',
        drug_b: 'Losartan',
        severity: 'CRITICAL',
        clinical_significance: 'AKI risk',
        evidence_source: 'KDIGO 2024',
        recommended_action: 'Avoid NSAID',
      },
    ],
    clinical_risk: {
      risk_score: 86,
      risk_classification: 'CRITICAL',
      calibrated_probability_note: 'Calibrated',
      is_synthetic_demo: false,
      shap_features: [],
      patient_specific_factors: [],
      evidence_citations: [],
      limitations: [],
    },
    safer_alternatives: [],
    bangla_companion: {
      patient_id: 'P1',
      date_bengali: '১৪ ডিসেম্বর ২০২৬',
      overview_bengali: 'সতর্কতা',
      medicines: [],
      critical_safety_notice_bengali: 'সতর্কতা',
      emergency_instructions_bengali: 'জরুরি',
      clinician_reviewed: false,
    },
    summary: {
      medicine_count: 2,
      syntax_errors_count: 0,
      critical_issues_count: 2,
      needs_review_count: 1,
      legibility: 0.95,
      overall_safety_rating: 'HIGH_RISK_INTERVENTION_NEEDED',
    },
    clinician_review: {
      reviewed: false,
    },
    ...overrides,
  };
}

describe('ClinicalPipelineTrace', () => {
  beforeEach(async () => {
    await act(async () => {
      await setLanguage('en');
    });
  });

  it('renders all 6 stages with dynamic counts for a high-risk prescription', () => {
    render(<ClinicalPipelineTrace result={makeResult()} />);

    expect(screen.getByText('6-Stage Clinical Agent Pipeline')).toBeInTheDocument();
    expect(screen.getByText('2 meds parsed')).toBeInTheDocument();
    expect(screen.getByText('Catalog mapped')).toBeInTheDocument();
    expect(screen.getByText('3 alerts')).toBeInTheDocument();
    expect(screen.getByText('Risk: 86/100')).toBeInTheDocument();
    expect(screen.getByText('Labs & history linked')).toBeInTheDocument();
    expect(screen.getByText('BN TTS • FHIR R4')).toBeInTheDocument();
  });

  it('renders cleanly for a low-risk 0-alert prescription', () => {
    const lowRisk = makeResult({
      prescription_level_alerts: [],
      drug_interactions: [],
      extracted_prescription: [
        {
          brand_name: 'Napa 500mg',
          generic_name: 'Paracetamol',
          dosage_syntax: '1+0+1',
          duration_days: 5,
          syntax_valid: true,
          syntax_note: 'Valid',
          issues: [],
          confidence: 0.99,
          needs_review: false,
        },
      ],
      clinical_risk: {
        risk_score: 12,
        risk_classification: 'LOW',
        calibrated_probability_note: 'Calibrated',
        is_synthetic_demo: false,
        shap_features: [],
        patient_specific_factors: [],
        evidence_citations: [],
        limitations: [],
      },
      summary: {
        medicine_count: 1,
        syntax_errors_count: 0,
        critical_issues_count: 0,
        needs_review_count: 0,
        legibility: 0.99,
        overall_safety_rating: 'SAFE',
      },
    });

    render(<ClinicalPipelineTrace result={lowRisk} />);

    expect(screen.getByText('1 med parsed')).toBeInTheDocument();
    expect(screen.getByText('0 risks')).toBeInTheDocument();
    expect(screen.getByText('Risk: 12/100')).toBeInTheDocument();
  });

  it('supports Bangla localization and privacyMode masked badge', async () => {
    const { rerender } = render(<ClinicalPipelineTrace result={makeResult()} privacyMode />);
    expect(screen.getByText('FHIR R4 • Masked')).toBeInTheDocument();

    await act(async () => {
      await setLanguage('bn');
    });
    rerender(<ClinicalPipelineTrace result={makeResult()} privacyMode />);

    expect(screen.getByText('৬-ধাপের ক্লিনিক্যাল এআই পাইপলাইন')).toBeInTheDocument();
    expect(screen.getByText('২টি ওষুধ শনাক্ত')).toBeInTheDocument();
    expect(screen.getByText('৩টি সতর্কতা')).toBeInTheDocument();
    expect(screen.getByText('ঝুঁকি: ৮৬/১০০')).toBeInTheDocument();
    expect(screen.getByText('FHIR R4 • গোপন মোড')).toBeInTheDocument();
  });
});
