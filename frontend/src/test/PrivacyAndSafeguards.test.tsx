import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { buildFhirR4Bundle } from '@/utils/fhirExport';
import { getPrivacyMode, maskContactInfo, maskPatientName } from '@/utils/privacyMask';
import { TrustSafeguardsCard } from '@/components/clinical/TrustSafeguardsCard';
import { setLanguage } from '@/i18n';
import { PrescriptionAnalysisResult } from '@/types';

function makeSampleResult(): PrescriptionAnalysisResult {
  return {
    analysis_id: 'priv-1',
    prescription_id: 'RX-PRIV-001',
    timestamp: '2026-12-14T00:00:00Z',
    file_name: 'rx.jpg',
    status: 'COMPLETED',
    meta: {
      votes: 1,
      latency_ms: 90,
      ocr_engine: 'Gemini Vision',
      legibility: 0.95,
      is_prescription: true,
    },
    patient_context: {
      patient_id: 'MRN-2026-881',
      name: 'Md. Abdul Karim',
      age: 62,
      gender: 'Male',
      conditions: [],
      current_medications: [],
      allergies: [],
    },
    extracted_prescription: [
      {
        brand_name: 'Clopid 75mg',
        generic_name: 'Clopidogrel',
        dosage_syntax: '1/2+0+0',
        frequency_per_day: 0.5,
        timing: 'After Meal',
        duration_days: 30,
        syntax_valid: true,
        syntax_note: 'Valid',
        issues: [],
        confidence: 0.95,
        needs_review: false,
      },
    ],
    prescription_level_alerts: [],
    drug_interactions: [],
    clinical_risk: {
      risk_score: 20,
      risk_classification: 'LOW',
      calibrated_probability_note: 'Low risk',
      is_synthetic_demo: false,
      shap_features: [],
      patient_specific_factors: [],
      evidence_citations: [],
      limitations: [],
    },
    safer_alternatives: [],
    bangla_companion: {
      patient_id: 'MRN-2026-881',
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

describe('PII Anonymization & Trust Safeguards', () => {
  beforeEach(async () => {
    localStorage.clear();
    await act(async () => {
      await setLanguage('en');
    });
  });

  it('defaults privacy mode to false and preserves default FHIR export', () => {
    expect(getPrivacyMode()).toBe(false);

    const bundle = buildFhirR4Bundle(makeSampleResult());
    const patient = bundle.entry[0].resource as Record<string, any>;
    expect(patient.name[0].text).toBe('Md. Abdul Karim');
    expect(patient.id).toBe('MRN-2026-881');
    expect((bundle.meta as Record<string, any>).security).toBeUndefined();
  });

  it('masks patient identifiers in FHIR R4 when anonymize=true while preserving fractional doses', () => {
    const bundle = buildFhirR4Bundle(makeSampleResult(), { anonymize: true, lang: 'en' });
    const patient = bundle.entry[0].resource as Record<string, any>;
    const medReq = bundle.entry[1].resource as Record<string, any>;

    expect(patient.name[0].text).toMatch(/^Patient #PRX-[0-9A-F]{4}$/);
    expect(patient.name[0].text).not.toContain('Karim');
    expect(patient.id).toMatch(/^PRX-[0-9A-F]{4}$/);
    expect((bundle.meta as Record<string, any>).security).toEqual([
      expect.objectContaining({ code: 'R' }),
      expect.objectContaining({ code: 'MASKED' }),
    ]);

    // Fractional dose 0.5/day must still emit valid positiveInt repeat { frequency: 1, period: 2, periodUnit: 'd' }
    expect(medReq.dosageInstruction[0].timing.repeat).toEqual({
      frequency: 1,
      period: 2,
      periodUnit: 'd',
    });

    // Contact & Bangla masking helpers
    expect(maskPatientName('Karim', 'MRN-1', 'bn')).toMatch(/^রোগী #PRX-[0-9A-F]{4}$/);
    expect(maskContactInfo('doctor@predictrx.bd')).toBe('d***@predictrx.bd');
  });

  it('renders TrustSafeguardsCard cleanly in both English and Bangla', async () => {
    const { rerender } = render(<TrustSafeguardsCard />);
    expect(screen.getByText('Trust, Privacy & Clinical Safeguards')).toBeInTheDocument();
    expect(screen.getByText('Human-in-the-Loop Governance')).toBeInTheDocument();
    expect(screen.getByText('Privacy & Data Sovereignty')).toBeInTheDocument();

    await act(async () => {
      await setLanguage('bn');
    });
    rerender(<TrustSafeguardsCard />);
    expect(screen.getByText('বিশ্বাস, গোপনীয়তা ও ক্লিনিক্যাল সুরক্ষা নীতিমালা')).toBeInTheDocument();
    expect(screen.getByText('চিকিৎসক-নিয়ন্ত্রিত পর্যালোচনা (HITL)')).toBeInTheDocument();
  });
});
