# PredictRx-AI: AIBC Section 09 Submission Package

**Competition Track:** HealthSphere AI — Transforming Healthcare for Billions
**Challenge Area:** PredictRx (Early prediction of disease, complications, and medication risk)

---

## 1. Problem Definition
**The Problem & Real-World Need:**
In Bangladesh and globally, manual handwritten prescriptions often lead to medication errors (adverse drug events, ADEs) due to illegibility, oversight of patient-specific contraindications (e.g., CKD, pregnancy), and dangerous drug-drug interactions.
**Target Users:** Doctors, Clinical Pharmacists, and Healthcare Administrators in busy, resource-constrained hospitals.
**Urgency:** Preventable adverse drug events cause prolonged hospitalizations and fatalities. A system that can digitize, instantly audit against the DGDA master catalog, and flag critical hazards (like Triple Whammy or Renal Toxicity) is an urgent healthcare necessity.

## 2. AI Architecture
**System Architecture:**
PredictRx-AI utilizes a Neuro-Symbolic AI pipeline operating in 8 stages:
*   **Layer 1 (Perception):** A Resilient Multimodal Vision LLM (Gemini 2.5/3.5 with fallback to OpenRouter/Nemotron) extracts structured medication data from degraded handwritten images or PDFs.
*   **Layer 2 (Grounding):** O(1) in-memory lexical matching normalizes extracted brand names against 408 official DGDA-verified drug entities.
*   **Layer 3 (Deterministic Safeguards):** A Rules Engine applies 5-domain clinical safeguards (Allergy, Renal, Hepatic, Pregnancy, Pediatric).
*   **Layer 4 (Predictive ML):** Multi-output XGBoost models calculate probabilistic risk scores, while SHAP provides explainable, organ-specific feature attributions.
*   **Output:** Actionable, verified risk reports and a localized Bangla Audio Companion (via gTTS) for patient literacy.

## 3. Data & Sovereignty Strategy
**Privacy, Governance, and Ownership:**
*   **Data Minimization & PHI:** Patient Health Information (PHI) is processed ephemerally. The system operates strictly as a Clinical Decision Support System (CDSS) without retaining unencrypted biometric data.
*   **Local Caching:** A SHA-256 Smart Cache ensures sub-15ms fast-path responses for known scenarios without re-transmitting data to external LLMs, heavily reducing cloud footprint.
*   **Compliance:** Role-Based Access Control (RBAC) via JWT, strict OWASP security headers, and an isolated local PostgreSQL database ensure adherence to sovereign medical data protection standards.

## 4. Demo (Live Execution)
**Working Demonstration:**
*   **Live App URL:** [https://predict-rx.up.railway.app](https://predict-rx.up.railway.app)
*   **Live API Swagger:** [https://backend-production-419f3d64.up.railway.app/docs](https://backend-production-419f3d64.up.railway.app/docs)
*   **Demo User:** `doctor@predictrx.bd` | Password: `Doctor123!`
*   **Interactive Golden Scenarios:** Navigate to "Analyze Prescription" and click on any of the 5 Golden Benchmarks (e.g., `GOLDEN_01_CKD_KETOROLAC`) to instantly witness the CDSS catching a fatal NSAID-CKD interaction and proposing a safer alternative.

## 5. Scalability Roadmap
**Scaling Beyond Prototype:**
*   **Infrastructure:** The application is Dockerized (frontend on Nginx/Vercel, backend on Uvicorn/Railway) with stateless FastAPI nodes ready for Kubernetes horizontal auto-scaling.
*   **Catalog Expansion:** The DGDA module is designed to extend from 408 to 15,000+ national drugs using vectorized embedding search (RAG) in PostgreSQL/pgvector.
*   **Deployment:** Can be deployed entirely on-premise for high-security government hospitals using localized, self-hosted open-source vision models (e.g., LLaVA) replacing external API dependencies.

## 6. Ethical Safeguards
**Trustworthy AI Design:**
*   **No Black-Box Hallucinations:** The Vision LLM handles *only* OCR. Clinical decisions are never hallucinated; they are strictly vetted through the deterministic 5-Domain Guardrail service and DGDA catalog.
*   **Human-In-The-Loop (HITL):** PredictRx-AI mandates a "Clinician Review" sign-off. It provides advisory alerts (explainable via SHAP) but leaves the final authority to the registered physician.
*   **Bias Mitigation & Inclusivity:** Trained with local Bangladeshi demographics and outputs a "Bangla Audio Companion", bridging the digital and literacy divide for rural patients.

---

# Appendix: 3-Minute Congress-Day Pitch Script (Section 9.3)

**[0:00 - 0:30] Problem & Urgency**
"Honorable Judges, adverse drug events from handwritten prescriptions are a silent crisis in Bangladesh. Busy doctors inadvertently prescribe contraindicated drugs—like NSAIDs to CKD patients—causing fatal complications. The problem is illegibility and the lack of instant, localized safety audits. We need a system that digitizes and protects in real-time."

**[0:30 - 1:00] Solution & Differentiation**
"Meet PredictRx-AI. It’s not just an OCR tool—it is a Neuro-Symbolic Clinical Decision Support System. We combine the perception of Vision LLMs with the absolute certainty of deterministic medical rules grounded in the official DGDA catalog. It catches errors before the patient leaves the desk."

**[1:00 - 2:00] Demo / System Flow**
"Let’s look at a live scenario: *[Show GOLDEN_01 on screen]*. A patient with CKD Stage 3 is prescribed Ketorolac for 14 days. Our system instantly scans the Rx, normalizes the drugs against 408 DGDA records, and triggers a Critical Alert. It flags the 5-day ceiling limit and the renal contraindication, explaining the exact risk via XGBoost and SHAP, while suggesting Paracetamol as a safer alternative."

**[2:00 - 2:30] AI Approach (Architecture)**
"Under the hood, our pipeline is highly resilient. If Gemini OCR fails, we automatically cascade to OpenRouter Vision. Once extracted, we don't let AI guess the medical rules. We run a strict 5-Domain Deterministic Guardrail—checking Allergy, Renal, Hepatic, Pregnancy, and Pediatric safety. Finally, we generate a localized Bangla Audio Companion for the patient."

**[2:30 - 3:00] Impact & Next Steps**
"The impact is immediate: verifiable risk reduction, as seen in our benchmarks, dropping fatal risk from 85% to 43%. PredictRx-AI is enterprise-ready, secured against OWASP threats, and built for hospital deployment today. We are transforming healthcare for billions by making every prescription fundamentally safe. Thank you."
