"""Contrato interno estável para os dados da Ignav.

As funções ``parse_*`` convertem o JSON da Ignav nesses modelos; o restante do
sistema (rotas, tarefas do radar) depende apenas destes tipos, nunca do
formato bruto do provedor. ``to_dict()`` gera o JSON que a nossa API devolve.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .errors import IgnavResponseError

PRICE_VERIFIED = "verified"


@dataclass(frozen=True)
class Airport:
    code: str
    name: str
    city: str
    country: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Price:
    amount: float
    currency: str
    status: str  # "verified" | "unverified"

    @property
    def verified(self) -> bool:
        return self.status == PRICE_VERIFIED

    def to_dict(self) -> dict:
        return {**asdict(self), "verified": self.verified}


@dataclass(frozen=True)
class FlightPoint:
    airport: str
    time_local: str
    timezone: str | None
    time_utc: str | None


@dataclass(frozen=True)
class Segment:
    carrier_code: str | None
    flight_number: str | None
    operating_carrier: str | None
    departure: FlightPoint
    arrival: FlightPoint
    duration_minutes: int | None
    aircraft: str | None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Leg:
    carrier: str | None
    duration_minutes: int | None
    segments: list[Segment]

    @property
    def origin(self) -> str | None:
        return self.segments[0].departure.airport if self.segments else None

    @property
    def destination(self) -> str | None:
        return self.segments[-1].arrival.airport if self.segments else None

    @property
    def stops(self) -> int:
        return max(len(self.segments) - 1, 0)

    def to_dict(self) -> dict:
        return {
            "origin": self.origin,
            "destination": self.destination,
            "carrier": self.carrier,
            "duration_minutes": self.duration_minutes,
            "stops": self.stops,
            "segments": [s.to_dict() for s in self.segments],
        }


@dataclass(frozen=True)
class Baggage:
    carry_on: int | None = None
    checked: int | None = None
    # Preço inclui quantas malas e com que confiabilidade (estimated/reported_included/unknown).
    priced_carry_on: int | None = None
    priced_checked: int | None = None
    pricing_status: str | None = None


@dataclass(frozen=True)
class Itinerary:
    #: Id da Ignav, necessário para pedir links de compra. Não é um id nosso.
    ignav_id: str | None
    price: Price
    #: Ordem: ida, volta (ou as etapas da busca flexível).
    legs: list[Leg]
    cabin_class: str | None = None
    has_mixed_carriers: bool | None = None
    baggage: Baggage | None = None

    def to_dict(self) -> dict:
        return {
            "ignav_id": self.ignav_id,
            "price": self.price.to_dict(),
            "legs": [leg.to_dict() for leg in self.legs],
            "cabin_class": self.cabin_class,
            "has_mixed_carriers": self.has_mixed_carriers,
            "baggage": asdict(self.baggage) if self.baggage else None,
        }


@dataclass(frozen=True)
class FareSearchResult:
    trip_type: str  # "one_way" | "round_trip" | "multi"
    #: Etapas pesquisadas: [{"origin", "destination", "departure_date"}, ...]
    legs: list[dict]
    observed_at: str | None
    itineraries: list[Itinerary] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "trip_type": self.trip_type,
            "legs": self.legs,
            "observed_at": self.observed_at,
            "itineraries": [i.to_dict() for i in self.itineraries],
        }


@dataclass(frozen=True)
class BookingLink:
    provider_name: str
    url: str
    provider_type: str | None = None  # "airline" | "third_party"
    specificity: str | None = None  # "exact_flight" | "search_results"
    fare_name: str | None = None
    price: Price | None = None

    def to_dict(self) -> dict:
        return {**asdict(self), "price": self.price.to_dict() if self.price else None}


@dataclass(frozen=True)
class BookingOption:
    #: Índices das etapas cobertas pelos links (0 = ida, 1 = volta).
    leg_indexes: list[int]
    links: list[BookingLink]

    def to_dict(self) -> dict:
        return {"leg_indexes": self.leg_indexes, "links": [link.to_dict() for link in self.links]}


@dataclass(frozen=True)
class BookingLinksResult:
    ignav_id: str
    options: list[BookingOption]
    #: Preço/itinerário confirmado pela Ignav no momento da consulta, se veio.
    itinerary: Itinerary | None = None

    @property
    def available(self) -> bool:
        return any(o.links for o in self.options)

    def to_dict(self) -> dict:
        return {
            "ignav_id": self.ignav_id,
            "available": self.available,
            "itinerary": self.itinerary.to_dict() if self.itinerary else None,
            "options": [o.to_dict() for o in self.options],
        }


# Parsers ------------------------------------------------------------------

_LEG_NAMES = {"outbound": 0, "inbound": 1}


def _require(data: Any, key: str) -> Any:
    try:
        return data[key]
    except (KeyError, TypeError) as exc:
        raise IgnavResponseError(f"Resposta da Ignav sem o campo '{key}'.") from exc


def parse_airport(data: dict) -> Airport:
    return Airport(
        code=_require(data, "code"),
        name=data.get("name") or "",
        city=data.get("city") or "",
        country=data.get("country") or "",
    )


def parse_price(data: dict) -> Price:
    return Price(
        amount=float(_require(data, "amount")),
        currency=_require(data, "currency"),
        status=data.get("status") or "unverified",
    )


def _parse_point(data: dict, prefix: str) -> FlightPoint:
    return FlightPoint(
        airport=_require(data, f"{prefix}_airport"),
        time_local=_require(data, f"{prefix}_time_local"),
        timezone=data.get(f"{prefix}_timezone"),
        time_utc=data.get(f"{prefix}_time_utc"),
    )


def parse_segment(data: dict) -> Segment:
    return Segment(
        carrier_code=data.get("marketing_carrier_code"),
        flight_number=data.get("flight_number"),
        operating_carrier=data.get("operating_carrier_name"),
        departure=_parse_point(data, "departure"),
        arrival=_parse_point(data, "arrival"),
        duration_minutes=data.get("duration_minutes"),
        aircraft=data.get("aircraft"),
    )


def parse_leg(data: dict) -> Leg:
    return Leg(
        carrier=data.get("carrier"),
        duration_minutes=data.get("duration_minutes"),
        segments=[parse_segment(s) for s in _require(data, "segments")],
    )


def _parse_baggage(data: dict) -> Baggage | None:
    bags = data.get("bags") or {}
    pricing = data.get("baggage_pricing") or {}
    if not bags and not pricing:
        return None
    return Baggage(
        carry_on=bags.get("carry_on"),
        checked=bags.get("checked"),
        priced_carry_on=pricing.get("carry_on_bags"),
        priced_checked=pricing.get("checked_bags"),
        pricing_status=pricing.get("status"),
    )


def parse_itinerary(data: dict) -> Itinerary:
    """Aceita tanto o formato ida/volta (outbound/inbound) quanto o de busca flexível (legs)."""
    if "legs" in data:
        legs = [parse_leg(leg) for leg in data["legs"] or []]
    else:
        legs = [parse_leg(_require(data, "outbound"))]
        if data.get("inbound"):
            legs.append(parse_leg(data["inbound"]))
    return Itinerary(
        ignav_id=data.get("ignav_id"),
        price=parse_price(_require(data, "price")),
        legs=legs,
        cabin_class=data.get("cabin_class"),
        has_mixed_carriers=data.get("has_mixed_carriers"),
        baggage=_parse_baggage(data),
    )


def parse_fare_search(data: dict, trip_type: str) -> FareSearchResult:
    if "legs" in data:
        legs = [
            {"origin": leg.get("origin"), "destination": leg.get("destination"), "departure_date": leg.get("departure_date")}
            for leg in data["legs"] or []
        ]
    else:
        legs = [
            {
                "origin": data.get("origin"),
                "destination": data.get("destination"),
                "departure_date": data.get("departure_date"),
            }
        ]
        if data.get("return_date"):
            legs.append(
                {
                    "origin": data.get("destination"),
                    "destination": data.get("origin"),
                    "departure_date": data.get("return_date"),
                }
            )
    return FareSearchResult(
        trip_type=trip_type,
        legs=legs,
        observed_at=data.get("observed_at"),
        itineraries=[parse_itinerary(i) for i in _require(data, "itineraries") or []],
    )


def parse_booking_link(data: dict) -> BookingLink:
    return BookingLink(
        provider_name=_require(data, "provider_name"),
        url=_require(data, "url"),
        provider_type=data.get("provider_type"),
        specificity=data.get("specificity"),
        fare_name=data.get("fare_name"),
        price=parse_price(data["price"]) if data.get("price") else None,
    )


def parse_booking_links(data: dict, ignav_id: str) -> BookingLinksResult:
    options = []
    for opt in _require(data, "booking_options") or []:
        if "leg_indexes" in opt:
            indexes = list(opt["leg_indexes"] or [])
        else:
            indexes = [_LEG_NAMES[name] for name in opt.get("legs") or [] if name in _LEG_NAMES]
        options.append(BookingOption(leg_indexes=indexes, links=[parse_booking_link(l) for l in opt.get("links") or []]))
    itinerary = data.get("itinerary")
    if itinerary:
        itinerary = parse_itinerary({**itinerary, "ignav_id": itinerary.get("ignav_id") or ignav_id})
    return BookingLinksResult(ignav_id=ignav_id, options=options, itinerary=itinerary or None)
