"""Monitoramento dos radares: execuções, histórico de preços, oportunidades e avisos.

Retenção (requisitos.md, seção 13, item 6):
- observações brutas: 90 dias;
- resumo diário (mínimo e mediana): 2 anos;
- notificações: 12 meses;
- execuções (logs de falha de consulta): 30 dias.
O histórico de preços não depende do usuário: ao excluir a conta ou o radar,
``radar_id`` vira NULL e a observação continua, anonimizada.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..extensions import db
from .user import utcnow


def _iso(value):
    return value.isoformat() if value else None


def _num(value):
    return float(value) if value is not None else None


class RunStatus:
    SUCCESS = "success"  # todas as consultas responderam
    PARTIAL = "partial"  # parte das consultas falhou
    FAILED = "failed"  # nenhuma consulta respondeu
    SKIPPED = "skipped"  # não consultou (sem chave, teto de gasto, datas vencidas)


class RadarRun(db.Model):
    """Uma execução de um radar (RF030/RF031)."""

    __tablename__ = "radar_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    radar_id: Mapped[int] = mapped_column(ForeignKey("radars.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default=RunStatus.SUCCESS)
    #: Consultas cobradas pela Ignav (respostas de cache não contam).
    queries: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cached_queries: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed_queries: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    offers_found: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    offers_notified: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    best_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    message: Mapped[str | None] = mapped_column(Text)
    errors: Mapped[list | None] = mapped_column(JSON)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "started_at": _iso(self.started_at),
            "finished_at": _iso(self.finished_at),
            "status": self.status,
            "queries": self.queries,
            "cached_queries": self.cached_queries,
            "failed_queries": self.failed_queries,
            "offers_found": self.offers_found,
            "offers_notified": self.offers_notified,
            "best_price": _num(self.best_price),
            "message": self.message,
        }


class PriceObservation(db.Model):
    """Menor preço em BRL de uma combinação de datas numa consulta (RF033).

    A "chave de comparação" (rota, tipo de viagem, cabine, passageiros, mala e
    faixa de antecedência) define quais observações formam a média (RN007/RN008).
    """

    __tablename__ = "price_observations"
    __table_args__ = (
        Index("ix_price_obs_compare", "comparison_key", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    radar_id: Mapped[int | None] = mapped_column(ForeignKey("radars.id", ondelete="SET NULL"), index=True)
    comparison_key: Mapped[str] = mapped_column(String(120))
    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    trip_type: Mapped[str] = mapped_column(String(16))
    departure_date: Mapped[date] = mapped_column(Date)
    return_date: Mapped[date | None] = mapped_column(Date)
    lead_band: Mapped[str] = mapped_column(String(16))
    passengers: Mapped[int] = mapped_column(Integer)
    cabin_class: Mapped[str] = mapped_column(String(20))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    carrier: Mapped[str | None] = mapped_column(String(80))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class PriceDailySummary(db.Model):
    """Resumo diário por chave de comparação, mantido por 2 anos."""

    __tablename__ = "price_daily_summaries"
    __table_args__ = (UniqueConstraint("comparison_key", "day", name="uq_price_daily_key_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    comparison_key: Mapped[str] = mapped_column(String(120), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    min_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    median_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    observations: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))


class Opportunity(db.Model):
    """Oferta aderente a um radar (RF040). Uma linha por oferta distinta (RN015)."""

    __tablename__ = "opportunities"
    __table_args__ = (UniqueConstraint("radar_id", "fingerprint", name="uq_opportunity_radar_fingerprint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    radar_id: Mapped[int] = mapped_column(ForeignKey("radars.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    departure_date: Mapped[date] = mapped_column(Date)
    return_date: Mapped[date | None] = mapped_column(Date)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    #: Categoria RN011 (excellent/great/good/regular/above) ou None sem média confiável.
    category: Mapped[str | None] = mapped_column(String(16))
    reference_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    #: Critério que tornou a oferta aderente: max_price, discount ou os dois.
    matched_by: Mapped[str] = mapped_column(String(20))
    ignav_id: Mapped[str | None] = mapped_column(String(200))
    carrier: Mapped[str | None] = mapped_column(String(80))
    stops: Mapped[int | None] = mapped_column(Integer)
    itinerary: Mapped[dict | None] = mapped_column(JSON)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_notified_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    last_notified_category: Mapped[str | None] = mapped_column(String(16))

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "departure_date": _iso(self.departure_date),
            "return_date": _iso(self.return_date),
            "price": _num(self.price),
            "currency": self.currency,
            "category": self.category,
            "reference_price": _num(self.reference_price),
            "discount_percent": _num(self.discount_percent),
            "matched_by": self.matched_by,
            "carrier": self.carrier,
            "stops": self.stops,
            "itinerary": self.itinerary,
            "first_seen_at": _iso(self.first_seen_at),
            "last_seen_at": _iso(self.last_seen_at),
            "last_notified_at": _iso(self.last_notified_at),
            "last_notified_price": _num(self.last_notified_price),
        }


class NotificationChannel:
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    ALL = (EMAIL, WHATSAPP)


class NotificationStatus:
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"  # esgotou as tentativas
    SKIPPED = "skipped"  # canal sem configuração no servidor


class Notification(db.Model):
    """Um aviso por canal (RF046). ``dedupe_key`` impede envio duplicado (RN018)."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    radar_id: Mapped[int | None] = mapped_column(ForeignKey("radars.id", ondelete="SET NULL"), index=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("radar_runs.id", ondelete="SET NULL"))
    channel: Mapped[str] = mapped_column(String(16))
    dedupe_key: Mapped[str] = mapped_column(String(120), unique=True)
    recipient: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str | None] = mapped_column(String(300))
    body_text: Mapped[str] = mapped_column(Text)
    body_html: Mapped[str | None] = mapped_column(Text)
    opportunity_ids: Mapped[list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default=NotificationStatus.PENDING, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    provider_id: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Mensagem da régua de engajamento (área admin > Notificações).
    engagement_rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("engagement_rules.id", ondelete="SET NULL"), index=True
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "radar_id": self.radar_id,
            "channel": self.channel,
            "status": self.status,
            "attempts": self.attempts,
            "subject": self.subject,
            "error": self.error,
            "created_at": _iso(self.created_at),
            "sent_at": _iso(self.sent_at),
        }
