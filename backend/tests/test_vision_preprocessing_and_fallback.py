"""Unit tests for Pre-Vision Image Compression and GitHub Models Safe HTTP/JSON Handling."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from PIL import Image

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from ai_engine.app.extractor import (  # noqa: E402
    FAIL_CLOSED_USER_MESSAGE,
    GitHubModelsExtractor,
    VisionExtractionUnavailableError,
    get_extractor,
)
from ai_engine.app.preprocess import prepare_image_for_vision  # noqa: E402


def test_prepare_image_for_vision_downscales_high_res_preserving_aspect_ratio():
    # Create a noisy 2400x3200 PNG so raw bytes are large
    img = Image.effect_noise((2400, 3200), 50.0).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw_png = buf.getvalue()

    compressed, out_mime = prepare_image_for_vision(raw_png, "image/png", max_dimension=1280, jpeg_quality=85)

    assert out_mime == "image/jpeg"
    assert len(compressed) < len(raw_png) * 0.5

    with Image.open(io.BytesIO(compressed)) as out_img:
        w, h = out_img.size
        assert max(w, h) == 1280
        # 2400 / 3200 = 0.75 -> 960 / 1280 = 0.75
        assert w == 960
        assert h == 1280
        assert out_img.mode == "RGB"


def test_prepare_image_for_vision_converts_transparent_rgba_png_cleanly():
    rgba = Image.new("RGBA", (800, 600), (0, 0, 0, 0))
    # Draw an opaque red pixel block in the center
    for x in range(300, 500):
        for y in range(200, 400):
            rgba.putpixel((x, y), (220, 20, 20, 255))
    buf = io.BytesIO()
    rgba.save(buf, format="PNG")
    raw_rgba = buf.getvalue()

    compressed, out_mime = prepare_image_for_vision(raw_rgba, "image/png", max_dimension=1280, jpeg_quality=85)
    assert out_mime == "image/jpeg"
    with Image.open(io.BytesIO(compressed)) as out_img:
        assert out_img.mode == "RGB"
        # Transparent corner (0,0) should be white, not black
        corner = out_img.getpixel((0, 0))
        assert corner[0] > 245 and corner[1] > 245 and corner[2] > 245


def test_prepare_image_for_vision_passthrough_for_pdf_and_synthetic_bytes():
    pdf_bytes = b"%PDF-1.4\n%fake-pdf-payload"
    out_pdf, pdf_mime = prepare_image_for_vision(pdf_bytes, "application/pdf")
    assert out_pdf == pdf_bytes
    assert pdf_mime == "application/pdf"

    synthetic = b"\xff\xd8\xff\xe0arbitrary-mock-bytes-not-a-real-jpeg"
    out_syn, syn_mime = prepare_image_for_vision(synthetic, "image/jpeg")
    assert out_syn == synthetic
    assert syn_mime == "image/jpeg"

    empty_out, empty_mime = prepare_image_for_vision(b"", "image/png")
    assert empty_out == b""
    assert empty_mime == "image/png"


@pytest.mark.parametrize("status_code,body_text", [
    (413, "Payload Too Large"),
    (429, '{"error": "rate limit exceeded"}'),
    (500, "Internal Server Error"),
    (200, ""),
    (200, "not-valid-json-at-all"),
])
def test_github_models_safe_http_and_empty_or_malformed_body_handling(status_code, body_text):
    extractor = GitHubModelsExtractor(token="fake-gh-token", timeout_seconds=5.0)

    fake_resp = MagicMock()
    fake_resp.status_code = status_code
    fake_resp.text = body_text
    fake_resp.json.side_effect = json.JSONDecodeError("Expecting value", body_text, 0)

    fake_client = MagicMock()
    fake_client.__enter__.return_value = fake_client
    fake_client.__exit__.return_value = False
    fake_client.post.return_value = fake_resp

    with patch.object(httpx, "Client", return_value=fake_client):
        with pytest.raises(RuntimeError) as exc_info:
            extractor.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    msg = str(exc_info.value)
    assert f"HTTP {status_code}" in msg
    assert not isinstance(exc_info.value, json.JSONDecodeError)


def test_four_tier_cascade_reaches_github_models_fallback_and_fails_closed(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GITHUB_MODELS_TOKEN", "fake-gh-token")
    monkeypatch.setenv("GITHUB_MODELS_MODEL", "openai/gpt-4o")
    monkeypatch.setenv("GITHUB_MODELS_FALLBACK_MODEL", "openai/gpt-4o-mini")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    valid_json = json.dumps(
        {
            "is_prescription": True,
            "legibility": 0.9,
            "medicines": [{"brand_name": "Napa 500", "dosage_raw": "1+0+1", "confidence": 0.95}],
        }
    )

    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.side_effect = RuntimeError("503 Service Unavailable")

    # 1. Tiers 1, 2, 3 fail -> Tier 4 (openai/gpt-4o-mini) succeeds
    gh_calls: list[str] = []

    def _fake_post_tier4_ok(self, payload: dict, headers: dict):
        gh_calls.append(payload["model"])
        if payload["model"] == "openai/gpt-4o":
            raise RuntimeError("GitHub Models HTTP 429: rate limit")
        return {"choices": [{"message": {"content": valid_json}}]}

    with (
        patch("google.genai.Client", return_value=fake_gemini),
        patch.object(GitHubModelsExtractor, "_post_json", autospec=True, side_effect=_fake_post_tier4_ok),
    ):
        ext = get_extractor()
        assert [n for n, _ in ext.providers] == [
            "gemini_primary",
            "gemini_backup",
            "github_models",
            "github_models_fallback",
        ]
        res = ext.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert gh_calls == ["openai/gpt-4o", "openai/gpt-4o-mini"]
    assert res.provider == "github_models"
    assert res.model == "openai/gpt-4o-mini"

    # 2. All 4 tiers fail -> fail-closed VisionExtractionUnavailableError with 4 tier errors
    with (
        patch("google.genai.Client", return_value=fake_gemini),
        patch.object(
            GitHubModelsExtractor,
            "_post_json",
            side_effect=RuntimeError("GitHub Models HTTP 503: unavailable"),
        ),
    ):
        ext_fail = get_extractor()
        with pytest.raises(VisionExtractionUnavailableError) as exc_info:
            ext_fail.extract_with_meta(b"\xff\xd8\xff\xe0img", "image/jpeg")

    assert str(exc_info.value) == FAIL_CLOSED_USER_MESSAGE
    assert len(exc_info.value.tier_errors) == 4
    assert "github_models_fallback" in exc_info.value.tier_errors[3]
