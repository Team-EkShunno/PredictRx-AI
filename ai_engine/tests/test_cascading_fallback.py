"""Unit tests for Strong-Only Multi-Model Cascading Fallback Chain in ai_engine/app/extractor.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.extractor import (  # noqa: E402
    FAIL_CLOSED_USER_MESSAGE,
    GeminiExtractor,
    GitHubModelsExtractor,
    ResilientExtractor,
    VisionExtractionUnavailableError,
    get_extractor,
)
from app.schemas import RawPrescription  # noqa: E402

SAMPLE_VALID_JSON = json.dumps(
    {
        "is_prescription": True,
        "legibility": 0.92,
        "medicines": [
            {
                "brand_name": "Napa 500",
                "form": "Tab",
                "strength": "500 mg",
                "dosage_raw": "1+0+1",
                "duration_raw": "5 days",
                "confidence": 0.95,
            }
        ],
    }
)


def _mock_gemini_client_with_outcomes(outcomes_by_model: dict[str, object]):
    """Build a fake google.genai.Client where generate_content dispatches per model."""
    calls: list[str] = []

    def _generate_content(model: str, contents, config):
        calls.append(model)
        outcome = outcomes_by_model[model]
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)

    client = MagicMock()
    client.models.generate_content.side_effect = _generate_content
    return client, calls


def test_tier1_gemini_primary_succeeds_normally(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.delenv("GITHUB_MODELS_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-pro")

    fake_client, calls = _mock_gemini_client_with_outcomes(
        {"gemini-2.5-flash": SAMPLE_VALID_JSON}
    )

    with patch("google.genai.Client", return_value=fake_client):
        ext = get_extractor()
        assert isinstance(ext, ResilientExtractor)
        tier_names = [name for name, _ in ext.providers]
        assert tier_names == ["gemini_primary", "gemini_backup"]
        # Ensure weak models are never included
        for _, sub in ext.providers:
            if isinstance(sub, GeminiExtractor):
                assert "gemini-2.5-flash-lite" not in sub.fallback_models
                assert "gemini-2.0-flash" not in sub.fallback_models

        res = ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert res.provider == "gemini"
    assert res.model == "gemini-2.5-flash"
    assert ext.last_model_used == "gemini-2.5-flash"
    assert len(res.prescription.medicines) == 1
    assert calls == ["gemini-2.5-flash"]


def test_tier1_429_or_timeout_fast_fails_to_tier2_gemini_pro(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.delenv("GITHUB_MODELS_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    fake_client, calls = _mock_gemini_client_with_outcomes(
        {
            "gemini-2.5-flash": RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"),
            "gemini-2.5-pro": SAMPLE_VALID_JSON,
        }
    )

    with patch("google.genai.Client", return_value=fake_client):
        ext = get_extractor()
        res = ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert res.provider == "gemini"
    assert res.model == "gemini-2.5-pro"
    assert ext.last_model_used == "gemini-2.5-pro"
    # Fast-fail: each model called only once, no retry loop
    assert calls == ["gemini-2.5-flash", "gemini-2.5-pro"]


def test_tier1_and_tier2_fail_cascades_to_tier3_github_models_gpt4o(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GITHUB_MODELS_TOKEN", "fake-gh-token")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    fake_client, calls = _mock_gemini_client_with_outcomes(
        {
            "gemini-2.5-flash": TimeoutError("Request timed out after 15s"),
            "gemini-2.5-pro": RuntimeError("503 Service Unavailable"),
        }
    )

    gh_response = {
        "choices": [
            {"message": {"content": SAMPLE_VALID_JSON}}
        ]
    }

    with (
        patch("google.genai.Client", return_value=fake_client),
        patch.object(GitHubModelsExtractor, "_post_json", return_value=gh_response) as mock_post,
    ):
        ext = get_extractor()
        assert [n for n, _ in ext.providers] == [
            "gemini_primary",
            "gemini_backup",
            "github_models",
            "github_models_fallback",
        ]
        res = ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert calls == ["gemini-2.5-flash", "gemini-2.5-pro"]
    assert mock_post.call_count == 1
    assert res.provider == "github_models"
    assert res.model == "gpt-4o"
    assert ext.last_model_used == "gpt-4o"
    assert res.prescription.medicines[0].brand_name == "Napa 500"


def test_malformed_json_or_pydantic_error_cascades_to_next_tier(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GITHUB_MODELS_TOKEN", "fake-gh-token")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    # Tier 1 returns malformed JSON, Tier 2 returns Pydantic-invalid schema (confidence > 1)
    bad_schema_json = json.dumps(
        {
            "is_prescription": True,
            "legibility": 0.9,
            "medicines": [{"brand_name": "Napa", "confidence": 99.0}],
        }
    )
    fake_client, calls = _mock_gemini_client_with_outcomes(
        {
            "gemini-2.5-flash": "{not-valid-json",
            "gemini-2.5-pro": bad_schema_json,
        }
    )
    gh_response = {"choices": [{"message": {"content": f"```json\n{SAMPLE_VALID_JSON}\n```"}}]}

    with (
        patch("google.genai.Client", return_value=fake_client),
        patch.object(GitHubModelsExtractor, "_post_json", return_value=gh_response),
    ):
        ext = get_extractor()
        res = ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert calls == ["gemini-2.5-flash", "gemini-2.5-pro"]
    assert res.provider == "github_models"
    assert res.model == "gpt-4o"
    assert isinstance(res.prescription, RawPrescription)


def test_all_tiers_failing_triggers_fail_closed_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GITHUB_MODELS_TOKEN", "fake-gh-token")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    fake_client, calls = _mock_gemini_client_with_outcomes(
        {
            "gemini-2.5-flash": RuntimeError("429 RESOURCE_EXHAUSTED"),
            "gemini-2.5-pro": RuntimeError("404 NOT_FOUND"),
        }
    )

    with (
        patch("google.genai.Client", return_value=fake_client),
        patch.object(GitHubModelsExtractor, "_post_json", side_effect=RuntimeError("GitHub Models HTTP 503")),
    ):
        ext = get_extractor()
        with pytest.raises(VisionExtractionUnavailableError) as exc_info:
            ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert calls == ["gemini-2.5-flash", "gemini-2.5-pro"]
    assert str(exc_info.value) == FAIL_CLOSED_USER_MESSAGE
    assert len(exc_info.value.tier_errors) == 4


def test_tier4_github_models_fallback_succeeds_and_skips_duplicate_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GITHUB_MODELS_TOKEN", "fake-gh-token")
    monkeypatch.setenv("GITHUB_MODELS_MODEL", "gpt-4o")
    monkeypatch.setenv("GITHUB_MODELS_FALLBACK_MODEL", "openai/gpt-4o-mini")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    fake_client, calls = _mock_gemini_client_with_outcomes(
        {
            "gemini-2.5-flash": RuntimeError("429 RESOURCE_EXHAUSTED"),
            "gemini-2.5-pro": RuntimeError("503 Service Unavailable"),
        }
    )

    gh_models_called: list[str] = []

    def _fake_post_json(self, payload: dict, headers: dict):
        gh_models_called.append(payload["model"])
        if payload["model"] == "gpt-4o":
            raise RuntimeError("GitHub Models HTTP 429: rate limit")
        return {"choices": [{"message": {"content": SAMPLE_VALID_JSON}}]}

    with (
        patch("google.genai.Client", return_value=fake_client),
        patch.object(GitHubModelsExtractor, "_post_json", autospec=True, side_effect=_fake_post_json),
    ):
        ext = get_extractor()
        res = ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert calls == ["gemini-2.5-flash", "gemini-2.5-pro"]
    assert gh_models_called == ["gpt-4o", "openai/gpt-4o-mini"]
    assert res.provider == "github_models"
    assert res.model == "openai/gpt-4o-mini"
    assert ext.last_model_used == "openai/gpt-4o-mini"

    # When GITHUB_MODELS_FALLBACK_MODEL is empty or identical, Tier 4 is skipped
    monkeypatch.setenv("GITHUB_MODELS_FALLBACK_MODEL", "")
    ext_empty = get_extractor()
    assert [n for n, _ in ext_empty.providers] == ["gemini_primary", "gemini_backup", "github_models"]

    monkeypatch.setenv("GITHUB_MODELS_FALLBACK_MODEL", "gpt-4o")
    ext_same = get_extractor()
    assert [n for n, _ in ext_same.providers] == ["gemini_primary", "gemini_backup", "github_models"]
