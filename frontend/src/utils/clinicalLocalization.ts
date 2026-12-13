/**
 * Dynamic Clinical Localization Helpers (Bangla 'bn' / English 'en')
 * Pure frontend localization for backend-generated alert codes, messages, badges, and SHAP XAI.
 */
import {
  CLINICAL_EXPLANATION_MAP_BN,
  CLINICAL_FEATURE_MAP_BN,
  CLINICAL_ISSUES_MAP_BN,
  translateCategoryName,
  translateClinicalExplanation,
  translateFeatureName,
  translateIssueCode,
  translateIssueMessage,
  translateObservedValue,
} from './clinicalTranslations';

const BN_DIGITS = ['০', '১', '২', '৩', '৪', '৫', '৬', '৭', '৮', '৯'];

function toBanglaDigits(value: number | string): string {
  return String(value).replace(/\d/g, (d) => BN_DIGITS[Number(d)] ?? d);
}

function isBangla(lang?: string): boolean {
  return Boolean(lang && lang.toLowerCase().startsWith('bn'));
}

export function localizeSeverity(severity: string, lang?: string): string {
  if (!isBangla(lang)) return severity;
  const map: Record<string, string> = {
    CRITICAL: 'গুরুতর',
    HIGH: 'উচ্চ',
    MODERATE: 'মাঝারি',
    LOW: 'কম',
    SAFE: 'নিরাপদ',
    INFO: 'তথ্য',
    WARNING: 'সতর্কতা',
  };
  return map[(severity || '').toUpperCase()] || severity;
}

export function localizeMedicationCount(count: number, lang?: string): string {
  if (!isBangla(lang)) return `${count} Medications`;
  return `${toBanglaDigits(count)}টি ওষুধ`;
}

export function localizeAlertCode(code: string, lang?: string): string {
  if (!isBangla(lang)) return code;
  const extended: Record<string, string> = {
    ...CLINICAL_ISSUES_MAP_BN,
    TIMING_MISSING: 'খাওয়ার সময় উল্লেখ নেই',
    TIMING_UNREADABLE: 'খাওয়ার সময় অস্পষ্ট',
    STRENGTH_MISSING: 'মাত্রা (Strength) উল্লেখ নেই',
    DURATION_MISSING: 'মেয়াদ উল্লেখ নেই',
    DURATION_UNREADABLE: 'মেয়াদ অস্পষ্ট',
    DURATION_EXCEEDS_MAX: 'সর্বোচ্চ মেয়াদ অতিক্রান্ত',
    DAILY_DOSE_EXCEEDS_MAX: 'দৈনিক সর্বোচ্চ ডোজ অতিক্রান্ত',
    DOSE_MISSING: 'ডোজ উল্লেখ নেই',
    DOSE_LIQUID_SCHEDULE: 'তরল ওষুধের সময়সূচি',
    DOSE_TWO_SLOT: 'দুই বেলার ডোজ',
    DOSE_SLOT_IMPLAUSIBLE: 'অস্বাভাবিক ডোজ সংখ্যা',
    GENERIC_UNRESOLVED: 'জেনেরিক নাম যাচাই প্রয়োজন',
    LLM_GUESSED_GENERIC: 'AI অনুমানকৃত জেনেরিক (যাচাই করুন)',
    PEDIATRIC_WEIGHT_OVERDOSE: 'শিশুর ওজন অনুযায়ী অতিরিক্ত ডোজ',
    KETOROLAC_DURATION_EXCEEDED: 'কিটোরোলাকের সর্বোচ্চ মেয়াদ অতিক্রান্ত',
    ELDERLY_CAUTION: 'বয়স্ক রোগীর সতর্কতা',
    RENAL_NSAID_AKI_CONTRAINDICATION: 'কিডনি রোগে NSAID নিষেধাজ্ঞা',
    RENAL_METFORMIN_CONTRAINDICATION: 'গুরুতর কিডনি রোগে Metformin নিষেধাজ্ঞা',
    RENAL_DOSE_ADJUSTMENT: 'কিডনি রোগে ডোজ সমন্বয় প্রয়োজন',
    ALLERGY_PENICILLIN_DIRECT: 'পেনিসিলিন অ্যালার্জি সতর্কতা',
    ALLERGY_BETA_LACTAM_CROSS_REACTIVITY: 'বিটা-ল্যাকটাম অ্যালার্জি ক্রস-রিঅ্যাক্টিভিটি',
    ALLERGY_SULFA_CONTRAINDICATION: 'সালফা অ্যালার্জি নিষেধাজ্ঞা',
    ALLERGY_NSAID_CONTRAINDICATION: 'NSAID অ্যালার্জি নিষেধাজ্ঞা',
    HEPATIC_NSAID_CONTRAINDICATION: 'লিভার রোগে NSAID নিষেধাজ্ঞা',
    PREGNANCY_TERATOGEN_CONTRAINDICATION: 'গর্ভাবস্থায় নিষিদ্ধ ওষুধ',
    THERAPEUTIC_DUPLICATION: 'একই ধরনের ওষুধের পুনরাবৃত্তি',
    CLASS_INTERACTION: 'ওষুধের শ্রেণিগত মিথস্ক্রিয়া',
    UNVERIFIED_DRUG_MANUAL_REVIEW: 'অযাচাইকৃত ওষুধ — ম্যানুয়াল রিভিউ প্রয়োজন',
    UNVERIFIED_CURRENT_MED_MANUAL_REVIEW: 'চলমান অযাচাইকৃত ওষুধ — রিভিউ প্রয়োজন',
    RENAL_CONTRAINDICATION: 'কিডনি রোগে নিষিদ্ধ',
    HEPATIC_CONTRAINDICATION: 'লিভার রোগে নিষিদ্ধ',
    PREGNANCY_CONTRAINDICATION: 'গর্ভাবস্থায় নিষিদ্ধ',
    ALLERGY_CROSS_REACTIVITY: 'অ্যালার্জি ক্রস-রিঅ্যাক্টিভিটি ঝুঁকি',
    OCR_DEGRADED_FALLBACK: 'ছবি পড়া ব্যর্থ — ম্যানুয়াল ওষুধে বিশ্লেষণ',
    OCR_EXTRACTION_FAILED: 'ছবি থেকে ওষুধ পড়া যায়নি',
  };
  return extended[code] || translateIssueCode(code, true);
}

export function localizeClinicalMessage(message: string, lang?: string): string {
  if (!isBangla(lang) || !message) return message;
  const trimmed = message.trim();

  // Exact matches
  const exactMap: Record<string, string> = {
    'Meal timing (before/after) not specified.': 'খাবারের আগে না পরে সেবন করতে হবে তা উল্লেখ নেই।',
    'Strength not written - confirm product strength.': 'ওষুধের মাত্রা (Strength) লেখা নেই — সঠিক মাত্রা নিশ্চিত করুন।',
    'Duration not specified.': 'ওষুধটি কত দিন সেবন করতে হবে তা উল্লেখ নেই।',
    'Generic name unresolved locally; Layer 2 DB lookup required.':
      'স্থানীয় ক্যাটালগে জেনেরিক নাম পাওয়া যায়নি; ডেটাবেজ যাচাই প্রয়োজন।',
    'Generic name came from Vision LLM guess (not matched in local DGDA catalog); verify via Layer 2 DB.':
      'জেনেরিক নামটি Vision AI থেকে অনুমানকৃত (DGDA ক্যাটালগে মেলেনি); যাচাই প্রয়োজন।',
  };
  if (exactMap[trimmed]) return exactMap[trimmed];
  if (CLINICAL_ISSUES_MAP_BN[trimmed]) return CLINICAL_ISSUES_MAP_BN[trimmed];

  // Banner prefix: Critical deterministic clinical contraindication triggered: <rest>
  const critPrefix = /^Critical deterministic clinical contraindication triggered:\s*(.+)$/i;
  const critMatch = trimmed.match(critPrefix);
  if (critMatch) {
    return `গুরুতর ক্লিনিক্যাল নিষেধাজ্ঞা শনাক্ত হয়েছে: ${localizeClinicalMessage(critMatch[1], lang)}`;
  }

  // Pediatric weight overdose template (supports embedded or standalone)
  const pedOverdoseRe =
    /Pediatric\s+(.+?)\s+overdose:\s*([\d.]+)\s*mg\/day\s+exceeds\s+weight-based\s+ceiling\s+of\s+([\d.]+)\s*mg\/day\s*\(([\d.]+)\s*mg\/kg\/day\s+for\s+([\d.]+)\s*kg\)\.?/i;
  const pedOverdose = trimmed.match(pedOverdoseRe);
  if (pedOverdose) {
    const [fullMatch, drug, actual, ceiling, perKg, weight] = pedOverdose;
    const translatedPed = `শিশুর ${drug} অতিরিক্ত ডোজ: দৈনিক ${actual} mg/day ওজনভিত্তিক সর্বোচ্চ সীমা ${ceiling} mg/day অতিক্রম করেছে (${weight} kg ওজনের জন্য ${perKg} mg/kg/day)।`;
    if (fullMatch.length === trimmed.length) {
      return translatedPed;
    }
    return trimmed.replace(fullMatch, translatedPed);
  }

  // Leading drug prefix: "<Brand>: <rest>" or "<Brand> (<Generic>): <rest>"
  const drugPrefixMatch = trimmed.match(/^([^:]+?):\s*(.+)$/);
  if (drugPrefixMatch) {
    const [, prefix, rest] = drugPrefixMatch;
    // Avoid infinite recursion if prefix is already a translated label or URL
    if (!/^https?$/i.test(prefix.trim()) && rest.trim() !== trimmed) {
      const localizedRest = localizeClinicalMessage(rest, lang);
      if (localizedRest !== rest) {
        return `${prefix}: ${localizedRest}`;
      }
    }
  }

  // Duration exceeds max template
  const durExceeds = trimmed.match(
    /^(.+?)\s+duration\s+(\d+)\s+days?\s+exceeds\s+the\s+(\d+)-day\s+safety\s+limit\.?(.*)$/i
  );
  if (durExceeds) {
    const [, drug, days, limit] = durExceeds;
    return `${drug}-এর মেয়াদ ${days} দিন, যা সর্বোচ্চ ${limit} দিনের নিরাপত্তা সীমা অতিক্রম করেছে।`;
  }

  // Daily dose exceeds max template
  const doseExceeds = trimmed.match(/^(.+?):\s*([\d.]+)\s*mg\/day\s+exceeds\s+max\s+([\d.]+)\s*mg\/day(.*)$/i);
  if (doseExceeds) {
    const [, drug, actual, maxDose] = doseExceeds;
    return `${drug}: দৈনিক ${actual} mg/day সর্বোচ্চ নিরাপদ মাত্রা ${maxDose} mg/day অতিক্রম করেছে।`;
  }

  // Unreadable duration / timing
  const durUnread = trimmed.match(/^Could not interpret duration\s+'([^']+)'\.?$/i);
  if (durUnread) {
    return `মেয়াদ '${durUnread[1]}' সঠিকভাবে পড়া যায়নি — অনুগ্রহ করে যাচাই করুন।`;
  }
  const timUnread = trimmed.match(/^Could not interpret timing\s+'([^']+)'\.?$/i);
  if (timUnread) {
    return `খাওয়ার সময় '${timUnread[1]}' সঠিকভাবে পড়া যায়নি — অনুগ্রহ করে যাচাই করুন।`;
  }

  // Risk summary banner
  const highProbMatch = trimmed.match(
    /^High acute complication probability\s*\(([\d.]+%)\)\.\s*Immediate clinical intervention advised\.?$/i
  );
  if (highProbMatch) {
    return `তীব্র জটিলতার উচ্চ ঝুঁকি (${highProbMatch[1]})। তাৎক্ষণিক চিকিৎসকের পর্যালোচনা ও হস্তক্ষেপ প্রয়োজন।`;
  }

  // Ketorolac 5-day ceiling (both 'exceeds' and 'Strict ceiling is 5 days' variants)
  const rolacStrict = trimmed.match(/Ketorolac\s+prescribed\s+for\s+(\d+)\s+days?\.\s*Strict\s+ceiling\s+is\s+5\s+days\.?/i);
  if (rolacStrict) {
    return `কিটোরোলাক ${rolacStrict[1]} দিনের জন্য নির্ধারিত হয়েছে। গ্যাস্ট্রিক রক্তক্ষরণ ও তীব্র কিডনি বিকলের ঝুঁকির কারণে সর্বোচ্চ নিরাপদ সীমা ৫ দিন।`;
  }
  const ketoDur = trimmed.match(/Ketorolac.*?(\d+)\s*days?.*exceeds.*5-?day/i);
  if (ketoDur) {
    return `কিটোরোলাকের মেয়াদ (${ketoDur[1]} দিন) সর্বোচ্চ ৫ দিনের নিরাপত্তা সীমা অতিক্রম করেছে — তীব্র কিডনি ক্ষতি (AKI) ও গ্যাস্ট্রিক রক্তক্ষরণের উচ্চ ঝুঁকি।`;
  }

  // Elderly NSAID caution
  if (/elderly|age\s*[>≥]=?\s*65|geriatric/i.test(trimmed) && /nsaid|ketorolac|naproxen|gi bleed|aki/i.test(trimmed)) {
    return 'বয়স্ক রোগীদের (≥৬৫ বছর) ক্ষেত্রে NSAID সেবনে গ্যাস্ট্রিক রক্তক্ষরণ, তীব্র কিডনি ক্ষতি (AKI) এবং হৃদরোগের ঝুঁকি অনেক বেশি।';
  }

  // Renal NSAID AKI contraindication
  const renalNsaid = trimmed.match(/(?:nsaid|ketorolac|naproxen|ibuprofen|diclofenac).*?eGFR\s*([\d.]+)\s*mL\/min/i);
  if (renalNsaid || (/renal|aki|kdigo/i.test(trimmed) && /nsaid/i.test(trimmed))) {
    const egfrVal = renalNsaid ? renalNsaid[1] : '';
    return egfrVal
      ? `রোগীর হ্রাসপ্রাপ্ত কিডনি কার্যক্ষমতা (eGFR ${egfrVal} mL/min)-এ সিস্টেমিক NSAID নিষিদ্ধ; তীব্র কিডনি বিকল (AKI) হওয়ার ঝুঁকি (KDIGO 2024)।`
      : 'হ্রাসপ্রাপ্ত কিডনি কার্যক্ষমতায় (eGFR <60 mL/min) সিস্টেমিক NSAID নিষিদ্ধ (KDIGO 2024)।';
  }

  // Renal Metformin contraindication
  const renalMet = trimmed.match(/metformin.*?eGFR\s*([\d.]+)\s*mL\/min/i);
  if (renalMet || (/metformin/i.test(trimmed) && /lactic acidosis|egfr|ckd/i.test(trimmed))) {
    const egfrVal = renalMet ? renalMet[1] : '<30';
    return `গুরুতর কিডনি রোগে (eGFR ${egfrVal} mL/min) Metformin সম্পূর্ণ নিষিদ্ধ — মারাত্মক ল্যাকটিক অ্যাসিডোসিসের ঝুঁকি রয়েছে (KDIGO 2024)।`;
  }

  // Penicillin / Beta-lactam allergy
  if (/penicillin|beta-lactam|anaphylaxis/i.test(trimmed) && /allerg|contraindic|cross/i.test(trimmed)) {
    return 'রোগীর নথিভুক্ত পেনিসিলিন অ্যালার্জি রয়েছে — বিটা-ল্যাকটাম অ্যান্টিবায়োটিক দিলে মারাত্মক অ্যানাফিল্যাক্সিস ও অ্যালার্জিক প্রতিক্রিয়ার ঝুঁকি।';
  }

  // Triple Whammy alert
  if (/triple whammy|31%\s*to\s*80%|acute kidney injury.*hemodialysis/i.test(trimmed)) {
    return 'ট্রিপল হোয়ামি সংঘাত (ACEi/ARB + Diuretic + NSAID): তীব্র কিডনি ক্ষতি (AKI) ও জরুরি ডায়ালাইসিসের ঝুঁকি ৩১% থেকে ৮০% পর্যন্ত বৃদ্ধি পায় (KDIGO 2024)।';
  }

  // Reuse DDI translator for top alert banner DDI messages
  const ddiLocalized = localizeDdiText(trimmed, lang);
  if (ddiLocalized !== trimmed) {
    return ddiLocalized;
  }

  // Fallback to existing translator
  return translateIssueMessage(trimmed, true);
}

export function localizeShapFeatureName(name: string, lang?: string): string {
  if (!isBangla(lang) || !name) return name;
  if (CLINICAL_FEATURE_MAP_BN[name]) return CLINICAL_FEATURE_MAP_BN[name];

  const exact: Record<string, string> = {
    'Deterministic Contraindication Guardrail': 'ক্লিনিক্যাল নিষেধাজ্ঞা গার্ডরেল',
    'Preserved / Unspecified Baseline Kidney Function (eGFR)': 'স্বাভাবিক / অনুল্লেখিত বেসলাইন কিডনি কার্যক্ষমতা (eGFR)',
    'Systemic NSAID Exposure': 'সিস্টেমিক ব্যথানাশক (NSAID) সেবন',
    'Anticoagulant / Antiplatelet Exposure': 'রক্ত পাতলা করার ওষুধ (Anticoagulant/Antiplatelet)',
    'Systemic Corticosteroid Exposure': 'সিস্টেমিক স্টেরয়েড (Corticosteroid) সেবন',
    'Hepatic Impairment': 'লিভারের কার্যক্ষমতা হ্রাস',
  };
  if (exact[name]) return exact[name];

  const nsaidDurMatch = name.match(/^(.+?)\s*\/\s*NSAID Duration\s*\((\d+)\s*Days?\)$/i);
  if (nsaidDurMatch) {
    return `NSAID (${nsaidDurMatch[1]}) সেবনের মেয়াদ (${nsaidDurMatch[2]} দিন)`;
  }

  const egfrMatch = name.match(/^Reduced Baseline eGFR\s*\((.+)\)$/i);
  if (egfrMatch) {
    return `কম বেসলাইন কিডনি কার্যক্ষমতা eGFR (${egfrMatch[1]})`;
  }
  const crMatch = name.match(/^Elevated Serum Creatinine\s*\((.+)\)$/i);
  if (crMatch) {
    return `উচ্চ সিরাম ক্রিয়েটিনিন (${crMatch[1]})`;
  }
  const durMatch = name.match(/^Ketorolac Duration\s*\((\d+)\s*Days?\)$/i);
  if (durMatch) {
    return `কিটোরোলাকের মেয়াদ (${durMatch[1]} দিন)`;
  }
  const ageMatch = name.match(/^Geriatric Age Vulnerability\s*\((\d+)\s*yrs?\)$/i);
  if (ageMatch) {
    return `বয়সজনিত ঝুঁকি (${ageMatch[1]} বছর)`;
  }
  const polyMatch = name.match(/^Polypharmacy Burden\s*\((\d+)\s*Meds?\)$/i);
  if (polyMatch) {
    return `বহু-ওষুধের চাপ (${polyMatch[1]}টি ওষুধ)`;
  }
  const qtMatch = name.match(/^QT-Prolonging Drug Load\s*\((\d+)\s*Agents?\)$/i);
  if (qtMatch) {
    return `QT-দীর্ঘায়িতকারী ওষুধের চাপ (${qtMatch[1]}টি)`;
  }

  return translateFeatureName(name, true);
}

export function localizeShapDescription(desc: string, lang?: string): string {
  if (!isBangla(lang) || !desc) return desc;
  if (CLINICAL_EXPLANATION_MAP_BN[desc]) return CLINICAL_EXPLANATION_MAP_BN[desc];

  const exact: Record<string, string> = {
    'No baseline CKD or reduced eGFR (<60 mL/min) documented, providing a protective baseline buffer against acute kidney injury.':
      'বেসলাইনে কোনো দীর্ঘস্থায়ী কিডনি রোগ (CKD) বা কম eGFR (<60 mL/min) উল্লেখ নেই, যা তীব্র কিডনি ক্ষতির বিরুদ্ধে সুরক্ষামূলক বাফার হিসেবে কাজ করে।',
    'Impaired glomerular filtration severely reduces drug clearance and predisposes the patient to acute toxic nephropathy.':
      'কিডনির ছাঁকন ক্ষমতা কমে যাওয়ায় ওষুধ শরীর থেকে বের হতে দেরি হয় এবং তীব্র কিডনি বিষক্রিয়ার (AKI) ঝুঁকি বাড়ে।',
    'Exceeding the strict 5-day ceiling sharply increases the risk of renal papillary necrosis and gastrointestinal hemorrhage (FDA / BNF Black Box).':
      '৫ দিনের কঠোর সীমা অতিক্রম করলে কিডনির টিস্যু ক্ষতি এবং পাকস্থলীতে রক্তক্ষরণের ঝুঁকি বহুগুণ বেড়ে যায় (FDA / BNF ব্ল্যাক বক্স)।',
    'Simultaneous afferent vasoconstriction (NSAID) and efferent vasodilation (ARB) causes critical loss of glomerular perfusion pressure.':
      'একসাথে NSAID (অ্যাফারেন্ট সংকোচন) ও ARB (ইফারেন্ট প্রসারণ) কিডনির ছাঁকন চাপ মারাত্মকভাবে কমিয়ে দেয়।',
    'Synergistic hemodynamic collapse triggers acute kidney injury requiring emergency dialysis (CMAJ 2013).':
      'ত্রিমুখী রক্তচাপ পতনের ফলে তীব্র কিডনি বিকল (AKI) হতে পারে, যাতে জরুরি ডায়ালাইসিস লাগতে পারে।',
    'Elevated creatinine confirms pre-existing renal functional deficit.':
      'উচ্চ ক্রিয়েটিনিন আগে থেকেই কিডনির কার্যক্ষমতা কমে থাকার প্রমাণ দেয়।',
    'Age-related reduction in nephron mass and renal autoregulation increases vulnerability to drug toxicity.':
      'বয়স বাড়ার সাথে কিডনির নেফ্রন ও রক্ত সঞ্চালন নিয়ন্ত্রণ কমে যাওয়ায় ওষুধের বিষক্রিয়ার ঝুঁকি বাড়ে।',
    'Systemic NSAID blunts renal prostaglandins and causes volume-dependent vasoconstriction.':
      'সিস্টেমিক NSAID কিডনির সুরক্ষামূলক প্রোস্টাগ্ল্যান্ডিন কমিয়ে রক্তনালী সংকুচিত করে।',
    'Concurrent polypharmacy increases cumulative organ burden and multi-drug interaction risk.':
      'একসাথে অনেক ওষুধ সেবনে অঙ্গপ্রত্যঙ্গের ওপর চাপ এবং পারস্পরিক ক্রিয়ার ঝুঁকি বাড়ে।',
    'Concurrent anticoagulant or antiplatelet therapy significantly amplifies GI and systemic hemorrhage risk.':
      'রক্ত পাতলা করার ওষুধের সাথে সেবনে পাকস্থলী ও শরীরের অন্যান্য স্থানে রক্তক্ষরণের ঝুঁকি অনেক বেড়ে যায়।',
    'Corticosteroids impair gastric mucosal protection and compound NSAID-induced GI ulceration.':
      'স্টেরয়েড পাকস্থলীর সুরক্ষা স্তর দুর্বল করে এবং NSAID-জনিত আলসারের ঝুঁকি বাড়িয়ে দেয়।',
    'Impaired hepatic metabolism reduces drug clearance and increases coagulopathy/bleeding risk.':
      'লিভারের কার্যক্ষমতা কমে যাওয়ায় ওষুধ বিপাক ব্যাহত হয় এবং রক্তক্ষরণের ঝুঁকি বাড়ে।',
    'Additive QT-interval prolongation elevates risk of Torsades de Pointes arrhythmia.':
      'একাধিক ওষুধ মিলে হৃদস্পন্দনের QT-ইন্টারভ্যাল বাড়িয়ে বিপজ্জনক অ্যারিদমিয়ার ঝুঁকি তৈরি করে।',
  };
  if (exact[desc]) return exact[desc];

  const prolongedNsaidMatch = desc.match(
    /^Prolonged systemic\s+(.+?)\s+therapy\s*\((\d+)\s*days?\)\s+increases gastrointestinal bleeding,\s*ulceration,\s*and renal prostaglandin inhibition risks\.?$/i
  );
  if (prolongedNsaidMatch) {
    return `দীর্ঘমেয়াদী সিস্টেমিক ${prolongedNsaidMatch[1]} সেবন (${prolongedNsaidMatch[2]} দিন) পাকস্থলীতে রক্তক্ষরণ, আলসার এবং কিডনির রক্ত সঞ্চালন ব্যাহত হওয়ার ঝুঁকি বাড়ায়।`;
  }

  // If the SHAP description comes from guardrail_report.top_critical_reason, localize it cleanly
  const localizedMsg = localizeClinicalMessage(desc, lang);
  if (localizedMsg !== desc) return localizedMsg;

  return translateClinicalExplanation(desc, true);
}

export function localizeShapCategory(cat: string, lang?: string): string {
  if (!isBangla(lang) || !cat) return cat;
  const map: Record<string, string> = {
    'Patient Condition': 'রোগীর শারীরিক অবস্থা',
    Renal: 'কিডনি সংক্রান্ত',
    Duration: 'সময়সীমা',
    Interaction: 'ওষুধের পারস্পরিক ক্রিয়া',
    Protective: 'সুরক্ষামূলক',
    Age: 'বয়স',
    Dosage: 'ডোজের মাত্রা',
  };
  return map[cat] || translateCategoryName(cat, true);
}

export function localizeObservedValue(val: unknown, lang?: string): string {
  if (!isBangla(lang) || val === null || val === undefined) return String(val ?? '');
  const str = String(val);
  const map: Record<string, string> = {
    CRITICAL: 'গুরুতর',
    HIGH: 'উচ্চ',
    MODERATE: 'মাঝারি',
    LOW: 'কম',
    Prescribed: 'নির্ধারিত',
    Present: 'উপস্থিত',
    Absent: 'অনুপস্থিত',
    'Not provided': 'অনুল্লেখিত',
  };
  if (map[str]) return map[str];
  const daysMatch = str.match(/^(\d+(?:\.\d+)?)\s*days?$/i);
  if (daysMatch) return `${daysMatch[1]} দিন`;
  return translateObservedValue(val, true);
}

export function getAlternativeSafetyBadge(
  alt: {
    original_generic?: string;
    alternative_generic?: string;
    clinical_rationale?: string;
    safety_benefit?: string;
  },
  isBn: boolean
): string {
  const text = `${alt.original_generic || ''} ${alt.alternative_generic || ''} ${alt.clinical_rationale || ''} ${alt.safety_benefit || ''}`.toLowerCase();
  if (/allerg|penicillin|beta-lactam|anaphylaxis|hypersensitiv/.test(text)) {
    return isBn ? 'অ্যালার্জি-নিরাপদ (Allergy-safe)' : 'Allergy-Safe';
  }
  if (/cyp2c19|clopidogrel|antiplatelet|stent|pantoprazole/.test(text)) {
    return isBn ? 'কার্ডিও-নিরাপদ (CYP2C19-safe)' : 'CYP2C19-Safe';
  }
  if (/renal|kidney|egfr|creatinine|nephro|triple whammy|prostaglandin/.test(text)) {
    return isBn ? 'কিডনি-বান্ধব (Renal-sparing)' : 'Renal-Sparing';
  }
  if (/gi|gastro|ulcer|bleed|stomach|hemorrhage|mucosal/.test(text)) {
    return isBn ? 'পাকস্থলী-বান্ধব (GI-safe)' : 'GI-Safer';
  }
  return isBn ? 'নিরাপদ বিকল্প (Safer Option)' : 'Safer Alternative';
}

export function buildDynamicCriticalBanner(
  analysisResult: {
    patient_context?: { egfr?: number | null };
    clinical_risk?: { calibrated_probability_note?: string | null };
    prescription_level_alerts?: Array<{ severity?: string; message?: string }>;
  },
  isBn: boolean
): string {
  const lang = isBn ? 'bn' : 'en';
  const egfr = analysisResult.patient_context?.egfr;
  const note = analysisResult.clinical_risk?.calibrated_probability_note;
  const topCriticalAlert = (analysisResult.prescription_level_alerts || []).find(
    (a) => (a.severity || '').toUpperCase() === 'CRITICAL' && a.message
  );

  const parts: string[] = [];
  if (note) {
    parts.push(localizeClinicalMessage(note, lang));
  }
  if (typeof egfr === 'number' && egfr < 60) {
    const stage = egfr < 15 ? 5 : egfr < 30 ? 4 : 3;
    const egfrPart = isBn
      ? `রোগীর সিকেডি স্টেজ ${stage} (eGFR ${egfr} mL/min) বিবেচনায় উচ্চ-ঝুঁকিপূর্ণ ওষুধ অবিলম্বে পর্যালোচনা প্রয়োজন।`
      : `Patient CKD Stage ${stage} (eGFR ${egfr} mL/min) requires immediate review of nephrotoxic or renally cleared medications.`;
    if (!parts.some((p) => p.includes(String(egfr)))) {
      parts.push(egfrPart);
    }
  }
  if (topCriticalAlert?.message) {
    const localizedAlert = localizeClinicalMessage(topCriticalAlert.message, lang);
    if (!parts.some((p) => p.includes(localizedAlert))) {
      parts.push(localizedAlert);
    }
  }

  if (parts.length > 0) {
    return parts.join(' ');
  }
  return isBn
    ? 'প্রেসক্রিপশনে ঝুঁকিপূর্ণ ওষুধের সংমিশ্রণ পাওয়া গেছে। তাৎক্ষণিক চিকিৎসকের পর্যালোচনা প্রয়োজন।'
    : 'High-risk medication combination detected. Immediate clinician review required.';
}

export function localizeAlternativeRationale(text: string | undefined | null, lang?: string): string {
  if (!text) return '';
  if (!isBangla(lang)) return text;
  const t = text.trim();
  if (/paracetamol provides analgesia without prostaglandin-mediated renal vasoconstriction/i.test(t)) {
    return 'প্যারাসিটামল প্রোস্টাগ্ল্যান্ডিন-জনিত কিডনির রক্তনালী সংকোচন ছাড়াই কার্যকর ব্যথা উপশম দেয়।';
  }
  if (/ketorolac.*contraindicated.*renal|modified-release paracetamol/i.test(t)) {
    return 'কিডনি রোগে এবং ৫ দিনের বেশি মেয়াদে কিটোরোলাক নিষিদ্ধ (AKI ও গ্যাস্ট্রিক রক্তক্ষরণের ঝুঁকি)। পরিমিত মাত্রার প্যারাসিটামল কিডনির প্রোস্টাগ্ল্যান্ডিন ক্ষতিগ্রস্ত না করেই ব্যথা কমায়।';
  }
  if (/omeprazole\/esomeprazole inhibit cyp2c19/i.test(t)) {
    return 'ওমিপ্রাজল/ইসোমিপ্রাজল ক্লোপিডোগ্রেলের CYP2C19 সক্রিয়করণে বাধা দেয়। প্যান্টোপ্রাজল অ্যান্টিপ্লাটিলেট কার্যকারিতা অক্ষুণ্ণ রাখে।';
  }
  if (/metformin.*lactic acidosis|linagliptin/i.test(t)) {
    return 'কম eGFR (<30 mL/min)-এ মেটফরমিন মারাত্মক ল্যাকটিক অ্যাসিডোসিসের ঝুঁকি তৈরি করে। লিনাগ্লিপটিন ডোজ সমন্বয় ছাড়াই কিডনি-নিরাপদ।';
  }
  if (/penicillin|amoxicillin.*allerg|azithromycin/i.test(t)) {
    return 'পেনিসিলিন অ্যালার্জিযুক্ত রোগীদের ক্ষেত্রে বিটা-ল্যাকটাম অ্যান্টিবায়োটিক প্রাণঘাতী অ্যানাফিল্যাক্সিস ঘটাতে পারে। অ্যাজিথ্রোমাইসিন একটি নিরাপদ ম্যাক্রোলাইড বিকল্প।';
  }
  if (/triple whammy/i.test(t)) {
    return 'একসাথে ACEi/ARB + Diuretic + NSAID (ট্রিপল হোয়ামি) কিডনির রক্ত সঞ্চালন ধ্বংস করে। সিস্টেমিক NSAID বন্ধ করলে কিডনির রক্তপ্রবাহ সুরক্ষিত থাকে।';
  }
  return t;
}

export function localizeAlternativeBenefit(text: string | undefined | null, lang?: string): string {
  if (!text) return '';
  if (!isBangla(lang)) return text;
  const t = text.trim();
  if (/protects residual nephron perfusion in ckd/i.test(t)) {
    return 'সিকেডি (CKD) রোগীদের অবশিষ্ট নেফ্রনের রক্ত সঞ্চালন সুরক্ষিত রাখে।';
  }
  if (/maintains glycemic control safely in severe renal impairment/i.test(t)) {
    return 'গুরুতর কিডনি বৈকল্যেও নিরাপদভাবে রক্তের শর্করা নিয়ন্ত্রণ করে।';
  }
  if (/renal-sparing.*prostaglandin|preserves renal plasma flow/i.test(t)) {
    return 'কিডনি-বান্ধব; কিডনির রক্তনালীর প্রোস্টাগ্ল্যান্ডিনে বাধা দেয় না এবং গ্যাস্ট্রিক রক্তক্ষরণ প্রতিরোধ করে।';
  }
  if (/stent thrombosis|recurrent ischemic/i.test(t)) {
    return 'স্টেন্ট থ্রম্বোসিস ও পুনরায় হার্ট অ্যাটাকের ঝুঁকি প্রতিরোধ করে।';
  }
  if (/lactic acidosis|no renal dose adjustment/i.test(t)) {
    return 'ল্যাকটিক অ্যাসিডোসিসের ঝুঁকি নেই এবং কিডনি রোগে ডোজ পরিবর্তনের প্রয়োজন হয় না।';
  }
  if (/anaphylaxis|macrolide|cross-reactivity/i.test(t)) {
    return 'বিটা-ল্যাকটাম ক্রস-রিঅ্যাক্টিভিটি ও অ্যানাফিল্যাক্সিসের ঝুঁকি সম্পূর্ণ দূর করে।';
  }
  return t;
}

export function localizeDdiText(text: string | undefined | null, lang?: string): string {
  if (!text) return '';
  if (!isBangla(lang)) return text;
  const trimmed = text.trim();
  const map: Record<string, string> = {
    'Competitive inhibition of CYP2C19 bioactivation reduces circulating active clopidogrel thiol metabolite.':
      'CYP2C19 এনজাইম বাধাগ্রস্ত হওয়ায় ক্লোপিডোগ্রেলের কার্যকরী মেটাবলাইট তৈরি কমে যায়।',
    'Attenuated antiplatelet protection, increased risk of stent thrombosis and recurrent myocardial infarction.':
      'অ্যান্টিপ্লাটিলেট সুরক্ষা কমে যায়, ফলে স্টেন্ট থ্রম্বোসিস ও পুনরায় হার্ট অ্যাটাকের ঝুঁকি বাড়ে।',
    'Substitute omeprazole/esomeprazole with pantoprazole or famotidine, which lack significant CYP2C19 interaction.':
      'ওমিপ্রাজল/ইসোমিপ্রাজলের পরিবর্তে প্যান্টোপ্রাজল বা ফ্যামোটিডিন ব্যবহার করুন (যেগুলোর CYP2C19 মিথস্ক্রিয়া নেই)।',
    'Additive COX-1 gastric mucosal injury and impaired platelet aggregation (and competitive COX-1 antagonism reducing Aspirin cardioprotection).':
      'পাকস্থলীর ঝিল্লিতে COX-1 ক্ষতি ও প্লেটলেট জমাট বাঁধায় দ্বৈত বাধা (এবং অ্যাসপিরিনের কার্ডিওপ্রোটেকশন হ্রাস)।',
    'Markedly elevated upper gastrointestinal hemorrhage risk, especially with dual antiplatelet therapy.':
      'পাকস্থলীর ওপরের অংশে রক্তক্ষরণের ঝুঁকি অনেক বেড়ে যায়, বিশেষ করে ডুয়াল অ্যান্টিপ্লাটিলেট থেরাপির সাথে।',
    'Avoid systemic NSAIDs alongside antiplatelet therapy; use Paracetamol or topical analgesia, and ensure PPI gastroprotection.':
      'অ্যান্টিপ্লাটিলেট ওষুধের সাথে সিস্টেমিক NSAID এড়িয়ে চলুন; প্যারাসিটামল বা টপিক্যাল ব্যথানাশক এবং PPI গ্যাস্ট্রোপ্রোটেকশন নিশ্চিত করুন।',
    'Synergistic inhibition of clotting factor synthesis/thrombin and platelet aggregation, coupled with direct NSAID-induced gastric mucosal injury.':
      'রক্ত জমাট বাঁধার ফ্যাক্টর ও প্লেটলেট একত্রে বাধাগ্রস্ত হওয়া এবং NSAID-জনিত পাকস্থলীর ঝিল্লির সরাসরি ক্ষতি।',
    'Catastrophic gastrointestinal hemorrhage and life-threatening systemic bleeding complications.':
      'ভয়াবহ গ্যাস্ট্রিক রক্তক্ষরণ এবং প্রাণঘাতী সিস্টেমিক রক্তপাতের ঝুঁকি।',
    'Strictly avoid systemic NSAIDs with anticoagulants. Substitute with Paracetamol or topical therapy.':
      'অ্যান্টিকোয়াগুল্যান্টের সাথে সিস্টেমিক NSAID কঠোরভাবে এড়িয়ে চলুন। পরিবর্তে প্যারাসিটামল বা টপিক্যাল থেরাপি ব্যবহার করুন।',
    'Dual antithrombotic hemostasis blockade: concurrent inhibition of coagulation factor synthesis/thrombin and platelet aggregation.':
      'দ্বৈত অ্যান্টিথ্রম্বোটিক রক্তক্ষরণ ঝুঁকি: ক্লটিং ফ্যাক্টর এবং প্লেটলেট উভয়ই একসাথে বাধাগ্রস্ত হয়।',
    'Severe major hemorrhage and upper gastrointestinal bleeding risk; requires strict clinical justification.':
      'তীব্র অভ্যন্তরীণ ও গ্যাস্ট্রিক রক্তক্ষরণের ঝুঁকি; শুধুমাত্র সুনির্দিষ্ট কার্ডিওলজি/হেমাটোলজি নির্দেশনায় ব্যবহার্য।',
    'Avoid dual anticoagulant + antiplatelet therapy unless clearly indicated by cardiology/hematology; monitor INR closely and add PPI gastroprotection.':
      'সুনির্দিষ্ট নির্দেশনা ছাড়া ডুয়াল অ্যান্টিকোয়াগুল্যান্ট + অ্যান্টিপ্লাটিলেট এড়িয়ে চলুন; নিয়মিত INR পরীক্ষা এবং PPI গ্যাস্ট্রোপ্রোটেকশন নিশ্চিত করুন।',
    // Ketorolac + Aspirin
    'Both agents competitively bind COX-1; combined use diminishes aspirin cardioprotection while multiplying GI mucosal erosion.':
      'উভয় ওষুধই COX-1 এনজাইমে প্রতিযোগিতা করে; একসাথে সেবনে অ্যাসপিরিনের হৃদরোগ সুরক্ষা কমে যায় এবং পাকস্থলীর ঝিল্লির ক্ষয় বহুগুণ বাড়ে।',
    'Synergistic inhibition of platelet COX-1 and gastric mucosal prostaglandins, drastically raising gastrointestinal perforation, ulceration, and catastrophic bleeding.':
      'প্লেটলেট COX-1 ও পাকস্থলীর সুরক্ষামূলক প্রোস্টাগ্ল্যান্ডিন একত্রে বাধাগ্রস্ত হওয়ায় গ্যাস্ট্রিক আলসার, ছিদ্র এবং ভয়াবহ রক্তক্ষরণের ঝুঁকি চরমভাবে বাড়ে।',
    'Strictly contraindicated by DGDA, BNF, and FDA black box warning. Discontinue Ketorolac immediately.':
      'DGDA, BNF এবং FDA ব্ল্যাক বক্স সতর্কতা অনুযায়ী সম্পূর্ণ নিষিদ্ধ। অবিলম্বে কিটোরোলাক বন্ধ করুন।',
    // Metformin + Ketorolac
    'NSAID-induced acute decline in renal glomerular clearance leads to systemic toxic accumulation of biguanides.':
      'NSAID-জনিত কিডনির ছাঁকন ক্ষমতা হঠাৎ কমে যাওয়ায় শরীরে বিগুয়ানাইড (মেটফরমিন) বিষাক্ত মাত্রায় জমে যায়।',
    'Heightened risk of Metformin-Associated Lactic Acidosis (MALA) and acute toxic nephropathy.':
      'মেটফরমিন-জনিত মারাত্মক ল্যাকটিক অ্যাসিডোসিস (MALA) এবং তীব্র কিডনি বিষক্রিয়ার উচ্চ ঝুঁকি।',
    'Hold metformin or switch analgesia to paracetamol if renal function or eGFR fluctuates below 45 mL/min.':
      'কিডনি ফাংশন বা eGFR 45 mL/min-এর নিচে নামলে মেটফরমিন স্থগিত রাখুন অথবা ব্যথানাশক হিসেবে প্যারাসিটামল ব্যবহার করুন।',
    // Warfarin + Aspirin
    'Synergistic inhibition of coagulation factors and platelet aggregation with direct gastric mucosal erosion.':
      'রক্ত জমাট বাঁধার ফ্যাক্টর ও প্লেটলেট একত্রে বাধাগ্রস্ত হওয়া এবং পাকস্থলীর ঝিল্লির সরাসরি ক্ষয়।',
    'Severe gastrointestinal and systemic hemorrhagic complications with catastrophic bleeding hazard.':
      'গুরুতর গ্যাস্ট্রিক ও সিস্টেমিক রক্তক্ষরণ এবং প্রাণঘাতী রক্তপাতের উচ্চ ঝুঁকি।',
    'Strictly contraindicated without specialized hematology justification and co-prescription of PPI gastroprotection.':
      'বিশেষজ্ঞ হেমাটোলজি পরামর্শ এবং PPI গ্যাস্ট্রোপ্রোটেকশন ছাড়া এই সংমিশ্রণ সম্পূর্ণ নিষিদ্ধ।',
  };
  if (map[trimmed]) return map[trimmed];

  // Pattern-based fallback for Triple Whammy, Esomeprazole DB mechanism, and Therapeutic Duplication
  if (/triple whammy/i.test(trimmed) && /efferent|afferent|autoregulation/i.test(trimmed)) {
    return 'ট্রিপল হোয়ামি: ACEi/ARB (ইফারেন্ট প্রসারণ), NSAID (অ্যাফারেন্ট সংকোচন) এবং Diuretic (রক্তের তরল হ্রাস) একত্রে কিডনির স্ব-নিয়ন্ত্রণ নষ্ট করে।';
  }
  if (/31%\s*to\s*80%|acute kidney injury.*hemodialysis/i.test(trimmed)) {
    return 'তীব্র কিডনি ক্ষতি (AKI) এবং জরুরি ডায়ালাইসিসের ঝুঁকি ৩১% থেকে ৮০% পর্যন্ত বৃদ্ধি পায়।';
  }
  if (/replace nsaid with paracetamol/i.test(trimmed)) {
    return 'অবিলম্বে NSAID বন্ধ করে প্যারাসিটামল বা টপিক্যাল ব্যথানাশক ব্যবহার করুন এবং ৪৮–৭২ ঘণ্টার মধ্যে কিডনি ফাংশন পরীক্ষা করুন।';
  }
  if (/competitively inhibits cyp2c19/i.test(trimmed)) {
    return 'ওমিপ্রাজল/ইসোমিপ্রাজল CYP2C19 এনজাইম বাধাগ্রস্ত করে ক্লোপিডোগ্রেলের কার্যকর রূপান্তর কমিয়ে দেয়।';
  }
  if (/attenuated antiplatelet inhibition|stent thrombosis/i.test(trimmed)) {
    return 'অ্যান্টিপ্লাটিলেট সুরক্ষা কমে যায়, ফলে স্টেন্ট থ্রম্বোসিস ও হার্ট অ্যাটাকের ঝুঁকি বাড়ে।';
  }
  if (/substitute.*pantoprazole/i.test(trimmed)) {
    return 'ওমিপ্রাজল/ইসোমিপ্রাজলের বদলে প্যান্টোপ্রাজল বা ফ্যামোটিডিন ব্যবহার করুন।';
  }
  if (/concurrent prescribing of two distinct/i.test(trimmed)) {
    return 'একই থেরাপিউটিক শ্রেণির দুটি ভিন্ন ওষুধ একসাথে দেওয়া হয়েছে, যা অতিরিক্ত পার্শ্বপ্রতিক্রিয়ার ঝুঁকি বাড়ায়।';
  }
  if (/same-class therapeutic duplication/i.test(trimmed)) {
    return 'একই শ্রেণির ওষুধের পুনরাবৃত্তি — অতিরিক্ত বিষক্রিয়ার ঝুঁকি বাড়ে।';
  }
  if (/retain a single .* discontinue the redundant duplicate/i.test(trimmed)) {
    return 'একই শ্রেণির যেকোনো একটি ওষুধ রাখুন এবং অপ্রয়োজনীয় ডুপ্লিকেট ওষুধটি বাদ দিন।';
  }
  return trimmed;
}
