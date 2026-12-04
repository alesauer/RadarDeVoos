"""Régua de engajamento: regras de mensagem automática e templates editados no admin.

Cada envio fica registrado em ``notifications`` (com ``engagement_rule_id``), usando a
mesma fila, as mesmas tentativas e a mesma proteção contra duplicidade dos avisos.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .user import utcnow


def _iso(value):
    return value.isoformat() if value else None


class EngagementTrigger:
    #: Cadastrou e não criou nenhum radar depois de ``delay_hours``.
    NO_RADAR = "no_radar"
    #: Não abre o app há ``delay_hours`` (contado do último acesso).
    INACTIVE = "inactive"
    #: Tem radares, mas nenhum ativo há ``delay_hours``.
    NO_ACTIVE_RADAR = "no_active_radar"
    #: Faltam ``delay_hours`` ou menos para o fim do teste grátis (sem assinatura).
    TRIAL_ENDING = "trial_ending"
    #: Teste grátis acabou (aviso com o link de pagamento, uma vez por pessoa).
    TRIAL_EXPIRED = "trial_expired"
    ALL = (NO_RADAR, INACTIVE, NO_ACTIVE_RADAR, TRIAL_ENDING, TRIAL_EXPIRED)


class EngagementChannel:
    WHATSAPP_OR_EMAIL = "whatsapp_or_email"  # WhatsApp se houver número; senão, e-mail
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    BOTH = "both"
    ALL = (WHATSAPP_OR_EMAIL, WHATSAPP, EMAIL, BOTH)


class MessageTemplate(db.Model):
    __tablename__ = "message_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(320))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "subject": self.subject, "body": self.body,
            "updated_at": _iso(self.updated_at), "updated_by": self.updated_by,
        }


class EngagementRule(db.Model):
    __tablename__ = "engagement_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    trigger: Mapped[str] = mapped_column(String(30), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: Quanto tempo depois do marco (cadastro, último acesso...) a regra dispara.
    delay_hours: Mapped[int] = mapped_column(Integer, default=24)
    #: Repetir a cada N horas enquanto a condição continuar (vazio = só uma vez).
    repeat_every_hours: Mapped[int | None] = mapped_column(Integer)
    #: Máximo de envios por pessoa em cada ciclo (o ciclo recomeça quando ela volta ao app).
    max_sends: Mapped[int] = mapped_column(Integer, default=1)
    #: Não mandar para quem passou do marco há mais que isso (evita disparar para contas antigas).
    max_age_hours: Mapped[int | None] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(20), default=EngagementChannel.WHATSAPP_OR_EMAIL)
    #: Janela de envio, no horário de Brasília (ex.: 9 a 21).
    send_hour_start: Mapped[int] = mapped_column(Integer, default=9)
    send_hour_end: Mapped[int] = mapped_column(Integer, default=21)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("message_templates.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(320))
    #: Quando foi ligada pela última vez.
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    template = relationship("MessageTemplate")

    @property
    def is_system(self) -> bool:
        return self.trigger == EngagementTrigger.TRIAL_EXPIRED

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "trigger": self.trigger, "enabled": self.enabled,
            "delay_hours": self.delay_hours, "repeat_every_hours": self.repeat_every_hours,
            "max_sends": self.max_sends, "max_age_hours": self.max_age_hours, "channel": self.channel,
            "send_hour_start": self.send_hour_start, "send_hour_end": self.send_hour_end,
            "template_id": self.template_id, "is_system": self.is_system,
            "updated_at": _iso(self.updated_at), "updated_by": self.updated_by,
            "enabled_at": _iso(self.enabled_at), "last_run_at": _iso(self.last_run_at),
        }
