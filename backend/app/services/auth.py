"""Login: cria ou localiza o usuário a partir da identidade Google validada."""
from __future__ import annotations

from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token
from sqlalchemy import select

from ..extensions import db
from ..integrations.google import GoogleIdentity
from ..models import User


def login_with_google(identity: GoogleIdentity) -> User:
    user = db.session.scalar(select(User).where(User.google_sub == identity.sub))
    if user is None:
        # Conta nova. Não vinculamos automaticamente a outra conta pelo e-mail (apis.md, seção 6).
        user = User(google_sub=identity.sub, email=identity.email)
        db.session.add(user)
    user.email = identity.email
    user.name = identity.name or user.name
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
