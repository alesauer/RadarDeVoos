"""Valida o ID Token do Google (assinatura, emissor, audiência e validade).

Usa a biblioteca oficial google-auth, que baixa e guarda em cache as chaves
públicas do Google. O identificador da conta é o `sub`, nunca o e-mail.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

log = logging.getLogger(__name__)

_VALID_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
_transport = google_requests.Request()


class GoogleTokenError(Exception):
    """Token ausente, inválido, expirado ou destinado a outro client_id."""


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str | None
    picture: str | None


def verify_google_id_token(token: str, client_id: str) -> GoogleIdentity:
    if not token:
        raise GoogleTokenError("Token do Google ausente.")
    try:
        claims = id_token.verify_oauth2_token(token, _transport, client_id, clock_skew_in_seconds=10)
    except ValueError as exc:
        # A mensagem da biblioteca não contém o token; registramos só o motivo.
        log.info("google: id token rejeitado: %s", exc)
        raise GoogleTokenError("Não foi possível validar o login do Google.") from exc

    if claims.get("iss") not in _VALID_ISSUERS:
        raise GoogleTokenError("Emissor do token inválido.")
    if not claims.get("sub"):
        raise GoogleTokenError("Token sem identificador de conta.")
    if not claims.get("email") or not claims.get("email_verified"):
        raise GoogleTokenError("A conta Google precisa ter e-mail verificado.")

    return GoogleIdentity(
        sub=str(claims["sub"]),
        email=str(claims["email"]).lower(),
        name=claims.get("name"),
        picture=claims.get("picture"),
    )
