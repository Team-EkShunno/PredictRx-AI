import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { PatientRiskTrendChart } from '@/components/clinical/PatientRiskTrendChart';
import { setLanguage } from '@/i18n';
import { PrescriptionAnalysisResult } from '@/types';

function makeVisit(
  id: string,
  timestamp: string,
  riskScore: number,
  egfr?: number
): PrescriptionAnalysisResult {
  return {
    analysis_id: `an-${id}`,
    prescription_id: id,
    timestamp,
    file_name: 'rx.jpg',
    status: 'COMPLETED',
    meta: {
      votes: 1,
      latency_ms: 80,
      ocr_engine: 'Gemini Vision',
      legibility: 0.95,
      is_prescription: true,
    },
    patient_context: {
      name: 'Test Patient',
      age: 60,
      gender: 'Male',
      egfr,
      conditions: [],
      current_medications: [],
      allergies: [],
    },
    extracted_prescription: [],
    prescription_level_alerts: [],
    drug_interactions: [],
    clinical_risk: {
      risk_score: riskScore,
      risk_classification: riskScore >= 70 ? 'CRITICAL' : 'MODERATE',
      calibrated_probability_note: 'Note',
      is_synthetic_demo: false,
      shap_features: [],
      patient_specific_factors: [],
      evidence_citations: [],
      limitations: [],
    },
    safer_alternatives: [],
    bangla_companion: {
      patient_id: 'P1',
      date_bengali: '১৪-১২-২০২৬',
      overview_bengali: 'নিরাপদ',
      medicines: [],
      critical_safety_notice_bengali: 'নিরাপদ',
      emergency_instructions_bengali: 'জরুরি',
      clinician_reviewed: false,
    },
    summary: {
      medicine_count: 1,
      syntax_errors_count: 0,
      critical_issues_count: 0,
      needs_review_count: 0,
      legibility: 0.95,
      overall_safety_rating: 'SAFE',
    },
    clinician_review: { reviewed: false },
  };
}

describe('PatientRiskTrendChart', () => {
  beforeEach(async () => {
    await act(async () => {
      await setLanguage('en');
    });
  });

  it('renders single-visit baseline fallback in English and Bangla', async () => {
    const { rerender } = render(
      <PatientRiskTrendChart prescriptions={[makeVisit('RX-1', '2026-12-01T10:00:00Z', 42, 55)]} />
    );
    expect(
      screen.getByText('Baseline established — trend will appear after the next visit')
    ).toBeInTheDocument();
    expect(screen.getByText(/Risk Score 42\/100/i)).toBeInTheDocument();

    await act(async () => {
      await setLanguage('bn');
    });
    rerender(
      <PatientRiskTrendChart prescriptions={[makeVisit('RX-1', '2026-12-01T10:00:00Z', 42, 55)]} />
    );
    expect(
      screen.getByText('বেসলাইন নির্ধারিত হয়েছে — পরবর্তী ভিজিটের পর ট্রেন্ড দেখা যাবে')
    ).toBeInTheDocument();
  });

  it('computes escalating and improving trend badges across multi-visit history', async () => {
    const escalating = [
      makeVisit('RX-1', '2026-11-01T10:00:00Z', 35, 58),
      makeVisit('RX-2', '2026-12-01T10:00:00Z', 78, 32),
    ];
    const { rerender } = render(<PatientRiskTrendChart prescriptions={escalating} />);
    expect(screen.getByText('Escalating (+43 pts)')).toBeInTheDocument();

    const improving = [
      makeVisit('RX-1', '2026-11-01T10:00:00Z', 82, 30),
      makeVisit('RX-2', '2026-12-01T10:00:00Z', 40, 48),
    ];
    rerender(<PatientRiskTrendChart prescriptions={improving} />);
    expect(screen.getByText('Improving (-42 pts)')).toBeInTheDocument();

    await act(async () => {
      await setLanguage('bn');
    });
    rerender(<PatientRiskTrendChart prescriptions={improving} />);
    expect(screen.getByText('উন্নতি হচ্ছে (-42 পয়েন্ট)')).toBeInTheDocument();
  });
});
