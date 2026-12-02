"""Locust load testing suite for PredictRx-AI CDSS backend.

Usage:
  locust -f load_tests/locustfile.py --host=http://localhost:8000 --headless -u 30 -r 5 -t 30s
"""

from locust import HttpUser, between, task


class PredictRxClinicianUser(HttpUser):
    wait_time = between(0.2, 1.0)

    @task(3)
    def health_check(self):
        self.client.get("/health", name="GET /health")

    @task(2)
    def dashboard_overview(self):
        self.client.get("/api/v1/dashboard/overview", name="GET /api/v1/dashboard/overview")

    @task(2)
    def golden_scenario_fast_path(self):
        self.client.get(
            "/api/v1/predict-rx/scenarios/GOLDEN_01_CKD_KETOROLAC",
            name="GET /api/v1/predict-rx/scenarios/{id}",
        )

    @task(3)
    def layer2_cdss_recheck(self):
        payload = {
            "patient_context": {
                "patient_id": "PRX-LOAD-001",
                "name": "Load Test Patient",
                "age": 64,
                "gender": "Male",
                "egfr": 34.5,
                "creatinine": 2.1,
                "conditions": ["CKD Stage 3a", "Hypertension"],
                "current_medications": [],
            },
            "medications": [
                {
                    "brand_name": "Rolac 10",
                    "generic_name": "Ketorolac Tromethamine",
                    "form": "Tablet",
                    "strength": "10 mg",
                    "dosage_syntax": "1+0+1",
                    "duration_days": 14,
                    "timing": "After Meal",
                },
                {
                    "brand_name": "Angilock 50",
                    "generic_name": "Losartan",
                    "form": "Tablet",
                    "strength": "50 mg",
                    "dosage_syntax": "1+0+0",
                    "duration_days": 30,
                    "timing": "After Meal",
                },
            ],
        }
        self.client.post("/api/v1/predict-rx/analyze", json=payload, name="POST /api/v1/predict-rx/analyze (Layer 2)")
