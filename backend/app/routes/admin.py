"""Saúde do sistema (somente administradores): falhas, backups, limpeza e alertas."""
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required

from ..models import EventLevel, EventSource
from ..services.auth import is_admin
from ..services.events import create_admin_alerts, health_report, list_events, record_event
from .utils import current_user_or_404, error

admin_bp = Blueprint("admin", __name__)


def _require_admin():
    user = current_user_or_404()
    if not is_admin(user):
        return None
    return user


@admin_bp.get("/health")
@jwt_required()
def health():
    if not _require_admin():
        return error("Somente administradores.", 403, code="forbidden")
    return jsonify(health=health_report(current_app.config), events=list_events(limit=50))


@admin_bp.get("/events")
@jwt_required()
def events():
    if not _require_admin():
        return error("Somente administradores.", 403, code="forbidden")
    try:
        limit = int(request.args.get("limit") or 100)
    except ValueError:
        limit = 100
    return jsonify(events=list_events(request.args.get("level"), request.args.get("source"), limit))


@admin_bp.post("/alerts/test")
@jwt_required()
def test_alert():
    """Gera um erro de teste e manda o alerta na hora, sem esperar o intervalo."""
    user = _require_admin()
    if not user:
        return error("Somente administradores.", 403, code="forbidden")
    record_event(EventLevel.ERROR, EventSource.API, f"Teste de alerta pedido por {user.email}.")
    ids = create_admin_alerts(current_app.config, force=True)
    if not ids:
        return error(
            "Nenhum canal disponível: ligue e-mail ou WhatsApp no seu perfil e confirme que estão configurados no servidor.",
            409, code="no_channel",
        )
    from ..services.notifications import deliver

    # Envio na hora (sem fila), para o resultado aparecer na tela.
    results = [deliver(notification_id, current_app.config, max_attempts=1) for notification_id in ids]
    sent = results.count("sent")
    if not sent:
        return error("O alerta de teste não foi entregue. Veja o motivo na lista de eventos.", 502, code="send_failed")
    return jsonify(ok=True, sent=sent, total=len(results))
