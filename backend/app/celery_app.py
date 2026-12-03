"""Instância do Celery, compartilhada pelo worker e pelo Beat.

Worker:    celery -A app.celery_app worker --loglevel=INFO
Scheduler: celery -A app.celery_app beat --loglevel=INFO
"""
from celery import Celery, Task

from . import create_app

flask_app = create_app()


class FlaskTask(Task):
    def __call__(self, *args, **kwargs):
        with flask_app.app_context():
            return self.run(*args, **kwargs)


celery = Celery(
    "radar",
    broker=flask_app.config["CELERY_BROKER_URL"],
    backend=flask_app.config["CELERY_RESULT_BACKEND"],
    task_cls=FlaskTask,
    include=["app.tasks.health"],
)
celery.conf.update(
    timezone="America/Sao_Paulo",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "heartbeat": {"task": "app.tasks.health.heartbeat", "schedule": 300.0},
    },
)
