"""Assinatura do plano Pro pelo Stripe (Checkout, portal do cliente e webhooks).

Sem ``STRIPE_SECRET_KEY`` e ``STRIPE_PRICE_ID_PRO`` a assinatura fica desligada e o app
segue funcionando no plano grátis. O estado da assinatura vem sempre do Stripe: o webhook
avisa que algo mudou e buscamos a assinatura atualizada antes de gravar.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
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


def trial_days_for(user: User, cfg: Mapping[str, Any]) -> int:
    """Teste grátis só na primeira assinatura: quem já teve uma vai direto para a cobrança."""
    if user.stripe_subscription_id:
        return 0
    return max(int(cfg.get("STRIPE_TRIAL_DAYS") or 0), 0)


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
        "trial_days": trial_days_for(user, cfg),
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
    subscription_data: dict[str, Any] = {"metadata": {"user_id": str(user.id)}}
    trial = trial_days_for(user, cfg)
    if trial:
        # O cartão é pedido já no Checkout; sem forma de pagamento no fim do teste, cancela.
        subscription_data["trial_period_days"] = trial
        subscription_data["trial_settings"] = {"end_behavior": {"missing_payment_method": "cancel"}}
    session = stripe_create_checkout(cfg, {
        "mode": "subscription",
        "customer": _ensure_customer(user, cfg),
        "client_reference_id": str(user.id),
        "line_items": [{"price": cfg["STRIPE_PRICE_ID_PRO"], "quantity": 1}],
        "payment_method_collection": "always",
        "subscription_data": subscription_data,
        "allow_promotion_codes": True,
        "locale": "pt-BR",
        "success_url": f"{app_url}/perfil?assinatura=ok",
        "cancel_url": f"{app_url}/perfil?assinatura=cancelada",
    })
    return session["url"]


def create_portal_url(user: User, cfg: Mapping[str, Any]) -> str:
    if not cfg.get("STRIPE_SECRET_KEY"):
        raise BillingError("Assinaturas ainda não estão disponíveis.", 503, "billing_disabled")
    if not user.stripe_customer_id:
        raise BillingError("Você ainda não tem assinatura.", 404, "no_customer")
    session = stripe_create_portal(cfg, {
        "customer": user.stripe_customer_id,
        "return_url": f"{cfg['APP_URL'].rstrip('/')}/perfil",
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
