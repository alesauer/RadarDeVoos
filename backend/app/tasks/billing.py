"""Tarefas da assinatura: aviso de fim do teste grátis e conferência diária dos pagamentos."""
from __future__ import annotations

from flask import current_app

from ..celery_app import celery
from ..services.billing import notify_expired_trials


@celery.task(name="app.tasks.billing.notify_expired_trials")
def notify_expired_trials_task() -> int:
    from .radars import send_notification

    ids = notify_expired_trials(current_app.config)
    for notification_id in ids:
        send_notification.delay(notification_id)
    return len(ids)


@celery.task(name="app.tasks.billing.sync_payments")
def sync_payments_task() -> dict | None:
    """Confere os pagamentos dos últimos 40 dias no Stripe (caso algum webhook tenha se perdido)."""
    from ..services.finance import sync_payments

    if not current_app.config.get("STRIPE_SECRET_KEY"):
        return None
    return sync_payments(current_app.config, days=40)
