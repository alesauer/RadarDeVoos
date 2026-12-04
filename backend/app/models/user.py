from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Identificador estável da conta Google (claim `sub`). O e-mail não é chave.
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(String(1024))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Última requisição autenticada (atualizada no máximo a cada poucos minutos).
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    # Gestão pelo administrador.
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    blocked_reason: Mapped[str | None] = mapped_column(String(300))
    #: Limite de radares ativos só deste usuário (vazio = limite geral).
    max_active_radars: Mapped[int | None] = mapped_column(Integer)

    # Canais de aviso (RF042). E-mail ligado por padrão; WhatsApp exige número.
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: Número em E.164 sem o "+" (ex.: 5511987654321), como a Evolution espera.
    whatsapp_phone: Mapped[str | None] = mapped_column(String(20))
    #: Só administradores: avisar quando o consumo da Ignav chegar perto do teto mensal.
    #: Resumo no WhatsApp após cada consulta, com o menor preço de cada data, mesmo sem oferta.
    notify_whatsapp_every_run: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    notify_budget_alert: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: Só administradores: alertas de falhas (consultas, avisos, backup, erros da API).
    notify_system_alerts: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    # Assinatura (Stripe). Status como o Stripe informa: active, trialing, past_due, canceled...
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), index=True)
    subscription_status: Mapped[str | None] = mapped_column(String(30))
    subscription_current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    subscription_cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    subscription_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Início da assinatura e quando terminou (cancelada/encerrada), como o Stripe informa.
    subscription_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    subscription_ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Fim do teste grátis (definido no primeiro acesso). Depois disso, só com assinatura.
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Quando avisamos (WhatsApp/e-mail) que o teste acabou, com o link de pagamento.
    trial_expired_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    radars = relationship("Radar", back_populates="user", cascade="all, delete-orphan", passive_deletes=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "avatar_url": self.avatar_url,
            "is_admin": self.is_admin,
            "notify_email": self.notify_email,
            "notify_whatsapp": self.notify_whatsapp,
            "whatsapp_phone": self.whatsapp_phone,
            "notify_budget_alert": self.notify_budget_alert,
            "notify_whatsapp_every_run": self.notify_whatsapp_every_run,
            "notify_system_alerts": self.notify_system_alerts,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
