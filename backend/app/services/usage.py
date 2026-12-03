"""Consumo da Ignav no mês e aviso aos administradores quando chega perto do teto."""
from __future__ import annotations

import calendar
import logging
from datetime import datetime, timezone
from typing import Any, Mapping

from sqlalchemy import func, or_, select

from ..extensions import db
from ..models import Notification, NotificationChannel, NotificationStatus, RadarRun, User
from .monitoring import budget_status
from .notifications import channel_configured, enabled_channels

log = logging.getLogger(__name__)


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def usage_report(cfg: Mapping[str, Any], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    start = _month_start(now)
    status = budget_status(now, cfg)
    totals = db.session.execute(
        select(
            func.coalesce(func.sum(RadarRun.cached_queries), 0),
            func.coalesce(func.sum(RadarRun.failed_queries), 0),
            func.count(RadarRun.id),
        ).where(RadarRun.started_at >= start)
    ).one()
    day_col = func.date(RadarRun.started_at)
    daily = db.session.execute(
        select(day_col, func.coalesce(func.sum(RadarRun.queries), 0))
        .where(RadarRun.started_at >= start)
        .group_by(day_col)
        .order_by(day_col)
    ).all()
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    elapsed = max((now - start).total_seconds() / 86400, 1 / 24)
    cost = float(cfg["IGNAV_COST_PER_1000_USD"])
    projected_queries = int(status["queries"] / elapsed * days_in_month) if status["queries"] else 0
    return {
        **status,
        "month": now.strftime("%Y-%m"),
        "cached_queries": int(totals[0]),
        "failed_queries": int(totals[1]),
        "runs": int(totals[2]),
        "cost_per_1000_usd": cost,
        "alert_percent": float(cfg["IGNAV_BUDGET_ALERT_PERCENT"]),
        "projected_queries": projected_queries,
        "projected_usd": round(projected_queries * cost / 1000, 2),
        "daily": [{"day": str(d), "queries": int(q)} for d, q in daily],
    }


def _admins(cfg: Mapping[str, Any]) -> list[User]:
    emails = cfg.get("ADMIN_EMAILS") or []
    cond = User.is_admin.is_(True)
    if emails:
        cond = or_(cond, func.lower(User.email).in_(emails))
    return list(db.session.scalars(select(User).where(cond, User.notify_budget_alert.is_(True))))


def budget_alert_message(status: dict, level: int) -> tuple[str, str]:
    spent = f"US$ {status['spent_usd']:.2f}"
    budget = f"US$ {status['budget_usd']:.2f}"
    if level >= 100:
        subject = "⚠️ Teto mensal da Ignav atingido"
        text = (
            f"O consumo da Ignav chegou a {spent} de {budget} ({status['queries']} consultas). "
            "As consultas dos radares estão paradas até o próximo mês. "
            "Para retomar agora, aumente IGNAV_MONTHLY_BUDGET_USD no Dokploy."
        )
    else:
        subject = f"Consumo da Ignav em {status['percent']:.0f}% do teto"
        text = (
            f"O consumo da Ignav está em {spent} de {budget} ({status['queries']} consultas, "
            f"{status['percent']:.0f}% do teto mensal). Ao chegar em 100%, as consultas param até o próximo mês."
        )
    return subject, text


def create_budget_alerts(cfg: Mapping[str, Any], now: datetime | None = None) -> list[int]:
    """Cria (uma vez por mês e por nível) os avisos de consumo. Devolve os ids a enviar."""
    now = now or datetime.now(timezone.utc)
    status = budget_status(now, cfg)
    if status["budget_usd"] <= 0:
        return []
    levels = [lvl for lvl in (int(cfg["IGNAV_BUDGET_ALERT_PERCENT"]), 100) if status["percent"] >= lvl]
    if not levels:
        return []
    level = max(levels)  # avisa só o nível mais alto atingido
    subject, text = budget_alert_message(status, level)
    month = now.strftime("%Y-%m")
    created: list[Notification] = []
    for user in _admins(cfg):
        for channel in enabled_channels(user):
            key = f"budget:{month}:{level}:{user.id}:{channel}"
            if db.session.query(Notification.id).filter_by(dedupe_key=key).first():
                continue
            notif = Notification(
                user_id=user.id, channel=channel, dedupe_key=key,
                recipient=user.email if channel == NotificationChannel.EMAIL else user.whatsapp_phone,
                subject=subject,
                body_text=text if channel == NotificationChannel.EMAIL else f"*{subject}*\n\n{text}",
                created_at=now,
            )
            if not channel_configured(channel, cfg):
                notif.status, notif.error = NotificationStatus.SKIPPED, "Canal não configurado no servidor."
            db.session.add(notif)
            created.append(notif)
    if created:
        db.session.commit()
        log.warning("budget alert level=%s percent=%s notifications=%d", level, status["percent"], len(created))
    return [n.id for n in created if n.status == NotificationStatus.PENDING]
