import json
from datetime import date, timedelta

import pytest

from app import create_app
from app.config import TestConfig
from app.integrations.ignav import (
    IgnavNotConfiguredError,
    IgnavValidationError,
    build_ignav_service,
    get_ignav_service,
)

from .conftest import BASE, ONE_WAY_RESPONSE, ROUND_TRIP_RESPONSE

FUTURE = (date.today() + timedelta(days=60)).isoformat()
LATER = (date.today() + timedelta(days=74)).isoformat()


def body(mocked, i=0):
    return json.loads(mocked.calls[i].request.body)


# Aeroportos ---------------------------------------------------------------


def test_search_airports_normalizes(mocked, service):
    mocked.get(f"{BASE}/airports", json=[{"code": "GRU", "name": "Guarulhos Intl", "city": "São Paulo", "country": "BR"}])
    [airport] = service.search_airports("  guarulhos ")
    assert airport.to_dict() == {"code": "GRU", "name": "Guarulhos Intl", "city": "São Paulo", "country": "BR"}
    assert "q=guarulhos" in mocked.calls[0].request.url


@pytest.mark.parametrize("q,limit", [("a", 10), ("", 10), ("rio", 0), ("rio", 21)])
def test_search_airports_validation(mocked, service, q, limit):
    with pytest.raises(IgnavValidationError):
        service.search_airports(q, limit)
    assert len(mocked.calls) == 0


# Só ida -------------------------------------------------------------------


def test_one_way_payload_and_normalization(mocked, service):
    mocked.post(f"{BASE}/fares/one-way", json=ONE_WAY_RESPONSE)
    result = service.search_one_way("gru", "sdu", FUTURE, adults=2, cabin_class="ECONOMY", max_stops=1, max_price=1500)

    assert body(mocked) == {
        "origin": "GRU",
        "destination": "SDU",
        "departure_date": FUTURE,
        "adults": 2,
        "children": 0,
        "infants_in_seat": 0,
        "infants_on_lap": 0,
        "cabin_class": "economy",
        "market": "BR",
        "max_stops": 1,
        "max_price": 1500,
    }

    data = result.to_dict()
    assert data["trip_type"] == "one_way"
    assert data["observed_at"] == "2026-12-03T16:00:00Z"
    assert data["legs"] == [{"origin": "GRU", "destination": "SDU", "departure_date": "2027-03-10"}]

    first, second = data["itineraries"]
    assert first["ignav_id"] == "ig_one_1"
    assert first["price"] == {"amount": 389.9, "currency": "BRL", "status": "verified", "verified": True}
    assert first["baggage"]["carry_on"] == 1 and first["baggage"]["pricing_status"] == "reported_included"
    leg = first["legs"][0]
    assert (leg["origin"], leg["destination"], leg["stops"], leg["duration_minutes"]) == ("GRU", "SDU", 0, 65)
    seg = leg["segments"][0]
    assert seg["carrier_code"] == "LA" and seg["flight_number"] == "1234"
    assert seg["departure"] == {
        "airport": "GRU",
        "time_local": "2027-03-10T08:00",
        "timezone": "America/Sao_Paulo",
        "time_utc": "2027-03-10T11:00:00Z",
    }

    # moeda preservada e preço não verificado sinalizado
    assert second["price"]["currency"] == "USD" and second["price"]["verified"] is False
    assert second["legs"][0]["stops"] == 1
    assert second["baggage"] is None


# Ida e volta --------------------------------------------------------------


def test_round_trip(mocked, service):
    mocked.post(f"{BASE}/fares/round-trip", json=ROUND_TRIP_RESPONSE)
    result = service.search_round_trip("GRU", "LIS", FUTURE, LATER)
    assert body(mocked)["return_date"] == LATER
    data = result.to_dict()
    assert data["trip_type"] == "round_trip"
    assert [l["origin"] for l in data["legs"]] == ["GRU", "LIS"]
    itin = data["itineraries"][0]
    assert [l["destination"] for l in itin["legs"]] == ["LIS", "GRU"]
    assert itin["ignav_id"] == "ig_rt_1"


def test_round_trip_return_before_departure(mocked, service):
    with pytest.raises(IgnavValidationError) as info:
        service.search_round_trip("GRU", "LIS", LATER, FUTURE)
    assert info.value.field == "return_date"
    assert len(mocked.calls) == 0


# Busca flexível -----------------------------------------------------------


def test_search_legs(mocked, service):
    mocked.post(
        f"{BASE}/fares/search",
        json={
            "legs": [
                {"origin": "GRU", "destination": "LIS", "departure_date": FUTURE},
                {"origin": "MAD", "destination": "GRU", "departure_date": LATER},
            ],
            "observed_at": None,
            "itineraries": [
                {
                    "price": {"amount": 5000, "currency": "BRL", "status": "verified"},
                    "legs": [
                        {"carrier": "TAP", "duration_minutes": 600, "segments": []},
                        {"carrier": "Iberia", "duration_minutes": 700, "segments": []},
                    ],
                    "ignav_id": "ig_multi",
                }
            ],
        },
    )
    result = service.search_legs(
        [
            {"origin": "GRU", "destination": "LIS", "departure_date": FUTURE, "max_stops": 0},
            {"origin": "MAD", "destination": "GRU", "departure_date": LATER},
        ]
    )
    sent = body(mocked)
    assert sent["legs"][0]["max_stops"] == 0 and "max_stops" not in sent
    assert result.trip_type == "multi" and len(result.itineraries[0].legs) == 2


def test_search_legs_must_be_ordered(service):
    with pytest.raises(IgnavValidationError):
        service.search_legs(
            [
                {"origin": "GRU", "destination": "LIS", "departure_date": LATER},
                {"origin": "LIS", "destination": "GRU", "departure_date": FUTURE},
            ]
        )


# Validação ----------------------------------------------------------------


@pytest.mark.parametrize(
    "args,kwargs,field",
    [
        (("GR", "SDU", FUTURE), {}, "origin"),
        (("GRU", "GRU", FUTURE), {}, "destination"),
        (("GRU", "SDU", "10/03/2027"), {}, "departure_date"),
        (("GRU", "SDU", (date.today() - timedelta(days=1)).isoformat()), {}, "departure_date"),
        (("GRU", "SDU", FUTURE), {"adults": 0}, "adults"),
        (("GRU", "SDU", FUTURE), {"adults": 5, "children": 5}, "adults"),
        (("GRU", "SDU", FUTURE), {"infants_on_lap": 2}, "infants_on_lap"),
        (("GRU", "SDU", FUTURE), {"cabin_class": "luxo"}, "cabin_class"),
        (("GRU", "SDU", FUTURE), {"max_stops": 3}, "max_stops"),
        (("GRU", "SDU", FUTURE), {"airlines_include": ["LATAM"]}, "airlines_include"),
        (("GRU", "SDU", FUTURE), {"foo": 1}, "foo"),
    ],
)
def test_one_way_validation(mocked, service, args, kwargs, field):
    with pytest.raises(IgnavValidationError) as info:
        service.search_one_way(*args, **kwargs)
    assert info.value.field == field
    assert len(mocked.calls) == 0


# Links de compra ----------------------------------------------------------


def test_booking_links_one_way_format(mocked, service):
    mocked.post(
        f"{BASE}/fares/booking-links",
        json={
            "itinerary": ROUND_TRIP_RESPONSE["itineraries"][0] | {"ignav_id": None},
            "booking_options": [
                {
                    "legs": ["outbound", "inbound"],
                    "links": [
                        {
                            "provider_name": "TAP Air Portugal",
                            "provider_type": "airline",
                            "specificity": "exact_flight",
                            "price": {"amount": 4300, "currency": "BRL", "status": "verified"},
                            "url": "https://www.flytap.com/x",
                        }
                    ],
                }
            ],
        },
    )
    result = service.get_booking_links("ig_rt_1")
    assert body(mocked) == {"ignav_id": "ig_rt_1", "market": "BR"}
    data = result.to_dict()
    assert data["available"] is True
    assert data["options"][0]["leg_indexes"] == [0, 1]
    link = data["options"][0]["links"][0]
    assert link["url"] == "https://www.flytap.com/x" and link["price"]["amount"] == 4300
    assert data["itinerary"]["ignav_id"] == "ig_rt_1"


def test_booking_links_search_format(mocked, service):
    mocked.post(
        f"{BASE}/fares/booking-links",
        json={
            "itinerary": {"price": {"amount": 1, "currency": "BRL", "status": "verified"}, "legs": []},
            "booking_options": [{"leg_indexes": [1], "links": [{"provider_name": "Iberia", "url": "https://iberia.com"}]}],
        },
    )
    data = service.get_booking_links("ig_multi").to_dict()
    assert data["options"][0]["leg_indexes"] == [1]


def test_booking_links_404_means_no_links(mocked, service):
    mocked.post(f"{BASE}/fares/booking-links", status=404, json={"error": {"type": "t", "code": "not_found", "message": "m"}})
    result = service.get_booking_links("ig_old")
    assert result.available is False and result.options == []


def test_booking_links_requires_id(service):
    with pytest.raises(IgnavValidationError):
        service.get_booking_links("  ")


# Configuração -------------------------------------------------------------


def test_build_from_config_without_key_is_safe(mocked):
    service = build_ignav_service({"IGNAV_API_KEY": "", "IGNAV_MARKET": "br"})
    assert service.is_configured is False and service.market == "BR"
    with pytest.raises(IgnavNotConfiguredError):
        service.search_one_way("GRU", "SDU", FUTURE)
    assert len(mocked.calls) == 0


def test_get_ignav_service_from_app():
    class Cfg(TestConfig):
        IGNAV_API_KEY = "abc"
        IGNAV_API_BASE_URL = BASE
        IGNAV_TIMEOUT_SECONDS = 3

    app = create_app(Cfg)
    with app.app_context():
        service = get_ignav_service()
        assert service is get_ignav_service()
        assert service.is_configured and service.client.base_url == BASE and service.client.timeout == 3


def test_app_boots_without_key():
    app = create_app(TestConfig)
    with app.app_context():
        assert get_ignav_service().is_configured is False
