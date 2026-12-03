"""Erros da integração Ignav.

Cada erro tem um ``kind`` estável que as rotas podem mapear para uma resposta
amigável, sem expor detalhes do provedor nem credenciais.
"""
from __future__ import annotations


class IgnavError(Exception):
    """Erro base da integração Ignav."""

    kind = "error"
    #: Status HTTP sugerido para a resposta da nossa própria API.
    http_status = 502

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        field: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code  # status HTTP devolvido pela Ignav, se houver
        self.code = code  # código de erro devolvido pela Ignav, se houver
        self.field = field

    def to_dict(self) -> dict:
        data = {"kind": self.kind, "message": self.message}
        if self.field:
            data["field"] = self.field
        return data


class IgnavNotConfiguredError(IgnavError):
    """IGNAV_API_KEY ausente: a integração está desabilitada neste ambiente."""

    kind = "not_configured"
    http_status = 503


class IgnavValidationError(IgnavError, ValueError):
    """Parâmetros inválidos (detectados por nós ou pela Ignav com 400)."""

    kind = "validation"
    http_status = 400


class IgnavAuthError(IgnavError):
    """Chave inválida/sem permissão (401/403)."""

    kind = "auth"


class IgnavQuotaError(IgnavError):
    """Créditos/plano esgotados (402)."""

    kind = "quota"


class IgnavNotFoundError(IgnavError):
    """Recurso inexistente (404), ex.: sem links de compra para o itinerário."""

    kind = "not_found"
    http_status = 404


class IgnavRateLimitError(IgnavError):
    """Limite de requisições atingido (429)."""

    kind = "rate_limited"
    http_status = 429

    def __init__(self, message: str, *, retry_after: float | None = None, **kwargs) -> None:
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class IgnavUnavailableError(IgnavError):
    """Ignav ou um fornecedor dela indisponível (5xx, 424) ou falha de rede."""

    kind = "unavailable"
    http_status = 503


class IgnavTimeoutError(IgnavUnavailableError):
    """A chamada excedeu IGNAV_TIMEOUT_SECONDS."""

    kind = "timeout"
    http_status = 504


class IgnavResponseError(IgnavError):
    """Resposta em formato inesperado."""

    kind = "bad_response"
