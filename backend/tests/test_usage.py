from datetime import datetime, timezone

from app.extensions import db
from app.models import Notification, RadarRun, RunStatus, User
from app.services.usage import create_budget_alerts
from tests.test_monitoring import cfg, make_radar, make_user  # noqa: F401


def test_usage_requires_admin(app, client, login):
    headers = login(email="alesauer@example.com")
    assert client.get("/api/v1/me/usage", headers=headers).status_code == 403
    assert client.patch("/api/v1/me/preferences", headers=headers, json={"notify_budget_alert": True}).status_code == 403

    app.config["ADMIN_EMAILS"] = ["alesauer@example.com"]
    body = client.get("/api/v1/me/usage", headers=headers).get_json()["usage"]
    assert body["queries"] == 0 and body["budget_usd"] == 30.0
    prefs = client.patch("/api/v1/me/preferences", headers=headers,
                         json={"notify_budget_alert": True, "name": "Alexandre"}).get_json()
    assert prefs["preferences"]["notify_budget_alert"] is True
    assert prefs["profile"] == {**prefs["profile"], "name": "Alexandre", "is_admin": True}
    assert client.get("/api/v1/auth/me", headers=headers).get_json()["user"]["is_admin"] is True


def test_budget_alert_once_per_level(app, cfg):  # noqa: F811
    app.config.update(IGNAV_MONTHLY_BUDGET_USD=10.0, ADMIN_EMAILS=["ana@example.com"])
    user = make_user(notify_budget_alert=True)
    radar = make_radar(user)
    now = datetime.now(timezone.utc)
    db.session.add(RadarRun(radar_id=radar.id, started_at=now, queries=4100, status=RunStatus.SUCCESS))
    db.session.commit()
    ids = create_budget_alerts(cfg, now)  # 4100 * US$ 2 / 1000 = US$ 8,20 = 82%
    assert len(ids) == 1
    note = db.session.get(Notification, ids[0])
    assert note.channel == "email" and "82%" in note.subject
    assert create_budget_alerts(cfg, now) == []  # mesmo nível no mesmo mês: não repete

    db.session.add(RadarRun(radar_id=radar.id, started_at=now, queries=1000, status=RunStatus.SUCCESS))
    db.session.commit()
    ids = create_budget_alerts(cfg, now)
    assert len(ids) == 1 and "atingido" in db.session.get(Notification, ids[0]).subject

    other = User(google_sub="g-9", email="x@example.com", notify_budget_alert=True)
    db.session.add(other)
    db.session.commit()
    assert create_budget_alerts(cfg, now) == []  # quem não é admin não recebe
