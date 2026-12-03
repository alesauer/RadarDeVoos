"""Erros comuns dos canais de aviso (e-mail e WhatsApp)."""
from __future__ import annotations

import requests


class ChannelError(Exception):
    """Falha ao enviar. ``retryable`` indica se vale tentar de novo mais tarde."""

    def __init__(self, message: str, *, retryable: bool = True, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable
        self.status_code = status_code


class ChannelNotConfiguredError(ChannelError):
    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


def post_json(session: requests.Session, url: str, *, headers: dict, payload: dict, timeout: float, provider: str) -> dict:
    """POST com mapeamento de erros: 5xx/429/rede = repetível; demais 4xx = definitivo."""
    try:
        resp = session.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.Timeout as exc:
        raise ChannelError(f"{provider}: tempo esgotado.") from exc
    except requests.RequestException as exc:
        raise ChannelError(f"{provider}: falha de conexão.") from exc
    if resp.status_code >= 400:
        detail = resp.text[:300] if resp.text else ""
        retryable = resp.status_code >= 500 or resp.status_code == 429
        raise ChannelError(
            f"{provider}: HTTP {resp.status_code} {detail}".strip(), retryable=retryable, status_code=resp.status_code
        )
    try:
        return resp.json()
    except ValueError:
        return {}
