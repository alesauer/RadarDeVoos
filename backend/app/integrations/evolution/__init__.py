"""Envio de WhatsApp pela Evolution API v2.

POST {EVOLUTION_API_URL}/message/sendText/{EVOLUTION_INSTANCE}
Header ``apikey``; corpo ``{"number": "5511999999999", "text": "..."}``.
Docs: https://doc.evolution-api.com/v2/api-reference/message-controller/send-text
"""
from __future__ import annotations

import re
from typing import Any, Mapping
from urllib.parse import quote

import requests

from ..channel import ChannelError, ChannelNotConfiguredError, post_json

_DIGITS = re.compile(r"\D+")


def normalize_phone(raw: str | None, default_country: str = "55") -> str | None:
    """Normaliza para E.164 só com dígitos (sem "+"). Devolve None se inválido.

    Aceita "+55 (11) 98765-4321", "11987654321" (assume Brasil) e "5511987654321".
    """
    if not raw:
        return None
    raw = str(raw).strip()
    digits = _DIGITS.sub("", raw)
    if raw.startswith("+") or raw.startswith("00"):
        digits = digits[2:] if raw.startswith("00") else digits
    elif len(digits) in (10, 11):  # DDD + número brasileiro
        digits = default_country + digits
    if not 10 <= len(digits) <= 15 or digits.startswith("0"):
        return None
    if digits.startswith("55") and len(digits) not in (12, 13):
        return None
    return digits


class EvolutionClient:
    def __init__(self, base_url: str, api_key: str, instance: str, *, timeout: float = 15,
                 session: requests.Session | None = None) -> None:
        self.base_url = (base_url or "").strip().rstrip("/")
        self._api_key = (api_key or "").strip()
        self.instance = (instance or "").strip()
        self.timeout = timeout
        self._session = session or requests.Session()

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self._api_key and self.instance)

    def __repr__(self) -> str:
        return f"EvolutionClient(configured={self.is_configured})"

    def send_text(self, number: str, text: str) -> str:
        if not self.is_configured:
            raise ChannelNotConfiguredError(
                "WhatsApp desligado: defina EVOLUTION_API_URL, EVOLUTION_API_KEY e EVOLUTION_INSTANCE."
            )
        normalized = normalize_phone(number)
        if not normalized:
            raise ChannelError("Número de WhatsApp inválido.", retryable=False)
        url = f"{self.base_url}/message/sendText/{quote(self.instance, safe='')}"
        data = post_json(
            self._session, url,
            headers={"apikey": self._api_key, "Content-Type": "application/json"},
            payload={"number": normalized, "text": text},
            timeout=self.timeout, provider="Evolution",
        )
        key = data.get("key") if isinstance(data, dict) else None
        return str((key or {}).get("id") or data.get("id") or "") if isinstance(data, dict) else ""


def build_evolution_client(config: Mapping[str, Any]) -> EvolutionClient:
    return EvolutionClient(
        config.get("EVOLUTION_API_URL") or "",
        config.get("EVOLUTION_API_KEY") or "",
        config.get("EVOLUTION_INSTANCE") or "",
        timeout=float(config.get("NOTIFY_TIMEOUT_SECONDS") or 15),
    )
