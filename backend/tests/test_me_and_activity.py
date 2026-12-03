from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.integrations.evolution import normalize_phone
from app.models import Radar
from tests.test_radars import payload


def test_normalize_phone():
    assert normalize_phone("(11) 98765-4321") == "5511987654321"
    assert normalize_phone("+55 11 98765-4321") == "5511987654321"
    assert normalize_phone("+351 912 345 678") == "351912345678"
    assert normalize_phone("123") is None
    assert normalize_phone("+55 11 9876") is None


def test_preferences(client, login):
    headers = login()
    body = client.get("/api/v1/me/preferences", headers=headers).get_json()
    assert body["preferences"]["notify_email"] is True
    assert body["available"] == {"search": False, "email": False, "whatsapp": False}

    resp = client.patch("/api/v1/me/preferences", headers=headers, json={"notify_whatsapp": True})
    assert resp.status_code == 422 and "whatsapp_phone" in resp.get_json()["fields"]

    resp = client.patch("/api/v1/me/preferences", headers=headers,
                        json={"notify_whatsapp": True, "whatsapp_phone": "(11) 98765-4321"})
    assert resp.status_code == 200
    assert resp.get_json()["preferences"]["whatsapp_phone"] == "5511987654321"

    resp = client.post("/api/v1/me/notifications/test", headers=headers, json={"channel": "email"})
    assert resp.status_code == 503


def test_activity_and_run_now(app, client, login):
    headers = login()
    radar_id = client.post("/api/v1/radars", headers=headers, json=payload()).get_json()["radar"]["id"]
    body = client.get(f"/api/v1/radars/{radar_id}/activity", headers=headers).get_json()
    assert body["runs"] == [] and body["opportunities"] == []
    assert body["reference"]["reliable"] is False

    assert client.post(f"/api/v1/radars/{radar_id}/run", headers=headers).status_code == 503
    app.config["IGNAV_API_KEY"] = "k"
    radar = db.session.get(Radar, radar_id)
    radar.last_run_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.session.commit()
    assert client.post(f"/api/v1/radars/{radar_id}/run", headers=headers).status_code == 429
    radar.last_run_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.session.commit()
    assert client.post(f"/api/v1/radars/{radar_id}/run", headers=headers).status_code == 200

    other = login(sub="g-2", email="b@example.com")
    assert client.get(f"/api/v1/radars/{radar_id}/activity", headers=other).status_code == 404
