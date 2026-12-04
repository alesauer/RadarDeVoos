"""Tarefas do monitoramento: agendamento, execução dos radares, avisos e limpeza."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import select

from ..celery_app import celery
from ..extensions import db
from ..models import EventLevel, EventSource, Radar, RadarStatus, User
from ..services.events import record_event, record_run_problem
from ..services.fare_cache import build_monitoring_ignav
from ..services.monitoring import execute_radar, purge_old_data
from ..services.billing import billing_enabled, expired_user_ids_query, has_access
from ..services.notifications import RetryLater, create_run_notifications, create_run_summary, deliver
from ..services.usage import create_budget_alerts

log = logging.getLogger(__name__)

MAX_DISPATCH_PER_TICK = 50


def claim_due_radars(now: datetime | None = None, limit: int = MAX_DISPATCH_PER_TICK) -> list[int]:
    """Reserva os radares vencidos empurrando o next_run_at (evita enfileirar duas vezes)."""
    now = now or datetime.now(timezone.utc)
    stmt = (
        select(Radar)
        .where(Radar.status == RadarStatus.ACTIVE, Radar.next_run_at.is_not(None), Radar.next_run_at <= now)
        # Contas bloqueadas não consultam (e não gastam a Ignav) até serem reativadas.
        .where(Radar.user_id.not_in(select(User.id).where(User.is_blocked.is_(True))))
    )
    cfg = current_app.config
    if billing_enabled(cfg):
        # Teste vencido sem assinatura: o radar espera; ao assinar, volta a consultar na hora.
        stmt = stmt.where(Radar.user_id.not_in(expired_user_ids_query(cfg, now)))
    rows = db.session.scalars(
        stmt
        .order_by(Radar.next_run_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    for radar in rows:
        radar.next_run_at = now + timedelta(hours=radar.frequency_hours)
    ids = [r.id for r in rows]
    db.session.commit()
    return ids


@celery.task(name="app.tasks.radars.dispatch_due_radars")
def dispatch_due_radars() -> int:
    """Roda a cada minuto (Beat): enfileira cada radar ativo cuja hora chegou."""
    if not current_app.config.get("IGNAV_API_KEY"):
        # Sem chave nada é consultado e o next_run_at fica como está:
        # ao configurar a chave, os radares vencidos rodam na hora.
        log.info("dispatch: IGNAV_API_KEY não configurada; radares aguardando")
        return 0
    ids = claim_due_radars()
    for radar_id in ids:
        run_radar.delay(radar_id)
    if ids:
        log.info("dispatch: %d radares enfileirados", len(ids))
    return len(ids)


@celery.task(name="app.tasks.radars.run_radar")
def run_radar(radar_id: int) -> dict:
    cfg = current_app.config
    radar = db.session.get(Radar, radar_id)
    if radar is None or radar.status != RadarStatus.ACTIVE:
        return {"radar_id": radar_id, "status": "ignored"}
    owner = db.session.get(User, radar.user_id)
    if owner is None or owner.is_blocked:
        return {"radar_id": radar_id, "status": "blocked"}
    if not has_access(owner, cfg):
        return {"radar_id": radar_id, "status": "no_access"}
    service, billing = build_monitoring_ignav(cfg)
    result = execute_radar(radar, service, cfg, billing=billing)
    record_run_problem(result.run, radar)
    ids = create_run_notifications(radar, result.run, result.notify, service, cfg, billing=billing)
    summary_id = create_run_summary(radar, result.run, result.prices, cfg)
    if summary_id:
        ids.append(summary_id)
    try:
        ids += create_budget_alerts(cfg)
    except Exception:  # noqa: BLE001 - o aviso de consumo nunca derruba a execução
        db.session.rollback()
        log.exception("budget alert check failed")
    for notification_id in ids:
        send_notification.delay(notification_id)
    log.info(
        "radar=%s run=%s status=%s queries=%s cached=%s offers=%s notified=%s",
        radar_id, result.run.id, result.run.status, result.run.queries, result.run.cached_queries,
        result.run.offers_found, result.run.offers_notified,
    )
    return {"radar_id": radar_id, "run_id": result.run.id, "status": result.run.status, "notifications": ids}


@celery.task(
    name="app.tasks.radars.send_notification",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
)
def send_notification(self, notification_id: int) -> str:
    try:
        return deliver(notification_id, current_app.config, max_attempts=self.max_retries + 1)
    except RetryLater as exc:
        # 2, 4 e 8 minutos.
        raise self.retry(exc=exc, countdown=120 * (2 ** self.request.retries))


@celery.task(name="app.tasks.radars.purge_old_data")
def purge_old_data_task() -> dict:
    counts = purge_old_data(current_app.config)
    log.info("retention purge %s", counts)
    total = sum(counts.values())
    record_event(EventLevel.INFO, EventSource.RETENTION, f"Limpeza de dados antigos: {total} registros apagados.",
                 detail=counts)
    return counts
