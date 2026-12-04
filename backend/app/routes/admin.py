"""Área do administrador: usuários, uso, configurações, auditoria e saúde do sistema."""
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import select

from ..extensions import db
from ..models import EventLevel, EventSource, Radar, RadarStatus, User
from ..services import admin as admin_service
from ..services.auth import is_admin, is_admin_email
from ..services.settings import save_settings, settings_report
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
    admin_service.audit(user, "alert.test")
    db.session.commit()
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


def _forbidden():
    return error("Somente administradores.", 403, code="forbidden")


def _target(user_id: int) -> User | None:
    return db.session.get(User, user_id)


# Usuários --------------------------------------------------------------------------


@admin_bp.get("/overview")
@jwt_required()
def overview():
    if not _require_admin():
        return _forbidden()
    return jsonify(admin_service.overview(current_app.config))


@admin_bp.get("/users")
@jwt_required()
def users():
    if not _require_admin():
        return _forbidden()
    rows = admin_service.list_users(
        current_app.config, q=(request.args.get("q") or "")[:100], status=request.args.get("status") or "",
        sort=request.args.get("sort") or "last_seen",
    )
    return jsonify(users=rows, cost_per_1000_usd=current_app.config["IGNAV_COST_PER_1000_USD"],
                   default_max_active=current_app.config["RADAR_MAX_ACTIVE_PER_USER"])


@admin_bp.get("/users/<int:user_id>")
@jwt_required()
def user_detail(user_id: int):
    if not _require_admin():
        return _forbidden()
    target = _target(user_id)
    if target is None:
        return error("Usuário não encontrado.", 404, code="not_found")
    return jsonify(admin_service.user_detail(target, current_app.config))


@admin_bp.post("/users/<int:user_id>/block")
@jwt_required()
def block_user(user_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    target = _target(user_id)
    if target is None:
        return error("Usuário não encontrado.", 404, code="not_found")
    if target.id == admin.id:
        return error("Você não pode bloquear a própria conta.", 409, code="self")
    if is_admin_email(target.email):
        return error("Esta conta é administradora pelo ADMIN_EMAILS e não pode ser bloqueada.", 409, code="env_admin")
    reason = ((request.get_json(silent=True) or {}).get("reason") or "").strip()[:300] or None
    target.is_blocked = True
    target.blocked_at = datetime.now(timezone.utc)
    target.blocked_reason = reason
    admin_service.audit(admin, "user.block", target, {"reason": reason} if reason else None)
    db.session.commit()
    return jsonify(user=admin_service.user_summary(target, current_app.config))


@admin_bp.post("/users/<int:user_id>/unblock")
@jwt_required()
def unblock_user(user_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    target = _target(user_id)
    if target is None:
        return error("Usuário não encontrado.", 404, code="not_found")
    target.is_blocked = False
    target.blocked_at = None
    target.blocked_reason = None
    admin_service.audit(admin, "user.unblock", target)
    db.session.commit()
    return jsonify(user=admin_service.user_summary(target, current_app.config))


@admin_bp.post("/users/<int:user_id>/pause-radars")
@jwt_required()
def pause_user_radars(user_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    target = _target(user_id)
    if target is None:
        return error("Usuário não encontrado.", 404, code="not_found")
    radars = db.session.scalars(
        select(Radar).where(Radar.user_id == target.id, Radar.status == RadarStatus.ACTIVE)
    ).all()
    for radar in radars:
        radar.status = RadarStatus.PAUSED
        radar.next_run_at = None
    admin_service.audit(admin, "user.pause_radars", target, {"radars": len(radars)})
    db.session.commit()
    return jsonify(paused=len(radars))


@admin_bp.patch("/users/<int:user_id>")
@jwt_required()
def update_user(user_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    target = _target(user_id)
    if target is None:
        return error("Usuário não encontrado.", 404, code="not_found")
    data = request.get_json(silent=True) or {}
    if "max_active_radars" in data:
        raw = data["max_active_radars"]
        if raw is None or raw == "":
            value = None
        else:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                value = -1
            if isinstance(raw, bool) or not 0 <= value <= 100:
                return error("Use um número de 0 a 100, ou deixe vazio para o limite geral.", 422,
                             code="validation_error", fields={"max_active_radars": "Valor inválido."})
        if value != target.max_active_radars:
            admin_service.audit(admin, "user.limit", target, {"from": target.max_active_radars, "to": value})
            target.max_active_radars = value
    if data.get("end_trial") is True:
        from datetime import datetime, timezone

        target.trial_ends_at = datetime.now(timezone.utc)
        target.trial_expired_notified_at = None  # o aviso com o link sai na próxima rodada (até 15 min)
        admin_service.audit(admin, "user.trial_end", target, {})
    if "extend_trial_days" in data:
        try:
            days = int(data["extend_trial_days"])
        except (TypeError, ValueError):
            days = 0
        if isinstance(data["extend_trial_days"], bool) or not 1 <= days <= 365:
            return error("Use um número de dias de 1 a 365.", 422, code="validation_error",
                         fields={"extend_trial_days": "Valor inválido."})
        from datetime import datetime, timedelta, timezone

        from ..services.billing import trial_end

        now = datetime.now(timezone.utc)
        base = max(trial_end(target, current_app.config) or now, now)
        target.trial_ends_at = base + timedelta(days=days)
        target.trial_expired_notified_at = None
        admin_service.audit(admin, "user.trial", target, {"days": days, "until": target.trial_ends_at.isoformat()})
    if "is_admin" in data:
        value = bool(data["is_admin"])
        if target.id == admin.id and not value:
            return error("Você não pode tirar o próprio acesso de administrador.", 409, code="self")
        if is_admin_email(target.email) and not value:
            return error("Esta conta é administradora pelo ADMIN_EMAILS; tire o e-mail de lá no Dokploy.", 409,
                         code="env_admin")
        if value != bool(target.is_admin):
            admin_service.audit(admin, "user.admin", target, {"to": value})
            target.is_admin = value
    db.session.commit()
    return jsonify(user=admin_service.user_summary(target, current_app.config))


@admin_bp.delete("/users/<int:user_id>")
@jwt_required()
def delete_user(user_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    target = _target(user_id)
    if target is None:
        return error("Usuário não encontrado.", 404, code="not_found")
    if target.id == admin.id:
        return error("Para excluir a própria conta, use a página de perfil.", 409, code="self")
    if is_admin_email(target.email):
        return error("Esta conta é administradora pelo ADMIN_EMAILS e não pode ser excluída aqui.", 409,
                     code="env_admin")
    confirm = ((request.get_json(silent=True) or {}).get("confirm") or "").strip().lower()
    if confirm != target.email.lower():
        return error("Para confirmar, digite o e-mail do usuário.", 400, code="confirmation_required")
    admin_service.audit(admin, "user.delete", target, {"email": target.email, "name": target.name})
    db.session.flush()
    admin_service.delete_user_account(target)
    db.session.commit()
    return "", 204


# Configurações e auditoria ---------------------------------------------------------


@admin_bp.get("/settings")
@jwt_required()
def get_settings():
    if not _require_admin():
        return _forbidden()
    return jsonify(settings=settings_report(current_app.config))


@admin_bp.patch("/settings")
@jwt_required()
def update_settings():
    admin = _require_admin()
    if not admin:
        return _forbidden()
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return error("Envie um objeto com as configurações.", 400, code="validation_error")
    changes, errors = save_settings(current_app.config, data, admin.email)
    if errors:
        return error("Revise os campos destacados.", 422, code="validation_error", fields=errors)
    if changes:
        admin_service.audit(admin, "settings.update", None, changes)
        db.session.commit()
    return jsonify(settings=settings_report(current_app.config), changed=list(changes))


@admin_bp.get("/audit")
@jwt_required()
def audit_log():
    if not _require_admin():
        return _forbidden()
    try:
        limit = min(int(request.args.get("limit") or 100), 500)
    except ValueError:
        limit = 100
    return jsonify(entries=admin_service.list_audit(limit, request.args.get("action") or None),
                   actions=admin_service.ACTION_LABELS)


# Notificações de engajamento (régua) -----------------------------------------------


def _engagement_error(exc):
    return error(exc.message, 422, code="validation_error", fields=exc.fields)


@admin_bp.get("/engagement")
@jwt_required()
def engagement_overview():
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..services.engagement import admin_payload

    return jsonify(admin_payload(admin, current_app.config))


@admin_bp.get("/engagement/sends")
@jwt_required()
def engagement_sends():
    if not _require_admin():
        return _forbidden()
    from ..services.engagement import list_sends

    try:
        limit = min(int(request.args.get("limit") or 100), 500)
        rule_id = int(request.args.get("rule_id") or 0) or None
    except ValueError:
        limit, rule_id = 100, None
    return jsonify(sends=list_sends(rule_id, limit))


@admin_bp.post("/engagement/rules")
@jwt_required()
def engagement_create_rule():
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..models import EngagementRule
    from ..services.engagement import EngagementError, apply_rule

    data = request.get_json(silent=True) or {}
    rule = EngagementRule(name="", trigger="", enabled=False, delay_hours=24, max_sends=1,
                          channel="whatsapp_or_email", send_hour_start=9, send_hour_end=21)
    try:
        apply_rule(rule, {"name": "", "trigger": "", "template_id": None, **data}, admin.email)
    except EngagementError as exc:
        db.session.rollback()
        return _engagement_error(exc)
    db.session.add(rule)
    db.session.flush()
    admin_service.audit(admin, "engagement.rule_create", None, {"rule": rule.name, "enabled": rule.enabled})
    db.session.commit()
    return jsonify(rule=rule.to_dict()), 201


def _rule(rule_id: int):
    from ..models import EngagementRule

    return db.session.get(EngagementRule, rule_id)


@admin_bp.patch("/engagement/rules/<int:rule_id>")
@jwt_required()
def engagement_update_rule(rule_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..services.engagement import EngagementError, apply_rule

    rule = _rule(rule_id)
    if rule is None:
        return error("Regra não encontrada.", 404, code="not_found")
    try:
        changes = apply_rule(rule, request.get_json(silent=True) or {}, admin.email)
    except EngagementError as exc:
        db.session.rollback()
        return _engagement_error(exc)
    if changes:
        admin_service.audit(admin, "engagement.rule_update", None, {"rule": rule.name, **changes})
    db.session.commit()
    return jsonify(rule=rule.to_dict())


@admin_bp.delete("/engagement/rules/<int:rule_id>")
@jwt_required()
def engagement_delete_rule(rule_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    rule = _rule(rule_id)
    if rule is None:
        return error("Regra não encontrada.", 404, code="not_found")
    if rule.is_system:
        return error("A regra de fim do teste grátis não pode ser excluída; desligue-a se quiser.", 409,
                     code="system_rule")
    admin_service.audit(admin, "engagement.rule_delete", None, {"rule": rule.name})
    db.session.delete(rule)
    db.session.commit()
    return "", 204


@admin_bp.get("/engagement/rules/<int:rule_id>/preview")
@jwt_required()
def engagement_preview(rule_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..services.engagement import preview

    rule = _rule(rule_id)
    if rule is None:
        return error("Regra não encontrada.", 404, code="not_found")
    return jsonify(preview(rule, admin, current_app.config))


@admin_bp.post("/engagement/rules/<int:rule_id>/test")
@jwt_required()
def engagement_test(rule_id: int):
    """Manda a mensagem da regra para o próprio administrador, na hora."""
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..services.engagement import send_test
    from ..services.notifications import deliver

    rule = _rule(rule_id)
    if rule is None:
        return error("Regra não encontrada.", 404, code="not_found")
    if rule.template is None:
        return error("Escolha um template para a regra.", 409, code="no_template")
    ids = send_test(rule, admin, current_app.config)
    admin_service.audit(admin, "engagement.test", None, {"rule": rule.name})
    db.session.commit()
    results = [deliver(i, current_app.config, max_attempts=1) for i in ids]
    from ..models import Notification

    notes = [db.session.get(Notification, i) for i in ids]
    return jsonify(results=[{"channel": n.channel, "recipient": n.recipient, "status": n.status, "error": n.error}
                            for n in notes], sent=results.count("sent"))


@admin_bp.post("/engagement/rules/<int:rule_id>/run")
@jwt_required()
def engagement_run(rule_id: int):
    """Roda a regra agora (fora do horário de envio também) e põe as mensagens na fila."""
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..services.engagement import run_rule

    rule = _rule(rule_id)
    if rule is None:
        return error("Regra não encontrada.", 404, code="not_found")
    if not rule.enabled:
        return error("Ligue a regra antes de rodar.", 409, code="disabled")
    ids = run_rule(rule, current_app.config, ignore_window=True)
    admin_service.audit(admin, "engagement.run", None, {"rule": rule.name, "messages": len(ids)})
    db.session.commit()
    if ids:
        from ..tasks.radars import send_notification

        for notification_id in ids:
            send_notification.delay(notification_id)
    return jsonify(queued=len(ids))


@admin_bp.post("/engagement/templates")
@jwt_required()
def engagement_create_template():
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..models import MessageTemplate
    from ..services.engagement import EngagementError, apply_template

    data = request.get_json(silent=True) or {}
    tpl = MessageTemplate(name="", subject="", body="")
    try:
        apply_template(tpl, {"name": "", "subject": "", "body": "", **data}, admin.email)
    except EngagementError as exc:
        db.session.rollback()
        return _engagement_error(exc)
    db.session.add(tpl)
    db.session.flush()
    admin_service.audit(admin, "engagement.template_create", None, {"template": tpl.name})
    db.session.commit()
    return jsonify(template=tpl.to_dict()), 201


@admin_bp.patch("/engagement/templates/<int:template_id>")
@jwt_required()
def engagement_update_template(template_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..models import MessageTemplate
    from ..services.engagement import EngagementError, apply_template

    tpl = db.session.get(MessageTemplate, template_id)
    if tpl is None:
        return error("Template não encontrado.", 404, code="not_found")
    try:
        changes = apply_template(tpl, request.get_json(silent=True) or {}, admin.email)
    except EngagementError as exc:
        db.session.rollback()
        return _engagement_error(exc)
    if changes:
        admin_service.audit(admin, "engagement.template_update", None, {"template": tpl.name})
    db.session.commit()
    return jsonify(template=tpl.to_dict())


@admin_bp.delete("/engagement/templates/<int:template_id>")
@jwt_required()
def engagement_delete_template(template_id: int):
    admin = _require_admin()
    if not admin:
        return _forbidden()
    from ..models import EngagementRule, MessageTemplate

    tpl = db.session.get(MessageTemplate, template_id)
    if tpl is None:
        return error("Template não encontrado.", 404, code="not_found")
    used = db.session.scalars(select(EngagementRule.name).where(EngagementRule.template_id == tpl.id)).all()
    if used:
        return error(f"Template em uso pela regra: {', '.join(used)}. Troque o template dela antes.", 409,
                     code="in_use")
    admin_service.audit(admin, "engagement.template_delete", None, {"template": tpl.name})
    db.session.delete(tpl)
    db.session.commit()
    return "", 204
