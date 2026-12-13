"""
Prescription Syntax Validator (deterministic rule engine - NO LLM involved).

Handles BD conventions: 1+0+1, 1-0-1, ১+০+১ (Bangla digits), ½+0+½, 1+1+1+1,
syrup/spoon formats ("২ চামচ x ৩ বার", "2 tsp 3 times", "10 ml 3 times"),
BD/TDS/OD/HS/SOS abbreviations, and durations ("14 days" / "২ সপ্তাহ" / "1 month" / "continue").
"""
from __future__ import annotations
import difflib
import json
from pathlib import Path
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .drug_rules import BRAND_SEED, match_rule
from .schemas import Issue, RawMedicine, RawPrescription, ValidatedMedicine

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
ABBR = {"od": 1, "qd": 1, "daily": 1, "hs": 1, "on": 1, "stat": 1,
        "bd": 2, "bid": 2, "tds": 3, "tid": 3, "qds": 4, "qid": 4,
        "sos": None, "prn": None}
SLOT_STEP = 0.25
MAX_SLOT = 4.0
MAX_SLOT_TSP = 6.0
MAX_SLOT_ML = 30.0
_PLACEHOLDER_NAMES = {"none", "null", "unknown", "unnamed patient", "demo patient", "redacted"}


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x).rstrip("0")


# ------------------------------------------------------------------ dosage
@dataclass
class ParsedDose:
    status: str                      # slots | abbr | prn | missing | invalid
    normalized: Optional[str] = None
    per_day: Optional[float] = None
    slots: Optional[List[float]] = None
    reason: str = ""
    unit: Optional[str] = None       # None (solid oral) | "tsp" | "ml"


def _to_num(tok: str) -> Optional[float]:
    tok = tok.strip()
    if re.fullmatch(r"\d+(\.\d+)?", tok):
        return float(tok)
    m = re.fullmatch(r"(\d+)/(\d+)", tok)
    if m and int(m.group(2)) != 0:
        return int(m.group(1)) / int(m.group(2))
    return None


def parse_dosage(raw: Optional[str]) -> ParsedDose:
    if raw is None or not str(raw).strip():
        return ParsedDose("missing", reason="Dosage pattern missing")
    s = str(raw).lower().translate(BN_DIGITS)
    s = re.sub(r"\b(tab|tablet|cap|capsule|dose|daily)\b\.?", "", s) if s.strip() not in ABBR else s
    for u, v in {"½": "0.5", "¼": "0.25", "¾": "0.75"}.items():
        s = re.sub(rf"(\d){u}", lambda m, v=v: str(int(m.group(1)) + float(v)), s)
        s = s.replace(u, v)

    # Handle Bangla & English Spoon/Syrup format BEFORE stripping spaces
    # e.g., "২ চামচ x ৩ বার", "১ চামচ করে দিনে ৩ বার", "2 tsp x 3 times", "10 ml 3 times"
    spoon_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(চামচ|চা\s*চামচ|tsp|tsf|ml|মি\.?লি\.?)\s*(?:করে)?\s*(?:[xX×*]|দিনে|দৈনিক)?\s*(\d+)\s*(?:বার|বেলা|times?)",
        s,
        re.IGNORECASE,
    )
    if spoon_match:
        amt = float(spoon_match.group(1))
        raw_unit = spoon_match.group(2).lower()
        times = int(spoon_match.group(3))
        unit = "ml" if ("ml" in raw_unit or "মি" in raw_unit) else "tsp"
        if times == 3:
            slots = [amt, amt, amt]
        elif times == 2:
            slots = [amt, 0.0, amt]
        elif times == 1:
            slots = [0.0, 0.0, amt]
        elif times == 4:
            slots = [amt, amt, amt, amt]
        else:
            return ParsedDose(
                "slots",
                normalized=f"{_fmt(amt)}x{times}",
                per_day=amt * times,
                slots=[amt] * times,
                reason=f"Syrup/liquid dosing ({_fmt(amt)} {unit} x {times} times/day)",
                unit=unit,
            )
        return ParsedDose(
            "slots",
            normalized="+".join(_fmt(v) for v in slots),
            per_day=sum(slots),
            slots=slots,
            reason=f"Syrup/liquid dosing ({_fmt(amt)} {unit} x {times} times/day)",
            unit=unit,
        )

    s = re.sub(r"[–—−]", "-", s)
    s = re.sub(r"\s+", "", s).strip("()[].")
    if s in ABBR:
        pd = ABBR[s]
        if pd is None:
            return ParsedDose("prn", normalized=s.upper(), reason="As-needed (SOS/PRN) - no fixed schedule")
        return ParsedDose("abbr", normalized=s.upper(), per_day=float(pd), reason=f"Latin abbreviation {s.upper()}")

    toks: Optional[List[str]] = None
    for sep in ("+", "-", "/"):
        if sep in s:
            parts = s.split(sep)
            # Prevent bare fractions like "1/2" or "1/4" from being misparsed as morning+night slots
            if sep == "/" and len(parts) == 2:
                return ParsedDose(
                    "invalid",
                    reason=f"Standalone fraction '{raw}' is not a complete daily schedule",
                )
            toks = parts
            break
    if toks is None:
        return ParsedDose("invalid", reason=f"Unrecognised dosage format '{raw}'")

    vals = [_to_num(t) for t in toks]
    if any(v is None for v in vals):
        return ParsedDose("invalid", reason=f"Unrecognised dosage format '{raw}' (empty/non-numeric slot)")
    if len(vals) not in (2, 3, 4):
        return ParsedDose("invalid", reason=f"Dosage has {len(vals)} slots; expected 3 (morning+noon+night) or 4")
    return ParsedDose("slots", normalized="+".join(_fmt(v) for v in vals), per_day=sum(vals), slots=vals,
                      reason="2-slot pattern read as morning+night" if len(vals) == 2 else "")


# ---------------------------------------------------------------- duration
def parse_duration(raw: Optional[str]) -> Tuple[Optional[int], bool]:
    """-> (days or None, is_continuous)."""
    if not raw or not str(raw).strip():
        return None, False
    s = str(raw).lower().translate(BN_DIGITS).strip()
    if re.search(r"continu|ongoing|lifelong|চলবে|চলমান|nirantar|regular", s):
        return None, True
    m = re.search(r"(\d+(?:\.\d+)?)\s*(days?|d\b|দিন|সপ্তাহ|সপ্তা|weeks?|wks?|w\b|months?|mos?\b|মাস)", s)
    if not m:
        m2 = re.fullmatch(r"x?\s*(\d+)", s)           # bare "14" or "x14" -> days
        return (int(m2.group(1)), False) if m2 else (None, False)
    n, unit = float(m.group(1)), m.group(2)
    if unit.startswith(("w", "সপ্তা")):
        n *= 7
    elif unit.startswith(("m", "মাস")) and not unit.startswith("mi"):
        n *= 30
    return int(round(n)), False


# ------------------------------------------------------------------ timing
def normalize_timing(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = str(raw).lower()
    if re.search(r"empty|খালি|fasting", s):
        return "Empty Stomach"
    if re.search(r"bed|night|\bhs\b|\bon\b|ঘুম|রাতে|শোয়ার|শোয়ার", s):
        return "Bedtime"
    if re.search(r"\bwith\b|সাথে|সঙ্গে|মাঝে", s):
        return "With Meal"
    if re.search(r"before|\ba/?c\b|a\.c\.?|আগে|পূর্বে", s):
        return "Before Meal"
    if re.search(r"after|\bp/?c\b|p\.c\.?|পরে|পর\b|ভরা\s*পেটে", s):
        return "After Meal"
    if re.search(r"\bmorning\b|সকাল", s):
        return "Morning"
    if re.search(r"\bevening\b|\bnoon\b|দুপুর|বিকাল", s):
        return "Evening"
    return None


# --------------------------------------------------------------- strength
def strength_mg(strength: Optional[str]) -> Optional[float]:
    if not strength:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(mg|g|mcg|µg)\s*", str(strength).lower().translate(BN_DIGITS))
    if not m:
        return None
    v, u = float(m.group(1)), m.group(2)
    return v * 1000 if u == "g" else v / 1000 if u in ("mcg", "µg") else v


def _split_generic_components(generic: Optional[str]) -> List[str]:
    if not generic:
        return []
    return [part.strip().lower() for part in generic.split("+") if part.strip()]


def _parse_component_strengths_mg(strength: Optional[str], component_count: int) -> List[Optional[float]]:
    if not strength or component_count <= 0:
        return [None] * max(component_count, 0)
    if component_count == 1:
        return [strength_mg(strength)]

    s = str(strength).lower().translate(BN_DIGITS).strip()
    parts = [p.strip() for p in re.split(r"[+/]", s) if p.strip()]
    if len(parts) != component_count:
        return [None] * component_count

    trailing_unit_match = re.search(r"(mg|g|mcg|µg)\s*$", parts[-1])
    fallback_unit = trailing_unit_match.group(1) if trailing_unit_match else None

    result: List[Optional[float]] = []
    for p in parts:
        val = strength_mg(p)
        if val is None and fallback_unit and re.fullmatch(r"\d+(?:\.\d+)?", p):
            val = strength_mg(f"{p} {fallback_unit}")
        result.append(val)
    return result


_DGDA_CATALOG_CACHE: Optional[Dict[str, str]] = None
_DGDA_CATALOG_PATH = Path(__file__).resolve().parent / "dgda_catalog.json"


def _get_dgda_brand_map() -> Dict[str, str]:
    """
    Load the pre-built static brand->generic lookup map from dgda_catalog.json,
    falling back gracefully to shared_brand_seed.json (BRAND_SEED) if absent.
    """
    global _DGDA_CATALOG_CACHE
    if _DGDA_CATALOG_CACHE is not None:
        return _DGDA_CATALOG_CACHE

    combined: Dict[str, str] = {k.lower(): v for k, v in BRAND_SEED.items()}

    if _DGDA_CATALOG_PATH.is_file():
        try:
            raw_catalog = json.loads(_DGDA_CATALOG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw_catalog, dict):
                for brand, generic in raw_catalog.items():
                    b = str(brand).strip().lower()
                    g = str(generic).strip()
                    if b and g:
                        combined.setdefault(b, g)
        except Exception:
            # Corrupt or unreadable catalog -> keep BRAND_SEED fallback
            pass

    _DGDA_CATALOG_CACHE = combined
    return _DGDA_CATALOG_CACHE


def resolve_generic_with_source(med: RawMedicine) -> Tuple[Optional[str], str]:
    """
    Deterministic-first generic resolution:
    1. Exact/base lookup in local DGDA brand catalog ("dgda")
    2. Fallback to Vision LLM guess ("llm_guess")
    3. Unresolved ("unresolved")
    """
    brand_map = _get_dgda_brand_map()
    key = re.sub(r"[\s-]+\d.*$", "", med.brand_name.lower().strip())     # drop strength suffix
    key = re.sub(r"^(tab|cap|syp|inj)\.?\s*", "", key).strip()
    dgda_match = brand_map.get(key) or brand_map.get(key.split()[0] if key else "")
    if dgda_match:
        return dgda_match, "dgda"
    if med.generic_name_guess and med.generic_name_guess.strip():
        return med.generic_name_guess.strip(), "llm_guess"
    return None, "unresolved"


def resolve_generic(med: RawMedicine) -> Optional[str]:
    generic, _ = resolve_generic_with_source(med)
    return generic


def get_top_dgda_candidates(brand_name: str, limit: int = 5) -> List[Tuple[str, str, float]]:
    """Return top-N fuzzy-matched DGDA catalog candidates (brand, generic, score) for Stage-2 grounding."""
    cleaned = re.sub(r"\s+\d.*$", "", (brand_name or "").lower().strip())
    cleaned = re.sub(r"^(tab|cap|syp|inj)\.?\s*", "", cleaned).strip()
    if not cleaned:
        return []
    brand_map = _get_dgda_brand_map()
    scored: List[Tuple[str, str, float]] = []
    for seed_brand, generic in brand_map.items():
        ratio = difflib.SequenceMatcher(None, cleaned, seed_brand).ratio()
        if cleaned[:2] == seed_brand[:2]:
            ratio = min(1.0, ratio + 0.08)
        scored.append((seed_brand.title(), generic, round(ratio, 3)))
    scored.sort(key=lambda item: item[2], reverse=True)
    return scored[:limit]


# ------------------------------------------------------------------ engine
def _issue(issues, code, sev, msg):
    issues.append(Issue(code=code, severity=sev, message=msg))


def validate_medicine(med: RawMedicine, age: Optional[float] = None, gender: Optional[str] = None,
                      weight: Optional[float] = None) -> ValidatedMedicine:
    issues: List[Issue] = []
    generic, generic_source = resolve_generic_with_source(med)
    dose = parse_dosage(med.dosage_raw)
    days, continuous = parse_duration(med.duration_raw)
    timing = normalize_timing(med.timing_raw)
    mg = strength_mg(med.strength)
    is_combo = bool(generic and "+" in generic)
    is_solid_oral = (med.form or "tab").lower().strip(". ") in ("tab", "tablet", "cap", "capsule", "")

    # Unit-aware slot ceiling
    if dose.unit == "ml":
        max_slot = MAX_SLOT_ML
    elif dose.unit == "tsp":
        max_slot = MAX_SLOT_TSP
    else:
        max_slot = MAX_SLOT

    # --- format checks
    if dose.status == "missing":
        _issue(issues, "DOSE_MISSING", "WARNING", "Dosage pattern missing - cannot verify daily dose.")
    elif dose.status == "invalid":
        _issue(issues, "DOSE_FORMAT_INVALID", "CRITICAL", dose.reason)
    elif dose.status == "slots":
        if all(v == 0 for v in dose.slots):
            _issue(issues, "DOSE_ALL_ZERO", "CRITICAL", "Dosage 0+0+0: no dose is scheduled.")
        for v in dose.slots:
            if v < 0 or v > max_slot or (v / SLOT_STEP) % 1 != 0:
                _issue(issues, "DOSE_SLOT_IMPLAUSIBLE", "CRITICAL",
                       f"Implausible units per dose ({_fmt(v)}). Possible misread.")
                break
        else:
            if any(v > 2 for v in dose.slots) and is_solid_oral and dose.unit is None:
                _issue(issues, "DOSE_SLOT_HIGH", "WARNING", "More than 2 tablets/capsules in one slot - please confirm.")
        if dose.reason:
            code = "DOSE_LIQUID_SCHEDULE" if dose.unit in ("ml", "tsp") else "DOSE_TWO_SLOT"
            _issue(issues, code, "INFO", dose.reason)

    if med.duration_raw and days is None and not continuous:
        _issue(issues, "DURATION_UNREADABLE", "WARNING", f"Could not interpret duration '{med.duration_raw}'.")
    if days is None and not continuous and not med.duration_raw and dose.status != "prn":
        _issue(issues, "DURATION_MISSING", "WARNING", "Duration not specified.")
    if timing is None and med.timing_raw:
        _issue(issues, "TIMING_UNREADABLE", "INFO", f"Could not interpret timing '{med.timing_raw}'.")
    if timing is None and not med.timing_raw:
        _issue(issues, "TIMING_MISSING", "INFO", "Meal timing (before/after) not specified.")
    if not med.strength and not re.search(r"\d", med.brand_name):
        _issue(issues, "STRENGTH_MISSING", "WARNING", "Strength not written - confirm product strength.")
    if not generic:
        _issue(issues, "GENERIC_UNRESOLVED", "INFO", "Generic name unresolved locally; Layer 2 DB lookup required.")
    elif generic_source == "llm_guess":
        _issue(issues, "LLM_GUESSED_GENERIC", "INFO",
               "Generic name came from Vision LLM guess (not matched in local DGDA catalog); verify via Layer 2 DB.")

    # --- drug-specific safety rules
    for key, rule in match_rule(generic):
        name = key.capitalize()
        if rule.get("max_duration_days") and days and days > rule["max_duration_days"]:
            _issue(issues, "DURATION_EXCEEDS_MAX", "CRITICAL",
                   f"{name} duration {days} days exceeds the {rule['max_duration_days']}-day safety limit. "
                   + rule.get("note", ""))
        cap = rule.get("elderly_max_daily_mg") if (age and age >= 65 and rule.get("elderly_max_daily_mg")) \
            else rule.get("max_daily_mg")
        if cap and mg and not is_combo and is_solid_oral and dose.per_day and dose.unit is None:
            daily = mg * dose.per_day
            if daily > cap:
                _issue(issues, "DAILY_DOSE_EXCEEDS_MAX", "CRITICAL",
                       f"{name}: {daily:g} mg/day exceeds max {cap:g} mg/day"
                       f"{' (age >= 65)' if cap != rule.get('max_daily_mg') else ''}.")
        if age is not None:
            if rule.get("min_age_years") and age < rule["min_age_years"]:
                _issue(issues, "AGE_BELOW_MIN", "CRITICAL",
                       rule.get("min_age_note") or f"{name} not recommended under {rule['min_age_years']} years (age {age:g}).")
            if age >= 65 and rule.get("beers"):
                _issue(issues, "ELDERLY_CAUTION", "WARNING", rule["beers"])
            if gender and gender.lower().startswith("f") and 12 <= age <= 50 and rule.get("pregnancy"):
                _issue(issues, "PREGNANCY_CAUTION", rule["pregnancy"],
                       f"{name}: avoid in pregnancy - pregnancy status not documented.")
    if age is not None and age < 12 and weight is None and mg:
        _issue(issues, "PEDIATRIC_WEIGHT_MISSING", "WARNING", "Child patient: weight needed to verify mg/kg dosing.")

    # --- confidence / review
    needs_review = (med.confidence < 0.8 or med.agreement < 0.67 or
                    any(i.code in ("DOSE_FORMAT_INVALID", "DOSE_SLOT_IMPLAUSIBLE", "DURATION_UNREADABLE") for i in issues))
    crit = [i for i in issues if i.severity == "CRITICAL"]
    syntax_valid = not crit and dose.status in ("slots", "abbr", "prn")
    if crit:
        note = "CRITICAL: " + crit[0].message
    elif dose.status == "missing":
        note = "Dosage missing"
    elif issues and any(i.severity == "WARNING" for i in issues):
        note = "Valid syntax; " + next(i.message for i in issues if i.severity == "WARNING")
    else:
        note = "Valid standard dosing"

    return ValidatedMedicine(
        brand_name=med.brand_name, generic_name=generic, form=med.form, strength=med.strength,
        dosage_syntax=dose.normalized, frequency_per_day=dose.per_day, timing=timing,
        duration_days=days, syntax_valid=syntax_valid, syntax_note=note, issues=issues,
        confidence=round(med.confidence * (0.5 + 0.5 * med.agreement), 3), needs_review=needs_review,
        bbox=med.bbox,
    )

def validate_prescription(raw: RawPrescription, patient_context: Optional[dict] = None) -> dict:
    """Patient context (from DB/form) wins over values read from the paper."""
    ctx = patient_context or {}
    ctx_age = ctx.get("age")
    age = ctx_age if (ctx_age is not None and ctx_age > 0) else raw.patient_age_years
    gender = ctx.get("gender") or raw.patient_gender
    weight = ctx.get("weight_kg") or raw.patient_weight_kg

    # Smart Fallback: If AI placed dosage or timing inside instructions_raw, recover them!
    for m in raw.medicines:
        if not m.dosage_raw and m.instructions_raw:
            if parse_dosage(m.instructions_raw).status not in ("missing", "invalid"):
                m.dosage_raw = m.instructions_raw
        if not m.timing_raw and m.instructions_raw:
            if normalize_timing(m.instructions_raw) is not None:
                m.timing_raw = m.instructions_raw
        if m.duration_raw and m.duration_raw.strip() in ("দিন", "মাস", "সপ্তাহ", "days", "day"):
            m.duration_raw = None

    meds = [validate_medicine(m, age, gender, weight) for m in raw.medicines]

    # prescription-level: therapeutic duplication & cumulative API daily dose (single + combo)
    rx_alerts: List[dict] = []
    groups: Dict[str, List[str]] = defaultdict(list)
    api_daily_mg: Dict[str, float] = defaultdict(float)
    api_brands: Dict[str, List[str]] = defaultdict(list)
    api_has_combo: Dict[str, bool] = defaultdict(bool)

    for v in meds:
        comps = _split_generic_components(v.generic_name)
        for comp in comps:
            groups[comp].append(v.brand_name)

        is_solid_oral = (v.form or "tab").lower().strip(". ") in ("tab", "tablet", "cap", "capsule", "")
        is_liquid_dose = any(i.code == "DOSE_LIQUID_SCHEDULE" for i in v.issues)
        if comps and is_solid_oral and not is_liquid_dose and v.frequency_per_day:
            comp_mgs = _parse_component_strengths_mg(v.strength, len(comps))
            for comp, comp_mg in zip(comps, comp_mgs):
                if comp_mg is not None:
                    api_daily_mg[comp] += comp_mg * v.frequency_per_day
                    api_brands[comp].append(v.brand_name)
                    if len(comps) > 1:
                        api_has_combo[comp] = True

    for g, brands in groups.items():
        if len(brands) > 1:
            rx_alerts.append({"code": "DUPLICATE_GENERIC", "severity": "WARNING",
                              "message": f"{g.title()} prescribed more than once ({', '.join(brands)}): "
                                         "risk of overdose through duplication."})

    for comp, total_daily in api_daily_mg.items():
        # Emit prescription-level cumulative alert for cross-drug or combo-drug overdoses
        if len(api_brands[comp]) <= 1 and not api_has_combo[comp]:
            continue
        for key, rule in match_rule(comp):
            cap = rule.get("elderly_max_daily_mg") if (age and age >= 65 and rule.get("elderly_max_daily_mg")) \
                else rule.get("max_daily_mg")
            if cap and total_daily > cap:
                rx_alerts.append({
                    "code": "CUMULATIVE_DAILY_DOSE_EXCEEDS_MAX",
                    "severity": "CRITICAL",
                    "message": (
                        f"Cumulative {key.capitalize()} dose ({total_daily:g} mg/day across "
                        f"{', '.join(api_brands[comp])}) exceeds max {cap:g} mg/day"
                        f"{' (age >= 65)' if cap != rule.get('max_daily_mg') else ''}."
                    ),
                })

    if raw.legibility < 0.6:
        rx_alerts.append({"code": "LOW_LEGIBILITY", "severity": "WARNING",
                          "message": f"Image legibility low ({raw.legibility:.0%}); manual verification advised."})
    if not raw.is_prescription:
        rx_alerts.append({"code": "NOT_A_PRESCRIPTION", "severity": "CRITICAL",
                          "message": "Image does not appear to be a prescription."})

    raw_name = getattr(raw, "patient_name", None)
    clean_name = (
        str(raw_name).strip()
        if (raw_name and str(raw_name).strip().lower() not in _PLACEHOLDER_NAMES)
        else None
    )

    return {
        "extracted_prescription": [m.model_dump() for m in meds],
        "prescription_level_alerts": rx_alerts,
        "detected_patient": {
            "name": clean_name,
            "age": raw.patient_age_years if (raw.patient_age_years is not None and raw.patient_age_years > 0) else age,
            "gender": raw.patient_gender or gender,
            "weight_kg": raw.patient_weight_kg or weight,
            "systolic_bp": getattr(raw, "systolic_bp", None),
            "diastolic_bp": getattr(raw, "diastolic_bp", None),
            "creatinine": getattr(raw, "creatinine_mg_dl", None),
            "egfr": getattr(raw, "egfr", None),
            "hba1c": getattr(raw, "hba1c", None),
            "allergies": getattr(raw, "allergies", []) or [],
        },
        "summary": {
            "medicine_count": len(meds),
            "syntax_errors_count": sum(not m.syntax_valid for m in meds),
            "critical_issues_count": sum(i.severity == "CRITICAL" for m in meds for i in m.issues)
                                     + sum(a["severity"] == "CRITICAL" for a in rx_alerts),
            "needs_review_count": sum(m.needs_review for m in meds),
            "legibility": raw.legibility,
        },
    }