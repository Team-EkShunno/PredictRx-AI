"""Deterministic, cached, fault-tolerant client for the public NIH RxNorm REST API."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import threading
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("app.services.rxnorm_client")

RXNORM_BASE_URL = "https://rxnav.nlm.nih.gov/REST"
_MISS = object()


@dataclass(frozen=True)
class RxNormResolution:
    """Resolved canonical ingredient from NIH RxNorm REST API."""

    rxcui: str
    generic_name: str
    confidence: float
    match_type: str  # "rxnorm_exact" | "rxnorm_approx"


class RxNormClient:
    """Fault-tolerant NIH RxNorm REST API client with bounded in-memory positive & negative cache."""

    def __init__(
        self,
        timeout_seconds: Optional[float] = None,
        cache_maxsize: Optional[int] = None,
        base_url: str = RXNORM_BASE_URL,
    ):
        self.timeout_seconds = (
            float(timeout_seconds) if timeout_seconds is not None else float(settings.RXNORM_TIMEOUT_SECONDS)
        )
        self.cache_maxsize = max(1, int(cache_maxsize if cache_maxsize is not None else settings.RXNORM_CACHE_MAXSIZE))
        self.base_url = base_url.rstrip("/")
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, Any] = OrderedDict()

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def _cache_get(self, key: str) -> Any:
        with self._lock:
            if key not in self._cache:
                return None
            self._cache.move_to_end(key)
            return self._cache[key]

    def _cache_set(self, key: str, value: Any) -> None:
        with self._lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > self.cache_maxsize:
                self._cache.popitem(last=False)

    def _get_json(self, path: str) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=self.timeout_seconds) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.json()

    def _find_exact_rxcui(self, term: str) -> Optional[str]:
        encoded = quote(term, safe="")
        data = self._get_json(f"/rxcui.json?name={encoded}&search=2")
        rx_ids = (data.get("idGroup") or {}).get("rxnormId") or []
        if rx_ids and str(rx_ids[0]).strip():
            return str(rx_ids[0]).strip()
        return None

    def _find_approx_rxcui(self, term: str) -> Optional[str]:
        encoded = quote(term, safe="")
        data = self._get_json(f"/approximateTerm.json?term={encoded}&maxEntries=1")
        candidates = (data.get("approximateGroup") or {}).get("candidate") or []
        if not candidates:
            return None
        top = candidates[0]
        rxcui = str(top.get("rxcui") or "").strip()
        if not rxcui:
            return None
        try:
            score = float(top.get("score") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        if score < 75.0:
            return None
        cand_name = str(top.get("name") or "").strip()
        if len(term) >= 5 and cand_name and cand_name[0].lower() != term[0].lower():
            return None
        return rxcui

    def _resolve_ingredients(self, rxcui: str) -> Optional[str]:
        encoded_id = quote(rxcui, safe="")
        data = self._get_json(f"/rxcui/{encoded_id}/related.json?tty=IN+MIN")
        groups = (data.get("relatedGroup") or {}).get("conceptGroup") or []

        min_names: List[str] = []
        in_names: List[str] = []
        for grp in groups:
            tty = str(grp.get("tty") or "").upper()
            props = grp.get("conceptProperties") or []
            for p in props:
                name = str(p.get("name") or "").strip()
                if not name:
                    continue
                if tty == "MIN":
                    min_names.append(name)
                elif tty == "IN":
                    in_names.append(name)

        if min_names:
            # RxNorm MIN names often use " / " between ingredients
            return " + ".join(part.strip() for part in min_names[0].split("/") if part.strip())
        if in_names:
            # Deduplicate preserving order
            unique_in = list(dict.fromkeys(in_names))
            return " + ".join(unique_in)
        return None

    def resolve(self, term: str) -> Optional[RxNormResolution]:
        """Resolve a drug brand/generic name to its canonical RxNorm ingredient(s)."""
        cleaned = (term or "").strip()
        if len(cleaned) < 3:
            return None

        cache_key = cleaned.lower()
        cached = self._cache_get(cache_key)
        if cached is _MISS:
            return None
        if isinstance(cached, RxNormResolution):
            return cached

        try:
            match_type = "rxnorm_exact"
            confidence = 0.88
            rxcui = self._find_exact_rxcui(cleaned)
            if not rxcui:
                rxcui = self._find_approx_rxcui(cleaned)
                if rxcui:
                    match_type = "rxnorm_approx"
                    confidence = 0.80

            if not rxcui:
                self._cache_set(cache_key, _MISS)
                return None

            generic_name = self._resolve_ingredients(rxcui)
            if not generic_name:
                self._cache_set(cache_key, _MISS)
                return None

            resolution = RxNormResolution(
                rxcui=rxcui,
                generic_name=generic_name,
                confidence=confidence,
                match_type=match_type,
            )
            self._cache_set(cache_key, resolution)
            logger.info(
                "RxNorm resolved '%s' -> '%s' (rxcui=%s, type=%s)",
                cleaned,
                generic_name,
                rxcui,
                match_type,
            )
            return resolution
        except Exception as exc:
            logger.warning("RxNorm lookup failed safely for '%s' (%s: %s)", cleaned, type(exc).__name__, exc)
            return None


rxnorm_client = RxNormClient()
