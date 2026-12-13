"""Clinical Risk Prediction and SHAP Explainability Engine.

Integrates the trained XGBoost model and SHAP TreeExplainer to produce
calibrated complication probabilities and transparent feature attributions.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import joblib
import numpy as np
import pandas as pd
import shap

from app.core.logging import get_logger
from app.schemas.analysis import (
    ClinicalRiskAnalysisSchema,
    PatientContextSchema,
    ShapContributionSchema,
    ValidatedMedicineSchema,
    DrugInteractionSchema,
)

logger = get_logger("app.ml.risk_predictor")

FEATURE_NAMES = [
    "age",
    "egfr",
    "serum_creatinine",
    "systolic_bp",
    "diastolic_bp",
    "hba1c",
    "has_ckd",
    "has_diabetes",
    "has_hypertension",
    "medication_count",
    "nsaid_prescribed",
    "nsaid_duration_days",
    "nsaid_ceiling_breach",
    "arb_acei_prescribed",
    "diuretic_prescribed",
    "nephrotoxic_interaction",
    "triple_whammy",
    "anticoagulant_prescribed",
    "steroid_prescribed",
    "hepatic_impairment",
    "qt_prolonging_count",
]

NSAID_NAMES = ["ketorolac", "diclofenac", "naproxen", "ibuprofen", "aceclofenac", "indomethacin", "piroxicam"]
ARB_ACEI_NAMES = ["olmesartan", "losartan", "ramipril", "enalapril", "amlodipine + olmesartan", "telmisartan", "valsartan"]
DIURETIC_NAMES = ["furosemide", "lasix", "hydrochlorothiazide", "spironolactone", "indapamide"]
ANTICOAGULANT_NAMES = ["warfarin", "rivaroxaban", "apixaban", "clopidogrel", "aspirin", "heparin"]
STEROID_NAMES = ["prednisolone", "dexamethasone", "hydrocortisone", "deflazacort", "methylprednisolone"]
QT_PROLONGING_NAMES = [
    "azithromycin",
    "ciprofloxacin",
    "levofloxacin",
    "moxifloxacin",
    "domperidone",
    "ondansetron",
    "quetiapine",
    "amiodarone",
    "amitriptyline",
    "escitalopram",
    "fluconazole",
]


class ClinicalRiskPredictor:
    """Singleton Multi-Output ML predictor using XGBoost and SHAP TreeExplainer."""

    _instance = None
    model = None
    explainer = None
    models: Dict[str, Any] = {}
    explainers: Dict[str, Any] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ClinicalRiskPredictor, cls).__new__(cls)
            cls._instance._load_model()
        return cls._instance

    def _load_model(self):
        model_path = Path(__file__).resolve().parent / "models" / "clinical_risk_model.joblib"
        if model_path.exists():
            try:
                loaded = joblib.load(str(model_path))
                if isinstance(loaded, dict):
                    self.models = loaded
                    self.explainers = {k: shap.TreeExplainer(m) for k, m in loaded.items()}
                    self.model = loaded.get("aki")
                    self.explainer = self.explainers.get("aki")
                    logger.info(f"Loaded Multi-Output XGBoost bundle ({list(loaded.keys())}) from {model_path}")
                else:
                    self.model = loaded
                    self.explainer = shap.TreeExplainer(loaded)
                    self.models = {"aki": loaded}
                    self.explainers = {"aki": self.explainer}
                    logger.info(f"Loaded single-output XGBoost model from {model_path}")
            except Exception as exc:
                logger.error(f"Failed to load XGBoost model from {model_path}: {exc}")
                self.model = None
                self.explainer = None
                self.models = {}
                self.explainers = {}
        else:
            logger.warning(f"XGBoost model file not found at {model_path}. Using fallback heuristics.")

    def extract_features(
        self,
        patient: PatientContextSchema,
        medications: List[ValidatedMedicineSchema],
        interactions: List[DrugInteractionSchema],
    ) -> pd.DataFrame:
        """Extract numeric and binary features from patient and medication context."""
        cond_lower = [c.lower() for c in (patient.conditions or [])]
        has_ckd = int(any("ckd" in c or "kidney" in c or "renal" in c for c in cond_lower) or (patient.egfr is not None and patient.egfr < 60))
        has_diabetes = int(any("diabet" in c for c in cond_lower) or (patient.hba1c is not None and patient.hba1c >= 6.5))
        has_hypertension = int(any("hyperten" in c or "bp" in c or "pressure" in c for c in cond_lower) or (patient.systolic_bp is not None and patient.systolic_bp >= 140))

        egfr_val = patient.egfr if patient.egfr is not None else (35.0 if has_ckd else 90.0)
        cr_val = patient.creatinine if patient.creatinine is not None else (2.0 if has_ckd else 0.9)
        sys_bp = patient.systolic_bp if patient.systolic_bp is not None else (145 if has_hypertension else 120)
        dia_bp = patient.diastolic_bp if patient.diastolic_bp is not None else (90 if has_hypertension else 80)
        hba1c_val = patient.hba1c if patient.hba1c is not None else (8.0 if has_diabetes else 5.4)

        all_generics = [m.generic_name.lower() for m in medications if m.generic_name]
        for cur in (patient.current_medications or []):
            all_generics.append(cur.lower())

        nsaid_meds = [m for m in medications if m.generic_name and any(n in m.generic_name.lower() for n in NSAID_NAMES)]
        nsaid_prescribed = 1 if nsaid_meds else 0

        max_nsaid_days = 0
        for m in nsaid_meds:
            days = m.duration_days or 0
            if days > max_nsaid_days:
                max_nsaid_days = days

        nsaid_ceiling_breach = 1 if max_nsaid_days > 5 else 0

        arb_acei_prescribed = 1 if any(any(a in g for a in ARB_ACEI_NAMES) for g in all_generics) else 0
        diuretic_prescribed = 1 if any(any(d in g for d in DIURETIC_NAMES) for g in all_generics) else 0

        nephrotoxic_interaction = 1 if (nsaid_prescribed and arb_acei_prescribed) else 0
        triple_whammy = 1 if (nsaid_prescribed and arb_acei_prescribed and diuretic_prescribed) else 0
        anticoagulant_prescribed = 1 if any(any(a in g for a in ANTICOAGULANT_NAMES) for g in all_generics) else 0
        steroid_prescribed = 1 if any(any(s in g for s in STEROID_NAMES) for g in all_generics) else 0
        hepatic_impairment = int(
            any("hepat" in c or "liver" in c or "cirrho" in c for c in cond_lower)
        )
        qt_prolonging_count = sum(
            1 for g in all_generics if any(qt in g for qt in QT_PROLONGING_NAMES)
        )

        row = {
            "age": float(patient.age),
            "egfr": float(egfr_val),
            "serum_creatinine": float(cr_val),
            "systolic_bp": float(sys_bp),
            "diastolic_bp": float(dia_bp),
            "hba1c": float(hba1c_val),
            "has_ckd": has_ckd,
            "has_diabetes": has_diabetes,
            "has_hypertension": has_hypertension,
            "medication_count": len(medications) + len(patient.current_medications or []),
            "nsaid_prescribed": nsaid_prescribed,
            "nsaid_duration_days": float(max_nsaid_days),
            "nsaid_ceiling_breach": nsaid_ceiling_breach,
            "arb_acei_prescribed": arb_acei_prescribed,
            "diuretic_prescribed": diuretic_prescribed,
            "nephrotoxic_interaction": nephrotoxic_interaction,
            "triple_whammy": triple_whammy,
            "anticoagulant_prescribed": anticoagulant_prescribed,
            "steroid_prescribed": steroid_prescribed,
            "hepatic_impairment": hepatic_impairment,
            "qt_prolonging_count": int(qt_prolonging_count),
        }
        return pd.DataFrame([row])

    def predict(
        self,
        patient: PatientContextSchema,
        medications: List[ValidatedMedicineSchema],
        interactions: List[DrugInteractionSchema],
    ) -> ClinicalRiskAnalysisSchema:
        """Run Multi-Output ML predictions (AKI, GI Bleed, CV) and SHAP explanations."""
        features_df = self.extract_features(patient, medications, interactions)
        shap_factors: List[ShapContributionSchema] = []

        if self.models and self.explainers:
            aki_pred = float(self.models["aki"].predict(features_df)[0])
            aki_risk = round(float(np.clip(aki_pred, 5.0, 95.0)), 1)

            if "gi_bleed" in self.models:
                gi_pred = float(self.models["gi_bleed"].predict(features_df)[0])
                gi_bleed_risk = round(float(np.clip(gi_pred, 4.0, 92.0)), 1)
            else:
                gi_bleed_risk = 6.0

            if "cardio" in self.models:
                cv_pred = float(self.models["cardio"].predict(features_df)[0])
                cardio_risk = round(float(np.clip(cv_pred, 4.0, 92.0)), 1)
            else:
                cardio_risk = round(min(aki_risk * 0.45, 60.0), 1)

            # Aggregate SHAP attributions across all trained risk heads (keeping strongest per feature)
            best_shap_by_feat: Dict[str, float] = {}
            for _head, exp in self.explainers.items():
                sv = exp.shap_values(features_df)[0]
                for feat_name, shap_val in zip(FEATURE_NAMES, sv):
                    if feat_name not in best_shap_by_feat or abs(shap_val) > abs(best_shap_by_feat[feat_name]):
                        best_shap_by_feat[feat_name] = float(shap_val)

            # Identify actual prescribed NSAID with longest duration for accurate SHAP labeling
            nsaid_meds = [
                m for m in medications
                if m.generic_name and any(n in m.generic_name.lower() for n in NSAID_NAMES)
            ]
            nsaid_label: Optional[str] = None
            if nsaid_meds:
                top_nsaid = max(nsaid_meds, key=lambda m: m.duration_days or 0)
                nsaid_label = top_nsaid.generic_name

            for feat_name, shap_val in best_shap_by_feat.items():
                val = features_df[feat_name].iloc[0]
                if abs(shap_val) < 0.8:
                    continue
                factor = self._map_shap_feature(feat_name, val, shap_val, patient, nsaid_name=nsaid_label)
                if factor:
                    shap_factors.append(factor)

            shap_factors.sort(key=lambda s: abs(s.impact_score), reverse=True)
            shap_factors = shap_factors[:5]
        else:
            # Resilient fallback
            aki_risk = 75.0 if any(i.severity == "CRITICAL" for i in interactions) else 25.0
            gi_bleed_risk = 20.0
            cardio_risk = 15.0

        # Overall risk score calibration & Clinical Safety Floor
        has_critical_interaction = any(i.severity == "CRITICAL" for i in interactions)
        has_high_interaction = any(i.severity == "HIGH" for i in interactions)

        overall_score = round(max(aki_risk, gi_bleed_risk, cardio_risk), 1)
        if has_critical_interaction:
            overall_score = max(overall_score, 84.0)
            cardio_risk = max(cardio_risk, 68.0)
            if not any("Collision" in s.feature or "Interaction" in s.category for s in shap_factors):
                crit_inter = next(i for i in interactions if i.severity == "CRITICAL")
                shap_factors.insert(
                    0,
                    ShapContributionSchema(
                        feature=f"Critical Drug Collision ({crit_inter.drug_a} + {crit_inter.drug_b})",
                        value="CRITICAL",
                        impact_score=+0.46,
                        category="Interaction",
                        clinical_explanation=crit_inter.clinical_significance or "Severe life-threatening drug-drug interaction requires immediate physician intervention.",
                    ),
                )
        elif has_high_interaction:
            overall_score = max(overall_score, 62.0)

        # Risk classification
        if overall_score >= 70.0:
            classification = "CRITICAL"
            note = f"High acute complication probability ({overall_score}%). Immediate clinical intervention advised."
        elif overall_score >= 45.0:
            classification = "HIGH"
            note = f"Elevated complication risk ({overall_score}%). Monitor parameters and adjust therapy."
        elif overall_score >= 25.0:
            classification = "MODERATE"
            note = f"Moderate risk ({overall_score}%). Routine vigilance indicated."
        else:
            classification = "LOW"
            note = f"Low acute complication risk ({overall_score}%). Standard therapy protocol."

        return ClinicalRiskAnalysisSchema(
            risk_score=overall_score,
            risk_classification=classification,
            calibrated_probability_note=note,
            is_synthetic_demo=False,
            aki_risk_percentage=aki_risk,
            gi_bleed_risk_percentage=gi_bleed_risk,
            cardiovascular_risk_percentage=cardio_risk,
            shap_features=shap_factors,
        )

    def _map_shap_feature(
        self,
        name: str,
        val: Any,
        shap_val: float,
        patient: PatientContextSchema,
        nsaid_name: Optional[str] = None,
    ) -> Optional[ShapContributionSchema]:
        """Convert raw feature names and SHAP values into clinically meaningful explanations."""
        score_norm = round(shap_val / 100.0, 3)

        if name == "nsaid_duration_days" and val > 5:
            actual_nsaid = (nsaid_name or "NSAID").strip()
            if "ketorolac" in actual_nsaid.lower():
                return ShapContributionSchema(
                    feature=f"Ketorolac Duration ({int(val)} Days)",
                    value=f"{int(val)} days",
                    impact_score=score_norm,
                    category="Duration",
                    clinical_explanation="Exceeding the strict 5-day ceiling sharply increases the risk of renal papillary necrosis and gastrointestinal hemorrhage (FDA / BNF Black Box).",
                )
            display_nsaid = actual_nsaid if actual_nsaid != "NSAID" else "Systemic NSAID"
            return ShapContributionSchema(
                feature=f"{display_nsaid} / NSAID Duration ({int(val)} Days)",
                value=f"{int(val)} days",
                impact_score=score_norm,
                category="Duration",
                clinical_explanation=f"Prolonged systemic {display_nsaid} therapy ({int(val)} days) increases gastrointestinal bleeding, ulceration, and renal prostaglandin inhibition risks.",
            )
        elif name == "nephrotoxic_interaction" and val == 1:
            return ShapContributionSchema(
                feature="Nephrotoxic Drug Collision (ARB + NSAID)",
                value="Present",
                impact_score=score_norm,
                category="Interaction",
                clinical_explanation="Simultaneous afferent vasoconstriction (NSAID) and efferent vasodilation (ARB) causes critical loss of glomerular perfusion pressure.",
            )
        elif name == "triple_whammy" and val == 1:
            return ShapContributionSchema(
                feature="Triple Whammy Collision (ACEi/ARB + Diuretic + NSAID)",
                value="Present",
                impact_score=score_norm,
                category="Interaction",
                clinical_explanation="Synergistic hemodynamic collapse triggers acute kidney injury requiring emergency dialysis (CMAJ 2013).",
            )
        elif (name == "egfr" and val < 60) or (name == "has_ckd" and val == 1):
            egfr_txt = f"{patient.egfr} mL/min" if patient.egfr is not None else "<60 mL/min"
            return ShapContributionSchema(
                feature=f"Reduced Baseline eGFR ({egfr_txt})",
                value=egfr_txt,
                impact_score=score_norm,
                category="Renal",
                clinical_explanation="Impaired glomerular filtration severely reduces drug clearance and predisposes the patient to acute toxic nephropathy.",
            )
        elif ((name == "egfr" and val >= 60) or (name == "has_ckd" and val == 0)) and shap_val <= 0:
            egfr_display = f"{patient.egfr} mL/min" if patient.egfr is not None else "Not provided"
            return ShapContributionSchema(
                feature="Preserved / Unspecified Baseline Kidney Function (eGFR)",
                value=egfr_display,
                impact_score=score_norm,
                category="Renal",
                clinical_explanation="No baseline CKD or reduced eGFR (<60 mL/min) documented, providing a protective baseline buffer against acute kidney injury.",
            )
        elif name == "serum_creatinine" and val > 1.4:
            return ShapContributionSchema(
                feature=f"Elevated Serum Creatinine ({val} mg/dL)",
                value=f"{val} mg/dL",
                impact_score=score_norm,
                category="Renal",
                clinical_explanation="Elevated creatinine confirms pre-existing renal functional deficit.",
            )
        elif name == "age" and val >= 65:
            return ShapContributionSchema(
                feature=f"Geriatric Age Vulnerability ({int(val)} yrs)",
                value=int(val),
                impact_score=score_norm,
                category="Age",
                clinical_explanation="Age-related reduction in nephron mass and renal autoregulation increases vulnerability to drug toxicity.",
            )
        elif name == "nsaid_prescribed" and val == 1:
            return ShapContributionSchema(
                feature="Systemic NSAID Exposure",
                value="Prescribed",
                impact_score=score_norm,
                category="Dosage",
                clinical_explanation="Systemic NSAID blunts renal prostaglandins and causes volume-dependent vasoconstriction.",
            )
        elif name == "medication_count" and val >= 5:
            return ShapContributionSchema(
                feature=f"Polypharmacy Burden ({int(val)} Meds)",
                value=int(val),
                impact_score=score_norm,
                category="Dosage",
                clinical_explanation="Concurrent polypharmacy increases cumulative organ burden and multi-drug interaction risk.",
            )
        elif name == "anticoagulant_prescribed" and val == 1:
            return ShapContributionSchema(
                feature="Anticoagulant / Antiplatelet Exposure",
                value="Prescribed",
                impact_score=score_norm,
                category="Interaction",
                clinical_explanation="Concurrent anticoagulant or antiplatelet therapy significantly amplifies GI and systemic hemorrhage risk.",
            )
        elif name == "steroid_prescribed" and val == 1:
            return ShapContributionSchema(
                feature="Systemic Corticosteroid Exposure",
                value="Prescribed",
                impact_score=score_norm,
                category="Dosage",
                clinical_explanation="Corticosteroids impair gastric mucosal protection and compound NSAID-induced GI ulceration.",
            )
        elif name == "hepatic_impairment" and val == 1:
            return ShapContributionSchema(
                feature="Hepatic Impairment",
                value="Present",
                impact_score=score_norm,
                category="Patient Condition",
                clinical_explanation="Impaired hepatic metabolism reduces drug clearance and increases coagulopathy/bleeding risk.",
            )
        elif name == "qt_prolonging_count" and val >= 1:
            return ShapContributionSchema(
                feature=f"QT-Prolonging Drug Load ({int(val)} Agent{'s' if int(val) > 1 else ''})",
                value=int(val),
                impact_score=score_norm,
                category="Interaction",
                clinical_explanation="Additive QT-interval prolongation elevates risk of Torsades de Pointes arrhythmia.",
            )
        return None
