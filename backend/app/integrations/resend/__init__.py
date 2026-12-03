"""Envio de e-mail pela Resend (https://resend.com/docs/api-reference/emails/send-email)."""
from __future__ import annotations

from typing import Any, Mapping

import requests

from ..channel import ChannelNotConfiguredError, post_json


class ResendClient:
    def __init__(self, api_key: str, from_email: str, *, base_url: str = "https://api.resend.com", timeout: float = 15,
                 session: requests.Session | None = None) -> None:
        self._api_key = (api_key or "").strip()
        self.from_email = (from_email or "").strip()
        self.base_url = (base_url or "https://api.resend.com").rstrip("/")
        self.timeout = timeout
        self._session = session or requests.Session()

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self.from_email)

    def __repr__(self) -> str:
        return f"ResendClient(configured={self.is_configured})"

    def send(self, *, to: str, subject: str, text: str, html: str | None = None, idempotency_key: str | None = None) -> str:
        """Envia e devolve o id da Resend. A chave de idempotência evita e-mail duplicado em novas tentativas."""
        if not self.is_configured:
            raise ChannelNotConfiguredError("E-mail desligado: defina RESEND_API_KEY e RESEND_FROM_EMAIL.")
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key[:256]
        payload: dict[str, Any] = {"from": self.from_email, "to": [to], "subject": subject, "text": text}
        if html:
            payload["html"] = html
        data = post_json(self._session, f"{self.base_url}/emails", headers=headers, payload=payload,
                         timeout=self.timeout, provider="Resend")
        return str(data.get("id") or "")


def build_resend_client(config: Mapping[str, Any]) -> ResendClient:
    return ResendClient(
        config.get("RESEND_API_KEY") or "",
        config.get("RESEND_FROM_EMAIL") or "",
        base_url=config.get("RESEND_API_URL") or "https://api.resend.com",
        timeout=float(config.get("NOTIFY_TIMEOUT_SECONDS") or 15),
    )
