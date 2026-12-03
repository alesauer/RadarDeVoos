"""Login: cria ou localiza o usuário a partir da identidade Google validada."""
from __future__ import annotations

from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token
from sqlalchemy import select

from ..extensions import db
from ..integrations.google import GoogleIdentity
from ..models import User


def is_admin_email(email: str | None) -> bool:
    from flask import current_app

    return bool(email) and email.strip().lower() in current_app.config.get("ADMIN_EMAILS", [])


def is_admin(user: User) -> bool:
    return bool(user.is_admin) or is_admin_email(user.email)


def login_with_google(identity: GoogleIdentity) -> User:
    user = db.session.scalar(select(User).where(User.google_sub == identity.sub))
    if user is None:
        # Conta nova. Não vinculamos automaticamente a outra conta pelo e-mail (apis.md, seção 6).
        user = User(google_sub=identity.sub, email=identity.email)
        db.session.add(user)
    user.email = identity.email
    # O nome pode ter sido editado no perfil: o do Google só preenche quando está vazio.
    user.name = user.name or identity.name
    if is_admin_email(user.email):
        user.is_admin = True
    user.avatar_url = identity.picture or user.avatar_url
    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    return user


def issue_tokens(user: User) -> dict:
    identity = str(user.id)
    return {
        "access_token": create_access_token(identity=identity),
        "refresh_token": create_refresh_token(identity=identity),
        "user": user.to_dict(),
    }
