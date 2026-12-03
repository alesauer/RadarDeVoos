from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .user import utcnow


class TripType:
    ONE_WAY = "one_way"
    ROUND_TRIP = "round_trip"
    ALL = (ONE_WAY, ROUND_TRIP)


class RadarStatus:
    ACTIVE = "active"
    PAUSED = "paused"
    ALL = (ACTIVE, PAUSED)


class Radar(db.Model):
    """Intenção de viagem monitorada (requisitos.md, 1.4 e 5.2)."""

    __tablename__ = "radars"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str | None] = mapped_column(String(120))

    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    trip_type: Mapped[str] = mapped_column(String(16))

    # Janelas de datas (inclusive). Data específica = início igual ao fim.
    departure_start: Mapped[date] = mapped_column(Date)
    departure_end: Mapped[date] = mapped_column(Date)
    return_start: Mapped[date | None] = mapped_column(Date)
    return_end: Mapped[date | None] = mapped_column(Date)

    adults: Mapped[int] = mapped_column(Integer, default=1)
    children: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    infants_on_lap: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cabin_class: Mapped[str] = mapped_column(String(20), default="economy", server_default="economy")
    max_stops: Mapped[int | None] = mapped_column(Integer)
    checked_bag: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # Critérios de preço (RF020-RF023): basta atender um dos dois.
    max_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    discount_percent: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", server_default="BRL")

    frequency_hours: Mapped[int] = mapped_column(Integer, default=12)
    status: Mapped[str] = mapped_column(String(16), default=RadarStatus.ACTIVE, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="radars")

    def to_dict(self) -> dict:
        def iso(value):
            return value.isoformat() if value else None

        return {
            "id": self.id,
            "name": self.name,
            "origin": self.origin,
            "destination": self.destination,
            "trip_type": self.trip_type,
            "departure_start": iso(self.departure_start),
            "departure_end": iso(self.departure_end),
            "return_start": iso(self.return_start),
            "return_end": iso(self.return_end),
            "adults": self.adults,
            "children": self.children,
            "infants_on_lap": self.infants_on_lap,
            "cabin_class": self.cabin_class,
            "max_stops": self.max_stops,
            "checked_bag": self.checked_bag,
            "max_price": float(self.max_price) if self.max_price is not None else None,
            "discount_percent": self.discount_percent,
            "currency": self.currency,
            "frequency_hours": self.frequency_hours,
            "status": self.status,
            "last_run_at": iso(self.last_run_at),
            "next_run_at": iso(self.next_run_at),
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
        }
