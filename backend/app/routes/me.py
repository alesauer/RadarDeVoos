"""Preferências de aviso do usuário logado (RF042) e envio de teste."""
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import select

from ..extensions import db
from ..integrations.channel import ChannelError
from ..integrations.evolution import normalize_phone
from ..models import Notification, NotificationChannel
from ..services.auth import is_admin
from ..services.notifications import channel_configured, send_test
from ..services.usage import usage_report
from .utils import current_user_or_404, error

me_bp = Blueprint("me", __name__)


def _server_status() -> dict:
    cfg = current_app.config
    return {
        "search": bool(cfg.get("IGNAV_API_KEY")),
        "email": channel_configured(NotificationChannel.EMAIL, cfg),
        "whatsapp": channel_configured(NotificationChannel.WHATSAPP, cfg),
    }


def _payload(user) -> dict:
    return {
        "profile": {"name": user.name, "email": user.email, "avatar_url": user.avatar_url, "is_admin": is_admin(user)},
        "preferences": {
            "notify_budget_alert": user.notify_budget_alert,
            "notify_system_alerts": user.notify_system_alerts,
            "notify_whatsapp_every_run": user.notify_whatsapp_every_run,
            "notify_email": user.notify_email,
            "notify_whatsapp": user.notify_whatsapp,
            "whatsapp_phone": user.whatsapp_phone,
            "email": user.email,
        },
        "available": _server_status(),
    }


@me_bp.get("/preferences")
@jwt_required()
def get_preferences():
    return jsonify(_payload(current_user_or_404()))


@me_bp.patch("/preferences")
@jwt_required()
def update_preferences():
    user = current_user_or_404()
    data = request.get_json(silent=True) or {}
    errors = {}
    if "name" in data:
        name = (data.get("name") or "").strip()
        if len(name) > 200:
            errors["name"] = "Use no máximo 200 caracteres."
        else:
            user.name = name or None
    for admin_field in ("notify_budget_alert", "notify_system_alerts"):
        if admin_field in data:
            if not is_admin(user):
                return error("Somente administradores.", 403, code="forbidden")
            setattr(user, admin_field, bool(data[admin_field]))
    if "whatsapp_phone" in data:
        raw = (data.get("whatsapp_phone") or "").strip()
        if raw:
            phone = normalize_phone(raw)
            if not phone:
                errors["whatsapp_phone"] = "Número inválido. Use DDD + número, ex.: (11) 98765-4321."
            else:
                user.whatsapp_phone = phone
        else:
            user.whatsapp_phone = None
    for field in ("notify_email", "notify_whatsapp", "notify_whatsapp_every_run"):
        if field in data:
            user.__setattr__(field, bool(data[field]))
    if (user.notify_whatsapp or user.notify_whatsapp_every_run) and not user.whatsapp_phone and "whatsapp_phone" not in errors:
        errors["whatsapp_phone"] = "Informe o número para receber avisos no WhatsApp."
    if errors:
        db.session.rollback()
        return error("Revise os campos destacados.", 422, code="validation_error", fields=errors)
    db.session.commit()
    return jsonify(_payload(user))


@me_bp.post("/notifications/test")
@jwt_required()
def test_notification():
    user = current_user_or_404()
    channel = (request.get_json(silent=True) or {}).get("channel")
    if channel not in NotificationChannel.ALL:
        return error("Canal inválido.", 400, code="validation_error")
    if not channel_configured(channel, current_app.config):
        name = "E-mail" if channel == NotificationChannel.EMAIL else "WhatsApp"
        return error(f"{name} ainda não está configurado no servidor.", 503, code="channel_not_configured")
    try:
        send_test(user, channel, current_app.config)
    except ChannelError as exc:
        current_app.logger.warning("test notification failed channel=%s: %s", channel, exc.message)
        return error("Não foi possível enviar o teste agora. Confira o número/e-mail e tente de novo.", 502,
                     code="send_failed", detail=exc.message[:300])
    return jsonify(ok=True)


@me_bp.get("/notifications")
@jwt_required()
def list_notifications():
    user = current_user_or_404()
    items = db.session.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(30)
    ).all()
    return jsonify(notifications=[n.to_dict() for n in items])


@me_bp.get("/usage")
@jwt_required()
def usage():
    """Consumo da Ignav no mês (somente administradores)."""
    user = current_user_or_404()
    if not is_admin(user):
        return error("Somente administradores.", 403, code="forbidden")
    return jsonify(usage=usage_report(current_app.config))


@me_bp.delete("")
@jwt_required()
def delete_account():
    """Exclui a conta (seção 13, item 6): apaga dados pessoais, radares e avisos.

    O histórico de preços fica, anonimizado (as observações perdem o vínculo com o radar).
    """
    user = current_user_or_404()
    if (request.get_json(silent=True) or {}).get("confirm") != "EXCLUIR":
        return error('Para confirmar, envie "EXCLUIR".', 400, code="confirmation_required")
    from ..models import Opportunity, PriceObservation, Radar, RadarRun, SystemEvent

    radar_ids = select(Radar.id).where(Radar.user_id == user.id)
    # Explícito para não depender do ON DELETE do banco (e funcionar igual no SQLite dos testes).
    db.session.query(PriceObservation).filter(PriceObservation.radar_id.in_(radar_ids)).update(
        {PriceObservation.radar_id: None}, synchronize_session=False
    )
    db.session.query(SystemEvent).filter(SystemEvent.radar_id.in_(radar_ids)).update(
        {SystemEvent.radar_id: None}, synchronize_session=False
    )
    db.session.query(Notification).filter(Notification.user_id == user.id).delete(synchronize_session=False)
    for model in (Opportunity, RadarRun):
        db.session.query(model).filter(model.radar_id.in_(radar_ids)).delete(synchronize_session=False)
    db.session.query(Radar).filter(Radar.user_id == user.id).delete(synchronize_session=False)
    db.session.delete(user)
    db.session.commit()
    return "", 204
