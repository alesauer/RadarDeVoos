"""Instância do Celery, compartilhada pelo worker e pelo Beat.

Worker:    celery -A app.celery_app worker --loglevel=INFO
Scheduler: celery -A app.celery_app beat --loglevel=INFO
"""
import logging

from celery import Celery, Task
from celery.schedules import crontab
from celery.signals import task_failure

from . import create_app

flask_app = create_app()


class FlaskTask(Task):
    def __call__(self, *args, **kwargs):
        with flask_app.app_context():
            from .services.settings import apply_settings

            apply_settings(flask_app.config)
            return self.run(*args, **kwargs)


celery = Celery(
    "radar",
    broker=flask_app.config["CELERY_BROKER_URL"],
    backend=flask_app.config["CELERY_RESULT_BACKEND"],
    task_cls=FlaskTask,
    include=["app.tasks.health", "app.tasks.radars", "app.tasks.billing", "app.tasks.engagement"],
)
celery.conf.update(
    timezone="America/Sao_Paulo",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "heartbeat": {"task": "app.tasks.health.heartbeat", "schedule": 300.0},
        # Cada radar tem sua frequência (6/12/24h); o despachante acorda a cada minuto
        # e enfileira só os que venceram (next_run_at).
        "dispatch-due-radars": {
            "task": "app.tasks.radars.dispatch_due_radars",
            "schedule": float(flask_app.config["RADAR_DISPATCH_INTERVAL_SECONDS"]),
        },
        # Fim do teste grátis: avisa com o link de pagamento (uma vez por pessoa).
        "notify-expired-trials": {"task": "app.tasks.billing.notify_expired_trials", "schedule": 900.0},
        "sync-payments": {"task": "app.tasks.billing.sync_payments", "schedule": crontab(hour=4, minute=15)},
        # Régua de engajamento (área admin > Notificações): regras ligadas, sem duplicar.
        "run-engagement-rules": {"task": "app.tasks.engagement.run_engagement_rules", "schedule": 900.0},
        "alert-admins": {"task": "app.tasks.health.alert_admins", "schedule": 300.0},
        "purge-old-data": {
            "task": "app.tasks.radars.purge_old_data",
            "schedule": crontab(hour=3, minute=30),
        },
    },
)


@task_failure.connect
def _record_task_failure(sender=None, task_id=None, exception=None, args=None, **_):
    """Toda exceção não tratada numa tarefa vira um evento (e um alerta ao administrador)."""
    from .models import EventLevel, EventSource
    from .services.events import record_event

    name = getattr(sender, "name", str(sender))
    try:
        with flask_app.app_context():
            record_event(
                EventLevel.ERROR, EventSource.TASK, f"Tarefa {name} falhou: {type(exception).__name__}: {exception}"[:1000],
                detail={"task": name, "task_id": task_id, "args": [str(a)[:100] for a in (args or [])][:5]},
            )
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("não foi possível registrar a falha da tarefa %s", name)
