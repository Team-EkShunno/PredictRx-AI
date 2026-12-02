"""Training script for PredictRx Clinical Risk Predictive Model (XGBoost + SHAP).

Trains a clinical risk regression model predicting Acute Kidney Injury (AKI)
and Adverse Drug Event (ADE) complication risks based on clinical biomarkers,
comorbidities, and pharmacotherapy drug collisions.
"""

import json
import os
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score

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


def generate_synthetic_clinical_cohort(n_samples: int = 5000, random_seed: int = 42) -> pd.DataFrame:
    """Generate clinically representative patient cohort reflecting Bangladesh demographics and clinical guidelines."""
    rng = np.random.default_rng(random_seed)

    age = rng.integers(18, 88, size=n_samples)
    has_diabetes = (rng.random(n_samples) < (0.20 + 0.003 * (age - 18))).astype(int)
    has_hypertension = (rng.random(n_samples) < (0.25 + 0.005 * (age - 18))).astype(int)
    has_ckd = (rng.random(n_samples) < (0.05 + 0.004 * (age - 18) + 0.15 * has_diabetes + 0.10 * has_hypertension)).astype(int)

    # eGFR distribution
    egfr = np.where(
        has_ckd == 1,
        rng.uniform(15.0, 48.0, size=n_samples),
        rng.uniform(60.0, 115.0, size=n_samples),
    )
    # Serum creatinine inversely correlated with eGFR
    serum_creatinine = np.clip(140.0 / (egfr + 5.0) + rng.normal(0, 0.15, size=n_samples), 0.6, 5.5)

    systolic_bp = np.where(has_hypertension == 1, rng.integers(135, 185, size=n_samples), rng.integers(105, 130, size=n_samples))
    diastolic_bp = np.where(has_hypertension == 1, rng.integers(85, 105, size=n_samples), rng.integers(68, 82, size=n_samples))
    hba1c = np.where(has_diabetes == 1, rng.uniform(7.2, 11.5, size=n_samples), rng.uniform(4.8, 5.8, size=n_samples))

    medication_count = rng.integers(1, 8, size=n_samples) + has_diabetes * 2 + has_hypertension * 2

    # Medication exposure
    arb_acei_prescribed = np.where(has_hypertension == 1, (rng.random(n_samples) < 0.70).astype(int), 0)
    diuretic_prescribed = np.where(has_hypertension == 1, (rng.random(n_samples) < 0.35).astype(int), 0)
    nsaid_prescribed = (rng.random(n_samples) < 0.40).astype(int)
    nsaid_duration_days = np.where(nsaid_prescribed == 1, rng.choice([3, 5, 7, 10, 14, 21, 30], size=n_samples, p=[0.25, 0.30, 0.15, 0.10, 0.12, 0.05, 0.03]), 0)
    nsaid_ceiling_breach = (nsaid_duration_days > 5).astype(int)

    nephrotoxic_interaction = ((nsaid_prescribed == 1) & (arb_acei_prescribed == 1)).astype(int)
    triple_whammy = ((nsaid_prescribed == 1) & (arb_acei_prescribed == 1) & (diuretic_prescribed == 1)).astype(int)
    anticoagulant_prescribed = (rng.random(n_samples) < (0.08 + 0.002 * (age - 18))).astype(int)
    steroid_prescribed = (rng.random(n_samples) < 0.14).astype(int)
    hepatic_impairment = (rng.random(n_samples) < 0.09).astype(int)
    qt_prolonging_count = rng.choice([0, 1, 2, 3], size=n_samples, p=[0.62, 0.25, 0.10, 0.03])

    # -------------------------------------------------------------
    # Clinical Risk Formulas (KDIGO 2024, CMAJ Triple Whammy, BNF GI/CV)
    # -------------------------------------------------------------
    aki_raw = (
        12.0
        + (age >= 65) * 12.0
        + (egfr < 30) * 32.0
        + ((egfr >= 30) & (egfr < 60)) * 20.0
        + (serum_creatinine > 1.8) * 15.0
        + (systolic_bp >= 160) * 8.0
        + (hba1c > 8.5) * 6.0
        + (medication_count >= 5) * 8.0
        + (nsaid_prescribed == 1) * 8.0
        + (nsaid_ceiling_breach == 1) * 22.0
        + (nephrotoxic_interaction == 1) * 18.0
        + (triple_whammy == 1) * 25.0
        + ((egfr < 45) & (nephrotoxic_interaction == 1) & (nsaid_ceiling_breach == 1)) * 14.0
        + rng.normal(0, 2.5, size=n_samples)
    )
    aki_risk = np.clip(aki_raw, 5.0, 95.0)

    gi_raw = (
        6.0
        + (age >= 65) * 15.0
        + (nsaid_prescribed == 1) * 24.0
        + (nsaid_ceiling_breach == 1) * 28.0
        + (anticoagulant_prescribed == 1) * 20.0
        + ((nsaid_prescribed == 1) & (anticoagulant_prescribed == 1)) * 18.0
        + (steroid_prescribed == 1) * 12.0
        + ((nsaid_prescribed == 1) & (steroid_prescribed == 1)) * 14.0
        + (hepatic_impairment == 1) * 12.0
        + rng.normal(0, 2.2, size=n_samples)
    )
    gi_bleed_risk = np.clip(gi_raw, 4.0, 92.0)

    cv_raw = (
        8.0
        + (age >= 65) * 14.0
        + (has_hypertension == 1) * 10.0
        + (systolic_bp >= 160) * 14.0
        + (has_diabetes == 1) * 9.0
        + (hba1c > 8.5) * 7.0
        + (nsaid_prescribed == 1) * 9.0
        + (qt_prolonging_count == 1) * 10.0
        + (qt_prolonging_count >= 2) * 26.0
        + (triple_whammy == 1) * 12.0
        + rng.normal(0, 2.2, size=n_samples)
    )
    cardio_risk = np.clip(cv_raw, 4.0, 92.0)

    df = pd.DataFrame({
        "age": age,
        "egfr": egfr,
        "serum_creatinine": serum_creatinine,
        "systolic_bp": systolic_bp,
        "diastolic_bp": diastolic_bp,
        "hba1c": hba1c,
        "has_ckd": has_ckd,
        "has_diabetes": has_diabetes,
        "has_hypertension": has_hypertension,
        "medication_count": medication_count,
        "nsaid_prescribed": nsaid_prescribed,
        "nsaid_duration_days": nsaid_duration_days,
        "nsaid_ceiling_breach": nsaid_ceiling_breach,
        "arb_acei_prescribed": arb_acei_prescribed,
        "diuretic_prescribed": diuretic_prescribed,
        "nephrotoxic_interaction": nephrotoxic_interaction,
        "triple_whammy": triple_whammy,
        "anticoagulant_prescribed": anticoagulant_prescribed,
        "steroid_prescribed": steroid_prescribed,
        "hepatic_impairment": hepatic_impairment,
        "qt_prolonging_count": qt_prolonging_count,
        "aki_risk_percentage": aki_risk,
        "gi_bleed_risk_percentage": gi_bleed_risk,
        "cardiovascular_risk_percentage": cardio_risk,
    })

    return df


def train_and_export_model():
    """Train Multi-Output XGBoost regressors (AKI, GI Bleed, CV), calculate metrics, and save artifacts."""
    output_dir = Path(__file__).resolve().parent / "models"
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Generating synthetic clinical trial cohort (5,000 patients)...")
    df = generate_synthetic_clinical_cohort(n_samples=5000)

    X = df[FEATURE_NAMES]
    targets = {
        "aki": "aki_risk_percentage",
        "gi_bleed": "gi_bleed_risk_percentage",
        "cardio": "cardiovascular_risk_percentage",
    }

    models_bundle = {}
    metrics_summary = {}

    for key, target_col in targets.items():
        y = df[target_col]
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, random_state=42)
        print(f"Training XGBoost Regressor for [{key}] ({target_col})...")
        reg = xgb.XGBRegressor(
            n_estimators=120,
            max_depth=4,
            learning_rate=0.08,
            subsample=0.85,
            colsample_bytree=0.85,
            objective="reg:squarederror",
            random_state=42,
        )
        reg.fit(X_train, y_train)
        preds = reg.predict(X_test)
        rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
        r2 = float(r2_score(y_test, preds))
        print(f"  [{key}] RMSE = {rmse:.2f}%, R^2 = {r2:.4f}")
        models_bundle[key] = reg
        metrics_summary[key] = {"rmse": round(rmse, 2), "r2_score": round(r2, 4)}

    # Export primary AKI JSON for inspection + multi-output Joblib bundle
    model_json_path = output_dir / "clinical_risk_model.json"
    models_bundle["aki"].save_model(str(model_json_path))
    print(f"Saved AKI XGBoost model to JSON: {model_json_path}")

    model_joblib_path = output_dir / "clinical_risk_model.joblib"
    joblib.dump(models_bundle, str(model_joblib_path))
    print(f"Saved Multi-Output XGBoost bundle to Joblib: {model_joblib_path}")

    metadata = {
        "model_type": "MultiOutputXGBRegressor",
        "version": "2.0.0",
        "trained_date": "2026-12-02",
        "n_samples": len(df),
        "features": FEATURE_NAMES,
        "metrics": metrics_summary,
        "targets": list(targets.values()),
        "clinical_guidelines": [
            "KDIGO 2024 CKD Guidelines",
            "CMAJ 2013 Triple Whammy Study",
            "BNF 2024 Anticoagulant/GI & QT Guidelines",
            "AGS Beers Criteria 2023",
        ],
    }
    metadata_path = output_dir / "feature_metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    print(f"Saved feature metadata to: {metadata_path}")


if __name__ == "__main__":
    train_and_export_model()
