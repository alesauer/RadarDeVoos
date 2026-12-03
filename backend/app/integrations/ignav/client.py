"""Cliente HTTP da Ignav: autenticação, timeout, logs e mapeamento de erros.

Não contém regra de negócio: devolve o JSON bruto da Ignav. A normalização
fica em ``schemas.py`` e a validação de entrada em ``service.py``.
Docs: https://ignav.com/docs · OpenAPI: https://ignav.com/api/openapi.json
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Any

import requests

from .errors import (
    IgnavAuthError,
    IgnavError,
    IgnavNotConfiguredError,
    IgnavNotFoundError,
    IgnavQuotaError,
    IgnavRateLimitError,
    IgnavResponseError,
    IgnavTimeoutError,
    IgnavUnavailableError,
    IgnavValidationError,
)

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://ignav.com/api"
DEFAULT_TIMEOUT_SECONDS = 20.0


class IgnavClient:
    def __init__(
        self,
        api_key: str | None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        session: requests.Session | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self._session = session or requests.Session()

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    def __repr__(self) -> str:  # nunca mostra a chave
        return f"IgnavClient(base_url={self.base_url!r}, configured={self.is_configured})"

    # Endpoints ------------------------------------------------------------

    def search_airports(self, query: str, limit: int = 10) -> list[dict]:
        return self._request("GET", "/airports", "airports", params={"q": query, "limit": limit})

    def one_way(self, payload: dict) -> dict:
        return self._request("POST", "/fares/one-way", "fares.one_way", json=payload)

    def round_trip(self, payload: dict) -> dict:
        return self._request("POST", "/fares/round-trip", "fares.round_trip", json=payload)

    def search(self, payload: dict) -> dict:
        return self._request("POST", "/fares/search", "fares.search", json=payload)

    def booking_links(self, payload: dict) -> dict:
        return self._request("POST", "/fares/booking-links", "fares.booking_links", json=payload)

    # Infra ----------------------------------------------------------------

    def _request(self, method: str, path: str, operation: str, **kwargs: Any) -> Any:
        if not self.is_configured:
            raise IgnavNotConfiguredError("Busca de voos indisponível: IGNAV_API_KEY não configurada.")

        correlation_id = uuid.uuid4().hex[:12]
        headers = {
            "X-Api-Key": self._api_key,
            "Accept": "application/json",
            "X-Request-Id": correlation_id,
        }
        started = time.monotonic()
        try:
            resp = self._session.request(
                method, f"{self.base_url}{path}", headers=headers, timeout=self.timeout, **kwargs
            )
        except requests.Timeout as exc:
            self._log(operation, correlation_id, started, status="timeout")
            raise IgnavTimeoutError("A busca de voos demorou demais para responder.") from exc
        except requests.RequestException as exc:
            self._log(operation, correlation_id, started, status="network_error")
            raise IgnavUnavailableError("Não foi possível conectar ao serviço de busca de voos.") from exc

        self._log(operation, correlation_id, started, status=resp.status_code)

        if resp.status_code >= 400:
            raise self._error_from_response(resp)
        try:
            return resp.json()
        except ValueError as exc:
            raise IgnavResponseError("Resposta inválida do serviço de busca de voos.") from exc

    @staticmethod
    def _log(operation: str, correlation_id: str, started: float, *, status: Any) -> None:
        log.info(
            "ignav request op=%s status=%s duration_ms=%d request_id=%s",
            operation,
            status,
            int((time.monotonic() - started) * 1000),
            correlation_id,
        )

    @staticmethod
    def _error_from_response(resp: requests.Response) -> IgnavError:
        code = field = provider_message = None
        try:
            detail = (resp.json() or {}).get("error") or {}
            code, field, provider_message = detail.get("code"), detail.get("field"), detail.get("message")
        except (ValueError, AttributeError):
            pass
        status = resp.status_code
        kw = {"status_code": status, "code": code, "field": field}
        # A mensagem da Ignav vai só para o log (sem segredos); o usuário recebe texto nosso.
        log.warning("ignav error status=%s code=%s field=%s message=%s", status, code, field, provider_message)

        if status == 400 or status == 422:
            return IgnavValidationError("Parâmetros de busca inválidos.", **kw)
        if status in (401, 403):
            return IgnavAuthError("Falha de autenticação com o serviço de busca de voos.", **kw)
        if status == 402:
            return IgnavQuotaError("Cota do serviço de busca de voos esgotada.", **kw)
        if status == 404:
            return IgnavNotFoundError("Recurso não encontrado no serviço de busca de voos.", **kw)
        if status == 429:
            retry_after = None
            try:
                retry_after = float(resp.headers.get("Retry-After", ""))
            except ValueError:
                pass
            return IgnavRateLimitError(
                "Muitas buscas em pouco tempo. Tente novamente em instantes.", retry_after=retry_after, **kw
            )
        if status == 424 or status >= 500:
            return IgnavUnavailableError("Serviço de busca de voos temporariamente indisponível.", **kw)
        return IgnavError("Erro inesperado no serviço de busca de voos.", **kw)
