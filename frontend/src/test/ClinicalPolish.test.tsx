import React from 'react';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { BanglaPatientCompanion } from '@/components/clinical/BanglaPatientCompanion';
import {
  buildDynamicCriticalBanner,
  getAlternativeSafetyBadge,
  localizeAlertCode,
  localizeAlternativeBenefit,
  localizeAlternativeRationale,
  localizeClinicalMessage,
  localizeDdiText,
  localizeObservedValue,
  localizeShapFeatureName,
} from '@/utils/clinicalLocalization';
import { translateFormText } from '@/utils/clinicalTranslations';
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

  it('builds dynamic critical banner without leaking 34.5 or Olmesartan and detects Allergy-Safe badge', () => {
    const bannerBn = buildDynamicCriticalBanner(
      {
        patient_context: { egfr: 28 },
        clinical_risk: {
          calibrated_probability_note:
            'High acute complication probability (88%). Immediate clinical intervention advised.',
        },
        prescription_level_alerts: [],
      },
      true
    );
    expect(bannerBn).toContain('28');
    expect(bannerBn).toContain('স্টেজ 4');
    expect(bannerBn).not.toContain('34.5');
    expect(bannerBn).not.toContain('ওলমেসার্টান');

    const allergyAlt = {
      original_generic: 'Amoxicillin',
      alternative_generic: 'Azithromycin',
      clinical_rationale: 'Penicillin allergy cross-reactivity risk.',
      safety_benefit: 'Avoids anaphylaxis and beta-lactam hypersensitivity.',
    };
    expect(getAlternativeSafetyBadge(allergyAlt, false)).toBe('Allergy-Safe');
    expect(getAlternativeSafetyBadge(allergyAlt, true)).toBe('অ্যালার্জি-নিরাপদ (Allergy-safe)');
  });

  it('localizes guardrail codes, forms, alternatives, DDI cards, and days in Bangla mode', () => {
    expect(localizeAlertCode('KETOROLAC_DURATION_EXCEEDED', 'bn')).toBe('কিটোরোলাকের সর্বোচ্চ মেয়াদ অতিক্রান্ত');
    expect(localizeAlertCode('RENAL_METFORMIN_CONTRAINDICATION', 'bn')).toBe('গুরুতর কিডনি রোগে Metformin নিষেধাজ্ঞা');
    expect(localizeAlertCode('ALLERGY_PENICILLIN_DIRECT', 'bn')).toBe('পেনিসিলিন অ্যালার্জি সতর্কতা');
    expect(translateFormText('Enteric Coated Tablet', true)).toBe('এন্টেরিক কোটেড ট্যাবলেট');
    expect(localizeObservedValue('12 days', 'bn')).toBe('12 দিন');

    expect(
      localizeClinicalMessage('Metformin is contraindicated at eGFR 22 mL/min due to fatal lactic acidosis risk (KDIGO 2024).', 'bn')
    ).toContain('eGFR 22 mL/min');

    expect(
      localizeAlternativeRationale('Omeprazole/Esomeprazole inhibit CYP2C19 bioactivation of Clopidogrel.', 'bn')
    ).toContain('প্যান্টোপ্রাজল');
    expect(
      localizeAlternativeBenefit('Prevents stent thrombosis and recurrent ischemic events.', 'bn')
    ).toContain('স্টেন্ট থ্রম্বোসিস');

    expect(
      localizeDdiText(
        'Dual antithrombotic hemostasis blockade: concurrent inhibition of coagulation factor synthesis/thrombin and platelet aggregation.',
        'bn'
      )
    ).toContain('দ্বৈত অ্যান্টিথ্রম্বোটিক');
  });
});
