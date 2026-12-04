"""Pagamentos do Stripe (faturas da assinatura) para a área financeira do admin."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..extensions import db
from .user import utcnow


def _iso(value):
    if value is None:
        return None
    if value.tzinfo is None:  # SQLite devolve sem fuso; gravamos sempre em UTC
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


class PaymentStatus:
    PAID = "paid"  # fatura paga
    FAILED = "failed"  # cobrança recusada (o Stripe ainda pode tentar de novo)
    OPEN = "open"  # emitida e aguardando pagamento
    VOID = "void"  # anulada
    UNCOLLECTIBLE = "uncollectible"  # o Stripe desistiu de cobrar
    REFUNDED = "refunded"  # paga e devolvida por inteiro
    ALL = (PAID, FAILED, OPEN, VOID, UNCOLLECTIBLE, REFUNDED)


class Payment(db.Model):
    """Uma fatura do Stripe. Gravada pelo webhook e conferida pela sincronização."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    stripe_invoice_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), index=True)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(255), index=True)
    stripe_charge_id: Mapped[str | None] = mapped_column(String(255), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    customer_email: Mapped[str | None] = mapped_column(String(320))
    number: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), index=True)
    #: Motivo da fatura no Stripe: subscription_create, subscription_cycle, manual...
    billing_reason: Mapped[str | None] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3), default="brl")
    #: Valores em centavos.
    amount_due: Mapped[int] = mapped_column(Integer, default=0)
    amount_paid: Mapped[int] = mapped_column(Integer, default=0)
    amount_refunded: Mapped[int] = mapped_column(Integer, default=0)
    #: Taxa do Stripe sobre a cobrança (quando conhecida).
    fee: Mapped[int | None] = mapped_column(Integer)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    failure_message: Mapped[str | None] = mapped_column(String(500))
    hosted_invoice_url: Mapped[str | None] = mapped_column(String(1024))
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Criação da fatura no Stripe.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "invoice_id": self.stripe_invoice_id,
            "number": self.number,
            "user_id": self.user_id,
            "customer_email": self.customer_email,
            "status": self.status,
            "billing_reason": self.billing_reason,
            "currency": self.currency,
            "amount_due": self.amount_due / 100,
            "amount_paid": self.amount_paid / 100,
            "amount_refunded": self.amount_refunded / 100,
            "fee": self.fee / 100 if self.fee is not None else None,
            "net": (self.amount_paid - self.amount_refunded - (self.fee or 0)) / 100,
            "attempt_count": self.attempt_count,
            "failure_message": self.failure_message,
            "hosted_invoice_url": self.hosted_invoice_url,
            "created_at": _iso(self.created_at),
            "paid_at": _iso(self.paid_at),
            "failed_at": _iso(self.failed_at),
            "refunded_at": _iso(self.refunded_at),
        }
