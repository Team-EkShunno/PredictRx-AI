import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, act, fireEvent } from '@testing-library/react';
import { ClinicalKnowledgeGraph } from '@/components/clinical/ClinicalKnowledgeGraph';
import { setLanguage } from '@/i18n';
import { PrescriptionAnalysisResult } from '@/types';

function makeAnalysis(overrides?: Partial<PrescriptionAnalysisResult>): PrescriptionAnalysisResult {
  return {
    analysis_id: 'kg-1',
    prescription_id: 'RX-KG-001',
    timestamp: '2026-12-14T00:00:00Z',
    file_name: 'rx.jpg',
    status: 'COMPLETED',
    meta: {
      votes: 1,
      latency_ms: 100,
      ocr_engine: 'Gemini Vision',
      legibility: 0.95,
      is_prescription: true,
    },
    patient_context: {
      name: 'Patient',
      age: 62,
      gender: 'Male',
      egfr: 22,
      conditions: ['CKD Stage 4'],
      current_medications: [],
      allergies: ['Penicillin'],
    },
    extracted_prescription: [
      {
        brand_name: 'Comet 850mg',
        generic_name: 'Metformin',
        dosage_syntax: '1+0+1',
        duration_days: 30,
        syntax_valid: true,
        syntax_note: 'Valid',
        issues: [
          {
            code: 'RENAL_METFORMIN_CONTRAINDICATION',
            severity: 'CRITICAL',
            message: 'Metformin is contraindicated at eGFR 22 mL/min due to fatal lactic acidosis risk (KDIGO 2024).',
          },
        ],
        confidence: 0.96,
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
        confidence: 0.96,
        needs_review: false,
      },
    ],
    prescription_level_alerts: [],
    drug_interactions: [
      {
        id: 'DDI-1',
        drug_a: 'Losartan',
        drug_b: 'Ketorolac',
        severity: 'CRITICAL',
        clinical_significance: 'Acute kidney injury risk.',
        evidence_source: 'KDIGO 2024',
        recommended_action: 'Avoid NSAID.',
      },
    ],
    clinical_risk: {
      risk_score: 88,
      risk_classification: 'CRITICAL',
      calibrated_probability_note: 'High risk',
      is_synthetic_demo: false,
      shap_features: [],
      patient_specific_factors: [],
      evidence_citations: [],
      limitations: [],
    },
    safer_alternatives: [
      {
        original_brand: 'Comet 850mg',
        original_generic: 'Metformin',
        alternative_brand: 'Trajenta 5mg',
        alternative_generic: 'Linagliptin',
        clinical_rationale: 'Safe in CKD.',
        safety_benefit: 'No renal dose adjustment.',
        precautions: 'Monitor HbA1c.',
        requires_clinician_approval: true,
      },
    ],
    bangla_companion: {
      patient_id: 'P1',
      date_bengali: '১৪-১২-২০২৬',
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
    clinician_review: { reviewed: false },
    ...overrides,
  };
}

describe('ClinicalKnowledgeGraph', () => {
  beforeEach(async () => {
    await act(async () => {
      await setLanguage('en');
    });
  });

  it('renders medication, class, context, risk, and safe-alternative nodes for high-risk prescriptions', () => {
    render(<ClinicalKnowledgeGraph result={makeAnalysis()} />);

    expect(screen.getByText('Clinical Drug Knowledge Graph')).toBeInTheDocument();
    expect(screen.getByText('Comet 850mg')).toBeInTheDocument();
    expect(screen.getByText('Biguanide')).toBeInTheDocument();
    expect(screen.getByText('eGFR 22')).toBeInTheDocument();
    expect(screen.getByText('Allergy: Penicillin')).toBeInTheDocument();
    expect(screen.getByText('Losartan ↔ Ketorolac')).toBeInTheDocument();
    expect(screen.getByText('→ Trajenta 5mg')).toBeInTheDocument();

    // Clicking a node updates the detail card
    fireEvent.click(screen.getByText('→ Trajenta 5mg'));
    expect(screen.getByText(/Safer alternative for Comet 850mg/i)).toBeInTheDocument();
  });

  it('renders clean Verified Safe Pathway for low-risk 0-DDI prescriptions', () => {
    const safeResult = makeAnalysis({
      patient_context: {
        name: 'Safe Patient',
        age: 32,
        gender: 'Female',
        conditions: [],
        current_medications: [],
        allergies: [],
      },
      extracted_prescription: [
        {
          brand_name: 'Napa 500mg',
          generic_name: 'Paracetamol',
          dosage_syntax: '1+0+1',
          duration_days: 5,
          syntax_valid: true,
          syntax_note: 'Valid',
          issues: [],
          confidence: 0.98,
          needs_review: false,
        },
      ],
      drug_interactions: [],
      safer_alternatives: [],
    });

    render(<ClinicalKnowledgeGraph result={safeResult} />);
    expect(screen.getByText('0 Risk Edges (Safe)')).toBeInTheDocument();
    expect(screen.getByText('Verified Safe Pathway')).toBeInTheDocument();
  });

  it('renders cleanly in Bangla (bn) mode', async () => {
    await act(async () => {
      await setLanguage('bn');
    });

    render(<ClinicalKnowledgeGraph result={makeAnalysis()} />);
    expect(screen.getByText('ক্লিনিক্যাল ড্রাগ নলেজ গ্রাফ')).toBeInTheDocument();
    expect(screen.getByText('অ্যালার্জি: Penicillin')).toBeInTheDocument();
  });
});
