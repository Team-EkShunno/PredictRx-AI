# Real Handwritten Bangladeshi Prescription Benchmark Guide

Use this harness to benchmark **PredictRx-AI Layer 1 (Vision OCR + OpenCV CLAHE/Deskew + Adaptive Multi-View Voting + Two-Stage DGDA Grounding)** on your own 20–30 real handwritten Bangladeshi prescriptions.

---

## 1. Directory Setup

Place your anonymized prescription images (`.jpg`, `.png`, `.webp`) inside:

```text
ai_engine/samples/handwritten/
```

> **Privacy Note:** Crop or blur patient phone numbers / NID / identifiable headers before committing or sharing images.

---

## 2. Create `ai_engine/eval/ground_truth_handwritten.json`

Create `ai_engine/eval/ground_truth_handwritten.json` using the schema below (see `ground_truth.example.json` for reference):

```json
[
  {
    "image": "samples/handwritten/rx_01.jpg",
    "age": 62,
    "gender": "Male",
    "medicines": [
      {
        "brand_name": "Rolac 10",
        "dosage_syntax": "1+1+1",
        "duration_days": 14,
        "timing": "After Meal"
      },
      {
        "brand_name": "Sergel 20",
        "dosage_syntax": "1+0+1",
        "duration_days": 30,
        "timing": "Before Meal"
      }
    ]
  }
]
```

### Field Reference
- `image`: Relative path from `ai_engine/` (e.g., `samples/handwritten/rx_01.jpg`).
- `age`, `gender`, `weight_kg` (optional): Patient context passed into the validator.
- `medicines`: Expected ground-truth list:
  - `brand_name`: Written brand name (fuzzy-matched at >= 0.75 similarity).
  - `dosage_syntax`: Normalized BD notation (`1+0+1`, `0+0+1`, `1+1+1`, `OD`, `BD`, `SOS`, etc.).
  - `duration_days`: Integer number of days (e.g., `7`, `14`, `30`) or `null` if continuous/unspecified.
  - `timing`: `"Before Meal"`, `"After Meal"`, `"Empty Stomach"`, `"Bedtime"`, `"With Meal"`, or `null`.

---

## 3. Run the Benchmark in One Command

Ensure `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY`) is set in `.env`, then run from the repo root:

```bash
python ai_engine/eval/eval_extraction.py ai_engine/eval/ground_truth_handwritten.json \
  --votes 1 \
  --report-json ai_engine/eval/handwritten_report.json \
  --report-md ai_engine/eval/handwritten_report.md
```

- `--votes 1`: Runs Pass 1 and automatically triggers **Adaptive 3-Pass Multi-View Voting** (with OpenCV CLAHE + Deskew + Unsharp) whenever `legibility < 0.72` or `confidence < 0.75`.
- `--votes 3`: Forces full 3-pass Multi-View Voting on every image.

---

## 4. Reported Metrics

The script prints and saves both **JSON** and **Markdown** reports containing:
- **Valid JSON Rate**
- **Medicine Precision / Recall / F1 Score**
- **Dosage Syntax Accuracy**
- **Duration Accuracy**
- **Timing Accuracy**
- **Avg Latency (ms)**
- **Adaptive Multi-View Trigger Rate**
- **DGDA Grounding Trigger Rate**
