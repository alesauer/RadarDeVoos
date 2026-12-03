import pytest
import responses as responses_lib

from app.integrations.ignav import IgnavClient, IgnavService

BASE = "https://ignav.test/api"


@pytest.fixture
def mocked():
    with responses_lib.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


@pytest.fixture
def service():
    return IgnavService(IgnavClient("test-key-123", base_url=BASE, timeout=5), market="BR")


def segment(dep, arr, *, flight="1234", carrier="LA", dep_time="2027-03-10T08:00", arr_time="2027-03-10T09:05"):
    return {
        "marketing_carrier_code": carrier,
        "flight_number": flight,
        "operating_carrier_name": "LATAM Airlines Brasil",
        "departure_airport": dep,
        "departure_time_local": dep_time,
        "departure_timezone": "America/Sao_Paulo",
        "departure_time_utc": "2027-03-10T11:00:00Z",
        "arrival_airport": arr,
        "arrival_time_local": arr_time,
        "arrival_timezone": "America/Sao_Paulo",
        "arrival_time_utc": "2027-03-10T12:05:00Z",
        "duration_minutes": 65,
        "aircraft": "Airbus A320",
    }


ONE_WAY_RESPONSE = {
    "origin": "GRU",
    "destination": "SDU",
    "departure_date": "2027-03-10",
    "observed_at": "2026-12-03T16:00:00Z",
    "itineraries": [
        {
            "price": {"amount": 389.9, "currency": "BRL", "status": "verified"},
            "outbound": {"carrier": "LATAM", "duration_minutes": 65, "segments": [segment("GRU", "SDU")]},
            "cabin_class": "economy",
            "has_mixed_carriers": False,
            "bags": {"carry_on": 1, "checked": 0},
            "baggage_pricing": {"carry_on_bags": 1, "checked_bags": 0, "status": "reported_included"},
            "ignav_id": "ig_one_1",
        },
        {
            "price": {"amount": 120, "currency": "USD", "status": "unverified"},
            "outbound": {
                "carrier": "GOL",
                "duration_minutes": 240,
                "segments": [segment("GRU", "CNF", carrier="G3"), segment("CNF", "SDU", carrier="G3", flight="99")],
            },
            "ignav_id": "ig_one_2",
        },
    ],
}

ROUND_TRIP_RESPONSE = {
    "origin": "GRU",
    "destination": "LIS",
    "departure_date": "2027-03-10",
    "return_date": "2027-03-24",
    "observed_at": "2026-12-03T16:00:00Z",
    "itineraries": [
        {
            "price": {"amount": 4250.0, "currency": "BRL", "status": "verified"},
            "outbound": {"carrier": "TAP", "duration_minutes": 620, "segments": [segment("GRU", "LIS", carrier="TP")]},
            "inbound": {"carrier": "TAP", "duration_minutes": 640, "segments": [segment("LIS", "GRU", carrier="TP")]},
            "cabin_class": "economy",
            "ignav_id": "ig_rt_1",
        }
    ],
}
