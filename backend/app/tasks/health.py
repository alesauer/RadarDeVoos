import logging
from datetime import datetime, timezone

from flask import current_app

from ..celery_app import celery
from ..services.events import HEARTBEAT_KEY, create_admin_alerts, record_backup_check

log = logging.getLogger(__name__)


@celery.task(name="app.tasks.health.heartbeat")
def heartbeat() -> str:
    """Sinal de vida do worker (lido pela tela Saúde do sistema)."""
    try:
        import redis

        redis.Redis.from_url(current_app.config["REDIS_URL"], socket_timeout=2).set(
            HEARTBEAT_KEY, datetime.now(timezone.utc).isoformat(), ex=3600
        )
    except Exception:  # noqa: BLE001
        log.warning("heartbeat: não foi possível gravar no Redis")
    log.info("heartbeat ok")
    return "ok"


@celery.task(name="app.tasks.health.alert_admins")
def alert_admins() -> int:
    """Confere o backup e envia aos administradores os erros ainda não alertados."""
    from .radars import send_notification

    cfg = current_app.config
    record_backup_check(cfg)
    ids = create_admin_alerts(cfg)
    for notification_id in ids:
        send_notification.delay(notification_id)
    return len(ids)
