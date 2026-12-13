import React from 'react';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { BanglaPatientCompanion } from '@/components/clinical/BanglaPatientCompanion';
import {
  getAlternativeSafetyBadge,
  localizeShapFeatureName,
} from '@/utils/clinicalLocalization';
import { BanglaPatientCompanion as BanglaCompanionType } from '@/types';

const mockCompanion: BanglaCompanionType = {
  patient_name_bengali: 'রহিম',
  patient_id: 'PRX-1',
  date_bengali: '১৩-১২-২০২৬',
  overview_bengali: 'ওষুধ নিয়ম মেনে খান।',
  medicines: [
    {
      brand_name: 'Naprox 500mg',
      generic_name: 'Naproxen',
      purpose_bengali: 'ব্যথা ও প্রদাহ কমাতে',
      dosage_bengali: 'সকালে ১টি ও রাতে ১টি',
      timing_bengali: 'খাবার পরে ভরা পেটে খাবেন',
      duration_bengali: '৭ দিন পর্যন্ত',
      warnings_bengali: [],
    },
  ],
  clinician_reviewed: false,
  reviewer_name: null,
};

describe('Post-smoke clinical polish', () => {
  it('derives alternative safety badge dynamically for CYP2C19 vs Renal', () => {
    const cypAlt = {
      original_generic: 'Omeprazole',
      alternative_generic: 'Pantoprazole',
      clinical_rationale: 'Omeprazole inhibits CYP2C19 bioactivation of Clopidogrel.',
      safety_benefit: 'Prevents stent thrombosis.',
    };
    expect(getAlternativeSafetyBadge(cypAlt, false)).toBe('CYP2C19-Safe');
    expect(getAlternativeSafetyBadge(cypAlt, true)).toBe('কার্ডিও-নিরাপদ (CYP2C19-safe)');

    const renalAlt = {
      original_generic: 'Ketorolac',
      alternative_generic: 'Paracetamol',
      clinical_rationale: 'Contraindicated in renal impairment.',
      safety_benefit: 'Renal-sparing analgesia.',
    };
    expect(getAlternativeSafetyBadge(renalAlt, false)).toBe('Renal-Sparing');
    expect(getAlternativeSafetyBadge(renalAlt, true)).toBe('কিডনি-বান্ধব (Renal-sparing)');
  });

  it('localizes Naproxen duration and preserved eGFR SHAP labels in Bangla', () => {
    expect(localizeShapFeatureName('Naproxen / NSAID Duration (7 Days)', 'bn')).toBe(
      'NSAID (Naproxen) সেবনের মেয়াদ (7 দিন)'
    );
    expect(
      localizeShapFeatureName('Preserved / Unspecified Baseline Kidney Function (eGFR)', 'bn')
    ).toBe('স্বাভাবিক / অনুল্লেখিত বেসলাইন কিডনি কার্যক্ষমতা (eGFR)');
  });

  it('gates Physician Approved banner on actual approval state', () => {
    const { rerender } = render(
      <BanglaPatientCompanion data={mockCompanion} lang="en" isApproved={false} />
    );
    expect(screen.getByText(/Pending Physician Review/i)).toBeInTheDocument();
    expect(screen.queryByText(/Clinician Approved Explanation/i)).not.toBeInTheDocument();

    rerender(
      <BanglaPatientCompanion
        data={mockCompanion}
        lang="en"
        isApproved={true}
        reviewerName="Dr. Karim"
      />
    );
    expect(screen.getByText(/Clinician Approved Explanation: Dr\. Karim/i)).toBeInTheDocument();
  });
});
