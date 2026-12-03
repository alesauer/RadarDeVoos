"""Integração com a Ignav (busca de tarifas e links de compra).

Sem IGNAV_API_KEY a integração fica desabilitada: o app sobe normalmente e as
chamadas levantam IgnavNotConfiguredError, sem fazer requisição externa.
"""
from .client import IgnavClient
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
from .service import IgnavService, build_ignav_service, get_ignav_service

__all__ = [
    "IgnavClient",
    "IgnavService",
    "build_ignav_service",
    "get_ignav_service",
    "IgnavError",
    "IgnavAuthError",
    "IgnavNotConfiguredError",
    "IgnavNotFoundError",
    "IgnavQuotaError",
    "IgnavRateLimitError",
    "IgnavResponseError",
    "IgnavTimeoutError",
    "IgnavUnavailableError",
    "IgnavValidationError",
]
