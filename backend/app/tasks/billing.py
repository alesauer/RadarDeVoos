"""Tarefas da assinatura: aviso de fim do teste grátis com o link de pagamento."""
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
