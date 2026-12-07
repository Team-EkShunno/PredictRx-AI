"""Vision LLM adapters with resilient retries, backoff, circuit breaker, and multi-provider failover."""
from __future__ import annotations

import base64
import logging
import os
import random
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Protocol, Tuple
from pydantic import ValidationError

from .prompts import PROMPT_VERSION, SYSTEM_PROMPT, USER_PROMPT
from .schemas import RawPrescription

logger = logging.getLogger("ai_engine.extractor")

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
            "permission_denied",
        )
    )


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in ("429", "resource_exhausted", "rate limit", "503", "502", "504", "timeout", "timed out", "temporarily", "unavailable")
    )


def _backoff_sleep(attempt: int, base: float = 0.35, max_delay: float = 2.0) -> None:
    delay = min(max_delay, base * (2 ** attempt) + random.uniform(0.0, 0.15))
    time.sleep(delay)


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
    """Forced tool-use => schema-shaped JSON for images and PDFs with exponential backoff."""

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        retries: int = 2,
        timeout_seconds: float = 35.0,
    ):
        import anthropic

        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        self.client = anthropic.Anthropic(api_key=key, timeout=timeout_seconds)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
        self.retries = retries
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
                if _is_permanent_auth_error(exc):
                    logger.error("Anthropic auth failure (%s): aborting retries.", type(exc).__name__)
                    raise
                if attempt < self.retries and (_is_transient_error(exc) or isinstance(exc, (ValidationError, AttributeError))):
                    logger.warning("Anthropic attempt %d failed (%s); retrying with backoff.", attempt + 1, type(exc).__name__)
                    _backoff_sleep(attempt)
                    continue
                break
        raise RuntimeError(f"Anthropic vision extraction failed after retries: {last}")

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
    """Gemini Vision extractor with ordered model fallback, explicit timeout, and transient backoff."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        retries_per_model: int = 1,
        timeout_seconds: Optional[float] = None,
    ):
        from google import genai
        from google.genai import types

        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set")
        timeout = timeout_seconds if timeout_seconds is not None else float(os.getenv("GEMINI_TIMEOUT_SECONDS", "35.0"))
        try:
            self.client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(timeout=int(timeout * 1000)),
            )
        except (TypeError, AttributeError):
            self.client = genai.Client(api_key=key)

        self.model = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.retries_per_model = retries_per_model
        self.timeout_seconds = timeout
        self.fallback_models = [
            self.model,
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash",
        ]
        self._init_meta(default_provider="gemini", default_model=None)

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
        if prefer_diverse and "gemini-2.5-pro" in models_order:
            models_order = ["gemini-2.5-pro"] + [m for m in models_order if m != "gemini-2.5-pro"]

        for m in models_order:
            if not m or m in seen:
                continue
            seen.add(m)
            for attempt in range(self.retries_per_model + 1):
                try:
                    logger.info(
                        "Gemini extraction trying model=%s temp=%.2f (attempt=%d, prompt=%s)",
                        m,
                        temperature,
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
                    parsed = RawPrescription.model_validate_json(resp.text)
                    self._set_last_meta("gemini", m)
                    logger.info("Gemini extraction succeeded with model=%s (%d meds)", m, len(parsed.medicines))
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
                    if attempt < self.retries_per_model and _is_transient_error(exc):
                        logger.warning("Gemini transient error on model=%s (%s); backing off.", m, type(exc).__name__)
                        _backoff_sleep(attempt)
                        continue
                    logger.warning("Gemini model=%s unavailable (%s); trying next fallback.", m, type(exc).__name__)
                    break

        raise RuntimeError(f"All Gemini fallback models failed. Last error: {last_err}")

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
    """Failover wrapper across ordered Vision providers with per-provider circuit breaker."""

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
        for provider_name, ext in providers:
            if not self.circuit_breaker.allow_request(provider_name):
                errors.append(f"{provider_name}: circuit breaker open")
                continue
            t0 = time.perf_counter()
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
                        provider=getattr(ext, "last_provider_used", provider_name) or provider_name,
                        model=getattr(ext, "last_model_used", None),
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
                self.circuit_breaker.record_success(provider_name)
                self._set_last_meta(res.provider, res.model)
                return res
            except Exception as exc:
                self.circuit_breaker.record_failure(provider_name, permanent=_is_permanent_auth_error(exc))
                logger.warning("Vision provider '%s' failed (%s); checking next provider.", provider_name, type(exc).__name__)
                errors.append(f"{provider_name}: {exc}")
        raise RuntimeError(" | ".join(errors))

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
    from dotenv import load_dotenv

    load_dotenv()
    has_gemini = bool(os.getenv("GEMINI_API_KEY"))
    has_anthropic = bool(os.getenv("ANTHROPIC_API_KEY"))

    preferred = (provider or os.getenv("LLM_PROVIDER") or ("gemini" if has_gemini else "anthropic")).lower()
    ordered: List[Tuple[str, Extractor]] = []

    def _try_add_gemini() -> None:
        if has_gemini:
            ordered.append(("gemini", GeminiExtractor()))

    def _try_add_anthropic() -> None:
        if has_anthropic:
            ordered.append(("anthropic", AnthropicExtractor()))

    if preferred == "anthropic":
        _try_add_anthropic()
        _try_add_gemini()
    else:
        _try_add_gemini()
        _try_add_anthropic()

    if not ordered:
        # Preserve original error behavior if no API keys are configured
        if preferred == "anthropic":
            return AnthropicExtractor()
        return GeminiExtractor()

    if len(ordered) == 1:
        return ordered[0][1]
    return ResilientExtractor(ordered)