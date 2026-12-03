"""Execução dos radares: consulta a Ignav, grava o histórico, detecta e deduplica ofertas.

Regras (requisitos.md, seção 13 e RN006-RN017):
- até RADAR_MAX_DATE_COMBINATIONS combinações de datas por execução;
- só preços em BRL entram na comparação e na média;
- média confiável = PRICE_REFERENCE_MIN_OBSERVATIONS observações em pelo menos
  PRICE_REFERENCE_MIN_DAYS dias distintos, dentro de PRICE_REFERENCE_WINDOW_DAYS dias,
  para a mesma rota, tipo de viagem, cabine, passageiros, mala e faixa de antecedência;
- oferta aderente = preço <= preço máximo OU desconto >= % do radar sobre a média confiável;
- a mesma oferta só volta a ser avisada se cair NOTIFY_MIN_PRICE_DROP_PERCENT% ou subir de categoria;
- no máximo um aviso por radar por execução, com até NOTIFY_MAX_OFFERS ofertas.
"""
from __future__ import annotations

import hashlib
import logging
import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from ..extensions import db
from ..integrations.ignav import (
    IgnavAuthError,
    IgnavError,
    IgnavNotConfiguredError,
    IgnavQuotaError,
    IgnavService,
)
from ..integrations.ignav.schemas import Itinerary
from ..models import (
    Opportunity,
    PriceDailySummary,
    PriceObservation,
    Radar,
    RadarRun,
    RadarStatus,
    RunStatus,
    TripType,
)

log = logging.getLogger(__name__)

CURRENCY = "BRL"
CATEGORIES = ("excellent", "great", "good", "regular", "above")
CATEGORY_LABELS = {
    "excellent": "Excelente",
    "great": "Ótima",
    "good": "Boa",
    "regular": "Regular",
    "above": "Acima da média",
}
CATEGORY_RANK = {"above": 0, "regular": 1, "good": 2, "great": 3, "excellent": 4}
_CENT = Decimal("0.01")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _aware(value: datetime | None) -> datetime | None:
    """SQLite devolve datas sem fuso; no Postgres já vêm com UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


# Datas ------------------------------------------------------------------------


def date_combinations(radar: Radar, today: date, limit: int) -> list[tuple[date, date | None]]:
    """Combinações (ida, volta) ainda no futuro, em ordem, limitadas a ``limit``."""
    combos: list[tuple[date, date | None]] = []
    day = max(radar.departure_start, today)
    while day <= radar.departure_end and len(combos) < limit:
        if radar.trip_type == TripType.ONE_WAY:
            combos.append((day, None))
        else:
            ret = max(radar.return_start, day)
            while ret <= radar.return_end and len(combos) < limit:
                combos.append((day, ret))
                ret += timedelta(days=1)
        day += timedelta(days=1)
    return combos


def lead_band(departure: date, today: date, bands: list[int]) -> str:
    days = max((departure - today).days, 0)
    low = 0
    for high in sorted(bands):
        if days <= high:
            return f"{low}-{high}"
        low = high + 1
    return f"{low}+"


def passengers(radar: Radar) -> int:
    return radar.adults + radar.children + radar.infants_on_lap


def comparison_key(radar: Radar, band: str) -> str:
    bag = "bag" if radar.checked_bag else "nobag"
    return (
        f"{radar.origin}-{radar.destination}|{radar.trip_type}|{radar.cabin_class}|"
        f"a{radar.adults}c{radar.children}i{radar.infants_on_lap}|{bag}|{band}"
    )


# Média e categoria -------------------------------------------------------------


@dataclass
class Reference:
    key: str
    average: Decimal | None
    observations: int
    distinct_days: int
    window_days: int
    reliable: bool

    def to_dict(self) -> dict:
        return {
            "average": float(self.average) if self.average is not None else None,
            "observations": self.observations,
            "distinct_days": self.distinct_days,
            "window_days": self.window_days,
            "reliable": self.reliable,
        }


def price_reference(key: str, now: datetime, cfg: Mapping[str, Any]) -> Reference:
    window = int(cfg["PRICE_REFERENCE_WINDOW_DAYS"])
    since = now - timedelta(days=window)
    rows = db.session.execute(
        select(PriceObservation.price, PriceObservation.observed_at).where(
            PriceObservation.comparison_key == key,
            PriceObservation.currency == CURRENCY,
            PriceObservation.observed_at >= since,
        )
    ).all()
    prices = [Decimal(r.price) for r in rows]
    days = {_aware(r.observed_at).date() for r in rows}
    reliable = len(prices) >= int(cfg["PRICE_REFERENCE_MIN_OBSERVATIONS"]) and len(days) >= int(
        cfg["PRICE_REFERENCE_MIN_DAYS"]
    )
    average = _money(sum(prices) / len(prices)) if prices else None
    return Reference(key, average, len(prices), len(days), window, reliable)


def discount_percent(price: Decimal, average: Decimal) -> Decimal:
    return ((average - price) / average * 100).quantize(_CENT, rounding=ROUND_HALF_UP)


def categorize(price: Decimal, average: Decimal | None, thresholds: list[int]) -> str | None:
    """RN011: Excelente >= 30%, Ótima >= 20%, Boa >= 10%, Regular >= 0%, senão acima da média."""
    if average is None or average <= 0:
        return None
    pct = discount_percent(price, average)
    excellent, great, good = (list(thresholds) + [30, 20, 10])[:3]
    if pct >= excellent:
        return "excellent"
    if pct >= great:
        return "great"
    if pct >= good:
        return "good"
    if pct >= 0:
        return "regular"
    return "above"


# Identificação da oferta ------------------------------------------------------


def fingerprint(radar: Radar, dep: date, ret: date | None, itinerary: Itinerary) -> str:
    """RN015: rota, datas, passageiros, voos, tarifa (cabine/mala) e fonte."""
    flights = []
    for leg in itinerary.legs:
        for seg in leg.segments:
            flights.append(f"{seg.carrier_code}{seg.flight_number}@{seg.departure.time_local}")
    raw = "|".join([
        "ignav", radar.origin, radar.destination, dep.isoformat(), ret.isoformat() if ret else "-",
        f"a{radar.adults}c{radar.children}i{radar.infants_on_lap}", radar.cabin_class,
        "bag" if radar.checked_bag else "nobag", ",".join(flights),
    ])
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


def carrier_name(itinerary: Itinerary) -> str | None:
    names = [leg.carrier for leg in itinerary.legs if leg.carrier]
    unique = list(dict.fromkeys(names))
    return " / ".join(unique)[:80] if unique else None


def max_stops(itinerary: Itinerary) -> int:
    return max((leg.stops for leg in itinerary.legs), default=0)


# Execução --------------------------------------------------------------------


@dataclass
class Candidate:
    dep: date
    ret: date | None
    itinerary: Itinerary
    price: Decimal
    reference: Reference
    category: str | None
    discount: Decimal | None
    matched_by: str
    fingerprint: str


@dataclass
class RunResult:
    run: RadarRun
    notify: list[Opportunity] = field(default_factory=list)
    references: dict[str, Reference] = field(default_factory=dict)
    #: Menor preço em BRL de cada combinação consultada (para o resumo da execução).
    prices: list[dict] = field(default_factory=list)


def monthly_query_count(now: datetime) -> int:
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return int(db.session.scalar(select(func.coalesce(func.sum(RadarRun.queries), 0)).where(RadarRun.started_at >= start)) or 0)


def budget_status(now: datetime, cfg: Mapping[str, Any]) -> dict:
    queries = monthly_query_count(now)
    spent = queries * float(cfg["IGNAV_COST_PER_1000_USD"]) / 1000
    budget = float(cfg["IGNAV_MONTHLY_BUDGET_USD"])
    percent = (spent / budget * 100) if budget > 0 else 0.0
    return {
        "queries": queries,
        "spent_usd": round(spent, 2),
        "budget_usd": budget,
        "percent": round(percent, 1),
        "alert": budget > 0 and percent >= float(cfg["IGNAV_BUDGET_ALERT_PERCENT"]),
        "exceeded": budget > 0 and spent >= budget,
    }


def _search(service: IgnavService, radar: Radar, dep: date, ret: date | None):
    filters: dict[str, Any] = {
        "adults": radar.adults,
        "children": radar.children,
        "infants_on_lap": radar.infants_on_lap,
        "cabin_class": radar.cabin_class,
    }
    if radar.max_stops is not None:
        filters["max_stops"] = radar.max_stops
    if radar.checked_bag:
        filters["checked_bags"] = 1
    if ret is None:
        return service.search_one_way(radar.origin, radar.destination, dep, **filters)
    return service.search_round_trip(radar.origin, radar.destination, dep, ret, **filters)


def _local_today(cfg: Mapping[str, Any], now: datetime) -> date:
    return now.astimezone(ZoneInfo(cfg.get("APP_TIMEZONE") or "America/Sao_Paulo")).date()


def execute_radar(radar: Radar, service: IgnavService, cfg: Mapping[str, Any], *, now: datetime | None = None,
                  billing: Any = None) -> RunResult:
    """Executa um radar e grava tudo numa transação. Não envia avisos (ver notifications.py).

    ``billing`` é o CachingIgnavClient (contadores de consultas cobradas/cache), se houver.
    """
    now = now or utcnow()
    run = RadarRun(radar_id=radar.id, started_at=now, status=RunStatus.SUCCESS, errors=[])
    db.session.add(run)
    result = RunResult(run=run)

    def finish(status: str, message: str | None = None) -> RunResult:
        run.status = status
        run.message = message
        run.finished_at = utcnow()
        if billing is not None:
            run.queries = billing.billed_queries
            run.cached_queries = billing.cached_queries
        radar.last_run_at = now
        db.session.commit()
        return result

    if radar.status != RadarStatus.ACTIVE:
        return finish(RunStatus.SKIPPED, "Radar pausado.")
    if not service.is_configured:
        return finish(RunStatus.SKIPPED, "Busca de voos indisponível: IGNAV_API_KEY não configurada.")

    budget = budget_status(now, cfg)
    if budget["exceeded"]:
        log.warning("ignav budget exceeded spent=%s budget=%s", budget["spent_usd"], budget["budget_usd"])
        return finish(RunStatus.SKIPPED, "Teto mensal de consultas atingido; execução adiada.")
    if budget["alert"]:
        log.warning("ignav budget alert percent=%s spent=%s", budget["percent"], budget["spent_usd"])

    today = _local_today(cfg, now)
    combos = date_combinations(radar, today, int(cfg["RADAR_MAX_DATE_COMBINATIONS"]))
    if not combos:
        radar.status = RadarStatus.PAUSED
        radar.next_run_at = None
        return finish(RunStatus.SKIPPED, "As datas do radar já passaram; o radar foi pausado.")

    bands = cfg["PRICE_LEAD_BANDS_DAYS"]
    thresholds = cfg["OFFER_CATEGORY_THRESHOLDS"]
    references: dict[str, Reference] = {}
    new_observations: list[PriceObservation] = []
    candidates: dict[str, Candidate] = {}
    errors: list[dict] = []
    ok_queries = 0

    for dep, ret in combos:
        band = lead_band(dep, today, bands)
        key = comparison_key(radar, band)
        if key not in references:
            # Média calculada antes de gravar as observações desta execução.
            references[key] = price_reference(key, now, cfg)
        reference = references[key]
        try:
            fares = _search(service, radar, dep, ret)
        except (IgnavNotConfiguredError, IgnavAuthError, IgnavQuotaError) as exc:
            errors.append({"departure": dep.isoformat(), "return": ret.isoformat() if ret else None, "kind": exc.kind,
                           "message": exc.message})
            run.failed_queries += 1
            break  # nada adianta tentar as outras datas
        except IgnavError as exc:
            errors.append({"departure": dep.isoformat(), "return": ret.isoformat() if ret else None, "kind": exc.kind,
                           "message": exc.message})
            run.failed_queries += 1
            continue
        ok_queries += 1

        brl = [it for it in fares.itineraries if (it.price.currency or "").upper() == CURRENCY and it.price.amount > 0]
        if not brl:
            continue
        cheapest = min(brl, key=lambda it: it.price.amount)
        result.prices.append({
            "departure": dep, "return": ret, "price": _money(cheapest.price.amount),
            "carrier": carrier_name(cheapest), "stops": max_stops(cheapest),
            "reference": reference.average if reference.reliable else None,
        })
        from_cache = billing is not None and _was_cached(billing)
        if not from_cache:
            new_observations.append(PriceObservation(
                radar_id=radar.id, comparison_key=key, origin=radar.origin, destination=radar.destination,
                trip_type=radar.trip_type, departure_date=dep, return_date=ret, lead_band=band,
                passengers=passengers(radar), cabin_class=radar.cabin_class, price=_money(cheapest.price.amount),
                currency=CURRENCY, carrier=carrier_name(cheapest), observed_at=now,
            ))
        if run.best_price is None or _money(cheapest.price.amount) < run.best_price:
            run.best_price = _money(cheapest.price.amount)

        for it in brl:
            price = _money(it.price.amount)
            by_price = radar.max_price is not None and price <= radar.max_price
            discount = discount_percent(price, reference.average) if reference.reliable and reference.average else None
            by_discount = (
                radar.discount_percent is not None and discount is not None and discount >= radar.discount_percent
            )
            if not (by_price or by_discount):
                continue
            fp = fingerprint(radar, dep, ret, it)
            current = candidates.get(fp)
            if current and current.price <= price:
                continue
            candidates[fp] = Candidate(
                dep=dep, ret=ret, itinerary=it, price=price, reference=reference,
                category=categorize(price, reference.average, thresholds) if reference.reliable else None,
                discount=discount,
                matched_by="both" if by_price and by_discount else ("max_price" if by_price else "discount"),
                fingerprint=fp,
            )

    run.errors = errors or None
    for obs in new_observations:
        db.session.add(obs)
    db.session.flush()
    _update_daily_summaries({o.comparison_key for o in new_observations}, now)

    notify: list[Opportunity] = []
    min_drop = Decimal(str(cfg["NOTIFY_MIN_PRICE_DROP_PERCENT"]))
    for cand in candidates.values():
        opp = db.session.scalar(
            select(Opportunity).where(Opportunity.radar_id == radar.id, Opportunity.fingerprint == cand.fingerprint)
        )
        if opp is None:
            opp = Opportunity(radar_id=radar.id, fingerprint=cand.fingerprint, first_seen_at=now)
            db.session.add(opp)
        opp.departure_date, opp.return_date = cand.dep, cand.ret
        opp.price, opp.currency = cand.price, CURRENCY
        opp.category = cand.category
        opp.reference_price = cand.reference.average if cand.reference.reliable else None
        opp.discount_percent = cand.discount
        opp.matched_by = cand.matched_by
        opp.ignav_id = cand.itinerary.ignav_id
        opp.carrier = carrier_name(cand.itinerary)
        opp.stops = max_stops(cand.itinerary)
        opp.itinerary = cand.itinerary.to_dict()
        opp.last_seen_at = now
        if should_notify(opp, min_drop):
            notify.append(opp)

    notify.sort(key=lambda o: o.price)
    result.notify = notify[: int(cfg["NOTIFY_MAX_OFFERS"])]
    result.references = references
    run.offers_found = len(candidates)

    if ok_queries == 0:
        status = RunStatus.FAILED
        message = errors[0]["message"] if errors else "Nenhuma consulta respondeu."
    elif errors:
        status, message = RunStatus.PARTIAL, f"{len(errors)} de {len(combos)} consultas falharam."
    else:
        status, message = RunStatus.SUCCESS, None
    return finish(status, message)


def _was_cached(billing: Any) -> bool:
    """True se a última consulta de tarifas veio do cache (o contador acabou de subir)."""
    seen = getattr(billing, "_seen_cached", 0)
    billing._seen_cached = billing.cached_queries
    return billing.cached_queries > seen


def should_notify(opp: Opportunity, min_drop_percent: Decimal) -> bool:
    if opp.last_notified_at is None or opp.last_notified_price is None:
        return True
    limit = Decimal(opp.last_notified_price) * (1 - min_drop_percent / 100)
    if opp.price <= limit:
        return True
    if opp.category and opp.last_notified_category:
        return CATEGORY_RANK.get(opp.category, -1) > CATEGORY_RANK.get(opp.last_notified_category, -1)
    return False


def _update_daily_summaries(keys: set[str], now: datetime) -> None:
    day = now.date()
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    for key in keys:
        prices = [
            Decimal(p) for p in db.session.scalars(
                select(PriceObservation.price).where(
                    PriceObservation.comparison_key == key,
                    PriceObservation.observed_at >= start,
                    PriceObservation.observed_at < end,
                )
            )
        ]
        if not prices:
            continue
        summary = db.session.scalar(
            select(PriceDailySummary).where(PriceDailySummary.comparison_key == key, PriceDailySummary.day == day)
        )
        if summary is None:
            summary = PriceDailySummary(comparison_key=key, day=day, currency=CURRENCY)
            db.session.add(summary)
        summary.min_price = min(prices)
        summary.median_price = _money(statistics.median(prices))
        summary.observations = len(prices)


def radar_reference(radar: Radar, cfg: Mapping[str, Any], now: datetime | None = None) -> Reference | None:
    """Referência da primeira data ainda válida do radar (para exibir na tela)."""
    now = now or utcnow()
    today = _local_today(cfg, now)
    combos = date_combinations(radar, today, 1)
    if not combos:
        return None
    key = comparison_key(radar, lead_band(combos[0][0], today, cfg["PRICE_LEAD_BANDS_DAYS"]))
    return price_reference(key, now, cfg)


# Retenção ------------------------------------------------------------------------


def purge_old_data(cfg: Mapping[str, Any] | None = None, now: datetime | None = None) -> dict[str, int]:
    """Seção 13, item 6. Devolve quantas linhas foram apagadas por tabela.

    As execuções (log de falhas de consulta) ficam 30 dias, mas nunca são apagadas
    antes do fim do mês corrente: o consumo mensal da Ignav é somado a partir delas.
    """
    from ..models import Notification, SystemEvent, TrackedLink

    cfg = cfg or {}
    now = now or utcnow()

    def days(name: str, default: int) -> timedelta:
        return timedelta(days=int(cfg.get(name) or default))

    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    runs_cutoff = min(now - days("RETENTION_LOG_DAYS", 30), month_start)
    counts = {}
    for model, column, cutoff in (
        (PriceObservation, PriceObservation.observed_at, now - days("RETENTION_OBSERVATION_DAYS", 90)),
        (Notification, Notification.created_at, now - days("RETENTION_NOTIFICATION_DAYS", 365)),
        (TrackedLink, TrackedLink.created_at, now - days("RETENTION_NOTIFICATION_DAYS", 365)),
        (RadarRun, RadarRun.started_at, runs_cutoff),
        (SystemEvent, SystemEvent.created_at, now - days("RETENTION_LOG_DAYS", 30)),
        # Oportunidades não vistas há 90 dias (as datas já passaram ou o voo sumiu).
        (Opportunity, Opportunity.last_seen_at, now - days("RETENTION_OPPORTUNITY_DAYS", 90)),
    ):
        counts[model.__tablename__] = db.session.query(model).filter(column < cutoff).delete(
            synchronize_session=False
        )
    counts["price_daily_summaries"] = db.session.query(PriceDailySummary).filter(
        PriceDailySummary.day < (now - days("RETENTION_SUMMARY_DAYS", 730)).date()
    ).delete(synchronize_session=False)
    db.session.commit()
    return counts
