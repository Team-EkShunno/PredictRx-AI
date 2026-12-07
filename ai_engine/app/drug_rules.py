"""
Deterministic clinical safety rules and Bangladesh brand generic mappings.

CLINICAL SPECIFICATION:
Dosage ceilings and duration limits are calibrated against British National Formulary (BNF)
and Directorate General of Drug Administration (DGDA) clinical pharmacology guidelines.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

_SHARED_SEED_PATH = Path(__file__).resolve().parent / "shared_brand_seed.json"
BRAND_SEED: dict[str, str] = json.loads(_SHARED_SEED_PATH.read_text(encoding="utf-8"))

# key = lowercase generic token. All fields optional.
#  max_duration_days : hard duration ceiling for the course
#  max_daily_mg      : adult max total mg/day (single-ingredient products only)
#  elderly_max_daily_mg : cap for age >= 65
#  min_age_years     : below this age -> CRITICAL
#  beers             : age >= 65 caution text (WARNING)
#  pregnancy         : "WARNING" (known teratogen) | "INFO" (avoid in pregnancy)
RULES = {
    "ketorolac":    dict(max_duration_days=5, max_daily_mg=40, elderly_max_daily_mg=40, min_age_years=16,
                         note="Ketorolac: total course (all routes) must not exceed 5 days; oral max 40 mg/day. "
                              "High GI-bleed and renal risk.",
                         beers="Ketorolac in elderly: high GI-bleed/AKI risk."),
    "paracetamol":  dict(max_daily_mg=4000, elderly_max_daily_mg=3000,
                         note="Paracetamol: adult max 4 g/day (3 g/day if elderly/low weight/liver disease)."),
    "aspirin":      dict(min_age_years=16, min_age_note="Aspirin under 16 years: risk of Reye's syndrome.",
                         max_daily_mg=4000),
    "ibuprofen":    dict(max_daily_mg=2400, beers="NSAID in elderly: GI-bleed, renal and CV risk."),
    "naproxen":     dict(max_daily_mg=1250, beers="NSAID in elderly: GI-bleed, renal and CV risk."),
    "diclofenac":   dict(max_daily_mg=150, beers="NSAID in elderly: GI-bleed, renal and CV risk."),
    "tramadol":     dict(max_daily_mg=400, elderly_max_daily_mg=300, min_age_years=12,
                         beers="Tramadol in elderly: confusion, falls, hyponatraemia."),
    "codeine":      dict(min_age_years=12),
    "ciprofloxacin": dict(min_age_years=18, min_age_note="Fluoroquinolones are generally avoided under 18 years.",
                          max_daily_mg=1500),
    "levofloxacin": dict(min_age_years=18, min_age_note="Fluoroquinolones are generally avoided under 18 years."),
    "doxycycline":  dict(min_age_years=8, min_age_note="Tetracyclines: tooth discolouration risk under 8 years."),
    "metronidazole": dict(max_duration_days=14, max_daily_mg=2400),
    "azithromycin": dict(max_duration_days=10, max_daily_mg=500),
    "alprazolam":   dict(max_duration_days=28, beers="Benzodiazepine in elderly: falls, cognitive impairment."),
    "diazepam":     dict(max_duration_days=28, beers="Benzodiazepine in elderly: falls, cognitive impairment."),
    "clonazepam":   dict(max_duration_days=28, beers="Benzodiazepine in elderly: falls, cognitive impairment."),
    "methotrexate": dict(pregnancy="WARNING", note="Narrow therapeutic index: avoid concurrent NSAIDs; monitor hematology."),
    "isotretinoin": dict(pregnancy="WARNING"),
    "warfarin":     dict(pregnancy="WARNING", note="High bleeding hazard: strict INR monitoring; avoid systemic NSAIDs."),
    "misoprostol":  dict(pregnancy="WARNING"),
    "olmesartan":   dict(pregnancy="INFO"),
    "losartan":     dict(pregnancy="INFO"),
    "telmisartan":  dict(pregnancy="INFO"),
    "enalapril":    dict(pregnancy="INFO", note="ACE inhibitor: avoid potassium supplements due to hyperkalemia hazard."),
    "lisinopril":   dict(pregnancy="INFO", note="ACE inhibitor: avoid potassium supplements due to hyperkalemia hazard."),
    "ramipril":     dict(pregnancy="INFO", note="ACE inhibitor: avoid potassium supplements due to hyperkalemia hazard."),
    "potassium":    dict(note="Avoid with ACE inhibitors, ARBs, or spironolactone due to fatal hyperkalemia risk."),
    "spironolactone": dict(pregnancy="WARNING", beers="Spironolactone in elderly: severe hyperkalemia if eGFR < 30.", note="Potassium-sparing diuretic: monitor serum potassium."),
    "digoxin":      dict(beers="Digoxin in elderly: narrow therapeutic window; risk of toxic arrhythmias.", max_daily_mg=0.25),
    "atorvastatin": dict(pregnancy="INFO"),
    "rosuvastatin": dict(pregnancy="INFO"),
    "simvastatin":  dict(pregnancy="INFO"),
    "etoricoxib":   dict(max_daily_mg=120, max_duration_days=8, beers="COX-2 NSAID in elderly: CV, GI, and AKI risk.", pregnancy="WARNING"),
    "aceclofenac":  dict(max_daily_mg=200, beers="NSAID in elderly: GI-bleed and AKI risk."),
    "rivaroxaban":  dict(max_daily_mg=30, pregnancy="WARNING", note="DOAC: monitor renal function; avoid concurrent systemic NSAIDs."),
    "apixaban":     dict(max_daily_mg=20, pregnancy="WARNING", note="DOAC: check age/weight/creatinine dose reduction criteria."),
    "prednisolone": dict(max_daily_mg=80, note="Systemic steroid: give after meal; taper if > 2 weeks."),
    "pregabalin":   dict(max_daily_mg=600, beers="Gabapentinoid in elderly: falls, dizziness; reduce dose in CKD."),
    "gabapentin":   dict(max_daily_mg=3600, beers="Gabapentinoid in elderly: sedation/ataxia; reduce dose in CKD."),
    "quetiapine":   dict(beers="Antipsychotic in elderly: orthostatic hypotension and cerebrovascular risk."),
}

_RULE_PATTERNS: dict[str, re.Pattern[str]] = {
    k: re.compile(rf"\b{re.escape(k)}\b") for k in RULES
}

# Match actual potassium supplements (standalone or supplement salts) while excluding
# pharmaceutical salt forms of other drugs (e.g. Losartan Potassium, Diclofenac Potassium,
# Clavulanate Potassium, Potassium Clavulanate, Penicillin V Potassium).
_POTASSIUM_SUPPLEMENT_RE = re.compile(
    r"^(?:oral\s+)?potassium"
    r"(?:\s+(?:chloride|citrate|gluconate|bicarbonate|acetate|phosphate|iodide|supplements?))?"
    r"(?:\s+(?:sr|er|xr|cr))?$"
)


def _is_potassium_supplement(generic_lower: str) -> bool:
    for segment in generic_lower.split("+"):
        cleaned = re.sub(r"\([^)]*\)", "", segment)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned and _POTASSIUM_SUPPLEMENT_RE.fullmatch(cleaned):
            return True
    return False


def match_rule(generic: str | None):
    """Return list of (key, rule) matched with word-boundary and salt-safe rules."""
    if not generic:
        return []
    g = generic.lower()
    matched = []
    for k, r in RULES.items():
        if k == "potassium":
            if _is_potassium_supplement(g):
                matched.append((k, r))
        elif _RULE_PATTERNS[k].search(g):
            matched.append((k, r))
    return matched
