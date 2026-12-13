"""Deterministic Pharmacological Class Registry, Class-to-Class Interaction Rules, and Duplication Detector."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Set, Tuple

from app.schemas.analysis import DrugInteractionSchema


@dataclass(frozen=True)
class ClassInteractionRule:
    """Evidence-backed deterministic class-to-class interaction rule."""

    class_a: str
    class_b: str
    severity: str  # CRITICAL | HIGH | MODERATE | LOW
    mechanism: str
    clinical_significance: str
    recommended_action: str
    evidence_source: str
    management_protocol: str = "Clinical Review Required"


# ---------------------------------------------------------------------------
# 1. Pharmacological Class Registry (canonical lowercase generic -> classes)
# ---------------------------------------------------------------------------
_CLASS_MEMBERS: Dict[str, Set[str]] = {
    "NSAID": {
        "ketorolac",
        "ketorolac tromethamine",
        "diclofenac",
        "diclofenac sodium",
        "diclofenac potassium",
        "naproxen",
        "ibuprofen",
        "aceclofenac",
        "indomethacin",
        "meloxicam",
        "piroxicam",
        "etoricoxib",
        "celecoxib",
        "mefenamic acid",
        "flurbiprofen",
    },
    "ACEI": {
        "ramipril",
        "enalapril",
        "lisinopril",
        "captopril",
        "perindopril",
    },
    "ARB": {
        "losartan",
        "losartan potassium",
        "olmesartan",
        "valsartan",
        "telmisartan",
        "candesartan",
        "irbesartan",
    },
    "LOOP_DIURETIC": {
        "furosemide",
        "torsemide",
        "bumetanide",
    },
    "THIAZIDE_DIURETIC": {
        "hydrochlorothiazide",
        "indapamide",
        "chlorthalidone",
    },
    "POTASSIUM_SPARING": {
        "spironolactone",
        "eplerenone",
        "amiloride",
        "triamterene",
    },
    "POTASSIUM_SUPPLEMENT": {
        "potassium",
        "potassium chloride",
        "potassium citrate",
        "potassium supplement",
        "potassium supplements",
    },
    "ANTICOAGULANT": {
        "warfarin",
        "rivaroxaban",
        "apixaban",
        "dabigatran",
        "edoxaban",
        "heparin",
        "enoxaparin",
    },
    "ANTIPLATELET": {
        "aspirin",
        "clopidogrel",
        "prasugrel",
        "ticagrelor",
    },
    "CORTICOSTEROID": {
        "prednisolone",
        "prednisone",
        "dexamethasone",
        "methylprednisolone",
        "hydrocortisone",
        "deflazacort",
    },
    "SSRI_SNRI": {
        "escitalopram",
        "sertraline",
        "fluoxetine",
        "paroxetine",
        "citalopram",
        "venlafaxine",
        "duloxetine",
    },
    "SEROTONERGIC_RISK": {
        "tramadol",
        "linezolid",
        "amitriptyline",
        "sumatriptan",
    },
    "MACROLIDE": {
        "azithromycin",
        "clarithromycin",
        "erythromycin",
    },
    "CYP3A4_MACROLIDE": {
        "clarithromycin",
        "erythromycin",
    },
    "FLUOROQUINOLONE": {
        "ciprofloxacin",
        "levofloxacin",
        "moxifloxacin",
        "ofloxacin",
    },
    "CYP3A4_STATIN": {
        "simvastatin",
        "atorvastatin",
        "lovastatin",
    },
    "STATIN": {
        "simvastatin",
        "atorvastatin",
        "rosuvastatin",
        "lovastatin",
        "pravastatin",
        "pitavastatin",
    },
    "PPI": {
        "omeprazole",
        "esomeprazole",
        "pantoprazole",
        "pantoprazole sodium",
        "rabeprazole",
        "rabeprazole sodium",
        "lansoprazole",
        "dexlansoprazole",
    },
    "BENZODIAZEPINE": {
        "clonazepam",
        "alprazolam",
        "diazepam",
        "lorazepam",
        "bromazepam",
        "midazolam",
    },
    "OPIOID": {
        "tramadol",
        "morphine",
        "codeine",
        "oxycodone",
        "fentanyl",
        "pethidine",
        "tapentadol",
    },
    "NITRATE": {
        "nitroglycerin",
        "isosorbide mononitrate",
        "isosorbide dinitrate",
    },
    "PDE5_INHIBITOR": {
        "sildenafil",
        "tadalafil",
        "vardenafil",
    },
    "BETA_BLOCKER": {
        "atenolol",
        "bisoprolol",
        "bisoprolol fumarate",
        "metoprolol",
        "carvedilol",
        "nebivolol",
        "propranolol",
    },
    "NON_DHP_CCB": {
        "verapamil",
        "diltiazem",
    },
    "SULFONYLUREA": {
        "glimepiride",
        "gliclazide",
        "glibenclamide",
        "glipizide",
    },
    "QT_PROLONGING": {
        "azithromycin",
        "clarithromycin",
        "erythromycin",
        "ciprofloxacin",
        "levofloxacin",
        "moxifloxacin",
        "domperidone",
        "ondansetron",
        "amiodarone",
        "quetiapine",
        "quetiapine fumarate",
        "escitalopram",
        "fluconazole",
    },
}

GENERIC_TO_CLASSES: Dict[str, Set[str]] = {}
for _cls_name, _members in _CLASS_MEMBERS.items():
    for _gen in _members:
        GENERIC_TO_CLASSES.setdefault(_gen, set()).add(_cls_name)


# ---------------------------------------------------------------------------
# 2. Evidence-Backed Class-to-Class Interaction Rules
# ---------------------------------------------------------------------------
CLASS_INTERACTION_RULES: List[ClassInteractionRule] = [
    ClassInteractionRule(
        class_a="ANTICOAGULANT",
        class_b="NSAID",
        severity="CRITICAL",
        mechanism="Synergistic inhibition of coagulation pathways and platelet function combined with direct NSAID-induced gastric mucosal injury.",
        clinical_significance="Severe gastrointestinal and systemic hemorrhage risk.",
        recommended_action="Strictly avoid systemic NSAIDs with anticoagulants. Substitute with Paracetamol or topical therapy.",
        evidence_source="CHEST Antithrombotic Guidelines / BNF 86",
        management_protocol="Urgent Hemostatic Review Required",
    ),
    ClassInteractionRule(
        class_a="ANTICOAGULANT",
        class_b="ANTIPLATELET",
        severity="HIGH",
        mechanism="Additive impairment of both coagulation cascade and platelet aggregation.",
        clinical_significance="Significantly elevated risk of major GI and intracranial bleeding.",
        recommended_action="Verify dual antithrombotic indication and add PPI gastroprotection (e.g., Pantoprazole).",
        evidence_source="ACC/AHA Antithrombotic Guidelines / BNF 86",
        management_protocol="Gastroprotection & Bleeding Monitoring",
    ),
    ClassInteractionRule(
        class_a="NSAID",
        class_b="ANTIPLATELET",
        severity="HIGH",
        mechanism="Additive COX-1 gastric mucosal injury and impaired platelet aggregation (and competitive COX-1 antagonism reducing Aspirin cardioprotection).",
        clinical_significance="Markedly elevated upper gastrointestinal hemorrhage risk, especially with dual antiplatelet therapy.",
        recommended_action="Avoid systemic NSAIDs alongside antiplatelet therapy; use Paracetamol or topical analgesia, and ensure PPI gastroprotection.",
        evidence_source="FDA Advisory / ACC/AHA Guidelines / BNF 86",
        management_protocol="GI Hemorrhage Precaution & Substitution",
    ),
    ClassInteractionRule(
        class_a="ACEI",
        class_b="ARB",
        severity="CRITICAL",
        mechanism="Dual renin-angiotensin-aldosterone system (RAAS) blockade causes excessive efferent arteriolar dilation and aldosterone suppression.",
        clinical_significance="High risk of hyperkalemia, symptomatic hypotension, and Acute Kidney Injury (AKI).",
        recommended_action="Contraindicated per KDIGO/ACC. Discontinue one RAAS agent.",
        evidence_source="KDIGO 2024 / ACC/AHA Hypertension Guidelines",
        management_protocol="Discontinue Dual RAAS Blockade",
    ),
    ClassInteractionRule(
        class_a="ACEI",
        class_b="POTASSIUM_SPARING",
        severity="HIGH",
        mechanism="Combined aldosterone inhibition impairs distal renal potassium excretion.",
        clinical_significance="Additive hyperkalemia risk (serum K+ > 5.5 mmol/L) and arrhythmia potential.",
        recommended_action="Monitor serum potassium and creatinine closely; avoid unless closely supervised for HFrEF.",
        evidence_source="AHA/ACC Heart Failure Guidelines / BNF 86",
        management_protocol="Electrolyte & Renal Monitoring",
    ),
    ClassInteractionRule(
        class_a="ARB",
        class_b="POTASSIUM_SPARING",
        severity="HIGH",
        mechanism="Combined angiotensin receptor blockade and aldosterone antagonism impairs renal potassium excretion.",
        clinical_significance="Additive hyperkalemia risk (serum K+ > 5.5 mmol/L) and cardiac conduction disturbance.",
        recommended_action="Monitor serum potassium and creatinine closely; adjust dose if hyperkalemia occurs.",
        evidence_source="AHA/ACC Heart Failure Guidelines / BNF 86",
        management_protocol="Electrolyte & Renal Monitoring",
    ),
    ClassInteractionRule(
        class_a="ACEI",
        class_b="POTASSIUM_SUPPLEMENT",
        severity="HIGH",
        mechanism="ACE inhibition reduces aldosterone-mediated potassium excretion while exogenous potassium load increases.",
        clinical_significance="Hyperkalemia risk; avoid routine potassium supplementation.",
        recommended_action="Discontinue routine potassium supplements unless documented hypokalemia; monitor serum K+.",
        evidence_source="AHA/ACC Guidelines / BNF 86",
        management_protocol="Serum Potassium Monitoring",
    ),
    ClassInteractionRule(
        class_a="ARB",
        class_b="POTASSIUM_SUPPLEMENT",
        severity="HIGH",
        mechanism="ARB therapy reduces aldosterone-mediated potassium excretion while exogenous potassium load increases.",
        clinical_significance="Hyperkalemia risk; avoid routine potassium supplementation.",
        recommended_action="Discontinue routine potassium supplements unless documented hypokalemia; monitor serum K+.",
        evidence_source="AHA/ACC Guidelines / BNF 86",
        management_protocol="Serum Potassium Monitoring",
    ),
    ClassInteractionRule(
        class_a="NITRATE",
        class_b="PDE5_INHIBITOR",
        severity="CRITICAL",
        mechanism="Synergistic nitric oxide/cGMP-mediated systemic vasodilation.",
        clinical_significance="Life-threatening refractory hypotension, myocardial ischemia, and cardiovascular collapse.",
        recommended_action="Strictly contraindicated. Do not co-administer nitrates with PDE5 inhibitors.",
        evidence_source="FDA Contraindication / ACC/AHA Guidelines",
        management_protocol="Contraindicated Combination",
    ),
    ClassInteractionRule(
        class_a="OPIOID",
        class_b="BENZODIAZEPINE",
        severity="CRITICAL",
        mechanism="Synergistic central nervous system and medullary respiratory center depression.",
        clinical_significance="Profound sedation, respiratory depression, coma, and death.",
        recommended_action="Avoid concurrent prescribing whenever possible; if essential, use lowest effective doses and monitor closely.",
        evidence_source="FDA Boxed Warning / CDC Opioid Guidelines",
        management_protocol="Avoid Concurrent CNS Depressants",
    ),
    ClassInteractionRule(
        class_a="CORTICOSTEROID",
        class_b="NSAID",
        severity="HIGH",
        mechanism="Synergistic inhibition of gastric mucosal prostaglandin synthesis and impaired mucosal repair.",
        clinical_significance="Markedly increased risk of peptic ulceration and upper GI bleeding.",
        recommended_action="Add PPI gastroprotection (e.g., Pantoprazole) or substitute NSAID with Paracetamol.",
        evidence_source="BNF 86 / ACG Peptic Ulcer Guidelines",
        management_protocol="PPI Gastroprotection Required",
    ),
    ClassInteractionRule(
        class_a="SSRI_SNRI",
        class_b="NSAID",
        severity="MODERATE",
        mechanism="Depletion of platelet serotonin impairs hemostasis while NSAIDs injure gastric mucosa.",
        clinical_significance="Increased risk of upper gastrointestinal bleeding.",
        recommended_action="Consider PPI gastroprotection or non-NSAID analgesic (Paracetamol).",
        evidence_source="BNF 86 / NICE Clinical Guidelines",
        management_protocol="GI Bleeding Precaution",
    ),
    ClassInteractionRule(
        class_a="SSRI_SNRI",
        class_b="SEROTONERGIC_RISK",
        severity="CRITICAL",
        mechanism="Excessive synaptic serotonin accumulation via concurrent reuptake blockade and serotonergic agonism/release.",
        clinical_significance="Serotonin syndrome risk: agitation, hyperreflexia, hyperthermia, and autonomic instability.",
        recommended_action="Avoid concomitant use; substitute serotonergic analgesic/agent with non-serotonergic alternative.",
        evidence_source="Hunter Serotonin Toxicity Criteria / FDA Advisory",
        management_protocol="Neurological & Autonomic Assessment",
    ),
    ClassInteractionRule(
        class_a="CYP3A4_MACROLIDE",
        class_b="CYP3A4_STATIN",
        severity="HIGH",
        mechanism="Strong CYP3A4 inhibition markedly elevates systemic exposure of CYP3A4-metabolized statins.",
        clinical_significance="Elevated risk of severe myopathy, rhabdomyolysis, and secondary acute kidney injury.",
        recommended_action="Temporarily hold statin during macrolide course or switch to Azithromycin / Rosuvastatin.",
        evidence_source="FDA Drug Safety Communication / BNF 86",
        management_protocol="Hold Statin or Switch to Azithromycin",
    ),
    ClassInteractionRule(
        class_a="BETA_BLOCKER",
        class_b="NON_DHP_CCB",
        severity="CRITICAL",
        mechanism="Additive negative chronotropic, dromotropic, and inotropic suppression at SA/AV nodes.",
        clinical_significance="Severe bradycardia, high-grade AV block, and cardiogenic shock.",
        recommended_action="Avoid concurrent oral therapy; discontinue one agent and monitor ECG.",
        evidence_source="ACC/AHA Guidelines / BNF 86",
        management_protocol="Cardiac Rhythm Monitoring Required",
    ),
    ClassInteractionRule(
        class_a="QT_PROLONGING",
        class_b="QT_PROLONGING",
        severity="HIGH",
        mechanism="Additive inhibition of cardiac hERG delayed-rectifier potassium channels (IKr).",
        clinical_significance="Additive QTc prolongation and Torsades de Pointes arrhythmia risk.",
        recommended_action="Avoid combination when possible; monitor baseline/follow-up ECG QTc and serum K+/Mg2+.",
        evidence_source="CredibleMeds QT Drug List / BNF 86",
        management_protocol="ECG QTc & Electrolyte Monitoring",
    ),
]


# Single-agent classes where two distinct drugs in the same class represent therapeutic duplication.
# Note: ANTIPLATELET is intentionally excluded so DAPT (Aspirin + Clopidogrel) is never flagged as duplication.
SINGLE_AGENT_DUPLICATION_CLASSES: Dict[str, str] = {
    "NSAID": "HIGH",
    "ACEI": "HIGH",
    "ARB": "HIGH",
    "STATIN": "HIGH",
    "BENZODIAZEPINE": "HIGH",
    "SULFONYLUREA": "HIGH",
    "BETA_BLOCKER": "HIGH",
    "SSRI_SNRI": "HIGH",
    "PPI": "MODERATE",
}


def split_ingredients(generic: str) -> List[str]:
    """Split combination generics like 'Amlodipine + Olmesartan' into normalized active ingredients."""
    parts = re.split(r"\s*(?:\+|/|&|,|\band\b)\s*", (generic or "").strip().lower())
    return [p.strip() for p in parts if p.strip()]


def get_classes_for_ingredient(ingredient: str) -> Set[str]:
    """Return pharmacological classes for a single normalized ingredient."""
    ing = (ingredient or "").strip().lower()
    if not ing:
        return set()
    if ing in GENERIC_TO_CLASSES:
        return set(GENERIC_TO_CLASSES[ing])
    # Fallback token match for salt variants (e.g., "ketorolac tromethamine" or "metoprolol succinate")
    first_token = ing.split()[0]
    if first_token in GENERIC_TO_CLASSES:
        return set(GENERIC_TO_CLASSES[first_token])
    return set()


def _slug(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", value.upper()).strip("-")


def evaluate_class_interactions(drug_a: str, drug_b: str) -> Optional[DrugInteractionSchema]:
    """Evaluate deterministic class-to-class rules between two distinct medications."""
    ings_a = split_ingredients(drug_a)
    ings_b = split_ingredients(drug_b)
    if not ings_a or not ings_b:
        return None

    classes_a: Set[str] = set()
    for ing in ings_a:
        classes_a.update(get_classes_for_ingredient(ing))

    classes_b: Set[str] = set()
    for ing in ings_b:
        classes_b.update(get_classes_for_ingredient(ing))

    if not classes_a or not classes_b:
        return None

    severity_rank = {"CRITICAL": 4, "HIGH": 3, "MODERATE": 2, "LOW": 1}
    matched_rule: Optional[ClassInteractionRule] = None

    for rule in CLASS_INTERACTION_RULES:
        forward = (rule.class_a in classes_a and rule.class_b in classes_b)
        reverse = (rule.class_b in classes_a and rule.class_a in classes_b)
        if forward or reverse:
            if matched_rule is None or severity_rank.get(rule.severity, 0) > severity_rank.get(matched_rule.severity, 0):
                matched_rule = rule

    if matched_rule is None:
        return None

    return DrugInteractionSchema(
        id=f"CLASS-{matched_rule.class_a}-{matched_rule.class_b}",
        drug_a=drug_a.title(),
        drug_b=drug_b.title(),
        severity=matched_rule.severity,
        mechanism=matched_rule.mechanism,
        clinical_significance=matched_rule.clinical_significance,
        evidence_source=matched_rule.evidence_source,
        recommended_action=matched_rule.recommended_action,
        management_protocol=matched_rule.management_protocol,
    )


def detect_therapeutic_duplications(normalized_generics: List[str]) -> List[DrugInteractionSchema]:
    """
    Detect exact generic duplications (CRITICAL) and same-class therapeutic duplications (HIGH/MODERATE)
    across separate medication entries while handling combination pills safely.
    """
    alerts: List[DrugInteractionSchema] = []
    seen_ids: Set[str] = set()

    # Map canonical ingredient -> list of medication indices where it appears
    ingredient_occurrences: Dict[str, List[int]] = {}
    # Map class_name -> list of (ingredient, med_index)
    class_occurrences: Dict[str, List[Tuple[str, int]]] = {}

    for idx, med in enumerate(normalized_generics):
        ings = split_ingredients(med)
        for ing in dict.fromkeys(ings):
            ingredient_occurrences.setdefault(ing, []).append(idx)
            for cls_name in get_classes_for_ingredient(ing):
                if cls_name in SINGLE_AGENT_DUPLICATION_CLASSES:
                    class_occurrences.setdefault(cls_name, []).append((ing, idx))

    # 1. Exact generic duplication across >= 2 separate medication entries
    for ing, indices in ingredient_occurrences.items():
        if len(indices) >= 2:
            rule_id = f"DUP-GENERIC-{_slug(ing)}"
            if rule_id in seen_ids:
                continue
            seen_ids.add(rule_id)
            alerts.append(
                DrugInteractionSchema(
                    id=rule_id,
                    drug_a=ing.title(),
                    drug_b=f"{ing.title()} (Duplicate)",
                    severity="CRITICAL",
                    mechanism=f"Exact active ingredient '{ing.title()}' appears in {len(indices)} separate prescribed items.",
                    clinical_significance="Therapeutic duplication causing cumulative overdose and organ toxicity risk.",
                    evidence_source="ISMP Medication Safety / DGDA Prescribing Standards",
                    recommended_action=f"Consolidate or discontinue duplicate {ing.title()} therapy and verify total daily dose.",
                    management_protocol="Discontinue Duplicate Therapy",
                )
            )

    # 2. Same-class duplication across >= 2 distinct ingredients in separate medication entries
    for cls_name, entries in class_occurrences.items():
        distinct_ings = list(dict.fromkeys(ing for ing, _ in entries))
        distinct_meds = {idx for _, idx in entries}
        if len(distinct_ings) >= 2 and len(distinct_meds) >= 2:
            rule_id = f"DUP-CLASS-{_slug(cls_name)}"
            if rule_id in seen_ids:
                continue
            seen_ids.add(rule_id)
            severity = SINGLE_AGENT_DUPLICATION_CLASSES[cls_name]
            drug_a = distinct_ings[0].title()
            drug_b = distinct_ings[1].title()
            alerts.append(
                DrugInteractionSchema(
                    id=rule_id,
                    drug_a=drug_a,
                    drug_b=drug_b,
                    severity=severity,
                    mechanism=f"Concurrent prescribing of two distinct {cls_name} agents ({drug_a} and {drug_b}) without additive clinical benefit.",
                    clinical_significance=f"Same-class therapeutic duplication ({cls_name}) increasing additive adverse drug event risk.",
                    evidence_source="BNF 86 / AGS Beers & STOPP Criteria",
                    recommended_action=f"Retain a single {cls_name} agent and discontinue the redundant duplicate.",
                    management_protocol="De-duplicate Same-Class Therapy",
                )
            )

    return alerts
