from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.extensions import db
from app.models import PriceDailySummary, PriceObservation, Radar
from app.services.history import normalize_days, route_key_prefix, trend
from app.services.monitoring import comparison_key

DEP = date.today() + timedelta(days=40)


def _payload():
    return {
        "origin": "GRU", "destination": "SDU", "trip_type": "one_way",
        "departure_start": DEP.isoformat(), "departure_end": DEP.isoformat(),
        "adults": 1, "max_price": 500,
    }


def _obs(radar, price, days_ago, key=None):
    db.session.add(PriceObservation(
        radar_id=radar.id, comparison_key=key or comparison_key(radar, "31-60"), origin=radar.origin,
        destination=radar.destination, trip_type=radar.trip_type, departure_date=DEP, lead_band="31-60",
        passengers=1, cabin_class="economy", price=Decimal(str(price)), currency="BRL",
        observed_at=datetime.now(timezone.utc) - timedelta(days=days_ago, hours=1),
    ))


def test_normalize_days():
    assert normalize_days(None) == 30
    assert normalize_days("abc") == 30
    assert normalize_days("90") == 90
    assert normalize_days(1000) == 365
    assert normalize_days(10) == 7


def test_trend():
    assert trend([1, 2])["direction"] == "unknown"
    assert trend([100] * 7 + [80] * 7) == {"direction": "down", "percent": -20.0}
    assert trend([100] * 7 + [120] * 7)["direction"] == "up"
    assert trend([100] * 7 + [101] * 7)["direction"] == "stable"


def test_history_endpoint(client, login):
    h = login()
    radar_id = client.post("/api/v1/radars", json=_payload(), headers=h).get_json()["radar"]["id"]
    radar = db.session.get(Radar, radar_id)
    for days_ago, price in ((10, 600), (10, 500), (5, 450), (1, 400), (40, 999)):
        _obs(radar, price, days_ago)
    db.session.add(PriceDailySummary(
        comparison_key=route_key_prefix(radar) + "61-120", day=date.today() - timedelta(days=200),
        min_price=Decimal("700"), median_price=Decimal("750"), observations=3, currency="BRL",
    ))
    # Outra rota não entra.
    db.session.add(PriceDailySummary(
        comparison_key="GRU-REC|one_way|economy|a1c0i0|nobag|0-14", day=date.today() - timedelta(days=2),
        min_price=Decimal("100"), median_price=Decimal("100"), observations=1, currency="BRL",
    ))
    db.session.commit()

    body = client.get(f"/api/v1/radars/{radar_id}/history?days=30", headers=h).get_json()
    assert body["days"] == 30
    assert [p["min"] for p in body["series"]] == [500.0, 450.0, 400.0]
    assert body["series"][0]["avg"] == 550.0 and body["series"][0]["count"] == 2
    stats = body["stats"]
    assert stats["current"] == 400.0
    assert stats["lowest"]["price"] == 400.0
    assert stats["highest"]["price"] == 500.0
    assert stats["average"] == 487.5
    assert stats["observations"] == 4
    assert body["route_series"] == []
    assert body["max_price"] == 500.0

    body = client.get(f"/api/v1/radars/{radar_id}/history?days=365", headers=h).get_json()
    assert len(body["series"]) == 4
    assert body["route_series"] == [
        {"day": (date.today() - timedelta(days=200)).isoformat(), "min": 700.0, "median": 750.0}
    ]


def test_history_is_private(client, login):
    h = login()
    radar_id = client.post("/api/v1/radars", json=_payload(), headers=h).get_json()["radar"]["id"]
    other = login(sub="g-2", email="b@example.com")
    assert client.get(f"/api/v1/radars/{radar_id}/history", headers=other).status_code == 404
