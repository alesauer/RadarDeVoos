"""Régua de engajamento: mensagens automáticas configuradas na área admin."""
from __future__ import annotations

from flask import current_app

from ..celery_app import celery
from ..services.engagement import run_engagement


@celery.task(name="app.tasks.engagement.run_engagement_rules")
def run_engagement_rules() -> int:
    from .radars import send_notification

    ids = run_engagement(current_app.config)
    for notification_id in ids:
        send_notification.delay(notification_id)
    return len(ids)
