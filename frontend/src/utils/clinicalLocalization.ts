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

export function localizeDdiText(text: string | undefined | null, lang?: string): string {
  if (!text) return '';
  if (!isBangla(lang)) return text;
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
  };
  return map[text.trim()] || text;
}
