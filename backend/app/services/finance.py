"""Gestão financeira do SaaS: pagamentos do Stripe, MRR, assinantes, conversão e margem.

Os pagamentos (faturas) chegam pelo webhook do Stripe e são conferidos pela
sincronização (botão no admin e tarefa diária), que também traz as taxas do Stripe
e os reembolsos. As métricas são calculadas com o que está no banco.
"""
from __future__ import annotations

import calendar
import csv
import io
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

from sqlalchemy import func, or_, select

from ..extensions import db
from ..models import AppSetting, Payment, PaymentStatus, RadarRun, User
from .billing import PRO_STATUSES, STATUS_LABELS, _client, _to_dict, _ts, billing_enabled, in_trial, trial_end

log = logging.getLogger(__name__)

LAST_SYNC_KEY = "_FINANCE_LAST_SYNC"
#: Assinantes que geram receita recorrente (``past_due`` ainda está sendo cobrado).
MRR_STATUSES = ("active", "past_due")
DELINQUENT_STATUSES = ("past_due", "unpaid")
ENDED_STATUSES = ("canceled", "incomplete_expired", "unpaid")

PAYMENT_STATUS_LABELS = {
    PaymentStatus.PAID: "Pago",
    PaymentStatus.FAILED: "Falhou",
    PaymentStatus.OPEN: "Em aberto",
    PaymentStatus.VOID: "Anulado",
    PaymentStatus.UNCOLLECTIBLE: "Não cobrável",
    PaymentStatus.REFUNDED: "Reembolsado",
}

REASON_LABELS = {
    "subscription_create": "Primeira cobrança",
    "subscription_cycle": "Renovação",
    "subscription_update": "Mudança de plano",
    "manual": "Manual",
}


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _iso(value: datetime | None) -> str | None:
    value = _aware(value)
    return value.isoformat() if value else None


def _id(value: Any) -> str | None:
    if isinstance(value, Mapping):
        return value.get("id")
    return value or None


def _money(cents: int | float) -> float:
    return round((cents or 0) / 100, 2)


# Chamadas ao Stripe (isoladas para os testes substituírem) --------------------------


def _list_all(fetch, params: dict, max_pages: int = 30) -> list[dict]:
    out: list[dict] = []
    params = dict(params)
    for _ in range(max_pages):
        page = _to_dict(fetch(params))
        data = page.get("data") or []
        out.extend(data)
        if not page.get("has_more") or not data:
            break
        params["starting_after"] = data[-1]["id"]
    return out


def stripe_list_invoices(cfg: Mapping[str, Any], since: int) -> list[dict]:
    client = _client(cfg)
    params = {"limit": 100, "created": {"gte": since}}
    try:
        return _list_all(lambda p: client.v1.invoices.list(params={**p, "expand": ["data.payments"]}), params)
    except Exception:  # noqa: BLE001  (versões da API sem "payments" na fatura)
        return _list_all(lambda p: client.v1.invoices.list(params=p), params)


def stripe_list_charges(cfg: Mapping[str, Any], since: int) -> list[dict]:
    client = _client(cfg)
    return _list_all(
        lambda p: client.v1.charges.list(params=p),
        {"limit": 100, "created": {"gte": since}, "expand": ["data.balance_transaction"]},
    )


def stripe_invoice_for_payment_intent(cfg: Mapping[str, Any], payment_intent: str) -> str | None:
    """Fatura paga por um PaymentIntent (nas versões novas da API a cobrança não aponta a fatura)."""
    result = _to_dict(_client(cfg).v1.invoice_payments.list(
        params={"payment": {"type": "payment_intent", "payment_intent": payment_intent}, "limit": 1}))
    data = result.get("data") or []
    return _id(data[0].get("invoice")) if data else None


# Registro dos pagamentos --------------------------------------------------------------


def _invoice_payment_intent(inv: Mapping) -> str | None:
    if inv.get("payment_intent"):
        return _id(inv["payment_intent"])
    payments = ((inv.get("payments") or {}).get("data")) or []
    for item in payments:
        payment = item.get("payment") or {}
        if payment.get("payment_intent"):
            return _id(payment["payment_intent"])
    return None


def _invoice_subscription(inv: Mapping) -> str | None:
    if inv.get("subscription"):
        return _id(inv["subscription"])
    parent = (inv.get("parent") or {}).get("subscription_details") or {}
    return _id(parent.get("subscription"))


def _find_user_id(customer: str | None, email: str | None, metadata: Mapping | None = None) -> int | None:
    raw = (metadata or {}).get("user_id")
    if raw:
        try:
            if db.session.get(User, int(raw)) is not None:
                return int(raw)
        except (TypeError, ValueError):
            pass
    if customer:
        uid = db.session.scalar(select(User.id).where(User.stripe_customer_id == customer))
        if uid:
            return uid
    return None


def record_invoice(inv: Mapping, cfg: Mapping[str, Any] | None = None, event_type: str | None = None) -> Payment | None:
    """Cria ou atualiza o pagamento a partir de uma fatura do Stripe."""
    invoice_id = inv.get("id")
    if not invoice_id:
        return None
    if inv.get("status") == "draft":
        return None
    payment = db.session.scalar(select(Payment).where(Payment.stripe_invoice_id == invoice_id))
    if payment is None:
        payment = Payment(stripe_invoice_id=invoice_id, status=PaymentStatus.OPEN, amount_refunded=0)
        db.session.add(payment)

    customer = _id(inv.get("customer"))
    meta = ((inv.get("parent") or {}).get("subscription_details") or inv.get("subscription_details") or {}).get("metadata")
    with db.session.no_autoflush:
        user_id = _find_user_id(customer, inv.get("customer_email"), meta)
    payment.stripe_customer_id = customer or payment.stripe_customer_id
    payment.stripe_subscription_id = _invoice_subscription(inv) or payment.stripe_subscription_id
    payment.stripe_payment_intent_id = _invoice_payment_intent(inv) or payment.stripe_payment_intent_id
    if inv.get("charge"):
        payment.stripe_charge_id = _id(inv["charge"])
    payment.customer_email = inv.get("customer_email") or payment.customer_email
    payment.user_id = user_id or payment.user_id
    payment.number = inv.get("number") or payment.number
    payment.billing_reason = inv.get("billing_reason") or payment.billing_reason
    payment.currency = (inv.get("currency") or payment.currency or "brl").lower()
    payment.amount_due = int(inv.get("amount_due") or inv.get("total") or 0)
    payment.amount_paid = int(inv.get("amount_paid") or 0)
    payment.attempt_count = int(inv.get("attempt_count") or 0)
    payment.hosted_invoice_url = inv.get("hosted_invoice_url") or payment.hosted_invoice_url
    payment.period_start = _ts(inv.get("period_start")) or payment.period_start
    payment.period_end = _ts(inv.get("period_end")) or payment.period_end
    payment.created_at = _ts(inv.get("created")) or payment.created_at or datetime.now(timezone.utc)
    transitions = inv.get("status_transitions") or {}

    stripe_status = inv.get("status")
    now = datetime.now(timezone.utc)
    if stripe_status == "paid":
        if payment.status != PaymentStatus.REFUNDED:
            payment.status = PaymentStatus.PAID
        payment.paid_at = _ts(transitions.get("paid_at")) or payment.paid_at or now
        payment.failure_message = None if payment.status == PaymentStatus.PAID else payment.failure_message
    elif stripe_status == "void":
        payment.status = PaymentStatus.VOID
    elif stripe_status == "uncollectible":
        payment.status = PaymentStatus.UNCOLLECTIBLE
    else:  # open
        failed = event_type == "invoice.payment_failed" or payment.status == PaymentStatus.FAILED or (
            payment.attempt_count > 0 and not inv.get("paid"))
        payment.status = PaymentStatus.FAILED if failed else PaymentStatus.OPEN
        if failed:
            payment.failed_at = payment.failed_at or now
            error = ((inv.get("last_finalization_error") or {}).get("message")
                     or ((inv.get("last_payment_error") or {}).get("message")))
            if error:
                payment.failure_message = str(error)[:500]
    if payment.amount_paid == 0 and payment.amount_due == 0 and payment.status == PaymentStatus.PAID:
        payment.fee = payment.fee or 0
    db.session.flush()
    return payment


def apply_charge(payment: Payment, charge: Mapping) -> None:
    payment.stripe_charge_id = charge.get("id") or payment.stripe_charge_id
    if charge.get("payment_intent") and not payment.stripe_payment_intent_id:
        payment.stripe_payment_intent_id = _id(charge["payment_intent"])
    balance = charge.get("balance_transaction")
    if isinstance(balance, Mapping) and balance.get("fee") is not None:
        payment.fee = int(balance["fee"])
    if charge.get("status") == "failed" and payment.status in (PaymentStatus.OPEN, PaymentStatus.FAILED):
        payment.status = PaymentStatus.FAILED
        payment.failure_message = (charge.get("failure_message") or payment.failure_message or "")[:500] or None
        payment.failed_at = payment.failed_at or _ts(charge.get("created"))
    refunded = int(charge.get("amount_refunded") or 0)
    if refunded != (payment.amount_refunded or 0):
        payment.amount_refunded = refunded
        if refunded:
            dates = [r.get("created") for r in ((charge.get("refunds") or {}).get("data") or []) if r.get("created")]
            payment.refunded_at = _ts(max(dates)) if dates else (payment.refunded_at or datetime.now(timezone.utc))
    if refunded and payment.amount_paid and refunded >= payment.amount_paid:
        payment.status = PaymentStatus.REFUNDED
    elif payment.status == PaymentStatus.REFUNDED and refunded < payment.amount_paid:
        payment.status = PaymentStatus.PAID


def _payment_for_charge(charge: Mapping, cfg: Mapping[str, Any] | None, lookup: bool = True) -> Payment | None:
    if charge.get("invoice"):
        payment = db.session.scalar(select(Payment).where(Payment.stripe_invoice_id == _id(charge["invoice"])))
        if payment:
            return payment
    if charge.get("id"):
        payment = db.session.scalar(select(Payment).where(Payment.stripe_charge_id == charge["id"]))
        if payment:
            return payment
    pi = _id(charge.get("payment_intent"))
    if not pi:
        return None
    payment = db.session.scalar(select(Payment).where(Payment.stripe_payment_intent_id == pi))
    if payment or not lookup or not cfg or not cfg.get("STRIPE_SECRET_KEY"):
        return payment
    try:
        invoice_id = stripe_invoice_for_payment_intent(cfg, pi)
    except Exception:  # noqa: BLE001
        log.info("não foi possível achar a fatura do pagamento %s", pi, exc_info=True)
        return None
    if not invoice_id:
        return None
    payment = db.session.scalar(select(Payment).where(Payment.stripe_invoice_id == invoice_id))
    if payment:
        payment.stripe_payment_intent_id = pi
    return payment


def record_charge(charge: Mapping, cfg: Mapping[str, Any] | None = None) -> Payment | None:
    """Atualiza taxa e reembolso do pagamento ligado a uma cobrança do Stripe."""
    payment = _payment_for_charge(charge, cfg)
    if payment is None:
        return None
    apply_charge(payment, charge)
    db.session.flush()
    return payment


def sync_payments(cfg: Mapping[str, Any], days: int = 400, now: datetime | None = None) -> dict:
    """Confere no Stripe as faturas e cobranças dos últimos ``days`` dias."""
    if not cfg.get("STRIPE_SECRET_KEY"):
        raise ValueError("Stripe não configurado (STRIPE_SECRET_KEY).")
    now = now or datetime.now(timezone.utc)
    since = int((now - timedelta(days=days)).timestamp())
    invoices = stripe_list_invoices(cfg, since)
    for inv in invoices:
        record_invoice(inv, cfg)
    charges = stripe_list_charges(cfg, since)
    matched = 0
    for charge in charges:
        payment = _payment_for_charge(charge, cfg)
        if payment is not None:
            apply_charge(payment, charge)
            matched += 1
    row = db.session.get(AppSetting, LAST_SYNC_KEY)
    if row is None:
        db.session.add(AppSetting(key=LAST_SYNC_KEY, value=now.isoformat(), updated_by="sync"))
    else:
        row.value = now.isoformat()
    db.session.commit()
    log.info("sincronização financeira: %d faturas, %d cobranças (%d ligadas)", len(invoices), len(charges), matched)
    return {"invoices": len(invoices), "charges": len(charges), "matched_charges": matched, "synced_at": now.isoformat()}


def last_sync() -> str | None:
    row = db.session.get(AppSetting, LAST_SYNC_KEY)
    return row.value if row else None


# Métricas --------------------------------------------------------------------------------


def _month_start(dt: datetime) -> datetime:
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _add_months(dt: datetime, n: int) -> datetime:
    y, m = divmod(dt.month - 1 + n, 12)
    return dt.replace(year=dt.year + y, month=m + 1, day=1)


def _in(value: datetime | None, start: datetime, end: datetime) -> bool:
    value = _aware(value)
    return value is not None and start <= value < end


def _queries_between(start: datetime, end: datetime) -> int:
    return int(db.session.scalar(
        select(func.coalesce(func.sum(RadarRun.queries), 0)).where(RadarRun.started_at >= start, RadarRun.started_at < end)
    ) or 0)


def _is_admin_user(user: User, cfg: Mapping[str, Any]) -> bool:
    emails = [e.lower() for e in cfg.get("ADMIN_EMAILS") or []]
    return bool(user.is_admin or (user.email or "").lower() in emails)


def _user_label(user: User | None, payment: Payment | None = None) -> dict:
    if user is None:
        return {"user_id": None, "name": None, "email": payment.customer_email if payment else None}
    return {"user_id": user.id, "name": user.name, "email": user.email}


def _payment_row(p: Payment, users: Mapping[int, User]) -> dict:
    return {
        **p.to_dict(),
        **_user_label(users.get(p.user_id) if p.user_id else None, p),
        "status_label": PAYMENT_STATUS_LABELS.get(p.status, p.status),
        "reason_label": REASON_LABELS.get(p.billing_reason or "", p.billing_reason),
    }


def _sum(payments: Iterable[Payment], field: str) -> int:
    return sum(int(getattr(p, field) or 0) for p in payments)


def finance_report(cfg: Mapping[str, Any], now: datetime | None = None, months: int = 12) -> dict:
    now = now or datetime.now(timezone.utc)
    price = float(cfg.get("PRO_PRICE_MONTHLY_BRL") or 0)
    rate = float(cfg.get("USD_BRL_RATE") or 0)
    cost_per_1000 = float(cfg["IGNAV_COST_PER_1000_USD"])

    users = list(db.session.scalars(select(User)))
    by_id = {u.id: u for u in users}
    payments = list(db.session.scalars(select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc())))
    paid = [p for p in payments if p.status in (PaymentStatus.PAID, PaymentStatus.REFUNDED) and p.amount_paid > 0]

    # Assinantes ------------------------------------------------------------------
    customers = [u for u in users if not _is_admin_user(u, cfg)]
    status_counts: dict[str, int] = {}
    for u in users:
        if u.subscription_status:
            status_counts[u.subscription_status] = status_counts.get(u.subscription_status, 0) + 1
    last_paid_by_sub: dict[str, Payment] = {}
    for p in sorted(paid, key=lambda x: _aware(x.paid_at) or _aware(x.created_at)):
        if p.stripe_subscription_id:
            last_paid_by_sub[p.stripe_subscription_id] = p
    mrr_cents = 0
    paying = [u for u in users if u.subscription_status in MRR_STATUSES]
    for u in paying:
        last = last_paid_by_sub.get(u.stripe_subscription_id or "")
        mrr_cents += last.amount_paid if last else round(price * 100)
    pro = [u for u in users if u.subscription_status in PRO_STATUSES]
    canceling = [u for u in pro if u.subscription_cancel_at_period_end]
    app_trial = [u for u in customers if u.subscription_status not in PRO_STATUSES and in_trial(u, cfg, now)]
    stripe_trial = [u for u in users if u.subscription_status == "trialing"]
    ever_subscribed = {u.id for u in users if u.stripe_subscription_id or u.subscription_started_at}
    ever_subscribed |= {p.user_id for p in paid if p.user_id}
    expired = [u for u in customers if u.subscription_status not in PRO_STATUSES and not in_trial(u, cfg, now)]
    churned = [u for u in users if u.subscription_status in ENDED_STATUSES]
    delinquent = [u for u in users if u.subscription_status in DELINQUENT_STATUSES]

    # Conversão do teste para pago (quem já terminou o teste) ----------------------
    def conversion(since: datetime | None) -> dict:
        ended = []
        for u in customers:
            end = trial_end(u, cfg)
            if end and end <= now and (since is None or end >= since):
                ended.append(u)
        converted = [u for u in ended if u.id in ever_subscribed]
        return {"trial_ended": len(ended), "converted": len(converted),
                "rate": round(len(converted) / len(ended) * 100, 1) if ended else None}

    # Mês a mês ----------------------------------------------------------------------
    this_month = _month_start(now)
    series = []
    for i in range(months - 1, -1, -1):
        start = _add_months(this_month, -i)
        end = _add_months(start, 1)
        month_paid = [p for p in paid if _in(p.paid_at, start, end)]
        refunds = sum(p.amount_refunded for p in payments if p.amount_refunded and _in(p.refunded_at or p.paid_at, start, end))
        fees = _sum(month_paid, "fee")
        gross = _sum(month_paid, "amount_paid")
        queries = _queries_between(start, min(end, now + timedelta(seconds=1)))
        ignav_usd = queries * cost_per_1000 / 1000
        ignav_brl = ignav_usd * rate
        net = gross - refunds - fees
        series.append({
            "month": start.strftime("%Y-%m"),
            "gross": _money(gross),
            "refunds": _money(refunds),
            "fees": _money(fees),
            "net": _money(net),
            "payments": len(month_paid),
            "failed": sum(1 for p in payments if p.status in (PaymentStatus.FAILED, PaymentStatus.UNCOLLECTIBLE)
                          and _in(p.failed_at or p.created_at, start, end)),
            "new_subscribers": sum(1 for u in users if _in(u.subscription_started_at, start, end)),
            "cancellations": sum(1 for u in users if _in(u.subscription_ended_at, start, end)),
            "signups": sum(1 for u in customers if _in(u.created_at, start, end)),
            "ignav_queries": queries,
            "ignav_usd": round(ignav_usd, 2),
            "ignav_brl": round(ignav_brl, 2),
            "margin": round(net / 100 - ignav_brl, 2),
        })
    current = series[-1]
    previous = series[-2] if len(series) > 1 else None
    # Projeção do custo da Ignav até o fim do mês, no ritmo atual.
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    elapsed = max((now - this_month).total_seconds() / 86400, 1 / 24)
    projected_ignav_brl = round(current["ignav_brl"] / elapsed * days_in_month, 2)

    since_30 = now - timedelta(days=30)
    ended_30 = sum(1 for u in users if _in(u.subscription_ended_at, since_30, now + timedelta(seconds=1)))
    churn_base = len(paying) + ended_30
    renewals = [u for u in pro if not u.subscription_cancel_at_period_end and u.subscription_status != "past_due"
                and _in(u.subscription_current_period_end, now, now + timedelta(days=7))]
    renewal_cents = 0
    for u in renewals:
        last = last_paid_by_sub.get(u.stripe_subscription_id or "")
        renewal_cents += last.amount_paid if last else round(price * 100)

    failed_recent = [p for p in payments if p.status in (PaymentStatus.FAILED, PaymentStatus.UNCOLLECTIBLE)
                     and _in(p.failed_at or p.created_at, since_30, now + timedelta(seconds=1))]
    last_failed_by_user: dict[int, Payment] = {}
    for p in payments:  # mais recentes primeiro
        if p.user_id and p.status in (PaymentStatus.FAILED, PaymentStatus.UNCOLLECTIBLE, PaymentStatus.OPEN):
            last_failed_by_user.setdefault(p.user_id, p)

    lifetime_gross = _sum(paid, "amount_paid")
    lifetime_refunds = _sum(payments, "amount_refunded")
    lifetime_fees = _sum(paid, "fee")
    mrr = _money(mrr_cents)
    return {
        "enabled": billing_enabled(cfg),
        "last_sync": last_sync(),
        "currency": "BRL",
        "price_brl": price,
        "usd_brl_rate": rate,
        "kpis": {
            "mrr": mrr,
            "arr": round(mrr * 12, 2),
            "arpu": round(mrr / len(paying), 2) if paying else None,
            "paying": len(paying),
            "revenue_month": current["gross"],
            "net_month": current["net"],
            "revenue_prev_month": previous["gross"] if previous else 0,
            "growth_percent": (round((current["gross"] - previous["gross"]) / previous["gross"] * 100, 1)
                               if previous and previous["gross"] else None),
            "lifetime_gross": _money(lifetime_gross),
            "lifetime_net": _money(lifetime_gross - lifetime_refunds - lifetime_fees),
            "lifetime_refunds": _money(lifetime_refunds),
            "lifetime_fees": _money(lifetime_fees),
            "churn_30d": round(ended_30 / churn_base * 100, 1) if churn_base else None,
            "cancellations_30d": ended_30,
            "renewals_7d": len(renewals),
            "renewals_7d_amount": _money(renewal_cents),
        },
        "subscribers": {
            "active": status_counts.get("active", 0),
            "pro": len(pro),
            "app_trial": len(app_trial),
            "stripe_trial": len(stripe_trial),
            "canceling": len(canceling),
            "past_due": status_counts.get("past_due", 0),
            "unpaid": status_counts.get("unpaid", 0),
            "canceled": len(churned),
            "expired_without_plan": len(expired),
            "never_subscribed_expired": sum(1 for u in expired if u.id not in ever_subscribed),
            "by_status": [
                {"status": s, "label": STATUS_LABELS.get(s, s), "users": n}
                for s, n in sorted(status_counts.items(), key=lambda kv: -kv[1])
            ],
        },
        "conversion": {"all_time": conversion(None), "last_30d": conversion(since_30)},
        "ignav": {
            "month_queries": current["ignav_queries"],
            "month_usd": current["ignav_usd"],
            "month_brl": current["ignav_brl"],
            "projected_month_brl": projected_ignav_brl,
            "cost_per_paying_brl": round(current["ignav_brl"] / len(paying), 2) if paying else None,
            "share_of_revenue": (round(current["ignav_brl"] / current["net"] * 100, 1) if current["net"] > 0 else None),
            "margin_month": current["margin"],
        },
        "months": series,
        "delinquent": [
            {
                **_user_label(u),
                "status": u.subscription_status,
                "status_label": STATUS_LABELS.get(u.subscription_status or "", u.subscription_status),
                "current_period_end": _iso(u.subscription_current_period_end),
                "last_payment": _payment_row(last_failed_by_user[u.id], by_id) if u.id in last_failed_by_user else None,
            }
            for u in delinquent
        ],
        "failed_payments": [_payment_row(p, by_id) for p in failed_recent[:50]],
        "recent_payments": [_payment_row(p, by_id) for p in payments[:20]],
    }


def list_payments(status: str | None = None, q: str | None = None, limit: int = 200) -> list[dict]:
    stmt = select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc()).limit(min(max(limit, 1), 2000))
    if status:
        stmt = stmt.where(Payment.status == status)
    if q:
        like = f"%{q.lower()}%"
        user_ids = select(User.id).where(or_(func.lower(User.email).like(like), func.lower(User.name).like(like)))
        stmt = stmt.where(or_(func.lower(Payment.customer_email).like(like), Payment.number.ilike(like),
                              Payment.user_id.in_(user_ids)))
    rows = list(db.session.scalars(stmt))
    ids = {p.user_id for p in rows if p.user_id}
    users = {u.id: u for u in db.session.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
    return [_payment_row(p, users) for p in rows]


def payments_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Data", "Pago em", "Fatura", "Cliente", "E-mail", "Situação", "Motivo", "Valor", "Pago",
                     "Reembolsado", "Taxa Stripe", "Líquido", "Tentativas", "Erro"])

    def br(value):
        return "" if value is None else f"{value:.2f}".replace(".", ",")

    for r in rows:
        writer.writerow([
            (r["created_at"] or "")[:10], (r["paid_at"] or "")[:10], r["number"] or r["invoice_id"],
            r["name"] or "", r["email"] or "", r["status_label"], r["reason_label"] or "",
            br(r["amount_due"]), br(r["amount_paid"]), br(r["amount_refunded"]), br(r["fee"]), br(r["net"]),
            r["attempt_count"], r["failure_message"] or "",
        ])
    return "﻿" + buf.getvalue()  # BOM: o Excel abre com acentos certos
