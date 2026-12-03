"""Eventos do sistema: falhas de consulta, avisos, tarefas e API, backups e limpezas.

É o "log de falhas" da seção 13 (retido por 30 dias) e alimenta a tela de saúde do
administrador e os alertas enviados a ele.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from ..extensions import db
from .user import utcnow


class EventLevel:
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    ALL = (INFO, WARNING, ERROR)


class EventSource:
    RADAR_RUN = "radar_run"  # consulta à Ignav falhou (toda ou em parte)
    NOTIFICATION = "notification"  # aviso não foi entregue
    TASK = "task"  # tarefa do worker levantou exceção
    API = "api"  # erro 500 na API
    BACKUP = "backup"  # backup do banco (ok ou falha)
    RETENTION = "retention"  # limpeza de dados antigos
    ALERT = "alert"  # o próprio alerta ao administrador falhou


class SystemEvent(db.Model):
    __tablename__ = "system_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True
    )
    level: Mapped[str] = mapped_column(String(10), index=True)
    source: Mapped[str] = mapped_column(String(20), index=True)
    message: Mapped[str] = mapped_column(Text)
    detail: Mapped[dict | None] = mapped_column(JSON)
    radar_id: Mapped[int | None] = mapped_column(ForeignKey("radars.id", ondelete="SET NULL"), index=True)
    #: Quando entrou num alerta enviado ao administrador (None = ainda não alertado).
    alerted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "level": self.level,
            "source": self.source,
            "message": self.message,
            "detail": self.detail,
            "radar_id": self.radar_id,
            "alerted_at": self.alerted_at.isoformat() if self.alerted_at else None,
        }
