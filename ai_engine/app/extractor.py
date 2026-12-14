"""Vision LLM adapters with strong-only cascading fallback, strict per-tier timeouts, and circuit breaker."""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional, Protocol, Tuple
from pydantic import ValidationError

from .prompts import PROMPT_VERSION, SYSTEM_PROMPT, USER_PROMPT
from .schemas import RawPrescription

logger = logging.getLogger("ai_engine.extractor")

DEFAULT_TIER_TIMEOUT_SECONDS = 25.0
DEFAULT_GEMINI_PRIMARY_MODEL = "gemini-2.5-flash"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-2.5-pro"
DEFAULT_GITHUB_MODELS_MODEL = "gpt-4o"
DEFAULT_GITHUB_MODELS_FALLBACK_MODEL = "openai/gpt-4o-mini"
DEFAULT_GITHUB_MODELS_ENDPOINT = "https://models.inference.ai.azure.com/chat/completions"

FAIL_CLOSED_USER_MESSAGE = (
    "AI prescription extraction is temporarily busy across all vision models. "
    "Please enter medications manually or retry shortly."
)


class VisionExtractionUnavailableError(RuntimeError):
    """Fail-closed error raised when all configured strong vision models fail."""

    def __init__(self, message: str = FAIL_CLOSED_USER_MESSAGE, tier_errors: Optional[List[str]] = None):
        super().__init__(message)
        self.user_message = message
        self.tier_errors = tier_errors or []

_MED = {
    "type": "object",
    "properties": {
        "brand_name": {"type": "string"},
        "form": {"type": ["string", "null"]},
        "strength": {"type": ["string", "null"]},
        "generic_name_guess": {"type": ["string", "null"]},
        "dosage_raw": {"type": ["string", "null"]},
        "timing_raw": {"type": ["string", "null"]},
        "duration_raw": {"type": ["string", "null"]},
        "instructions_raw": {"type": ["string", "null"]},
        "bbox": {"type": ["array", "null"], "items": {"type": "integer"}, "minItems": 4, "maxItems": 4},
        "confidence": {"type": "number"},
    },
    "required": ["brand_name", "confidence"],
}

TOOL = {
    "name": "record_prescription",
    "description": "Record the structured contents of the prescription image or PDF.",
    "input_schema": {
        "type": "object",
        "properties": {
            "is_prescription": {"type": "boolean"},
            "legibility": {"type": "number"},
            "doctor_name": {"type": ["string", "null"]},
            "prescription_date": {"type": ["string", "null"]},
            "patient_name": {"type": ["string", "null"]},
            "patient_age_years": {"type": ["number", "null"]},
            "patient_gender": {"type": ["string", "null"]},
            "patient_weight_kg": {"type": ["number", "null"]},
            "systolic_bp": {"type": ["integer", "null"]},
            "diastolic_bp": {"type": ["integer", "null"]},
            "creatinine_mg_dl": {"type": ["number", "null"]},
            "egfr": {"type": ["number", "null"]},
            "hba1c": {"type": ["number", "null"]},
            "allergies": {"type": "array", "items": {"type": "string"}},
            "diagnosis_or_cc": {"type": ["string", "null"]},
            "medicines": {"type": "array", "items": _MED},
            "notes": {"type": ["string", "null"]},
        },
        "required": ["is_prescription", "legibility", "medicines"],
    },
}


@dataclass(frozen=True)
class ExtractionResult:
    """Thread-safe immutable container for Vision LLM extraction output + provenance."""
    prescription: RawPrescription
    provider: str
    model: Optional[str]
    latency_ms: int


class ProviderCircuitBreaker:
    """Thread-safe per-provider circuit breaker to fail fast during provider outages."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_seconds: float = 30.0):
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout_seconds = max(1.0, recovery_timeout_seconds)
        self._lock = threading.Lock()
        self._failures: Dict[str, int] = {}
        self._opened_until: Dict[str, float] = {}

    def allow_request(self, provider: str) -> bool:
        now = time.monotonic()
        with self._lock:
            until = self._opened_until.get(provider, 0.0)
            if until > now:
                return False
            return True

    def is_open(self, provider: str) -> bool:
        return not self.allow_request(provider)

    def record_success(self, provider: str) -> None:
        with self._lock:
            self._failures[provider] = 0
            self._opened_until.pop(provider, None)

    def record_failure(self, provider: str, permanent: bool = False) -> None:
        now = time.monotonic()
        with self._lock:
            count = self._failures.get(provider, 0) + 1
            self._failures[provider] = count
            if permanent or count >= self.failure_threshold:
                self._opened_until[provider] = now + self.recovery_timeout_seconds
                logger.warning(
                    "Circuit breaker OPEN for provider='%s' (failures=%d, permanent=%s, cooldown=%.0fs).",
                    provider,
                    count,
                    permanent,
                    self.recovery_timeout_seconds,
                )


def _is_permanent_auth_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "api_key_invalid",
            "api key not valid",
            "invalid api key",
            "authentication_error",
            "unauthenticated",
            "401",
            "403",
            "404",
            "not found",
            "no longer available",
            "permission_denied",
        )
    )


def _is_fast_fail_error(exc: Exception) -> bool:
    """Return True for quota, outage, 404 model-not-found, or timeout errors that must cascade immediately."""
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "429",
            "resource_exhausted",
            "rate limit",
            "503",
            "502",
            "504",
            "404",
            "not found",
            "timeout",
            "timed out",
            "deadline",
            "temporarily",
            "unavailable",
        )
    )


def _is_transient_error(exc: Exception) -> bool:
    return _is_fast_fail_error(exc)


def _get_tier_timeout(explicit: Optional[float] = None) -> float:
    """Return strict per-tier timeout (default 15.0s) to prevent gateway 504s."""
    if explicit is not None:
        return max(1.0, float(explicit))
    raw = os.getenv("VISION_TIER_TIMEOUT_SECONDS") or os.getenv("GEMINI_TIMEOUT_SECONDS")
    if raw:
        try:
            return max(1.0, min(60.0, float(raw)))
        except ValueError:
            pass
    return DEFAULT_TIER_TIMEOUT_SECONDS


def _strip_json_fences(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


class _ThreadLocalMetaMixin:
    """Keeps legacy last_provider_used / last_model_used attributes thread-safe."""

    def _init_meta(self, default_provider: Optional[str] = None, default_model: Optional[str] = None) -> None:
        self._tls = threading.local()
        self._default_provider = default_provider
        self._default_model = default_model

    def _set_last_meta(self, provider: Optional[str], model: Optional[str]) -> None:
        self._tls.provider = provider
        self._tls.model = model

    @property
    def last_provider_used(self) -> Optional[str]:
        return getattr(self._tls, "provider", self._default_provider)

    @last_provider_used.setter
    def last_provider_used(self, value: Optional[str]) -> None:
        self._tls.provider = value

    @property
    def last_model_used(self) -> Optional[str]:
        return getattr(self._tls, "model", self._default_model)

    @last_model_used.setter
    def last_model_used(self, value: Optional[str]) -> None:
        self._tls.model = value


class Extractor(Protocol):
    def extract(self, image: bytes, media_type: str) -> RawPrescription: ...


class AnthropicExtractor(_ThreadLocalMetaMixin):
    """Forced tool-use => schema-shaped JSON for images and PDFs with fast-fail resilience."""

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        retries: int = 0,
        timeout_seconds: Optional[float] = None,
    ):
        import anthropic

        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        self.timeout_seconds = _get_tier_timeout(timeout_seconds)
        self.client = anthropic.Anthropic(api_key=key, timeout=self.timeout_seconds)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
        self.retries = max(0, retries)
        self._init_meta(default_provider="anthropic", default_model=self.model)

    def extract_with_meta(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> ExtractionResult:
        t0 = time.perf_counter()
        last: Optional[Exception] = None
        encoded = base64.b64encode(image).decode()
        if media_type == "application/pdf":
            media_block = {
                "type": "document",
                "source": {"type": "base64", "media_type": "application/pdf", "data": encoded},
            }
        else:
            media_block = {
                "type": "image",
                "source": {"type": "base64", "media_type": media_type, "data": encoded},
            }

        for attempt in range(self.retries + 1):
            try:
                resp = self.client.messages.create(
                    model=self.model,
                    max_tokens=4000,
                    temperature=temperature,
                    system=SYSTEM_PROMPT,
                    tools=[TOOL],
                    tool_choice={"type": "tool", "name": "record_prescription"},
                    messages=[{"role": "user", "content": [media_block, {"type": "text", "text": prompt_override or USER_PROMPT}]}],
                )
                block = next((b for b in resp.content if b.type == "tool_use"), None)
                if block is None:
                    raise ValidationError.from_exception_data("RawPrescription", [])
                parsed = RawPrescription.model_validate(block.input)
                self._set_last_meta("anthropic", self.model)
                return ExtractionResult(
                    prescription=parsed,
                    provider="anthropic",
                    model=self.model,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                )
            except Exception as exc:
                last = exc
                if _is_permanent_auth_error(exc) or _is_fast_fail_error(exc) or isinstance(exc, ValidationError):
                    logger.warning("Anthropic fast-fail on model=%s (%s): %s", self.model, type(exc).__name__, exc)
                    raise
                if attempt < self.retries:
                    continue
                break
        raise RuntimeError(f"Anthropic vision extraction failed: {last}")

    def extract(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> RawPrescription:
        return self.extract_with_meta(
            image,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        ).prescription


class GeminiExtractor(_ThreadLocalMetaMixin):
    """Gemini Vision extractor with strong-only model config, strict per-tier timeout, and fast-fail."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        retries_per_model: int = 0,
        timeout_seconds: Optional[float] = None,
        fallback_models: Optional[List[str]] = None,
    ):
        from google import genai
        from google.genai import types

        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set")
        timeout = _get_tier_timeout(timeout_seconds)
        try:
            self.client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(timeout=int(timeout * 1000)),
            )
        except (TypeError, AttributeError):
            self.client = genai.Client(api_key=key)

        self.model = model or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_PRIMARY_MODEL)
        self.retries_per_model = max(0, retries_per_model)
        self.timeout_seconds = timeout
        if fallback_models is not None:
            self.fallback_models = list(fallback_models)
        else:
            backup = os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK_MODEL)
            self.fallback_models = [self.model] + ([backup] if backup and backup != self.model else [])
        self._init_meta(default_provider="gemini", default_model=self.model)

    def extract_with_meta(
        self,
        image_bytes: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> ExtractionResult:
        from google.genai import types

        t0 = time.perf_counter()
        part = types.Part.from_bytes(data=image_bytes, mime_type=media_type)
        last_err: Optional[Exception] = None
        seen = set()

        models_order = list(self.fallback_models)
        if prefer_diverse and len(models_order) > 1:
            models_order = list(reversed(models_order))

        for m in models_order:
            if not m or m in seen:
                continue
            seen.add(m)
            for attempt in range(self.retries_per_model + 1):
                try:
                    logger.info(
                        "Gemini extraction trying model=%s temp=%.2f timeout=%.1fs (attempt=%d, prompt=%s)",
                        m,
                        temperature,
                        self.timeout_seconds,
                        attempt + 1,
                        PROMPT_VERSION,
                    )
                    resp = self.client.models.generate_content(
                        model=m,
                        contents=[part, prompt_override or USER_PROMPT],
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            temperature=temperature,
                            response_mime_type="application/json",
                            response_schema=RawPrescription,
                        ),
                    )
                    raw_text = getattr(resp, "text", None)
                    if not raw_text:
                        raise ValidationError.from_exception_data("RawPrescription", [])
                    parsed = RawPrescription.model_validate_json(_strip_json_fences(raw_text))
                    self._set_last_meta("gemini", m)
                    logger.info("Gemini extraction succeeded with model_used=%s (%d meds)", m, len(parsed.medicines))
                    return ExtractionResult(
                        prescription=parsed,
                        provider="gemini",
                        model=m,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
                except Exception as exc:
                    last_err = exc
                    if _is_permanent_auth_error(exc):
                        logger.error("Gemini permanent auth error on model=%s: %s", m, type(exc).__name__)
                        raise
                    if _is_fast_fail_error(exc) or isinstance(exc, (ValidationError, json.JSONDecodeError, ValueError)):
                        logger.warning("Gemini fast-fail on model=%s (%s); cascading.", m, type(exc).__name__)
                        break
                    if attempt < self.retries_per_model:
                        continue
                    logger.warning("Gemini model=%s failed (%s); cascading.", m, type(exc).__name__)
                    break

        raise RuntimeError(f"Gemini strong model(s) failed: {last_err}")

    def extract(
        self,
        image_bytes: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> RawPrescription:
        return self.extract_with_meta(
            image_bytes,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        ).prescription


class GitHubModelsExtractor(_ThreadLocalMetaMixin):
    """Cross-provider strong backup via GitHub Models OpenAI-compatible Vision API (gpt-4o)."""

    def __init__(
        self,
        token: Optional[str] = None,
        model: Optional[str] = None,
        endpoint: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ):
        self.token = token or os.getenv("GITHUB_MODELS_TOKEN") or os.getenv("GITHUB_TOKEN")
        if not self.token:
            raise RuntimeError("GITHUB_MODELS_TOKEN / GITHUB_TOKEN not set")
        self.model = model or os.getenv("GITHUB_MODELS_MODEL", DEFAULT_GITHUB_MODELS_MODEL)
        self.endpoint = endpoint or os.getenv("GITHUB_MODELS_ENDPOINT", DEFAULT_GITHUB_MODELS_ENDPOINT)
        self.timeout_seconds = _get_tier_timeout(timeout_seconds)
        self._init_meta(default_provider="github_models", default_model=self.model)

    def _post_json(self, payload: dict, headers: dict) -> dict:
        try:
            import httpx

            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(self.endpoint, json=payload, headers=headers)
            raw_text = resp.text or ""
            if resp.status_code >= 400:
                logger.warning("GitHub Models HTTP %s: %s", resp.status_code, raw_text[:300])
                raise RuntimeError(f"GitHub Models HTTP {resp.status_code}: {raw_text[:200]}")
            if not raw_text.strip():
                logger.warning("GitHub Models returned empty body (HTTP %s).", resp.status_code)
                raise RuntimeError(f"GitHub Models returned empty body (HTTP {resp.status_code})")
            try:
                return resp.json()
            except ValueError as exc:
                logger.warning("GitHub Models invalid JSON (HTTP %s): %s", resp.status_code, raw_text[:300])
                raise RuntimeError(
                    f"GitHub Models returned invalid JSON (HTTP {resp.status_code}): {raw_text[:200]}"
                ) from exc
        except ImportError:
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                    status_code = getattr(resp, "status", 200)
                    raw_text = resp.read().decode("utf-8", errors="ignore")
                    if status_code >= 400:
                        logger.warning("GitHub Models HTTP %s: %s", status_code, raw_text[:300])
                        raise RuntimeError(f"GitHub Models HTTP {status_code}: {raw_text[:200]}")
                    if not raw_text.strip():
                        raise RuntimeError(f"GitHub Models returned empty body (HTTP {status_code})")
                    try:
                        return json.loads(raw_text)
                    except ValueError as exc:
                        raise RuntimeError(
                            f"GitHub Models returned invalid JSON (HTTP {status_code}): {raw_text[:200]}"
                        ) from exc
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="ignore")[:300]
                logger.warning("GitHub Models HTTP %s: %s", exc.code, body)
                raise RuntimeError(f"GitHub Models HTTP {exc.code}: {body[:200]}") from exc

    def extract_with_meta(
        self,
        image_bytes: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> ExtractionResult:
        if media_type == "application/pdf":
            raise RuntimeError("GitHub Models gpt-4o chat completions does not support raw PDF media_type")

        t0 = time.perf_counter()
        encoded = base64.b64encode(image_bytes).decode()
        schema_hint = json.dumps(TOOL["input_schema"])
        system_msg = (
            f"{SYSTEM_PROMPT}\n\n"
            "Return ONLY a valid JSON object matching this exact JSON Schema (no markdown fences, no commentary):\n"
            f"{schema_hint}"
        )
        payload = {
            "model": self.model,
            "temperature": temperature,
            "max_tokens": 4000,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_msg},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt_override or USER_PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}},
                    ],
                },
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

        logger.info(
            "GitHub Models extraction trying model=%s temp=%.2f timeout=%.1fs (prompt=%s)",
            self.model,
            temperature,
            self.timeout_seconds,
            PROMPT_VERSION,
        )
        data = self._post_json(payload, headers)
        choices = data.get("choices") or []
        if not choices:
            raise ValidationError.from_exception_data("RawPrescription", [])
        content = (choices[0].get("message") or {}).get("content")
        if not content or not isinstance(content, str):
            raise ValidationError.from_exception_data("RawPrescription", [])

        cleaned_content = _strip_json_fences(content)
        parsed = RawPrescription.model_validate(json.loads(cleaned_content))
        self._set_last_meta("github_models", self.model)
        logger.info("GitHub Models extraction succeeded with model_used=%s (%d meds)", self.model, len(parsed.medicines))
        return ExtractionResult(
            prescription=parsed,
            provider="github_models",
            model=self.model,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    def extract(
        self,
        image_bytes: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> RawPrescription:
        return self.extract_with_meta(
            image_bytes,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        ).prescription


class ResilientExtractor(_ThreadLocalMetaMixin):
    """Strong-only cascading fallback wrapper across ordered Vision tiers with per-tier circuit breaker."""

    def __init__(
        self,
        providers: List[Tuple[str, Extractor]],
        circuit_breaker: Optional[ProviderCircuitBreaker] = None,
    ):
        if not providers:
            raise RuntimeError("No Vision LLM providers configured.")
        self.providers = providers
        self.circuit_breaker = circuit_breaker or ProviderCircuitBreaker()
        self._init_meta(default_provider=None, default_model=None)

    def extract_with_meta(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> ExtractionResult:
        errors: List[str] = []
        providers = list(reversed(self.providers)) if (prefer_diverse and len(self.providers) > 1) else self.providers
        for tier_name, ext in providers:
            tier_model = getattr(ext, "model", None) or getattr(ext, "last_model_used", None)
            if not self.circuit_breaker.allow_request(tier_name):
                logger.info("Skipping tier='%s' (model=%s): circuit breaker OPEN.", tier_name, tier_model)
                errors.append(f"{tier_name}: circuit breaker open")
                continue
            t0 = time.perf_counter()
            logger.info("Attempting vision tier='%s' (model=%s, prefer_diverse=%s).", tier_name, tier_model, prefer_diverse)
            try:
                if hasattr(ext, "extract_with_meta"):
                    res = ext.extract_with_meta(
                        image,
                        media_type,
                        temperature=temperature,
                        prompt_override=prompt_override,
                        prefer_diverse=prefer_diverse,
                    )
                else:
                    try:
                        rx = ext.extract(
                            image,
                            media_type,
                            temperature=temperature,
                            prompt_override=prompt_override,
                            prefer_diverse=prefer_diverse,
                        )
                    except TypeError:
                        rx = ext.extract(image, media_type)
                    res = ExtractionResult(
                        prescription=rx,
                        provider=getattr(ext, "last_provider_used", tier_name) or tier_name,
                        model=getattr(ext, "last_model_used", tier_model),
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
                # Strict schema validation guard even for custom extractors
                validated_rx = (
                    res.prescription
                    if isinstance(res.prescription, RawPrescription)
                    else RawPrescription.model_validate(res.prescription)
                )
                if validated_rx is not res.prescription:
                    res = ExtractionResult(
                        prescription=validated_rx,
                        provider=res.provider,
                        model=res.model,
                        latency_ms=res.latency_ms,
                    )
                self.circuit_breaker.record_success(tier_name)
                self._set_last_meta(res.provider, res.model)
                logger.info(
                    "Vision extraction succeeded at tier='%s' provider='%s' model_used='%s' in %dms.",
                    tier_name,
                    res.provider,
                    res.model,
                    res.latency_ms,
                )
                return res
            except Exception as exc:
                self.circuit_breaker.record_failure(tier_name, permanent=_is_permanent_auth_error(exc))
                reason = f"{type(exc).__name__}: {str(exc)[:160]}"
                logger.warning("Vision tier='%s' (model=%s) failed (%s); cascading to next tier.", tier_name, tier_model, reason)
                errors.append(f"{tier_name}: {reason}")

        logger.error("All configured strong vision tiers failed (fail-closed): %s", " | ".join(errors))
        raise VisionExtractionUnavailableError(FAIL_CLOSED_USER_MESSAGE, tier_errors=errors)

    def extract(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> RawPrescription:
        return self.extract_with_meta(
            image,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        ).prescription


class MockExtractor(_ThreadLocalMetaMixin):
    """Offline testing / demo fallback: returns a fixed RawPrescription."""

    def __init__(self, fixture: RawPrescription):
        self.fixture = fixture
        self._init_meta(default_provider="mock", default_model="mock-fixture")

    def extract_with_meta(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> ExtractionResult:
        self._set_last_meta("mock", "mock-fixture")
        return ExtractionResult(
            prescription=self.fixture.model_copy(deep=True),
            provider="mock",
            model="mock-fixture",
            latency_ms=0,
        )

    def extract(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> RawPrescription:
        return self.extract_with_meta(
            image,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        ).prescription


def get_extractor(provider: Optional[str] = None) -> Extractor:
    """
    Build the Strong-Only Multi-Model Cascading Fallback Chain:
      1. Tier 1: GEMINI_MODEL (default: gemini-2.5-flash)
      2. Tier 2: GEMINI_FALLBACK_MODEL (default: gemini-2.5-pro)
      3. Tier 3: GitHub Models gpt-4o (GITHUB_MODELS_TOKEN / GITHUB_TOKEN)
      4. Optional: Anthropic Claude (ANTHROPIC_API_KEY)
    """
    from dotenv import load_dotenv

    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    has_gemini = bool(gemini_key)
    has_standard_gemini_key = gemini_key.startswith("AIza")
    has_github = bool(os.getenv("GITHUB_MODELS_TOKEN") or os.getenv("GITHUB_TOKEN"))
    has_anthropic = bool(os.getenv("ANTHROPIC_API_KEY"))

    tier_timeout = _get_tier_timeout()
    preferred = (provider or os.getenv("LLM_PROVIDER") or "gemini").lower()
    ordered: List[Tuple[str, Extractor]] = []

    def _add_gemini_tiers() -> None:
        if not has_gemini:
            logger.info("Skipping Gemini tiers: GEMINI_API_KEY not configured.")
            return
        primary_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_PRIMARY_MODEL).strip() or DEFAULT_GEMINI_PRIMARY_MODEL
        backup_model = os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK_MODEL).strip() or DEFAULT_GEMINI_FALLBACK_MODEL
        ordered.append(
            (
                "gemini_primary",
                GeminiExtractor(
                    model=primary_model,
                    fallback_models=[primary_model],
                    retries_per_model=0,
                    timeout_seconds=tier_timeout,
                ),
            )
        )
        if backup_model and backup_model != primary_model:
            ordered.append(
                (
                    "gemini_backup",
                    GeminiExtractor(
                        model=backup_model,
                        fallback_models=[backup_model],
                        retries_per_model=0,
                        timeout_seconds=tier_timeout,
                    ),
                )
            )

    def _add_github_tier() -> None:
        if not has_github:
            logger.info("Skipping GitHub Models tiers: GITHUB_MODELS_TOKEN/GITHUB_TOKEN not configured.")
            return
        primary_gh_model = os.getenv("GITHUB_MODELS_MODEL", DEFAULT_GITHUB_MODELS_MODEL).strip() or DEFAULT_GITHUB_MODELS_MODEL
        ordered.append(("github_models", GitHubModelsExtractor(model=primary_gh_model, timeout_seconds=tier_timeout)))
        fallback_gh_model = os.getenv("GITHUB_MODELS_FALLBACK_MODEL", DEFAULT_GITHUB_MODELS_FALLBACK_MODEL).strip()
        if fallback_gh_model and fallback_gh_model != primary_gh_model:
            ordered.append(
                (
                    "github_models_fallback",
                    GitHubModelsExtractor(model=fallback_gh_model, timeout_seconds=tier_timeout),
                )
            )

    def _add_anthropic_tier() -> None:
        if not has_anthropic:
            return
        ordered.append(("anthropic", AnthropicExtractor(retries=0, timeout_seconds=tier_timeout)))

    if preferred == "anthropic":
        _add_anthropic_tier()
        _add_github_tier() if (has_github and not has_standard_gemini_key) else _add_gemini_tiers()
        _add_gemini_tiers() if (has_github and not has_standard_gemini_key) else _add_github_tier()
    elif preferred in ("github", "github_models", "openrouter") or (has_github and not has_standard_gemini_key):
        _add_github_tier()
        _add_gemini_tiers()
        _add_anthropic_tier()
    else:
        _add_gemini_tiers()
        _add_github_tier()
        _add_anthropic_tier()

    if not ordered:
        # Preserve original error behavior if no API keys are configured
        if preferred == "anthropic":
            return AnthropicExtractor()
        if preferred in ("github", "github_models"):
            return GitHubModelsExtractor()
        return GeminiExtractor()

    return ResilientExtractor(ordered)