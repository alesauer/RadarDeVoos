"""Links de compra rastreados: conta o clique e redireciona para o site de compra."""
from datetime import datetime, timezone

from flask import Blueprint, current_app, redirect
from sqlalchemy import select

from ..extensions import db
from ..models import TrackedLink

links_bp = Blueprint("links", __name__)


@links_bp.get("/<token>")
def follow(token: str):
    link = db.session.scalar(select(TrackedLink).where(TrackedLink.token == token[:32]))
    if link is None or not link.url.startswith(("http://", "https://")):
        # Link antigo (apagado pela retenção) ou inválido: manda para o app.
        return redirect(current_app.config.get("APP_URL") or "/", code=302)
    now = datetime.now(timezone.utc)
    link.clicks = (link.clicks or 0) + 1
    link.first_clicked_at = link.first_clicked_at or now
    link.last_clicked_at = now
    db.session.commit()
    resp = redirect(link.url, code=302)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp
