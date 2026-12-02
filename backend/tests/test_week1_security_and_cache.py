"""Week 1 security hardening, magic-byte validation, RBAC, and XSS tests."""

import asyncio
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import DEFAULT_DEV_SECRET_KEY, settings
from app.core.security import create_access_token, get_password_hash
from app.db.session import SessionLocal
from app.main import app, lifespan
from app.models.user import User
from app.services.pdf_report_service import pdf_report_service


def test_magic_byte_validation_rejects_invalid_payload(client: TestClient):
    """Uploading spoofed .png with arbitrary text bytes must fail with HTTP 400."""
    files = {"prescription_file": ("fake_karim_rx01.png", b"not-a-real-png-or-jpeg", "image/png")}
    data = {"patient_context": json.dumps({"name": "Abdul Karim", "age": 62})}
    resp = client.post("/api/v1/predict-rx/analyze", files=files, data=data)
    assert resp.status_code == 400
    assert "Invalid or unsupported file signature" in resp.json()["detail"]


def test_magic_byte_validation_accepts_pdf_and_no_heuristic_hijack(client: TestClient, monkeypatch):
    """Valid PDF magic bytes pass validation and filename 'karim' does NOT trigger demo hijack."""
    import app.api.v1.endpoints.predict_rx as predict_rx_module

    monkeypatch.setattr(predict_rx_module, "AI_ENGINE_AVAILABLE", False)

    files = {"prescription_file": ("karim_rx01.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf")}
    data = {"patient_context": json.dumps({"name": "Abdul Karim", "age": 62, "current_medications": []})}
    resp = client.post("/api/v1/predict-rx/analyze", files=files, data=data)
    assert resp.status_code == 200
    body = resp.json()
    assert body["extracted_prescription"] == []
    assert body["meta"]["ocr_engine"] != "PredictRx Smart Offline Cache (Fail-Safe)"


def test_phi_rbac_enforced_when_flag_enabled(client: TestClient, monkeypatch):
    """When REQUIRE_AUTH_FOR_PHI=True, PHI endpoints enforce 401/403 and allow clinician JWT."""
    monkeypatch.setattr(settings, "REQUIRE_AUTH_FOR_PHI", True)

    # 1. Unauthenticated request -> 401
    resp_unauth = client.get("/api/v1/patients")
    assert resp_unauth.status_code == 401

    resp_rx_unauth = client.get("/api/v1/predict-rx/prescriptions")
    assert resp_rx_unauth.status_code == 401

    # Create temporary users for RBAC check
    with SessionLocal() as db:
        patient_user = User(
            id=uuid4(),
            email=f"patient_{uuid4().hex[:8]}@example.com",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Test Patient",
            role="patient",
            is_active=True,
        )
        doctor_user = User(
            id=uuid4(),
            email=f"doctor_{uuid4().hex[:8]}@example.com",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Dr. Test",
            role="doctor",
            is_active=True,
        )
        db.add(patient_user)
        db.add(doctor_user)
        db.commit()
        patient_id = str(patient_user.id)
        doctor_id = str(doctor_user.id)

    # 2. Non-clinician role ('patient') -> 403
    patient_token = create_access_token(subject=patient_id, claims={"role": "patient"})
    resp_forbidden = client.get(
        "/api/v1/patients",
        headers={"Authorization": f"Bearer {patient_token}"},
    )
    assert resp_forbidden.status_code == 403

    # 3. Clinician role ('doctor') -> 200
    doctor_token = create_access_token(subject=doctor_id, claims={"role": "doctor"})
    resp_ok = client.get(
        "/api/v1/patients",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert resp_ok.status_code == 200


def test_phi_demo_mode_when_flag_disabled(client: TestClient, monkeypatch):
    """When REQUIRE_AUTH_FOR_PHI=False (demo default), unauthenticated PHI read succeeds."""
    monkeypatch.setattr(settings, "REQUIRE_AUTH_FOR_PHI", False)
    resp = client.get("/api/v1/patients")
    assert resp.status_code == 200


def test_production_secret_guard_raises_runtime_error(monkeypatch):
    """ENVIRONMENT=production with default or <32-char SECRET_KEY must raise RuntimeError."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ENFORCE_PROD_SECRETS", True)
    monkeypatch.setattr(settings, "SECRET_KEY", DEFAULT_DEV_SECRET_KEY)

    async def _enter_lifespan():
        async with lifespan(app):
            pass

    with pytest.raises(RuntimeError, match="SECURITY CRITICAL"):
        asyncio.run(_enter_lifespan())

    monkeypatch.setattr(settings, "SECRET_KEY", "short_secret_key")
    with pytest.raises(RuntimeError, match="SECURITY CRITICAL"):
        asyncio.run(_enter_lifespan())


def test_pdf_html_escapes_xss_payloads():
    """Verify PdfReportService.generate_html escapes script tags in meds & patient fields."""
    xss_payload = '<script>alert("xss")</script>'
    report_data = {
        "language": "en",
        "prescription_data": {
            "prescription_id": f"RX-{xss_payload}",
            "analysis_id": f"AN-{xss_payload}",
            "patient_context": {
                "name": f"Karim {xss_payload}",
                "conditions": [xss_payload],
            },
            "extracted_prescription": [
                {
                    "brand_name": f"Rolac {xss_payload}",
                    "generic_name": f"Ketorolac {xss_payload}",
                    "form": "Tab",
                    "strength": "10mg",
                    "dosage_syntax": "1+0+1",
                    "duration": "5 days",
                    "timing": "After Meal",
                }
            ],
            "drug_interactions": [],
            "clinical_risk": {"risk_score": 50, "risk_classification": "MODERATE"},
        },
    }
    html = pdf_report_service.generate_html(report_data, lang="en")
    assert "<script>alert(" not in html
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html
