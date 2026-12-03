import logging

from ..celery_app import celery

log = logging.getLogger(__name__)


@celery.task(name="app.tasks.health.heartbeat")
def heartbeat() -> str:
    """Tarefa periódica de exemplo: confirma que Beat e worker estão conectados."""
    log.info("heartbeat ok")
    return "ok"
