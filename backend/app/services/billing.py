"""Assinatura do plano Pro pelo Stripe (Checkout, portal do cliente e webhooks).

Sem ``STRIPE_SECRET_KEY`` e ``STRIPE_PRICE_ID_PRO`` a assinatura fica desligada e o app
segue funcionando no plano grátis. O estado da assinatura vem sempre do Stripe: o webhook
avisa que algo mudou e buscamos a assinatura atualizada antes de gravar.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import select

from ..extensions import db
from ..models import Radar, RadarStatus, User

log = logging.getLogger(__name__)

#: Status do Stripe que liberam o plano Pro. ``past_due`` mantém o acesso enquanto o
#: Stripe tenta cobrar de novo; se desistir, a assinatura vira ``canceled``/``unpaid``.
PRO_STATUSES = ("active", "trialing", "past_due")

STATUS_LABELS = {
    "active": "Ativa",
    "trialing": "Em teste",
    "past_due": "Pagamento pendente",
    "canceled": "Cancelada",
    "unpaid": "Não paga",
    "incomplete": "Incompleta",
    "incomplete_expired": "Expirada",
    "paused": "Pausada",
}

HANDLED_EVENTS = (
    "checkout.session.completed",
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
    "invoice.payment_failed",
    "invoice.paid",
    "invoice.finalized",
    "invoice.voided",
    "invoice.marked_uncollectible",
    "charge.refunded",
)


class BillingError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "billing_error"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


# Configuração e plano -----------------------------------------------------------


def billing_enabled(cfg: Mapping[str, Any]) -> bool:
    return bool(cfg.get("STRIPE_SECRET_KEY") and cfg.get("STRIPE_PRICE_ID_PRO"))


def has_pro(user: User | None) -> bool:
    return bool(user is not None and user.subscription_status in PRO_STATUSES)


def plan_of(user: User | None) -> str:
    return "pro" if has_pro(user) else "free"


def effective_max_active(user: User | None, cfg: Mapping[str, Any]) -> int:
    """Limite de radares ativos: ficha do usuário > plano Pro > limite geral."""
    if user is not None and user.max_active_radars is not None:
        return user.max_active_radars
    free = int(cfg["RADAR_MAX_ACTIVE_PER_USER"])
    if has_pro(user):
        return max(int(cfg.get("STRIPE_PRO_MAX_ACTIVE_RADARS") or 0), free)
    return free


# Teste grátis e acesso ---------------------------------------------------------------


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def trial_days(cfg: Mapping[str, Any]) -> int:
    return max(int(cfg.get("STRIPE_TRIAL_DAYS") or 0), 0)


def start_trial(user: User, cfg: Mapping[str, Any], now: datetime | None = None) -> None:
    """Marca o fim do teste grátis no primeiro acesso (não mexe se já houver prazo)."""
    if user.trial_ends_at is None:
        user.trial_ends_at = (now or datetime.now(timezone.utc)) + timedelta(days=trial_days(cfg))


def trial_end(user: User, cfg: Mapping[str, Any]) -> datetime | None:
    if user.trial_ends_at is not None:
        return _aware(user.trial_ends_at)
    created = _aware(user.created_at)
    return created + timedelta(days=trial_days(cfg)) if created else None


def in_trial(user: User, cfg: Mapping[str, Any], now: datetime | None = None) -> bool:
    end = trial_end(user, cfg)
    return bool(end and end > (now or datetime.now(timezone.utc)))


def has_access(user: User | None, cfg: Mapping[str, Any], now: datetime | None = None) -> bool:
    """Pode usar o app: assinante, dentro do teste, administrador ou cobrança desligada."""
    from .auth import is_admin

    if user is None:
        return False
    if not billing_enabled(cfg) or has_pro(user) or is_admin(user):
        return True
    return in_trial(user, cfg, now)


def access_summary(user: User, cfg: Mapping[str, Any], now: datetime | None = None) -> dict:
    from .auth import is_admin

    now = now or datetime.now(timezone.utc)
    end = trial_end(user, cfg)
    if not billing_enabled(cfg):
        state = "open"
    elif has_pro(user):
        state = "subscribed"
    elif is_admin(user):
        state = "admin"
    elif end and end > now:
        state = "trial"
    else:
        state = "expired"
    left = (end - now).total_seconds() / 86400 if end else 0
    return {
        "has_access": state != "expired",
        "state": state,
        "trial_ends_at": _iso(end),
        "trial_days": trial_days(cfg),
        "trial_days_left": max(int(-(-left // 1)), 0),  # arredonda para cima
    }


def expired_user_ids_query(cfg: Mapping[str, Any], now: datetime):
    """Ids de quem está sem acesso (teste vencido e sem assinatura), para o worker não consultar."""
    from sqlalchemy import func, or_

    admins = [e.lower() for e in cfg.get("ADMIN_EMAILS") or []] or [""]
    created_cutoff = now - timedelta(days=trial_days(cfg))
    return (
        select(User.id)
        .where(User.is_admin.is_(False), func.lower(User.email).not_in(admins))
        .where(or_(User.subscription_status.is_(None), User.subscription_status.not_in(PRO_STATUSES)))
        .where(or_(User.trial_ends_at <= now, (User.trial_ends_at.is_(None) & (User.created_at <= created_cutoff))))
    )


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def subscription_summary(user: User, cfg: Mapping[str, Any]) -> dict:
    return {
        "enabled": billing_enabled(cfg),
        "plan": plan_of(user),
        "status": user.subscription_status,
        "status_label": STATUS_LABELS.get(user.subscription_status or "", user.subscription_status),
        "current_period_end": _iso(user.subscription_current_period_end),
        "cancel_at_period_end": bool(user.subscription_cancel_at_period_end),
        "has_customer": bool(user.stripe_customer_id),
        "access": access_summary(user, cfg),
        "max_active": effective_max_active(user, cfg),
        "free_max_active": int(cfg["RADAR_MAX_ACTIVE_PER_USER"]),
        "pro_max_active": max(int(cfg.get("STRIPE_PRO_MAX_ACTIVE_RADARS") or 0), int(cfg["RADAR_MAX_ACTIVE_PER_USER"])),
    }


def admin_summary(user: User) -> dict:
    return {
        "plan": plan_of(user),
        "status": user.subscription_status,
        "status_label": STATUS_LABELS.get(user.subscription_status or "", user.subscription_status),
        "current_period_end": _iso(user.subscription_current_period_end),
        "cancel_at_period_end": bool(user.subscription_cancel_at_period_end),
        "stripe_customer_id": user.stripe_customer_id,
        "stripe_subscription_id": user.stripe_subscription_id,
        "updated_at": _iso(user.subscription_updated_at),
        "trial_ends_at": _iso(user.trial_ends_at),
    }


# Chamadas ao Stripe (isoladas para os testes substituírem) ----------------------


def _client(cfg: Mapping[str, Any]):
    import stripe

    return stripe.StripeClient(cfg["STRIPE_SECRET_KEY"], max_network_retries=2)


def _to_dict(obj: Any) -> dict:
    if isinstance(obj, dict) and not hasattr(obj, "to_dict"):
        return obj
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return json.loads(str(obj))


def stripe_create_customer(cfg: Mapping[str, Any], params: dict) -> dict:
    return _to_dict(_client(cfg).v1.customers.create(params=params))


def stripe_create_checkout(cfg: Mapping[str, Any], params: dict) -> dict:
    return _to_dict(_client(cfg).v1.checkout.sessions.create(params=params))


def stripe_create_portal(cfg: Mapping[str, Any], params: dict) -> dict:
    return _to_dict(_client(cfg).v1.billing_portal.sessions.create(params=params))


def stripe_retrieve_subscription(cfg: Mapping[str, Any], subscription_id: str) -> dict:
    return _to_dict(_client(cfg).v1.subscriptions.retrieve(subscription_id))


def stripe_retrieve_checkout(cfg: Mapping[str, Any], session_id: str) -> dict:
    return _to_dict(_client(cfg).v1.checkout.sessions.retrieve(session_id))


def stripe_list_subscriptions(cfg: Mapping[str, Any], customer_id: str) -> list[dict]:
    result = _to_dict(_client(cfg).v1.subscriptions.list(params={"customer": customer_id, "status": "all", "limit": 10}))
    return result.get("data") or []


def verify_webhook(payload: bytes, signature: str, secret: str) -> dict:
    """Confere a assinatura do Stripe e devolve o evento como dicionário."""
    import stripe

    try:
        stripe.WebhookSignature.verify_header(payload.decode("utf-8"), signature, secret, tolerance=300)
    except (stripe.SignatureVerificationError, UnicodeDecodeError, ValueError) as exc:
        raise BillingError("Assinatura do webhook inválida.", 400, "invalid_signature") from exc
    try:
        return json.loads(payload)
    except ValueError as exc:
        raise BillingError("Corpo do webhook inválido.", 400, "invalid_payload") from exc


# Checkout e portal ---------------------------------------------------------------


def _ensure_customer(user: User, cfg: Mapping[str, Any]) -> str:
    if user.stripe_customer_id:
        return user.stripe_customer_id
    customer = stripe_create_customer(cfg, {
        "email": user.email,
        "name": user.name or user.email,
        "metadata": {"user_id": str(user.id)},
    })
    user.stripe_customer_id = customer["id"]
    db.session.commit()
    return user.stripe_customer_id


def create_checkout_url(user: User, cfg: Mapping[str, Any]) -> str:
    if not billing_enabled(cfg):
        raise BillingError("Assinaturas ainda não estão disponíveis.", 503, "billing_disabled")
    if has_pro(user):
        raise BillingError("Você já assina o Pro. Use \"Gerenciar assinatura\" para alterar.", 409, "already_subscribed")
    app_url = cfg["APP_URL"].rstrip("/")
    # O teste grátis é do app (a partir do cadastro); no Checkout a cobrança é imediata.
    subscription_data: dict[str, Any] = {"metadata": {"user_id": str(user.id)}}
    session = stripe_create_checkout(cfg, {
        "mode": "subscription",
        "customer": _ensure_customer(user, cfg),
        "client_reference_id": str(user.id),
        "line_items": [{"price": cfg["STRIPE_PRICE_ID_PRO"], "quantity": 1}],
        "payment_method_collection": "always",
        "subscription_data": subscription_data,
        "allow_promotion_codes": True,
        "locale": "pt-BR",
        "success_url": f"{app_url}/perfil?assinatura=ok&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{app_url}/perfil?assinatura=cancelada",
    })
    return session["url"]


def sync_from_stripe(user: User, cfg: Mapping[str, Any], session_id: str | None = None) -> None:
    """Busca a assinatura direto no Stripe, sem depender do webhook (volta do Checkout/portal)."""
    if not cfg.get("STRIPE_SECRET_KEY"):
        return
    sub_id = None
    if session_id:
        session = stripe_retrieve_checkout(cfg, session_id)
        customer = session.get("customer")
        customer = customer.get("id") if isinstance(customer, Mapping) else customer
        owner = (session.get("client_reference_id") or "") == str(user.id) or (
            customer and customer == user.stripe_customer_id)
        if not owner:
            raise BillingError("Esse pagamento não é desta conta.", 403, "forbidden")
        if customer and not user.stripe_customer_id:
            user.stripe_customer_id = customer
        sub = session.get("subscription")
        sub_id = sub.get("id") if isinstance(sub, Mapping) else sub
    if sub_id:
        apply_subscription(user, stripe_retrieve_subscription(cfg, sub_id), cfg)
    elif user.stripe_customer_id:
        subs = stripe_list_subscriptions(cfg, user.stripe_customer_id)
        if subs:
            # A mais relevante: uma que dá acesso; senão, a mais recente.
            subs.sort(key=lambda x: (x.get("status") in PRO_STATUSES, x.get("created") or 0), reverse=True)
            apply_subscription(user, subs[0], cfg)
    db.session.commit()


def create_portal_url(user: User, cfg: Mapping[str, Any]) -> str:
    if not cfg.get("STRIPE_SECRET_KEY"):
        raise BillingError("Assinaturas ainda não estão disponíveis.", 503, "billing_disabled")
    if not user.stripe_customer_id:
        raise BillingError("Você ainda não tem assinatura.", 404, "no_customer")
    session = stripe_create_portal(cfg, {
        "customer": user.stripe_customer_id,
        "return_url": f"{cfg['APP_URL'].rstrip('/')}/perfil?assinatura=portal",
    })
    return session["url"]


# Webhook -------------------------------------------------------------------------


def _find_user(customer_id: str | None, metadata: Mapping | None = None, reference: str | None = None) -> User | None:
    for raw in ((metadata or {}).get("user_id"), reference):
        try:
            user = db.session.get(User, int(raw)) if raw else None
        except (TypeError, ValueError):
            user = None
        if user is not None:
            return user
    if customer_id:
        return db.session.scalar(select(User).where(User.stripe_customer_id == customer_id))
    return None


def _ts(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc) if value else None
    except (TypeError, ValueError, OverflowError):
        return None


def _period_end(sub: Mapping) -> datetime | None:
    # Nas versões novas da API o fim do período fica nos itens da assinatura.
    if sub.get("current_period_end"):
        return _ts(sub["current_period_end"])
    items = ((sub.get("items") or {}).get("data")) or []
    ends = [i.get("current_period_end") for i in items if i.get("current_period_end")]
    return _ts(max(ends)) if ends else None


def apply_subscription(user: User, sub: Mapping, cfg: Mapping[str, Any]) -> None:
    """Grava no usuário o estado de uma assinatura do Stripe e ajusta os radares."""
    was_pro = has_pro(user)
    current = user.stripe_subscription_id
    status = sub.get("status")
    # Uma assinatura antiga cancelada não derruba a nova que estiver ativa.
    if current and current != sub.get("id") and has_pro(user) and status not in PRO_STATUSES:
        log.info("ignorando assinatura antiga %s do usuário %s", sub.get("id"), user.id)
        return
    customer = sub.get("customer")
    if isinstance(customer, Mapping):
        customer = customer.get("id")
    if customer and not user.stripe_customer_id:
        user.stripe_customer_id = customer
    user.stripe_subscription_id = sub.get("id")
    user.subscription_status = status
    user.subscription_current_period_end = _period_end(sub)
    user.subscription_cancel_at_period_end = bool(sub.get("cancel_at_period_end") or sub.get("cancel_at"))
    user.subscription_updated_at = datetime.now(timezone.utc)
    if sub.get("start_date"):
        user.subscription_started_at = _ts(sub["start_date"])
    ended = sub.get("ended_at") or (sub.get("canceled_at") if status in ("canceled", "incomplete_expired") else None)
    user.subscription_ended_at = _ts(ended) if status not in PRO_STATUSES else None
    if was_pro and not has_pro(user):
        pause_excess_radars(user, cfg)


def pause_excess_radars(user: User, cfg: Mapping[str, Any]) -> int:
    """Ao sair do Pro, mantém ativos só os radares mais antigos até o limite do plano grátis."""
    limit = effective_max_active(user, cfg)
    active = db.session.scalars(
        select(Radar).where(Radar.user_id == user.id, Radar.status == RadarStatus.ACTIVE)
        .order_by(Radar.created_at.asc(), Radar.id.asc())
    ).all()
    excess = active[limit:]
    for radar in excess:
        radar.status = RadarStatus.PAUSED
    if excess:
        log.info("usuário %s saiu do Pro: %d radar(es) pausado(s)", user.id, len(excess))
    return len(excess)


def handle_event(event: Mapping, cfg: Mapping[str, Any]) -> str:
    """Processa um evento do Stripe. Devolve um resumo curto para o log."""
    kind = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    if kind not in HANDLED_EVENTS:
        return f"ignorado: {kind}"

    # Pagamentos para a área financeira. Uma falha aqui não atrapalha a assinatura.
    if kind.startswith("invoice.") or kind.startswith("charge."):
        from . import finance

        try:
            if kind.startswith("invoice."):
                finance.record_invoice(obj, cfg, event_type=kind)
            else:
                finance.record_charge(obj, cfg)
            db.session.commit()
        except Exception:  # noqa: BLE001
            db.session.rollback()
            log.warning("não foi possível registrar o pagamento do evento %s", event.get("id"), exc_info=True)
        if kind.startswith("charge.") or kind in ("invoice.finalized", "invoice.voided", "invoice.marked_uncollectible"):
            return f"{kind}: pagamento registrado"

    if kind == "checkout.session.completed":
        if obj.get("mode") != "subscription" or not obj.get("subscription"):
            return "checkout sem assinatura"
        sub_id = obj["subscription"] if isinstance(obj["subscription"], str) else obj["subscription"].get("id")
        user = _find_user(obj.get("customer"), obj.get("metadata"), obj.get("client_reference_id"))
    elif kind.startswith("invoice."):
        sub_id = obj.get("subscription") or (
            ((obj.get("parent") or {}).get("subscription_details") or {}).get("subscription")
        )
        if not sub_id:
            return "fatura sem assinatura"
        user = _find_user(obj.get("customer"))
    else:
        sub_id = obj.get("id")
        user = _find_user(obj.get("customer"), obj.get("metadata"))

    if user is None:
        log.warning("evento %s %s sem usuário correspondente", kind, event.get("id"))
        return "usuário não encontrado"

    # Busca a assinatura atualizada: os eventos podem chegar fora de ordem.
    try:
        sub = stripe_retrieve_subscription(cfg, sub_id)
    except Exception:  # noqa: BLE001
        if kind.startswith("customer.subscription."):
            log.warning("não foi possível buscar a assinatura %s; usando a do evento", sub_id, exc_info=True)
            sub = obj
        else:
            raise
    apply_subscription(user, sub, cfg)
    db.session.commit()
    return f"{kind}: usuário {user.id} -> {user.subscription_status}"


# Aviso de fim do teste -------------------------------------------------------------


def trial_expired_message(user: User, cfg: Mapping[str, Any]) -> tuple[str, str]:
    link = f"{(cfg.get('APP_URL') or '').rstrip('/')}/assinar"
    first = (user.name or "").split(" ")[0]
    subject = "Seu teste grátis do Radar de Passagens acabou"
    text = (
        f"Olá{', ' + first if first else ''}! Seus {trial_days(cfg)} dias de teste grátis do Radar de Passagens acabaram "
        "e os seus radares estão parados.\n\n"
        f"Para continuar recebendo as ofertas, assine o plano Pro por este link:\n{link}\n\n"
        "Assim que o pagamento for confirmado, os radares voltam a consultar na hora."
    )
    return subject, text


def notify_expired_trials(cfg: Mapping[str, Any], now: datetime | None = None, *,
                          ignore_window: bool = False) -> list[int]:
    """Cria (uma única vez por pessoa) o aviso de fim do teste com o link de pagamento.

    O texto, o canal, o horário e o liga/desliga vêm da regra "Fim do teste grátis" da
    área admin > Notificações. Devolve os ids a enviar.
    """
    from ..models import NotificationStatus
    from .engagement import build_notification, compose, in_send_window, system_rule, targets_for

    if not billing_enabled(cfg):
        return []
    now = now or datetime.now(timezone.utc)
    rule = system_rule()
    if rule is not None and (not rule.enabled or (not ignore_window and not in_send_window(rule, cfg, now))):
        return []
    users = db.session.scalars(
        select(User).where(User.id.in_(expired_user_ids_query(cfg, now)),
                           User.trial_expired_notified_at.is_(None), User.is_blocked.is_(False))
    ).all()
    ids: list[int] = []
    for user in users:
        end = trial_end(user, cfg)
        too_old = bool(rule and rule.max_age_hours and end and now - end > timedelta(hours=rule.max_age_hours))
        if not too_old:
            if rule is not None and rule.template is not None:
                subject, text = compose(rule, user, cfg, now)
                targets = targets_for(rule.channel, user)
            else:
                subject, text = trial_expired_message(user, cfg)
                targets = targets_for("both", user)
            for channel, recipient in targets:
                notif = build_notification(rule, user, channel, recipient, subject, text,
                                           f"trial-expired:{user.id}:{channel}", cfg, now)
                db.session.add(notif)
                db.session.flush()
                if notif.status == NotificationStatus.PENDING:
                    ids.append(notif.id)
        user.trial_expired_notified_at = now
    if rule is not None:
        rule.last_run_at = now
    db.session.commit()
    if users:
        log.info("fim do teste avisado para %d usuário(s)", len(users))
    return ids
