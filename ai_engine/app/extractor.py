"""Vision LLM adapters with resilient retries, backoff, circuit breaker, and thread-safe metadata."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import logging
import os
import random
import threading
import time
from typing import Callable, List, Optional, Protocol, Tuple
from pydantic import ValidationError

from .prompts import PROMPT_VERSION, SYSTEM_PROMPT, USER_PROMPT
from .schemas import RawPrescription

logger = logging.getLogger("ai_engine.extractor")

DEFAULT_TIMEOUT_SECONDS = 35.0
MAX_BACKOFF_DELAY_SECONDS = 4.0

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
    """Immutable per-call extraction result with thread-safe provider/model metadata."""

    prescription: RawPrescription
    provider: str
    model: Optional[str]
    latency_ms: int


class _ThreadSafeMetaMixin:
    """Store last_provider_used / last_model_used in thread-local storage with safe defaults."""

    def _init_thread_meta(
        self,
        default_provider: Optional[str] = None,
        default_model: Optional[str] = None,
    ) -> None:
        self._tls = threading.local()
        self._default_provider = default_provider
        self._default_model = default_model

    @property
    def last_provider_used(self) -> Optional[str]:
        return getattr(self._tls, "last_provider_used", self._default_provider)

    @last_provider_used.setter
    def last_provider_used(self, value: Optional[str]) -> None:
        self._tls.last_provider_used = value

    @property
    def last_model_used(self) -> Optional[str]:
        return getattr(self._tls, "last_model_used", self._default_model)

    @last_model_used.setter
    def last_model_used(self, value: Optional[str]) -> None:
        self._tls.last_model_used = value


class ProviderCircuitBreaker:
    """Thread-safe per-provider circuit breaker for fast failover on degraded Vision providers."""

    def __init__(
        self,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = float(cooldown_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._failures: dict[str, int] = {}
        self._opened_until: dict[str, float] = {}

    def allow_request(self, provider: str) -> bool:
        now = self._clock()
        with self._lock:
            opened_until = self._opened_until.get(provider, 0.0)
            if opened_until > 0.0 and now < opened_until:
                return False
            return True

    def record_success(self, provider: str) -> None:
        with self._lock:
            self._failures[provider] = 0
            self._opened_until.pop(provider, None)

    def record_failure(self, provider: str, is_auth_error: bool = False) -> None:
        now = self._clock()
        with self._lock:
            if is_auth_error:
                self._failures[provider] = max(self._failures.get(provider, 0) + 1, self.failure_threshold)
                self._opened_until[provider] = now + self.cooldown_seconds
                return
            count = self._failures.get(provider, 0) + 1
            self._failures[provider] = count
            if count >= self.failure_threshold:
                self._opened_until[provider] = now + self.cooldown_seconds

    def get_state(self, provider: str) -> str:
        now = self._clock()
        with self._lock:
            opened_until = self._opened_until.get(provider, 0.0)
            if opened_until <= 0.0:
                return "closed"
            if now < opened_until:
                return "open"
            return "half_open"

    def reset(self, provider: Optional[str] = None) -> None:
        with self._lock:
            if provider is None:
                self._failures.clear()
                self._opened_until.clear()
            else:
                self._failures.pop(provider, None)
                self._opened_until.pop(provider, None)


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
        for tok in (
            "429",
            "resource_exhausted",
            "rate limit",
            "503",
            "502",
            "504",
            "timeout",
            "timed out",
            "temporarily",
            "unavailable",
        )
    )


def _backoff_sleep(attempt: int, base: float = 0.35, max_delay: float = MAX_BACKOFF_DELAY_SECONDS) -> None:
    delay = min(max_delay, base * (2 ** attempt) + random.uniform(0.0, 0.15))
    time.sleep(delay)


def _resolve_timeout_seconds(explicit: Optional[float], env_var: str, default: float = DEFAULT_TIMEOUT_SECONDS) -> float:
    if explicit is not None:
        return float(explicit)
    raw = os.getenv(env_var)
    if raw:
        try:
            val = float(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    return float(default)


class Extractor(Protocol):
    def extract(self, image: bytes, media_type: str) -> RawPrescription: ...


class AnthropicExtractor(_ThreadSafeMetaMixin):
    """Forced tool-use => schema-shaped JSON for images and PDFs with exponential backoff."""

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        retries: int = 2,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ):
        import anthropic

        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        self.timeout_seconds = float(timeout_seconds)
        self.client = anthropic.Anthropic(api_key=key, timeout=self.timeout_seconds)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
        self.retries = retries
        self._init_thread_meta(default_provider="anthropic", default_model=self.model)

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
                self.last_model_used = self.model
                self.last_provider_used = "anthropic"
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


class GeminiExtractor(_ThreadSafeMetaMixin):
    """Gemini Vision extractor with explicit HTTP timeout, ordered model fallback, and transient backoff."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        retries_per_model: int = 1,
        timeout_seconds: Optional[float] = None,
    ):
        from google import genai

        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set")
        self.timeout_seconds = _resolve_timeout_seconds(
            timeout_seconds, "GEMINI_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS
        )

        client_kwargs: dict = {"api_key": key}
        try:
            from google.genai import types as genai_types

            if hasattr(genai_types, "HttpOptions"):
                client_kwargs["http_options"] = genai_types.HttpOptions(
                    timeout=int(self.timeout_seconds * 1000)
                )
        except Exception:
            pass

        try:
            self.client = genai.Client(**client_kwargs)
        except TypeError:
            self.client = genai.Client(api_key=key)

        self.model = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.retries_per_model = retries_per_model
        self.fallback_models = [
            self.model,
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash",
        ]
        self._init_thread_meta(default_provider="gemini", default_model=None)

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
                    self.last_model_used = m
                    self.last_provider_used = "gemini"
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


def _invoke_child_extractor(
    provider_name: str,
    ext: Extractor,
    image: bytes,
    media_type: str,
    temperature: float,
    prompt_override: Optional[str],
    prefer_diverse: bool,
) -> ExtractionResult:
    if hasattr(ext, "extract_with_meta"):
        try:
            return ext.extract_with_meta(  # type: ignore[attr-defined]
                image,
                media_type,
                temperature=temperature,
                prompt_override=prompt_override,
                prefer_diverse=prefer_diverse,
            )
        except TypeError:
            return ext.extract_with_meta(image, media_type)  # type: ignore[attr-defined]

    t0 = time.perf_counter()
    try:
        parsed = ext.extract(
            image,
            media_type,
            temperature=temperature,
            prompt_override=prompt_override,
            prefer_diverse=prefer_diverse,
        )
    except TypeError:
        parsed = ext.extract(image, media_type)
    return ExtractionResult(
        prescription=parsed,
        provider=getattr(ext, "last_provider_used", None) or provider_name,
        model=getattr(ext, "last_model_used", None),
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )


class ResilientExtractor(_ThreadSafeMetaMixin):
    """Failover wrapper across ordered Vision providers (e.g. Gemini -> Anthropic) with circuit breaker."""

    def __init__(
        self,
        providers: List[Tuple[str, Extractor]],
        circuit_breaker: Optional[ProviderCircuitBreaker] = None,
    ):
        if not providers:
            raise RuntimeError("No Vision LLM providers configured.")
        self.providers = providers
        self.circuit_breaker = circuit_breaker or ProviderCircuitBreaker()
        self._init_thread_meta(default_provider=None, default_model=None)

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
                logger.warning("Vision provider '%s' skipped (circuit breaker open).", provider_name)
                errors.append(f"{provider_name}: circuit breaker open")
                continue
            try:
                res = _invoke_child_extractor(
                    provider_name,
                    ext,
                    image,
                    media_type,
                    temperature=temperature,
                    prompt_override=prompt_override,
                    prefer_diverse=prefer_diverse,
                )
                self.circuit_breaker.record_success(provider_name)
                self.last_provider_used = res.provider
                self.last_model_used = res.model
                return res
            except Exception as exc:
                self.circuit_breaker.record_failure(
                    provider_name,
                    is_auth_error=_is_permanent_auth_error(exc),
                )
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


class MockExtractor(_ThreadSafeMetaMixin):
    """Offline testing / demo fallback: returns a fixed RawPrescription."""

    def __init__(self, fixture: RawPrescription):
        self.fixture = fixture
        self._init_thread_meta(default_provider="mock", default_model="mock-fixture")

    def extract_with_meta(
        self,
        image: bytes,
        media_type: str = "image/jpeg",
        temperature: float = 0.0,
        prompt_override: Optional[str] = None,
        prefer_diverse: bool = False,
    ) -> ExtractionResult:
        t0 = time.perf_counter()
        parsed = self.fixture.model_copy(deep=True)
        self.last_provider_used = "mock"
        self.last_model_used = "mock-fixture"
        return ExtractionResult(
            prescription=parsed,
            provider="mock",
            model="mock-fixture",
            latency_ms=int((time.perf_counter() - t0) * 1000),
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
