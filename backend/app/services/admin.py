"""Área do administrador: usuários, uso, engajamento, avisos, rotas e auditoria."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select

from ..extensions import db
from ..models import (
    AdminAuditLog,
    Notification,
    NotificationStatus,
    Opportunity,
    PriceObservation,
    Radar,
    RadarRun,
    RadarStatus,
    SystemEvent,
    TrackedLink,
    User,
    UserActivityDay,
)
from .auth import is_admin, is_admin_email
from .billing import PRO_STATUSES, access_summary, effective_max_active
from .billing import admin_summary as billing_admin_summary


def _iso(value):
    return value.isoformat() if value else None


def _aware(value: datetime | None) -> datetime | None:
    # SQLite (testes) devolve datas sem fuso.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _cost(queries: int, cfg: Mapping[str, Any]) -> float:
    return round(queries * float(cfg["IGNAV_COST_PER_1000_USD"]) / 1000, 4)


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _local_today(cfg: Mapping[str, Any], now: datetime) -> date:
    return now.astimezone(ZoneInfo(cfg.get("APP_TIMEZONE") or "America/Sao_Paulo")).date()


# Auditoria --------------------------------------------------------------------

ACTION_LABELS = {
    "user.block": "Bloqueou usuário",
    "user.unblock": "Reativou usuário",
    "user.delete": "Excluiu usuário",
    "user.limit": "Mudou limite de radares",
    "user.trial": "Estendeu o teste grátis",
    "user.trial_end": "Encerrou o teste grátis",
    "user.admin": "Mudou acesso de administrador",
    "user.pause_radars": "Pausou os radares do usuário",
    "settings.update": "Mudou configurações",
    "alert.test": "Enviou alerta de teste",
    "finance.sync": "Sincronizou pagamentos com o Stripe",
    "engagement.rule_create": "Criou regra de notificação",
    "engagement.rule_update": "Mudou regra de notificação",
    "engagement.rule_delete": "Excluiu regra de notificação",
    "engagement.template_create": "Criou template de mensagem",
    "engagement.template_update": "Mudou template de mensagem",
    "engagement.template_delete": "Excluiu template de mensagem",
    "engagement.test": "Enviou teste de notificação",
    "engagement.run": "Rodou regra de notificação",
}


def audit(admin: User, action: str, target: User | None = None, detail: dict | None = None) -> None:
    db.session.add(AdminAuditLog(
        admin_id=admin.id, admin_email=admin.email, action=action,
        target_user_id=target.id if target else None,
        target_label=(f"{target.name} <{target.email}>" if target and target.name else target.email) if target else None,
        detail=detail or None,
    ))


def list_audit(limit: int = 100, action: str | None = None) -> list[dict]:
    stmt = select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc()).limit(limit)
    if action:
        stmt = stmt.where(AdminAuditLog.action == action)
    return [{**row.to_dict(), "label": ACTION_LABELS.get(row.action, row.action)} for row in db.session.scalars(stmt)]


# Uso por usuário ------------------------------------------------------------------


def _queries_by_user(since: datetime) -> dict[int, tuple[int, int]]:
    """user_id -> (consultas cobradas, execuções) desde ``since``."""
    rows = db.session.execute(
        select(Radar.user_id, func.coalesce(func.sum(RadarRun.queries), 0), func.count(RadarRun.id))
        .join(Radar, Radar.id == RadarRun.radar_id)
        .where(RadarRun.started_at >= since)
        .group_by(Radar.user_id)
    ).all()
    return {uid: (int(q), int(n)) for uid, q, n in rows}


def _radar_counts() -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = defaultdict(lambda: {"total": 0, "active": 0})
    for uid, status, n in db.session.execute(
        select(Radar.user_id, Radar.status, func.count(Radar.id)).group_by(Radar.user_id, Radar.status)
    ):
        out[uid]["total"] += n
        if status == RadarStatus.ACTIVE:
            out[uid]["active"] += n
    return out


def _notifications_by_user(since: datetime | None = None) -> dict[int, int]:
    stmt = select(Notification.user_id, func.count(Notification.id)).where(
        Notification.status == NotificationStatus.SENT
    )
    if since is not None:
        stmt = stmt.where(Notification.created_at >= since)
    return dict(db.session.execute(stmt.group_by(Notification.user_id)).all())


def _clicks_by_user() -> dict[int, int]:
    return {
        uid: int(n) for uid, n in db.session.execute(
            select(TrackedLink.user_id, func.coalesce(func.sum(TrackedLink.clicks), 0)).group_by(TrackedLink.user_id)
        )
    }


def _active_days(since: date) -> dict[int, int]:
    return dict(db.session.execute(
        select(UserActivityDay.user_id, func.count(UserActivityDay.id))
        .where(UserActivityDay.day >= since)
        .group_by(UserActivityDay.user_id)
    ).all())


def user_summary(user: User, cfg: Mapping[str, Any]) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "avatar_url": user.avatar_url,
        "is_admin": is_admin(user),
        "admin_by_env": is_admin_email(user.email),
        "is_blocked": user.is_blocked,
        "blocked_at": _iso(user.blocked_at),
        "blocked_reason": user.blocked_reason,
        "max_active_radars": user.max_active_radars,
        "effective_max_active": effective_max_active(user, cfg),
        "subscription": {**billing_admin_summary(user), "access": access_summary(user, cfg)},
        "created_at": _iso(user.created_at),
        "last_login_at": _iso(user.last_login_at),
        "last_seen_at": _iso(user.last_seen_at or user.last_login_at),
        "notify_email": user.notify_email,
        "notify_whatsapp": user.notify_whatsapp,
        "has_whatsapp": bool(user.whatsapp_phone),
    }


SORTS = {
    "last_seen": lambda r: r["last_seen_at"] or "",
    "created": lambda r: r["created_at"] or "",
    "cost": lambda r: r["usage"]["cost_month_usd"],
    "queries": lambda r: r["usage"]["queries_30d"],
    "radars": lambda r: r["radars"]["active"],
    "notifications": lambda r: r["usage"]["notifications_sent"],
    "name": lambda r: (r["name"] or r["email"]).lower(),
}


def list_users(cfg: Mapping[str, Any], *, q: str = "", status: str = "", sort: str = "last_seen",
               now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    stmt = select(User)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(func.coalesce(User.name, "")).like(like)))
    if status == "blocked":
        stmt = stmt.where(User.is_blocked.is_(True))
    elif status == "active":
        stmt = stmt.where(User.is_blocked.is_(False))
    elif status == "pro":
        stmt = stmt.where(User.subscription_status.in_(PRO_STATUSES))
    users = db.session.scalars(stmt).all()

    month = _queries_by_user(_month_start(now))
    last30 = _queries_by_user(now - timedelta(days=30))
    radars = _radar_counts()
    notifs = _notifications_by_user()
    notifs30 = _notifications_by_user(now - timedelta(days=30))
    clicks = _clicks_by_user()
    days30 = _active_days(_local_today(cfg, now) - timedelta(days=29))

    rows = []
    for u in users:
        q_month, runs_month = month.get(u.id, (0, 0))
        q_30, runs_30 = last30.get(u.id, (0, 0))
        rows.append({
            **user_summary(u, cfg),
            "radars": radars.get(u.id, {"total": 0, "active": 0}),
            "usage": {
                "queries_month": q_month,
                "runs_month": runs_month,
                "cost_month_usd": _cost(q_month, cfg),
                "queries_30d": q_30,
                "runs_30d": runs_30,
                "cost_30d_usd": _cost(q_30, cfg),
                "notifications_sent": int(notifs.get(u.id, 0)),
                "notifications_30d": int(notifs30.get(u.id, 0)),
                "clicks": clicks.get(u.id, 0),
                "active_days_30d": int(days30.get(u.id, 0)),
            },
        })
    key = SORTS.get(sort, SORTS["last_seen"])
    rows.sort(key=key, reverse=sort != "name")
    return rows


def user_detail(user: User, cfg: Mapping[str, Any], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since30 = now - timedelta(days=30)
    month_start = _month_start(now)
    radars = db.session.scalars(
        select(Radar).where(Radar.user_id == user.id).order_by(Radar.status, Radar.created_at.desc())
    ).all()
    ids = [r.id for r in radars]
    per_radar: dict[int, dict] = {}
    if ids:
        for rid, q, cached, n, last in db.session.execute(
            select(RadarRun.radar_id, func.coalesce(func.sum(RadarRun.queries), 0),
                   func.coalesce(func.sum(RadarRun.cached_queries), 0), func.count(RadarRun.id),
                   func.max(RadarRun.started_at))
            .where(RadarRun.radar_id.in_(ids), RadarRun.started_at >= since30)
            .group_by(RadarRun.radar_id)
        ):
            per_radar[rid] = {"queries_30d": int(q), "cached_30d": int(cached), "runs_30d": int(n)}
        opp = dict(db.session.execute(
            select(Opportunity.radar_id, func.count(Opportunity.id)).where(Opportunity.radar_id.in_(ids))
            .group_by(Opportunity.radar_id)
        ).all())
    else:
        opp = {}
    radar_items = []
    for r in radars:
        stats = per_radar.get(r.id, {"queries_30d": 0, "cached_30d": 0, "runs_30d": 0})
        radar_items.append({
            "id": r.id, "name": r.name, "origin": r.origin, "destination": r.destination, "trip_type": r.trip_type,
            "departure_start": _iso(r.departure_start), "departure_end": _iso(r.departure_end),
            "return_start": _iso(r.return_start), "return_end": _iso(r.return_end),
            "status": r.status, "frequency_hours": r.frequency_hours,
            "max_price": float(r.max_price) if r.max_price is not None else None,
            "discount_percent": r.discount_percent,
            "last_run_at": _iso(r.last_run_at), "created_at": _iso(r.created_at),
            "opportunities": int(opp.get(r.id, 0)),
            **stats, "cost_30d_usd": _cost(stats["queries_30d"], cfg),
        })

    month_q = _queries_by_user(month_start).get(user.id, (0, 0))
    q30 = _queries_by_user(since30).get(user.id, (0, 0))

    day_col = func.date(RadarRun.started_at)
    daily = {
        str(d): int(q) for d, q in db.session.execute(
            select(day_col, func.coalesce(func.sum(RadarRun.queries), 0))
            .join(Radar, Radar.id == RadarRun.radar_id)
            .where(Radar.user_id == user.id, RadarRun.started_at >= since30)
            .group_by(day_col)
        )
    }
    today = _local_today(cfg, now)
    active_days = {
        d.isoformat() if isinstance(d, date) else str(d)
        for d in db.session.scalars(
            select(UserActivityDay.day).where(UserActivityDay.user_id == user.id,
                                              UserActivityDay.day >= today - timedelta(days=29))
        )
    }
    days = []
    for i in range(29, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        days.append({"day": d, "queries": daily.get(d, 0), "active": d in active_days})

    notif_rows = db.session.execute(
        select(Notification.channel, Notification.status, func.count(Notification.id))
        .where(Notification.user_id == user.id).group_by(Notification.channel, Notification.status)
    ).all()
    by_channel: dict[str, dict[str, int]] = defaultdict(dict)
    for channel, status, n in notif_rows:
        by_channel[channel][status] = int(n)
    recent = db.session.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(15)
    ).all()
    links = db.session.execute(
        select(func.count(TrackedLink.id), func.coalesce(func.sum(TrackedLink.clicks), 0),
               func.count(TrackedLink.first_clicked_at), func.max(TrackedLink.last_clicked_at))
        .where(TrackedLink.user_id == user.id)
    ).one()
    audit_rows = db.session.scalars(
        select(AdminAuditLog).where(AdminAuditLog.target_user_id == user.id)
        .order_by(AdminAuditLog.created_at.desc()).limit(20)
    ).all()

    return {
        "user": {**user_summary(user, cfg), "whatsapp_phone": user.whatsapp_phone},
        "usage": {
            "queries_month": month_q[0], "runs_month": month_q[1], "cost_month_usd": _cost(month_q[0], cfg),
            "queries_30d": q30[0], "runs_30d": q30[1], "cost_30d_usd": _cost(q30[0], cfg),
            "active_days_30d": len(active_days),
            "links_sent": int(links[0]), "clicks": int(links[1]), "links_clicked": int(links[2]),
            "last_click_at": _iso(links[3]),
        },
        "days": days,
        "radars": radar_items,
        "notifications": {
            "by_channel": by_channel,
            "recent": [n.to_dict() for n in recent],
        },
        "audit": [{**a.to_dict(), "label": ACTION_LABELS.get(a.action, a.action)} for a in audit_rows],
    }


# Visão geral ------------------------------------------------------------------------


def overview(cfg: Mapping[str, Any], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    today = _local_today(cfg, now)
    since30 = now - timedelta(days=30)
    users = db.session.execute(select(User.id, User.created_at, User.last_seen_at, User.last_login_at,
                                      User.is_blocked)).all()
    total = len(users)

    def seen_within(row, days):
        seen = _aware(row.last_seen_at or row.last_login_at)
        return seen is not None and seen >= now - timedelta(days=days)

    radar_users = set(db.session.scalars(select(Radar.user_id).distinct()))
    active_radar_users = set(db.session.scalars(
        select(Radar.user_id).where(Radar.status == RadarStatus.ACTIVE).distinct()
    ))
    notified_users = set(db.session.scalars(
        select(Notification.user_id).where(Notification.status == NotificationStatus.SENT).distinct()
    ))
    clicked_users = set(db.session.scalars(
        select(TrackedLink.user_id).where(TrackedLink.clicks > 0).distinct()
    ))
    funnel = [
        {"step": "Cadastrados", "users": total},
        {"step": "Criaram radar", "users": len(radar_users)},
        {"step": "Com radar ativo", "users": len(active_radar_users)},
        {"step": "Receberam aviso", "users": len(notified_users)},
        {"step": "Clicaram no link de compra", "users": len(clicked_users)},
    ]
    pro_users = db.session.scalar(
        select(func.count(User.id)).where(User.subscription_status.in_(PRO_STATUSES))
    ) or 0
    if pro_users:
        funnel.append({"step": "Assinam o Pro", "users": pro_users})

    # Cadastros e usuários ativos por dia (30 dias, no fuso do app).
    tz = ZoneInfo(cfg.get("APP_TIMEZONE") or "America/Sao_Paulo")
    signups = Counter(
        _aware(r.created_at).astimezone(tz).date().isoformat() for r in users if r.created_at is not None
    )
    dau = {
        (d.isoformat() if isinstance(d, date) else str(d)): int(n)
        for d, n in db.session.execute(
            select(UserActivityDay.day, func.count(UserActivityDay.id))
            .where(UserActivityDay.day >= today - timedelta(days=29)).group_by(UserActivityDay.day)
        )
    }
    days = []
    for i in range(29, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        days.append({"day": d, "signups": signups.get(d, 0), "active_users": dau.get(d, 0)})

    # Custo: total do mês e os que mais consomem.
    month = _queries_by_user(_month_start(now))
    month_total = sum(q for q, _ in month.values())
    names = {u.id: u for u in db.session.scalars(select(User).where(User.id.in_(list(month) or [-1])))}
    top_cost = sorted(
        ({"user_id": uid, "email": names[uid].email if uid in names else "?",
          "name": names[uid].name if uid in names else None,
          "queries": q, "cost_usd": _cost(q, cfg),
          "share": round(q / month_total * 100, 1) if month_total else 0}
         for uid, (q, _) in month.items() if q),
        key=lambda r: r["queries"], reverse=True,
    )[:10]

    return {
        "users": {
            "total": total,
            "blocked": sum(1 for r in users if r.is_blocked),
            "new_7d": sum(1 for r in users if r.created_at and _aware(r.created_at) >= now - timedelta(days=7)),
            "new_30d": sum(1 for r in users if r.created_at and _aware(r.created_at) >= since30),
            "active_1d": sum(1 for r in users if seen_within(r, 1)),
            "active_7d": sum(1 for r in users if seen_within(r, 7)),
            "active_30d": sum(1 for r in users if seen_within(r, 30)),
        },
        "radars": {
            "total": db.session.scalar(select(func.count(Radar.id))) or 0,
            "active": db.session.scalar(select(func.count(Radar.id)).where(Radar.status == RadarStatus.ACTIVE)) or 0,
        },
        "cost": {
            "queries_month": month_total,
            "cost_month_usd": _cost(month_total, cfg),
            "avg_per_active_user_usd": _cost(month_total / len(month), cfg) if month else 0,
            "top_users": top_cost,
        },
        "subscriptions": {
            "pro": pro_users,
            "past_due": db.session.scalar(
                select(func.count(User.id)).where(User.subscription_status == "past_due")) or 0,
            "canceling": db.session.scalar(
                select(func.count(User.id)).where(User.subscription_status.in_(PRO_STATUSES),
                                                  User.subscription_cancel_at_period_end.is_(True))) or 0,
        },
        "funnel": funnel,
        "days": days,
        "routes": top_routes(cfg, now),
        "notifications": notification_stats(now),
    }


def top_routes(cfg: Mapping[str, Any], now: datetime, limit: int = 15) -> dict:
    radars = db.session.scalars(select(Radar)).all()
    q30 = {
        rid: int(q) for rid, q in db.session.execute(
            select(RadarRun.radar_id, func.coalesce(func.sum(RadarRun.queries), 0))
            .where(RadarRun.started_at >= now - timedelta(days=30)).group_by(RadarRun.radar_id)
        )
    }
    routes: dict[tuple[str, str], dict] = {}
    months: Counter = Counter()
    for r in radars:
        key = (r.origin, r.destination)
        item = routes.setdefault(key, {"origin": r.origin, "destination": r.destination, "radars": 0,
                                       "active": 0, "users": set(), "queries_30d": 0, "round_trip": 0})
        item["radars"] += 1
        item["active"] += r.status == RadarStatus.ACTIVE
        item["round_trip"] += r.trip_type == "round_trip"
        item["users"].add(r.user_id)
        item["queries_30d"] += q30.get(r.id, 0)
        months[r.departure_start.strftime("%Y-%m")] += 1
    items = sorted(routes.values(), key=lambda i: (len(i["users"]), i["radars"], i["queries_30d"]), reverse=True)
    for item in items:
        item["users"] = len(item["users"])
        item["cost_30d_usd"] = _cost(item["queries_30d"], cfg)

    # Menor preço visto nos últimos 30 dias por rota (histórico anonimizado).
    best = {
        (o, d): float(p) for o, d, p in db.session.execute(
            select(PriceObservation.origin, PriceObservation.destination, func.min(PriceObservation.price))
            .where(PriceObservation.observed_at >= now - timedelta(days=30))
            .group_by(PriceObservation.origin, PriceObservation.destination)
        )
    }
    for item in items:
        item["best_price_30d"] = best.get((item["origin"], item["destination"]))
    return {
        "routes": items[:limit],
        "departure_months": [{"month": m, "radars": n} for m, n in sorted(months.items())],
        "origins": Counter(r.origin for r in radars).most_common(8),
        "destinations": Counter(r.destination for r in radars).most_common(8),
    }


def notification_stats(now: datetime) -> dict:
    since = now - timedelta(days=30)
    rows = db.session.execute(
        select(Notification.channel, Notification.status, func.count(Notification.id))
        .where(Notification.created_at >= since).group_by(Notification.channel, Notification.status)
    ).all()
    channels: dict[str, dict[str, Any]] = {}
    for channel, status, n in rows:
        c = channels.setdefault(channel, {"sent": 0, "failed": 0, "skipped": 0, "pending": 0})
        c[status] = c.get(status, 0) + int(n)
    for c in channels.values():
        attempted = c["sent"] + c["failed"]
        c["delivery_rate"] = round(c["sent"] / attempted * 100, 1) if attempted else None
        c["total"] = sum(v for k, v in c.items() if k in ("sent", "failed", "skipped", "pending"))
    links = db.session.execute(
        select(func.count(TrackedLink.id), func.count(TrackedLink.first_clicked_at),
               func.coalesce(func.sum(TrackedLink.clicks), 0))
        .where(TrackedLink.created_at >= since)
    ).one()
    sent, clicked, clicks = int(links[0]), int(links[1]), int(links[2])
    return {
        "period_days": 30,
        "channels": channels,
        "links": {
            "sent": sent, "clicked": clicked, "clicks": clicks,
            "click_rate": round(clicked / sent * 100, 1) if sent else None,
        },
    }


# Gestão ------------------------------------------------------------------------------


def delete_user_account(user: User) -> None:
    """Apaga dados pessoais, radares e avisos. O histórico de preços fica, anonimizado."""
    radar_ids = select(Radar.id).where(Radar.user_id == user.id)
    # Explícito para não depender do ON DELETE do banco (e funcionar igual no SQLite dos testes).
    db.session.query(PriceObservation).filter(PriceObservation.radar_id.in_(radar_ids)).update(
        {PriceObservation.radar_id: None}, synchronize_session=False
    )
    db.session.query(SystemEvent).filter(SystemEvent.radar_id.in_(radar_ids)).update(
        {SystemEvent.radar_id: None}, synchronize_session=False
    )
    db.session.query(AdminAuditLog).filter(AdminAuditLog.target_user_id == user.id).update(
        {AdminAuditLog.target_user_id: None}, synchronize_session=False
    )
    db.session.query(AdminAuditLog).filter(AdminAuditLog.admin_id == user.id).update(
        {AdminAuditLog.admin_id: None}, synchronize_session=False
    )
    for model in (TrackedLink, UserActivityDay, Notification):
        db.session.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
    for model in (Opportunity, RadarRun):
        db.session.query(model).filter(model.radar_id.in_(radar_ids)).delete(synchronize_session=False)
    db.session.query(Radar).filter(Radar.user_id == user.id).delete(synchronize_session=False)
    db.session.delete(user)
