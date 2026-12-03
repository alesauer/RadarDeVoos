"""Serviço Ignav: valida critérios, chama o cliente e devolve modelos normalizados.

Uso (dentro de um app/tarefa Flask):

    from app.integrations.ignav import get_ignav_service
    result = get_ignav_service().search_round_trip("GRU", "LIS", "2027-03-10", "2027-03-24")

Rotas e tarefas do radar devem depender deste serviço, nunca do cliente HTTP.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable, Mapping

from flask import current_app

from .client import DEFAULT_BASE_URL, DEFAULT_TIMEOUT_SECONDS, IgnavClient
from .errors import IgnavNotFoundError, IgnavValidationError
from .schemas import (
    Airport,
    BookingLinksResult,
    FareSearchResult,
    parse_airport,
    parse_booking_links,
    parse_fare_search,
)

CABIN_CLASSES = ("economy", "premium_economy", "business", "first")
MAX_PASSENGERS = 9
_IATA_RE = re.compile(r"^[A-Z]{3}$")
_AIRLINE_RE = re.compile(r"^[A-Z0-9]{2}$")


class IgnavService:
    def __init__(self, client: IgnavClient, *, market: str = "BR") -> None:
        self.client = client
        self.market = (market or "BR").upper()

    @property
    def is_configured(self) -> bool:
        return self.client.is_configured

    # Aeroportos -------------------------------------------------------------

    def search_airports(self, query: str, limit: int = 10) -> list[Airport]:
        query = (query or "").strip()
        if len(query) < 2:
            raise IgnavValidationError("Digite ao menos 2 caracteres.", field="q")
        if not 1 <= int(limit) <= 20:
            raise IgnavValidationError("limit deve estar entre 1 e 20.", field="limit")
        data = self.client.search_airports(query, int(limit))
        return [parse_airport(a) for a in data or []]

    # Tarifas ------------------------------------------------------------------

    def search_one_way(self, origin: str, destination: str, departure_date: date | str, **filters: Any) -> FareSearchResult:
        payload = {
            **_route(origin, destination),
            "departure_date": _future_date(departure_date, "departure_date").isoformat(),
            **self._common(filters, allow_max_stops=True),
        }
        return parse_fare_search(self.client.one_way(payload), "one_way")

    def search_round_trip(
        self,
        origin: str,
        destination: str,
        departure_date: date | str,
        return_date: date | str,
        **filters: Any,
    ) -> FareSearchResult:
        dep = _future_date(departure_date, "departure_date")
        ret = _future_date(return_date, "return_date")
        if ret < dep:
            raise IgnavValidationError("A volta deve ser no mesmo dia ou depois da ida.", field="return_date")
        payload = {
            **_route(origin, destination),
            "departure_date": dep.isoformat(),
            "return_date": ret.isoformat(),
            **self._common(filters, allow_max_stops=True),
        }
        return parse_fare_search(self.client.round_trip(payload), "round_trip")

    def search_legs(self, legs: Iterable[Mapping[str, Any]], **filters: Any) -> FareSearchResult:
        """Busca flexível (1 ou 2 etapas ordenadas, ex.: open-jaw)."""
        legs = list(legs or [])
        if not 1 <= len(legs) <= 2:
            raise IgnavValidationError("Informe 1 ou 2 etapas.", field="legs")
        parsed, previous = [], None
        for i, leg in enumerate(legs):
            dep = _future_date(leg.get("departure_date"), f"legs[{i}].departure_date")
            if previous and dep < previous:
                raise IgnavValidationError("As etapas devem estar em ordem cronológica.", field=f"legs[{i}].departure_date")
            previous = dep
            item = {**_route(leg.get("origin"), leg.get("destination"), prefix=f"legs[{i}]."), "departure_date": dep.isoformat()}
            if leg.get("max_stops") is not None:
                item["max_stops"] = _int_range(leg["max_stops"], 0, 2, f"legs[{i}].max_stops")
            parsed.append(item)
        payload = {"legs": parsed, **self._common(filters, allow_max_stops=False)}
        return parse_fare_search(self.client.search(payload), "multi")

    # Links de compra -----------------------------------------------------------

    def get_booking_links(self, ignav_id: str) -> BookingLinksResult:
        """Links de compra para um itinerário. 404 da Ignav = nenhum link disponível."""
        ignav_id = (ignav_id or "").strip()
        if not ignav_id:
            raise IgnavValidationError("ignav_id é obrigatório.", field="ignav_id")
        try:
            data = self.client.booking_links({"ignav_id": ignav_id, "market": self.market})
        except IgnavNotFoundError:
            return BookingLinksResult(ignav_id=ignav_id, options=[])
        return parse_booking_links(data, ignav_id)

    # Validação comum ------------------------------------------------------------

    def _common(self, filters: Mapping[str, Any], *, allow_max_stops: bool) -> dict:
        allowed = {
            "adults", "children", "infants_in_seat", "infants_on_lap", "cabin_class",
            "max_stops", "max_price", "checked_bags", "carry_on_bags",
            "airlines_include", "airlines_exclude",
        }
        if not allow_max_stops:
            allowed.discard("max_stops")
        unknown = set(filters) - allowed
        if unknown:
            raise IgnavValidationError(f"Filtro não suportado: {sorted(unknown)[0]}.", field=sorted(unknown)[0])

        adults = _int_range(filters.get("adults", 1), 1, MAX_PASSENGERS, "adults")
        children = _int_range(filters.get("children", 0), 0, MAX_PASSENGERS, "children")
        in_seat = _int_range(filters.get("infants_in_seat", 0), 0, MAX_PASSENGERS, "infants_in_seat")
        on_lap = _int_range(filters.get("infants_on_lap", 0), 0, MAX_PASSENGERS, "infants_on_lap")
        if adults + children + in_seat + on_lap > MAX_PASSENGERS:
            raise IgnavValidationError(f"Máximo de {MAX_PASSENGERS} passageiros.", field="adults")
        if on_lap > adults:
            raise IgnavValidationError("Cada bebê de colo precisa de um adulto.", field="infants_on_lap")

        cabin = (filters.get("cabin_class") or "economy").lower()
        if cabin not in CABIN_CLASSES:
            raise IgnavValidationError("Classe de cabine inválida.", field="cabin_class")

        payload: dict[str, Any] = {
            "adults": adults,
            "children": children,
            "infants_in_seat": in_seat,
            "infants_on_lap": on_lap,
            "cabin_class": cabin,
            "market": self.market,
        }
        if filters.get("max_stops") is not None:
            payload["max_stops"] = _int_range(filters["max_stops"], 0, 2, "max_stops")
        if filters.get("max_price") is not None:
            payload["max_price"] = _int_range(filters["max_price"], 0, 10_000_000, "max_price")
        for bag in ("checked_bags", "carry_on_bags"):
            if filters.get(bag) is not None:
                payload[bag] = _int_range(filters[bag], 0, 9, bag)
        for key in ("airlines_include", "airlines_exclude"):
            if filters.get(key):
                codes = [str(c).strip().upper() for c in filters[key]]
                if not all(_AIRLINE_RE.match(c) for c in codes):
                    raise IgnavValidationError("Código de companhia aérea inválido.", field=key)
                payload[key] = codes
        return payload


# Helpers ----------------------------------------------------------------------


def _iata(value: Any, field: str) -> str:
    code = str(value or "").strip().upper()
    if not _IATA_RE.match(code):
        raise IgnavValidationError("Código de aeroporto inválido (use 3 letras, ex.: GRU).", field=field)
    return code


def _route(origin: Any, destination: Any, *, prefix: str = "") -> dict:
    o, d = _iata(origin, f"{prefix}origin"), _iata(destination, f"{prefix}destination")
    if o == d:
        raise IgnavValidationError("Origem e destino devem ser diferentes.", field=f"{prefix}destination")
    return {"origin": o, "destination": d}


def _future_date(value: Any, field: str) -> date:
    if isinstance(value, date):
        parsed = value
    else:
        try:
            parsed = date.fromisoformat(str(value or ""))
        except ValueError as exc:
            raise IgnavValidationError("Data inválida (use AAAA-MM-DD).", field=field) from exc
    if parsed < date.today():
        raise IgnavValidationError("A data não pode estar no passado.", field=field)
    return parsed


def _int_range(value: Any, low: int, high: int, field: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise IgnavValidationError(f"{field} deve ser um número inteiro.", field=field) from exc
    if isinstance(value, bool) or not low <= number <= high:
        raise IgnavValidationError(f"{field} deve estar entre {low} e {high}.", field=field)
    return number


# Fábrica ----------------------------------------------------------------------


def build_ignav_service(config: Mapping[str, Any]) -> IgnavService:
    client = IgnavClient(
        config.get("IGNAV_API_KEY"),
        base_url=config.get("IGNAV_API_BASE_URL") or DEFAULT_BASE_URL,
        timeout=float(config.get("IGNAV_TIMEOUT_SECONDS") or DEFAULT_TIMEOUT_SECONDS),
    )
    return IgnavService(client, market=config.get("IGNAV_MARKET") or "BR")


def get_ignav_service() -> IgnavService:
    """Instância por app Flask (reaproveita a sessão HTTP)."""
    app = current_app._get_current_object()
    service = app.extensions.get("ignav")
    if service is None:
        service = app.extensions["ignav"] = build_ignav_service(app.config)
    return service
