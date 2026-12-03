"""Histórico de preços de um radar, para o gráfico de tendência.

Duas fontes:
- ``series``: observações do próprio radar (guardadas por 90 dias), agrupadas por dia
  no fuso do app. Para cada dia: menor preço e preço médio entre as datas consultadas.
- ``route_series``: resumo diário (mantido por 2 anos) da mesma rota e dos mesmos
  parâmetros (tipo de viagem, cabine, passageiros, mala), somando todas as faixas de
  antecedência. Serve para ver a tendência além dos 90 dias.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ..extensions import db
from ..models import PriceDailySummary, PriceObservation, Radar
from .monitoring import CURRENCY, radar_reference

ALLOWED_DAYS = (7, 30, 90, 180, 365)
DEFAULT_DAYS = 30
#: Variação abaixo disso (em %) conta como "estável".
TREND_STABLE_PERCENT = 3.0


def _round(value: Decimal | float | None) -> float | None:
    return round(float(value), 2) if value is not None else None


def route_key_prefix(radar: Radar) -> str:
    """A chave de comparação sem a faixa de antecedência (ver monitoring.comparison_key)."""
    bag = "bag" if radar.checked_bag else "nobag"
    return (
        f"{radar.origin}-{radar.destination}|{radar.trip_type}|{radar.cabin_class}|"
        f"a{radar.adults}c{radar.children}i{radar.infants_on_lap}|{bag}|"
    )


def normalize_days(raw: Any) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_DAYS
    return min(ALLOWED_DAYS, key=lambda d: abs(d - value))


def trend(points: list[float], window: int = 7) -> dict:
    """Compara a média dos últimos ``window`` pontos com a dos ``window`` anteriores."""
    if len(points) < 4:
        return {"direction": "unknown", "percent": None}
    size = min(window, len(points) // 2)
    recent = statistics.mean(points[-size:])
    before = statistics.mean(points[-2 * size:-size])
    if before <= 0:
        return {"direction": "unknown", "percent": None}
    pct = round((recent - before) / before * 100, 1)
    direction = "stable" if abs(pct) < TREND_STABLE_PERCENT else ("down" if pct < 0 else "up")
    return {"direction": direction, "percent": pct}


def radar_history(radar: Radar, cfg: Mapping[str, Any], days: int = DEFAULT_DAYS,
                  now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    tz = ZoneInfo(cfg.get("APP_TIMEZONE") or "America/Sao_Paulo")
    since = now - timedelta(days=days)

    rows = db.session.execute(
        select(PriceObservation.price, PriceObservation.observed_at).where(
            PriceObservation.radar_id == radar.id,
            PriceObservation.currency == CURRENCY,
            PriceObservation.observed_at >= since,
        )
    ).all()
    by_day: dict[date, list[Decimal]] = defaultdict(list)
    for price, observed_at in rows:
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=timezone.utc)
        by_day[observed_at.astimezone(tz).date()].append(Decimal(price))
    series = [
        {
            "day": day.isoformat(),
            "min": _round(min(prices)),
            "avg": _round(sum(prices) / len(prices)),
            "count": len(prices),
        }
        for day, prices in sorted(by_day.items())
    ]

    prefix = route_key_prefix(radar)
    summaries = db.session.execute(
        select(PriceDailySummary.day, PriceDailySummary.min_price, PriceDailySummary.median_price).where(
            PriceDailySummary.comparison_key.like(prefix.replace("%", r"\%").replace("_", r"\_") + "%", escape="\\"),
            PriceDailySummary.currency == CURRENCY,
            PriceDailySummary.day >= since.date(),
        )
    ).all()
    route_by_day: dict[date, dict[str, list[Decimal]]] = defaultdict(lambda: {"min": [], "median": []})
    for day, min_price, median_price in summaries:
        route_by_day[day]["min"].append(Decimal(min_price))
        route_by_day[day]["median"].append(Decimal(median_price))
    route_series = [
        {"day": day.isoformat(), "min": _round(min(v["min"])), "median": _round(statistics.median(v["median"]))}
        for day, v in sorted(route_by_day.items())
    ]

    mins = [p["min"] for p in series]
    all_prices = [p for prices in by_day.values() for p in prices]
    lowest = min(series, key=lambda p: p["min"]) if series else None
    highest = max(series, key=lambda p: p["min"]) if series else None
    reference = radar_reference(radar, cfg, now)
    stats = {
        "current": series[-1]["min"] if series else None,
        "current_day": series[-1]["day"] if series else None,
        "average": _round(sum(all_prices) / len(all_prices)) if all_prices else None,
        "average_of_daily_min": _round(statistics.mean(mins)) if mins else None,
        "lowest": {"price": lowest["min"], "day": lowest["day"]} if lowest else None,
        "highest": {"price": highest["min"], "day": highest["day"]} if highest else None,
        "observations": len(all_prices),
        "trend": trend(mins if len(mins) >= 4 else [p["min"] for p in route_series]),
    }
    return {
        "days": days,
        "allowed_days": list(ALLOWED_DAYS),
        "currency": CURRENCY,
        "series": series,
        "route_series": route_series,
        "stats": stats,
        "reference": reference.to_dict() if reference else None,
        "max_price": _round(radar.max_price),
    }
