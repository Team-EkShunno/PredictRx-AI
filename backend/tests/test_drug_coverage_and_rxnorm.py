"""Unit tests for 2-Layer Hybrid Drug Coverage (Bulk DGDA Importer + NIH RxNorm API Fallback)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.import_dgda_catalog import import_catalog
from app.models.drug import BDDrugCatalog
from app.schemas.analysis import PatientContextSchema
from app.services.analysis_orchestrator import AnalysisOrchestrator
from app.services.drug_normalization_service import DrugNormalizationService
from app.services.rxnorm_client import RxNormClient, rxnorm_client


@pytest.fixture()
def temp_db_session(tmp_path: Path):
    """Isolated temporary SQLite database session for importer tests."""
    db_file = tmp_path / "importer_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with TestingSessionLocal() as session:
        yield session
    engine.dispose()


def test_bulk_importer_csv_json_dry_run_and_idempotency(temp_db_session, tmp_path: Path):
    # 1. Dry-run CSV must not write any rows
    csv_file = tmp_path / "medex_sample.csv"
    csv_file.write_text(
        "Brand Name,Generic,Strength,Type,Company,Drug Class,Max Daily Dose,DAR\n"
        "Zimor 500,Azithromycin,500 mg,Tablet,Square Pharma,Macrolide,500,DAR-101\n"
        "Fexofast 120,Fexofenadine,120 mg,Tablet,Eskayef,Antihistamine,180,DAR-102\n"
        ",MissingBrandOnly,10 mg,Tablet,Acme,,,\n",
        encoding="utf-8",
    )

    dry_summary = import_catalog(temp_db_session, csv_file, batch_size=2, dry_run=True)
    assert dry_summary.dry_run is True
    assert dry_summary.inserted == 2
    assert dry_summary.skipped == 1
    assert dry_summary.errors == 0
    count_after_dry = temp_db_session.scalar(select(func.count(BDDrugCatalog.id)))
    assert count_after_dry == 0

    # 2. Real CSV import
    summary_1 = import_catalog(temp_db_session, csv_file, batch_size=1, dry_run=False)
    assert summary_1.inserted == 2
    assert summary_1.updated == 0
    assert summary_1.skipped == 1
    assert temp_db_session.scalar(select(func.count(BDDrugCatalog.id))) == 2

    # 3. Re-importing same CSV must be idempotent (update, 0 duplicates)
    summary_2 = import_catalog(temp_db_session, csv_file, batch_size=500, dry_run=False)
    assert summary_2.inserted == 0
    assert summary_2.updated == 2
    assert temp_db_session.scalar(select(func.count(BDDrugCatalog.id))) == 2

    # 4. JSON import (1 update + 1 new insert)
    json_file = tmp_path / "dgda_extra.json"
    json_file.write_text(
        json.dumps(
            {
                "drugs": [
                    {
                        "brand_name": "Zimor 500",
                        "generic_name": "Azithromycin Dihydrate",
                        "strength": "500 mg",
                        "dosage_form": "Tablet",
                        "manufacturer": "Square Pharmaceuticals Ltd.",
                        "dgda_dar": "DAR-101",
                    },
                    {
                        "brand_name": "Algin 50",
                        "generic_name": "Tiemonium Methylsulphate",
                        "strength": "50 mg",
                        "dosage_form": "Tablet",
                        "manufacturer": "Renata Limited",
                        "dgda_dar": "DAR-103",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    summary_3 = import_catalog(temp_db_session, json_file, dry_run=False)
    assert summary_3.inserted == 1
    assert summary_3.updated == 1
    assert temp_db_session.scalar(select(func.count(BDDrugCatalog.id))) == 3


def test_local_bd_brands_resolve_without_calling_rxnorm(client, db_session):
    rxnorm_client.clear_cache()
    svc = DrugNormalizationService(db_session)

    with patch.object(rxnorm_client, "resolve") as mock_rxnorm:
        for brand in ("Napa", "Sergel 20", "Rolac 10", "Bizoran 5/20"):
            res = svc.normalize(brand)
            assert res.is_matched is True
            assert res.generic_name is not None
            assert res.normalized_source not in ("rxnorm_api", "rxnorm_approx")
        mock_rxnorm.assert_not_called()


def test_rxnorm_fallback_hit_and_cache(client, db_session):
    rxnorm_client.clear_cache()
    svc = DrugNormalizationService(db_session)

    def _fake_get_json(path: str):
        if "/rxcui.json" in path:
            return {"idGroup": {"rxnormId": ["202433"]}}
        if "/related.json" in path:
            return {
                "relatedGroup": {
                    "conceptGroup": [
                        {"tty": "IN", "conceptProperties": [{"rxcui": "161", "name": "Acetaminophen"}]}
                    ]
                }
            }
        return {}

    with patch.object(rxnorm_client, "_get_json", side_effect=_fake_get_json) as mock_http:
        res1 = svc.normalize("Tylenol 500mg")
        assert res1.is_matched is True
        assert res1.generic_name == "Acetaminophen"
        assert res1.normalized_source == "rxnorm_api"
        assert res1.confidence == 0.88
        assert mock_http.call_count == 2  # 1 exact rxcui + 1 related IN/MIN

        # Second call hits cache -> zero additional HTTP calls
        res2 = svc.normalize("Tylenol 500mg")
        assert res2.is_matched is True
        assert res2.generic_name == "Acetaminophen"
        assert mock_http.call_count == 2


def test_rxnorm_approximate_guardrail_and_negative_cache():
    local_client = RxNormClient(timeout_seconds=1.0, cache_maxsize=64)

    def _fake_get_json(path: str):
        if "/rxcui.json" in path:
            return {"idGroup": {}}
        if "/approximateTerm.json" in path:
            # First-letter mismatch ('X' vs 'K') must be rejected even if score >= 75
            if "Xeytruda" in path:
                return {"approximateGroup": {"candidate": [{"rxcui": "1547545", "score": "85", "name": "Keytruda"}]}}
            # High-score same-first-letter match succeeds
            return {"approximateGroup": {"candidate": [{"rxcui": "1547545", "score": "92", "name": "Keytruda"}]}}
        if "/related.json" in path:
            return {
                "relatedGroup": {
                    "conceptGroup": [
                        {"tty": "IN", "conceptProperties": [{"rxcui": "1547545", "name": "Pembrolizumab"}]}
                    ]
                }
            }
        return {}

    with patch.object(local_client, "_get_json", side_effect=_fake_get_json) as mock_http:
        # Rejected by first-letter guardrail -> negative cached
        miss = local_client.resolve("Xeytruda")
        assert miss is None
        calls_after_miss = mock_http.call_count
        assert local_client.resolve("Xeytruda") is None
        assert mock_http.call_count == calls_after_miss  # Negative cache hit

        # Accepted approximate match
        hit = local_client.resolve("Keytruda")
        assert hit is not None
        assert hit.generic_name == "Pembrolizumab"
        assert hit.match_type == "rxnorm_approx"
        assert hit.confidence == 0.80


def test_rxnorm_timeout_or_unmatched_preserves_unverified_manual_review(client, db_session):
    rxnorm_client.clear_cache()
    svc = DrugNormalizationService(db_session)

    # 1. Timeout / connection error -> clean raw_unmatched
    with patch.object(rxnorm_client, "_get_json", side_effect=httpx.ReadTimeout("Timed out")):
        res_timeout = svc.normalize("Zyxolam 500mg")
    assert res_timeout.is_matched is False
    assert res_timeout.generic_name is None
    assert res_timeout.normalized_source == "raw_unmatched"

    # 2. Orchestrator + ClinicalGuardrailService still flags UNVERIFIED_DRUG_MANUAL_REVIEW
    orchestrator = AnalysisOrchestrator(db_session)
    with patch.object(rxnorm_client, "_get_json", return_value={}):
        analysis = orchestrator.analyze(
            raw_medications=[
                {
                    "brand_name": "Zyxolam 500mg",
                    "dosage_raw": "1+0+1",
                    "duration_raw": "5 days",
                    "timing_raw": "After Meal",
                }
            ],
            patient_context=PatientContextSchema(name="Test Patient", age=40, gender="Male"),
        )

    med = analysis.extracted_prescription[0]
    assert med.generic_name is None
    assert any(i.code == "UNVERIFIED_DRUG_MANUAL_REVIEW" for i in med.issues)
    assert any(a.code == "UNVERIFIED_DRUG_MANUAL_REVIEW" for a in analysis.prescription_level_alerts)
