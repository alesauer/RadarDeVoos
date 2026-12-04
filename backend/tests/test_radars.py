from datetime import date, timedelta

import pytest

from app.services.radars import count_date_combinations


def d(days):
    return (date.today() + timedelta(days=days)).isoformat()


def payload(**overrides):
    base = {
        "origin": "cnf",
        "destination": "MCO",
        "trip_type": "round_trip",
        "departure_start": d(60),
        "departure_end": d(61),
        "return_start": d(70),
        "return_end": d(71),
        "adults": 2,
        "max_price": 2500,
    }
    base.update(overrides)
    return base


def test_count_combinations():
    a = date(2027, 1, 1)
    assert count_date_combinations("one_way", a, a + timedelta(days=6), None, None) == 7
    assert count_date_combinations("round_trip", a, a + timedelta(days=1), a + timedelta(days=9), a + timedelta(days=10)) == 4
    # volta antes da ida não conta
    assert count_date_combinations("round_trip", a, a + timedelta(days=2), a + timedelta(days=1), a + timedelta(days=1)) == 2


def test_create_list_and_defaults(client, login):
    h = login()
    resp = client.post("/api/v1/radars", json=payload(), headers=h)
    assert resp.status_code == 201, resp.get_json()
    radar = resp.get_json()["radar"]
    assert radar["origin"] == "CNF"
    assert radar["status"] == "active"
    assert radar["frequency_hours"] == 12
    assert radar["next_run_at"] is not None
    body = client.get("/api/v1/radars", headers=h).get_json()
    assert body["summary"] == {"total": 1, "active": 1, "paused": 0, "opportunities": 0}
    assert body["limits"]["max_active"] == 3


@pytest.mark.parametrize(
    "overrides, field",
    [
        ({"origin": "XX"}, "origin"),
        ({"destination": "CNF"}, "destination"),
        ({"departure_start": d(-1), "departure_end": d(0)}, "departure_start"),
        ({"max_price": None}, "price"),
        ({"frequency_hours": 3}, "frequency_hours"),
        ({"departure_end": d(64), "return_end": d(72)}, "dates"),
        ({"return_start": None, "return_end": None}, "return_start"),
        ({"adults": 0}, "adults"),
        ({"infants_on_lap": 3}, "infants_on_lap"),
    ],
)
def test_validation(client, login, overrides, field):
    resp = client.post("/api/v1/radars", json=payload(**overrides), headers=login())
    assert resp.status_code == 422
    assert field in resp.get_json()["fields"]


def test_discount_only_and_one_way(client, login):
    resp = client.post(
        "/api/v1/radars",
        json=payload(trip_type="one_way", max_price=None, discount_percent=20, departure_end=d(66)),
        headers=login(),
    )
    assert resp.status_code == 201, resp.get_json()
    assert resp.get_json()["radar"]["return_start"] is None


def test_active_limit(client, login):
    h = login()
    ids = [client.post("/api/v1/radars", json=payload(), headers=h).get_json()["radar"]["id"] for _ in range(3)]
    resp = client.post("/api/v1/radars", json=payload(), headers=h)
    assert resp.status_code == 409
    assert resp.get_json()["code"] == "active_limit"
    # Pausado pode ser criado além do limite
    paused = client.post("/api/v1/radars", json=payload(status="paused"), headers=h)
    assert paused.status_code == 201
    paused_id = paused.get_json()["radar"]["id"]
    assert client.post(f"/api/v1/radars/{paused_id}/activate", headers=h).status_code == 409
    assert client.post(f"/api/v1/radars/{ids[0]}/pause", headers=h).get_json()["radar"]["status"] == "paused"
    assert client.post(f"/api/v1/radars/{paused_id}/activate", headers=h).get_json()["radar"]["status"] == "active"


def test_update_and_delete(client, login):
    h = login()
    rid = client.post("/api/v1/radars", json=payload(), headers=h).get_json()["radar"]["id"]
    resp = client.patch(f"/api/v1/radars/{rid}", json={"max_price": 1999.9, "frequency_hours": 6}, headers=h)
    assert resp.status_code == 200
    assert resp.get_json()["radar"]["max_price"] == 1999.9
    assert resp.get_json()["radar"]["frequency_hours"] == 6
    bad = client.patch(f"/api/v1/radars/{rid}", json={"origin": "MCO"}, headers=h)
    assert bad.status_code == 422
    assert client.get(f"/api/v1/radars/{rid}", headers=h).get_json()["radar"]["origin"] == "CNF"
    assert client.delete(f"/api/v1/radars/{rid}", headers=h).status_code == 204
    assert client.get(f"/api/v1/radars/{rid}", headers=h).status_code == 404


def test_users_cannot_see_each_others_radars(client, login):
    h1 = login("u1", "a@x.com")
    rid = client.post("/api/v1/radars", json=payload(), headers=h1).get_json()["radar"]["id"]
    h2 = login("u2", "b@x.com")
    assert client.get(f"/api/v1/radars/{rid}", headers=h2).status_code == 404
    assert client.patch(f"/api/v1/radars/{rid}", json={"max_price": 1}, headers=h2).status_code == 404
    assert client.delete(f"/api/v1/radars/{rid}", headers=h2).status_code == 404
    assert client.get("/api/v1/radars", headers=h2).get_json()["radars"] == []


def test_airports_disabled_without_ignav(client, login):
    resp = client.get("/api/v1/airports?q=bel", headers=login())
    assert resp.status_code == 503


def test_limits_include_active_count(client, login):
    h = login()
    assert client.get("/api/v1/radars/limits", headers=h).get_json()["active"] == 0
    client.post("/api/v1/radars", json=payload(), headers=h)
    assert client.get("/api/v1/radars/limits", headers=h).get_json()["active"] == 1


def test_reference_preview_for_unsaved_route(client, login):
    h = login()
    url = f"/api/v1/radars/reference?origin=CNF&destination=MCO&departure={d(60)}&trip_type=round_trip&adults=2"
    resp = client.get(url, headers=h)
    assert resp.status_code == 200
    ref = resp.get_json()["reference"]
    assert ref is not None and ref["observations"] == 0 and ref["average"] is None
    # Rota incompleta ou data inválida: sem referência, sem erro.
    assert client.get("/api/v1/radars/reference?origin=CNF", headers=h).get_json()["reference"] is None
    bad = client.get("/api/v1/radars/reference?origin=CNF&destination=MCO&departure=xx", headers=h)
    assert bad.get_json()["reference"] is None
