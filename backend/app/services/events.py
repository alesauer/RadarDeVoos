"""Monitoramento de erros sem serviço externo.

- ``record_event`` grava um evento numa transação própria (nunca derruba quem chamou);
- ``create_admin_alerts`` junta os erros ainda não alertados num único aviso aos
  administradores, no máximo um a cada ADMIN_ALERT_INTERVAL_MINUTES;
- ``health_report`` monta a tela "Saúde do sistema" do administrador.
O Sentry é opcional (SENTRY_DSN) e só complementa isto.
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import func, insert, or_, select

from ..extensions import db
from ..models import (
    EventLevel,
    EventSource,
    Notification,
    NotificationChannel,
    NotificationStatus,
    Radar,
    RadarRun,
    RadarStatus,
    RunStatus,
    SystemEvent,
    User,
)

log = logging.getLogger(__name__)

SOURCE_LABELS = {
    EventSource.RADAR_RUN: "Consultas de voos",
    EventSource.NOTIFICATION: "Avisos",
    EventSource.TASK: "Tarefas do worker",
    EventSource.API: "API",
    EventSource.BACKUP: "Backup",
    EventSource.RETENTION: "Limpeza de dados",
    EventSource.ALERT: "Alertas ao administrador",
}
HEARTBEAT_KEY = "radar:worker:heartbeat"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def record_event(level: str, source: str, message: str, *, detail: dict | None = None,
                 radar_id: int | None = None, at: datetime | None = None) -> None:
    """Grava um evento fora da transação corrente. Falhar aqui só gera log."""
    try:
        with db.engine.begin() as conn:
            conn.execute(insert(SystemEvent.__table__).values(
                created_at=at or utcnow(), level=level, source=source, message=(message or "")[:4000],
                detail=detail, radar_id=radar_id,
            ))
    except Exception:  # noqa: BLE001
        log.exception("não foi possível gravar o evento %s/%s: %s", level, source, message)


# Alertas ao administrador -------------------------------------------------------------


def admin_users(cfg: Mapping[str, Any], *, only_alerts: bool = True) -> list[User]:
    emails = cfg.get("ADMIN_EMAILS") or []
    cond = User.is_admin.is_(True)
    if emails:
        cond = or_(cond, func.lower(User.email).in_(emails))
    query = select(User).where(cond)
    if only_alerts:
        query = query.where(User.notify_system_alerts.is_(True))
    return list(db.session.scalars(query))


def compose_alert(events: list[SystemEvent], app_url: str) -> tuple[str, str]:
    by_source = Counter(e.source for e in events)
    subject = f"🚨 Radar de Passagens: {len(events)} erro{'s' if len(events) > 1 else ''} recente{'s' if len(events) > 1 else ''}"
    lines = ["Foram registrados erros no Radar de Passagens:", ""]
    for source, count in by_source.most_common():
        lines.append(f"• {SOURCE_LABELS.get(source, source)}: {count}")
    lines += ["", "Mais recentes:"]
    for event in sorted(events, key=lambda e: e.id, reverse=True)[:5]:
        when = _aware(event.created_at).strftime("%d/%m %H:%M UTC") if event.created_at else ""
        lines.append(f"- {when} [{SOURCE_LABELS.get(event.source, event.source)}] {event.message[:200]}")
    if app_url:
        lines += ["", f"Detalhes na tela Saúde do sistema: {app_url.rstrip('/')}/admin"]
    return subject, "\n".join(lines)


def create_admin_alerts(cfg: Mapping[str, Any], now: datetime | None = None, *, force: bool = False) -> list[int]:
    """Cria um aviso por administrador e canal com os erros pendentes. Devolve os ids a enviar."""
    from .notifications import channel_configured, enabled_channels

    now = now or utcnow()
    pending = list(db.session.scalars(
        select(SystemEvent).where(
            SystemEvent.level == EventLevel.ERROR,
            SystemEvent.alerted_at.is_(None),
            SystemEvent.source != EventSource.ALERT,
            SystemEvent.created_at >= now - timedelta(days=1),
        ).order_by(SystemEvent.id)
    ))
    if not pending:
        return []
    last = _aware(db.session.scalar(select(func.max(SystemEvent.alerted_at))))
    interval = timedelta(minutes=int(cfg.get("ADMIN_ALERT_INTERVAL_MINUTES") or 60))
    if not force and last and now - last < interval:
        return []  # entram no próximo alerta

    subject, text = compose_alert(pending, cfg.get("APP_URL") or "")
    created: list[Notification] = []
    stamp = now.strftime("%Y%m%d%H%M%S")
    for user in admin_users(cfg):
        for channel in enabled_channels(user):
            notif = Notification(
                user_id=user.id, channel=channel, dedupe_key=f"alert:{stamp}:{pending[-1].id}:{user.id}:{channel}",
                recipient=user.email if channel == NotificationChannel.EMAIL else user.whatsapp_phone,
                subject=subject,
                body_text=text if channel == NotificationChannel.EMAIL else f"*{subject}*\n\n{text}",
                created_at=now,
            )
            if not channel_configured(channel, cfg):
                notif.status, notif.error = NotificationStatus.SKIPPED, "Canal não configurado no servidor."
            db.session.add(notif)
            created.append(notif)
    for event in pending:
        event.alerted_at = now
    db.session.commit()
    if not created:
        log.warning("%d erros sem administrador para alertar (ADMIN_EMAILS e canais de aviso)", len(pending))
    return [n.id for n in created if n.status == NotificationStatus.PENDING]


def record_run_problem(run: RadarRun, radar: Radar) -> None:
    """Consulta que falhou toda (erro) ou em parte (atenção)."""
    if run.status not in (RunStatus.FAILED, RunStatus.PARTIAL):
        return
    level = EventLevel.ERROR if run.status == RunStatus.FAILED else EventLevel.WARNING
    route = f"{radar.origin}→{radar.destination}"
    record_event(
        level, EventSource.RADAR_RUN, f"Radar {radar.id} ({route}): {run.message or 'consulta falhou'}",
        detail={"run_id": run.id, "errors": (run.errors or [])[:5], "failed_queries": run.failed_queries},
        radar_id=radar.id,
    )


def record_backup_check(cfg: Mapping[str, Any], now: datetime | None = None) -> None:
    """Se o serviço de backup existe (já gravou algo) e está atrasado, registra um erro por dia."""
    now = now or utcnow()
    last_any = _aware(db.session.scalar(
        select(func.max(SystemEvent.created_at)).where(SystemEvent.source == EventSource.BACKUP)
    ))
    if last_any is None:
        return  # backup ainda não instalado: nada a cobrar
    last_ok = _aware(db.session.scalar(
        select(func.max(SystemEvent.created_at)).where(
            SystemEvent.source == EventSource.BACKUP, SystemEvent.level == EventLevel.INFO
        )
    ))
    max_age = timedelta(hours=int(cfg.get("BACKUP_MAX_AGE_HOURS") or 30))
    if last_ok and now - last_ok < max_age:
        return
    already = db.session.scalar(
        select(func.count(SystemEvent.id)).where(
            SystemEvent.source == EventSource.BACKUP, SystemEvent.level == EventLevel.ERROR,
            SystemEvent.created_at >= now - timedelta(days=1),
        )
    )
    if already:
        return
    record_event(EventLevel.ERROR, EventSource.BACKUP,
                 f"Nenhum backup bem-sucedido nas últimas {int(max_age.total_seconds() // 3600)} horas.", at=now)


# Tela de saúde ------------------------------------------------------------------------


def _worker_heartbeat(cfg: Mapping[str, Any]) -> str | None:
    try:
        import redis

        value = redis.Redis.from_url(cfg["REDIS_URL"], socket_timeout=1, socket_connect_timeout=1).get(HEARTBEAT_KEY)
        return value.decode() if value else None
    except Exception:  # noqa: BLE001
        return None


def health_report(cfg: Mapping[str, Any], now: datetime | None = None) -> dict:
    from .notifications import channel_configured

    now = now or utcnow()
    day_ago = now - timedelta(days=1)

    runs = dict(db.session.execute(
        select(RadarRun.status, func.count(RadarRun.id)).where(RadarRun.started_at >= day_ago).group_by(RadarRun.status)
    ).all())
    notifs = dict(db.session.execute(
        select(Notification.status, func.count(Notification.id))
        .where(Notification.created_at >= day_ago).group_by(Notification.status)
    ).all())
    events = dict(db.session.execute(
        select(SystemEvent.level, func.count(SystemEvent.id))
        .where(SystemEvent.created_at >= day_ago).group_by(SystemEvent.level)
    ).all())

    search_on = bool(cfg.get("IGNAV_API_KEY"))
    overdue = 0
    if search_on:
        overdue = int(db.session.scalar(
            select(func.count(Radar.id)).where(
                Radar.status == RadarStatus.ACTIVE, Radar.next_run_at < now - timedelta(minutes=15)
            )
        ) or 0)
    last_run = db.session.scalar(select(func.max(RadarRun.started_at)))

    def last_event(source: str, level: str | None = None) -> SystemEvent | None:
        query = select(SystemEvent).where(SystemEvent.source == source)
        if level:
            query = query.where(SystemEvent.level == level)
        return db.session.scalar(query.order_by(SystemEvent.id.desc()).limit(1))

    backup_ok = last_event(EventSource.BACKUP, EventLevel.INFO)
    backup_fail = last_event(EventSource.BACKUP, EventLevel.ERROR)
    retention = last_event(EventSource.RETENTION)
    max_age = timedelta(hours=int(cfg.get("BACKUP_MAX_AGE_HOURS") or 30))
    backup_ok_at = _aware(backup_ok.created_at) if backup_ok else None
    heartbeat = _worker_heartbeat(cfg)
    heartbeat_at = None
    if heartbeat:
        try:
            heartbeat_at = datetime.fromisoformat(heartbeat)
        except ValueError:
            heartbeat_at = None

    problems: list[str] = []
    if events.get(EventLevel.ERROR):
        problems.append(f"{events[EventLevel.ERROR]} erros registrados nas últimas 24h (veja a lista de eventos).")
    if runs.get(RunStatus.FAILED):
        problems.append(f"{runs[RunStatus.FAILED]} consultas falharam nas últimas 24h.")
    if notifs.get(NotificationStatus.FAILED):
        problems.append(f"{notifs[NotificationStatus.FAILED]} avisos não foram entregues nas últimas 24h.")
    if overdue:
        problems.append(f"{overdue} radares atrasados: o worker ou o agendador podem estar parados.")
    if heartbeat_at is not None and now - heartbeat_at > timedelta(minutes=15):
        problems.append("O worker não dá sinal há mais de 15 minutos.")
    if backup_ok_at is None:
        problems.append("Nenhum backup registrado ainda.")
    elif now - backup_ok_at > max_age:
        problems.append(f"Último backup bem-sucedido há mais de {int(max_age.total_seconds() // 3600)} horas.")

    admins = admin_users(cfg)
    return {
        "generated_at": now.isoformat(),
        "status": "ok" if not problems else "attention",
        "problems": problems,
        "integrations": {
            "search": search_on,
            "email": channel_configured(NotificationChannel.EMAIL, cfg),
            "whatsapp": channel_configured(NotificationChannel.WHATSAPP, cfg),
            "sentry": bool(cfg.get("SENTRY_DSN")),
        },
        "worker": {
            "heartbeat_at": heartbeat_at.isoformat() if heartbeat_at else None,
            "last_run_at": _aware(last_run).isoformat() if last_run else None,
            "overdue_radars": overdue,
        },
        "last_24h": {
            "runs": sum(runs.values()),
            "runs_failed": runs.get(RunStatus.FAILED, 0),
            "runs_partial": runs.get(RunStatus.PARTIAL, 0),
            "notifications_sent": notifs.get(NotificationStatus.SENT, 0),
            "notifications_failed": notifs.get(NotificationStatus.FAILED, 0),
            "notifications_pending": notifs.get(NotificationStatus.PENDING, 0),
            "errors": events.get(EventLevel.ERROR, 0),
            "warnings": events.get(EventLevel.WARNING, 0),
        },
        "backup": {
            "last_success_at": backup_ok_at.isoformat() if backup_ok_at else None,
            "last_success": backup_ok.detail if backup_ok else None,
            "last_failure_at": _aware(backup_fail.created_at).isoformat() if backup_fail else None,
            "last_failure": backup_fail.message if backup_fail else None,
            "max_age_hours": int(max_age.total_seconds() // 3600),
        },
        "retention": {
            "last_at": _aware(retention.created_at).isoformat() if retention else None,
            "counts": retention.detail if retention else None,
            "days": {
                "observations": int(cfg.get("RETENTION_OBSERVATION_DAYS") or 90),
                "summaries": int(cfg.get("RETENTION_SUMMARY_DAYS") or 730),
                "notifications": int(cfg.get("RETENTION_NOTIFICATION_DAYS") or 365),
                "logs": int(cfg.get("RETENTION_LOG_DAYS") or 30),
            },
        },
        "alerts": {
            "recipients": len(admins),
            "interval_minutes": int(cfg.get("ADMIN_ALERT_INTERVAL_MINUTES") or 60),
        },
    }


def list_events(level: str | None = None, source: str | None = None, limit: int = 100) -> list[dict]:
    query = select(SystemEvent)
    if level in EventLevel.ALL:
        query = query.where(SystemEvent.level == level)
    if source:
        query = query.where(SystemEvent.source == source)
    rows = db.session.scalars(query.order_by(SystemEvent.id.desc()).limit(max(1, min(limit, 500))))
    return [e.to_dict() for e in rows]
