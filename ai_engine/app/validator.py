"""
Prescription Syntax Validator (deterministic rule engine - NO LLM involved).

Handles BD conventions: 1+0+1, 1-0-1, ১+০+১ (Bangla digits), ½+0+½, 1+1+1+1,
syrup/spoon formats ("২ চামচ x ৩ বার", "2 tsp 3 times"), BD/TDS/OD/HS/SOS abbreviations,
and durations ("14 days" / "২ সপ্তাহ" / "1 month" / "continue").
"""
from __future__ import annotations
import difflib
import importlib.util
import logging
from pathlib import Path
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .drug_rules import BRAND_SEED, match_rule
from .schemas import Issue, RawMedicine, RawPrescription, ValidatedMedicine

logger = logging.getLogger("ai_engine.validator")

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
ABBR = {"od": 1, "qd": 1, "daily": 1, "hs": 1, "on": 1, "stat": 1,
        "bd": 2, "bid": 2, "tds": 3, "tid": 3, "qds": 4, "qid": 4,
        "sos": None, "prn": None}
SLOT_STEP = 0.25
MAX_SLOT = 4.0
MAX_SLOT_TSP = 6.0
MAX_SLOT_ML = 30.0
LIQUID_FORMS = frozenset({
    "syp", "syrup", "susp", "suspension", "drops", "drop", "liq", "liquid", "oral solution", "elixir",
})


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
    unit: Optional[str] = None       # None (solid/unspecified) | "ml" | "tsp"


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
    # e.g., "২ চামচ x ৩ বার", "১ চামচ করে দিনে ৩ বার", "2 tsp x 3 times", "10 ml 3 times", "5 ml x 3"
    spoon_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(চা\s*চামচ|চামচ|tsp|tsf|ml|মি\.?লি\.?)\s*(?:করে)?\s*"
        r"(?:(?:[xX×*]|দিনে|দৈনিক)\s*(\d+)\s*(?:বার|বেলা|times?)?|(\d+)\s*(?:বার|বেলা|times?))",
        s,
        re.IGNORECASE,
    )
    if spoon_match:
        amt = float(spoon_match.group(1))
        raw_unit = spoon_match.group(2).lower()
        times = int(spoon_match.group(3) or spoon_match.group(4))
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

    # Keep '+' and '-' priority so fractions like "1/2+0+1/2" split on '+' first.
    # Only treat '/' as a slot separator when there are 3 or 4 slash-separated slots (e.g. 1/0/1).
    for sep in ("+", "-"):
        if sep in s:
            toks = s.split(sep)
            break
    else:
        if "/" in s:
            slash_toks = s.split("/")
            if len(slash_toks) in (3, 4):
                toks = slash_toks
            elif len(slash_toks) == 2 and all(_to_num(t) is not None for t in slash_toks):
                return ParsedDose(
                    "invalid",
                    reason=f"Standalone fraction '{raw}' lacks a daily dosing schedule (e.g. morning+noon+night).",
                )
            else:
                return ParsedDose("invalid", reason=f"Unrecognised dosage format '{raw}'")
        else:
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
    if re.search(r"before|\bac\b|a\.c|আগে|পূর্বে", s):
        return "Before Meal"
    if re.search(r"after|\bpc\b|p\.c|পরে|পর\b|ভরা\s*পেটে", s):
        return "After Meal"
    return None


# --------------------------------------------------------------- strength
def _unit_to_mg(value: float, unit: str) -> float:
    u = unit.lower()
    if u == "g":
        return value * 1000.0
    if u in ("mcg", "µg"):
        return value / 1000.0
    return value


def strength_mg(strength: Optional[str]) -> Optional[float]:
    if not strength:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(mg|g|mcg|µg)\s*", str(strength).lower().translate(BN_DIGITS))
    if not m:
        return None
    return _unit_to_mg(float(m.group(1)), m.group(2))


def _split_generic_components(generic: Optional[str]) -> List[str]:
    """Split single or combination generic names on '+' into normalized active ingredient (API) tokens."""
    if not generic:
        return []
    components: List[str] = []
    for part in str(generic).split("+"):
        cleaned = re.sub(r"\([^)]*\)", "", part)
        cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
        if cleaned:
            components.append(cleaned)
    return components


def _parse_component_strengths_mg(strength: Optional[str], component_count: int) -> List[Optional[float]]:
    """
    Parse strength(s) in mg matching component_count.
    - component_count == 1: delegates to strength_mg().
    - component_count > 1: parses explicit multi-strength patterns like '500mg+65mg',
      '500/65 mg', '500 + 65 mg'. Returns [None] * component_count if ambiguous or unmatched.
    """
    if component_count <= 0:
        return []
    if component_count == 1:
        return [strength_mg(strength)]
    if not strength:
        return [None] * component_count

    s = str(strength).lower().translate(BN_DIGITS).strip()
    parts = [p.strip() for p in re.split(r"[+/]", s) if p.strip()]
    if len(parts) != component_count:
        return [None] * component_count

    trailing_unit: Optional[str] = None
    last_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mg|g|mcg|µg)", parts[-1])
    if last_match:
        trailing_unit = last_match.group(2)

    parsed: List[Optional[float]] = []
    for part in parts:
        m_with_unit = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mg|g|mcg|µg)", part)
        if m_with_unit:
            parsed.append(_unit_to_mg(float(m_with_unit.group(1)), m_with_unit.group(2)))
            continue
        m_bare = re.fullmatch(r"(\d+(?:\.\d+)?)", part)
        if m_bare and trailing_unit:
            parsed.append(_unit_to_mg(float(m_bare.group(1)), trailing_unit))
            continue
        return [None] * component_count

    return parsed


_DGDA_CATALOG_CACHE: Optional[Dict[str, str]] = None


def _get_dgda_brand_map() -> Dict[str, str]:
    """
    Build a combined brand->generic lookup map from shared_brand_seed.json and,
    when available, the backend's 408+ DGDA master seed files without circular imports.
    """
    global _DGDA_CATALOG_CACHE
    if _DGDA_CATALOG_CACHE is not None:
        return _DGDA_CATALOG_CACHE

    combined: Dict[str, str] = {k.lower(): v for k, v in BRAND_SEED.items()}
    here = Path(__file__).resolve()
    candidate_seed_dirs = [
        here.parents[2] / "backend" / "app" / "db" / "seeds",
        here.parents[2] / "app" / "db" / "seeds",
    ]
    for seed_dir in candidate_seed_dirs:
        if not seed_dir.is_dir():
            continue
        for fname, attr in (
            ("bd_drugs_data.py", "BD_DRUGS_SEED_DATA"),
            ("bd_drugs_data_ext.py", "BD_DRUGS_SEED_EXT_DATA"),
        ):
            fpath = seed_dir / fname
            if not fpath.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location(f"_dgda_seed_{fname[:-3]}", str(fpath))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    rows = getattr(mod, attr, [])
                    for row in rows:
                        brand = str(row.get("brand_name") or "").strip().lower()
                        generic = str(row.get("generic_name") or "").strip().lower()
                        if not brand or not generic:
                            continue
                        combined.setdefault(brand, generic)
                        base = re.sub(r"\s+\d.*$", "", brand).strip()
                        if base:
                            combined.setdefault(base, generic)
            except Exception:
                # Standalone ai_engine fallback: keep shared_brand_seed.json
                continue
        break

    _DGDA_CATALOG_CACHE = combined
    return _DGDA_CATALOG_CACHE


def _normalize_brand_lookup_key(brand_name: str) -> str:
    key = re.sub(r"\s+\d.*$", "", (brand_name or "").lower().strip())     # drop strength suffix
    key = re.sub(r"^(tab|cap|syp|inj|susp|syrup|drop|drops)\.?\s*", "", key).strip()
    return key


def _generics_strongly_conflict(dgda_generic: str, llm_guess: str) -> bool:
    dgda_comps = _split_generic_components(dgda_generic)
    guess_comps = _split_generic_components(llm_guess)
    if not dgda_comps or not guess_comps:
        return False
    for gc in guess_comps:
        for dc in dgda_comps:
            if gc == dc or gc in dc or dc in gc:
                return False
            if difflib.SequenceMatcher(None, gc, dc).ratio() >= 0.72:
                return False
    return True


def resolve_generic_with_source(med: RawMedicine) -> Tuple[Optional[str], str]:
    """
    Deterministic DGDA-first generic resolution.
    Returns (generic_name, source) where source is 'dgda', 'llm_guess', or 'unresolved'.
    """
    brand_map = _get_dgda_brand_map()
    key = _normalize_brand_lookup_key(med.brand_name)
    dgda_generic = brand_map.get(key) or (brand_map.get(key.split()[0]) if key else None)
    if dgda_generic:
        return dgda_generic, "dgda"
    if med.generic_name_guess and med.generic_name_guess.strip():
        return med.generic_name_guess.strip(), "llm_guess"
    return None, "unresolved"


def resolve_generic(med: RawMedicine) -> Optional[str]:
    return resolve_generic_with_source(med)[0]


def get_top_dgda_candidates(brand_name: str, limit: int = 5) -> List[Tuple[str, str, float]]:
    """Return top-N fuzzy-matched DGDA catalog candidates (brand, generic, score) for Stage-2 grounding."""
    cleaned = _normalize_brand_lookup_key(brand_name)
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
    form_norm = (med.form or "").lower().strip(". ")
    is_liquid_form = form_norm in LIQUID_FORMS
    is_solid_oral = (med.form or "tab").lower().strip(". ") in ("tab", "tablet", "cap", "capsule", "") and dose.unit is None

    # --- format checks
    if dose.status == "missing":
        _issue(issues, "DOSE_MISSING", "WARNING", "Dosage pattern missing - cannot verify daily dose.")
    elif dose.status == "invalid":
        _issue(issues, "DOSE_FORMAT_INVALID", "CRITICAL", dose.reason)
    elif dose.status == "slots":
        if all(v == 0 for v in dose.slots):
            _issue(issues, "DOSE_ALL_ZERO", "CRITICAL", "Dosage 0+0+0: no dose is scheduled.")
        if dose.unit == "ml":
            max_slot, slot_step = MAX_SLOT_ML, SLOT_STEP
        elif dose.unit == "tsp":
            max_slot, slot_step = MAX_SLOT_TSP, SLOT_STEP
        else:
            max_slot, slot_step = MAX_SLOT, SLOT_STEP
        for v in dose.slots:
            step_rem = abs((v / slot_step) - round(v / slot_step))
            if v < 0 or v > max_slot or step_rem > 1e-6:
                _issue(issues, "DOSE_SLOT_IMPLAUSIBLE", "CRITICAL",
                       f"Implausible units per dose ({_fmt(v)}). Possible misread.")
                break
        else:
            if any(v > 2 for v in dose.slots) and is_solid_oral and not is_liquid_form:
                _issue(issues, "DOSE_SLOT_HIGH", "WARNING", "More than 2 tablets/capsules in one slot - please confirm.")
        if dose.reason:
            _issue(issues, "DOSE_TWO_SLOT", "INFO", dose.reason)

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
    if generic_source == "llm_guess":
        _issue(
            issues,
            "LLM_GUESSED_GENERIC",
            "INFO",
            f"Generic '{generic}' inferred by Vision LLM (brand not in local DGDA catalog); verify before dispensing.",
        )
    elif generic_source == "dgda" and med.generic_name_guess and _generics_strongly_conflict(generic or "", med.generic_name_guess):
        logger.warning(
            "DGDA catalog generic '%s' overrode conflicting Vision LLM guess '%s' for brand '%s'.",
            generic,
            med.generic_name_guess,
            med.brand_name,
        )
        _issue(
            issues,
            "DGDA_GENERIC_OVERRIDE",
            "INFO",
            f"Deterministic DGDA catalog mapped '{med.brand_name}' to '{generic}' (overriding LLM guess '{med.generic_name_guess.strip()}').",
        )
    elif not generic:
        _issue(issues, "GENERIC_UNRESOLVED", "INFO", "Generic name unresolved locally; Layer 2 DB lookup required.")

    # --- drug-specific safety rules
    for key, rule in match_rule(generic):
        name = key.capitalize()
        if rule.get("max_duration_days") and days and days > rule["max_duration_days"]:
            _issue(issues, "DURATION_EXCEEDS_MAX", "CRITICAL",
                   f"{name} duration {days} days exceeds the {rule['max_duration_days']}-day safety limit. "
                   + rule.get("note", ""))
        cap = rule.get("elderly_max_daily_mg") if (age and age >= 65 and rule.get("elderly_max_daily_mg")) \
            else rule.get("max_daily_mg")
        if cap and mg and not is_combo and is_solid_oral and dose.per_day:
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
        confidence=round(med.confidence * (0.5 + 0.5 * med.agreement), 3), needs_review=needs_review)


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

    # prescription-level: therapeutic duplication & cumulative daily dose across single + combination APIs
    rx_alerts: List[dict] = []
    api_brands: Dict[str, List[str]] = defaultdict(list)
    api_daily_mg: Dict[str, float] = defaultdict(float)
    api_dose_sources: Dict[str, List[Tuple[str, bool]]] = defaultdict(list)

    for raw_med, v in zip(raw.medicines, meds):
        components = _split_generic_components(v.generic_name)
        if not components:
            continue
        seen_in_med = set()
        for comp in components:
            if comp not in seen_in_med:
                seen_in_med.add(comp)
                api_brands[comp].append(v.brand_name)

        dose = parse_dosage(raw_med.dosage_raw)
        is_solid_oral = (v.form or "tab").lower().strip(". ") in ("tab", "tablet", "cap", "capsule", "") and dose.unit is None
        if is_solid_oral and v.frequency_per_day:
            comp_mgs = _parse_component_strengths_mg(v.strength, len(components))
            is_combo = len(components) > 1
            for comp, comp_mg in zip(components, comp_mgs):
                if comp_mg is not None:
                    api_daily_mg[comp] += comp_mg * v.frequency_per_day
                    api_dose_sources[comp].append((v.brand_name, is_combo))

    for g, brands in api_brands.items():
        if len(brands) > 1:
            rx_alerts.append({"code": "DUPLICATE_GENERIC", "severity": "WARNING",
                              "message": f"{g.title()} prescribed more than once ({', '.join(brands)}): "
                                         "risk of overdose through duplication."})

    for api, total_mg in api_daily_mg.items():
        sources = api_dose_sources[api]
        if len(sources) < 2 and not any(is_combo for _, is_combo in sources):
            continue
        for key, rule in match_rule(api):
            cap = rule.get("elderly_max_daily_mg") if (age and age >= 65 and rule.get("elderly_max_daily_mg")) \
                else rule.get("max_daily_mg")
            if cap and total_mg > cap:
                source_brands = ", ".join(b for b, _ in sources)
                rx_alerts.append({
                    "code": "CUMULATIVE_DAILY_DOSE_EXCEEDS_MAX",
                    "severity": "CRITICAL",
                    "message": (
                        f"Cumulative {key.capitalize()} daily dose {total_mg:g} mg/day across ({source_brands}) "
                        f"exceeds max {cap:g} mg/day"
                        f"{' (age >= 65)' if cap != rule.get('max_daily_mg') else ''}."
                    ),
                })
                break
    if raw.legibility < 0.6:
        rx_alerts.append({"code": "LOW_LEGIBILITY", "severity": "WARNING",
                          "message": f"Image legibility low ({raw.legibility:.0%}); manual verification advised."})
    if not raw.is_prescription:
        rx_alerts.append({"code": "NOT_A_PRESCRIPTION", "severity": "CRITICAL",
                          "message": "Image does not appear to be a prescription."})

    raw_name = getattr(raw, "patient_name", None)
    clean_name = raw_name if (raw_name and str(raw_name).strip().lower() not in ("none", "null", "unknown", "unnamed patient", "demo patient", "redacted", "porag")) else None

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
