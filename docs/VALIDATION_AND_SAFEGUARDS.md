# PredictRx-AI — Validation & Safeguards Benchmark Report

> **Core Philosophy:** *"AI Reads, Rules Decide"* — Multimodal Vision AI extracts prescription tokens, while 100% deterministic clinical pharmacology rules, catalog normalization, and calibrated ML + SHAP govern all safety decisions.

---

## 1. Executive Validation Summary

| Verification Pillar | Scope & Source | Verified Result |
|---|---|---|
| **Automated Test Suite** | `backend/tests` (95) + `ai_engine/tests` (35) + `frontend/src/test` (56) | **186 / 186 Passed (100%)**, **0 Warnings** |
| **Type Safety & Production Build** | `tsc --noEmit` + `vite build` (`frontend/`) | **0 TypeScript Errors**, **2,833 modules** bundled |
| **Predictive ML Calibration** | `MultiOutputXGBRegressor v2.0.0` (`n=5,000`, 21 clinical features) | **R² = 0.9838–0.9912** across AKI, GI Bleed & CV heads |
| **Golden Extraction Benchmark** | `ai_engine/eval/ground_truth.json` + `eval_extraction.py` | **15 Golden Prescription Cases** (CLAHE/Deskew + 3-Pass Vote) |
| **Load & Concurrency Readiness** | `load_tests/locustfile.py` + Redis Rate Limiter + `asyncio.to_thread` | **Stateless Horizontal Scaling Ready** (30+ concurrent users) |

---

## 2. Predictive ML & Explainability Metrics (`feature_metadata.json`)

Trained on **5,000** clinically representative patient profiles (`backend/app/ml/train_risk_model.py`) across **21 structured clinical, lab, and pharmacotherapy features** (`age`, `egfr`, `serum_creatinine`, `systolic_bp`, `diastolic_bp`, `hba1c`, `has_ckd`, `has_diabetes`, `has_hypertension`, `medication_count`, `nsaid_prescribed`, `nsaid_duration_days`, `nsaid_ceiling_breach`, `arb_acei_prescribed`, `diuretic_prescribed`, `nephrotoxic_interaction`, `triple_whammy`, `anticoagulant_prescribed`, `steroid_prescribed`, `hepatic_impairment`, `qt_prolonging_count`).

| Risk Prediction Head | Target Variable | RMSE | R² Score | Explainability Method |
|---|---|---|---|---|
| **Acute Kidney Injury (AKI)** | `aki_risk_percentage` | `2.87` | `0.9872` | SHAP `TreeExplainer` Waterfall Attribution |
| **GI Ulceration / Bleeding** | `gi_bleed_risk_percentage` | `2.25` | `0.9912` | SHAP `TreeExplainer` Waterfall Attribution |
| **Cardiovascular Complication** | `cardiovascular_risk_percentage` | `2.31` | `0.9838` | SHAP `TreeExplainer` Waterfall Attribution |

- **Clinical Guidelines Embedded:** `KDIGO 2024 CKD Guidelines`, `CMAJ 2013 Triple Whammy Study`, `BNF 86 Anticoagulant/GI & QT Guidelines`, `AGS Beers Criteria 2023`.

---

## 3. OCR, DGDA Mapping & Clinical Guardrail Verification

### A. 4-Tier Vision OCR Cascade & Benchmark Harness
- **Resilient 4-Tier Fail-Closed Cascade (`ai_engine/app/extractor.py`):**
  1. `gemini_primary` (`gemini-2.5-flash`) → 2. `gemini_backup` (`gemini-2.5-pro`) → 3. `github_models` (`gpt-4o`) → 4. `github_models_fallback` (`openai/gpt-4o-mini`).
- **Pre-Vision Hardening (`ai_engine/app/preprocess.py`):** EXIF orientation correction, `1280px` aspect-ratio-preserving JPEG compression, OpenCV CLAHE + Deskew + Unsharp Masking, and `Image.MAX_IMAGE_PIXELS = 25_000_000` decompression-bomb guard.
- **Bangladeshi Syntax & Catalog Grounding:** Normalizes `১+০+১`, `1-0-1`, `a/c` (before meal), `p/c` (after meal), `morning`, `night`/`bedtime`, against **408+ DGDA Bangladesh brands** (`O(1)` lookup) + **NIH RxNorm REST API** fallback (`2.5s` timeout, bounded cache).

### B. Clinical Stress Test vs. Low-Risk Sanity Benchmark

| Scenario | Patient Context | Clinical Findings & Verified Outcome |
|---|---|---|
| **High-Risk Polypharmacy Stress Test** (`test_clinical_guardrails.py`, `test_post_smoke_clinical_fixes.py`, live 10–12 drug stress test) | CKD Stage 4 (`eGFR 19–28`), `Penicillin` allergy; `Angilock`, `Lasix`, `Rolac` (12d), `Naprox` (10d), `Comet 850mg`, `Ecosprin`, `Clopid`, `Maxpro`, `Moxacil`, `Warfarin` | **CRITICAL Risk (`≥78/100`)**: Caught `Triple Whammy`, `Ketorolac >5d` ceiling, `NSAID` in CKD, `Metformin` lactic acidosis contraindication in CKD4, `Penicillin` allergy, `Warfarin + DAPT + NSAID` hemorrhage, `Clopidogrel + Esomeprazole` CYP2C19 block, and `NSAID` class duplication; preserved `Comet 850mg` strength. |
| **Low-Risk Sanity Benchmark** (Live 3-drug check) | Healthy adult, no CKD/allergies; `Napa` (Paracetamol), `Seclo` (Omeprazole), `Monas` (Montelukast) | **LOW Risk (`11.6/100`)**: **0 DDI alerts**, **0 false-positive warnings**, and verified safe pathway in Clinical Knowledge Graph. |

---

## 4. Documented Clinical, Security & Privacy Safeguards

| Safeguard Domain | Implementation & Verification |
|---|---|
| **Human-in-the-Loop (HITL) Governance** | `ClinicianReviewModal` captures BMDC registration #, decision (`APPROVED` / `MODIFIED` / `REJECTED`), and immutable `AuditLog` entries. Patient Companion "Physician Approved" banner stays pending until explicit clinician sign-off. |
| **Fail-Closed Unverified Drug & OCR Safety** | Unknown drugs never hallucinate generics (`UNVERIFIED_DRUG_MANUAL_REVIEW`); 4-tier OCR exhaustion fails closed (`VisionExtractionUnavailableError`) and falls back to clinician-entered medications (`OCR_DEGRADED_FALLBACK`). |
| **Privacy & Data Sovereignty** | Client-side **De-identified Mode** (`privacyMask.ts`) masks patient names (`Patient #PRX-XXXX`) in UI/reports and tags **HL7 FHIR R4** exports with `meta.security` (`R` / `MASKED`). Zero training on private patient prescriptions. |
| **OWASP & Production SRE Hardening** | JWT (`HS256`) + `bcrypt`, strict non-wildcard CORS, `SecurityHeadersAndTraceMiddleware` (`X-Request-ID`, `nosniff`, `DENY`, `HSTS`), Redis sliding-window rate limiting, and `10 MB` magic-byte upload validation. |
| **Medical Legal Disclaimer** | PredictRx-AI is an advisory **Clinical Decision Support System (CDSS)**. All outputs require independent verification by a licensed physician or clinical pharmacist before prescribing or dispensing. |
