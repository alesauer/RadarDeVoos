from datetime import date, datetime, timedelta, timezone

from app.extensions import db
from app.models import AdminAuditLog, Notification, Radar, RadarRun, RunStatus, TrackedLink, User, UserActivityDay
from app.services.activity import reset_cache
from app.tasks.radars import claim_due_radars
from tests.test_radars import payload

ADMIN = "chefe@example.com"


def setup_admin(app, login):
    app.config["ADMIN_EMAILS"] = [ADMIN]
    return login(sub="g-admin", email=ADMIN)


def test_admin_endpoints_require_admin(client, login):
    h = login()
    for path in ("/api/v1/admin/users", "/api/v1/admin/overview", "/api/v1/admin/settings", "/api/v1/admin/audit"):
        assert client.get(path, headers=h).status_code == 403
    assert client.patch("/api/v1/admin/settings", headers=h, json={"SIGNUPS_OPEN": False}).status_code == 403


def test_users_list_with_usage_and_last_access(app, client, login):
    admin = setup_admin(app, login)
    h = login(sub="g-ana", email="ana@example.com")
    rid = client.post("/api/v1/radars", json=payload(), headers=h).get_json()["radar"]["id"]
    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))
    now = datetime.now(timezone.utc)
    db.session.add(RadarRun(radar_id=rid, started_at=now, queries=500, status=RunStatus.SUCCESS))
    db.session.add(Notification(user_id=ana.id, radar_id=rid, channel="email", dedupe_key="k1", recipient="x",
                                body_text="x", status="sent", created_at=now))
    db.session.add(TrackedLink(token="tok1", url="https://cia.test/buy", user_id=ana.id, radar_id=rid))
    db.session.commit()
    assert ana.last_seen_at is not None
    assert db.session.query(UserActivityDay).filter_by(user_id=ana.id).count() == 1

    # O clique no link do aviso conta e redireciona.
    resp = client.get("/api/v1/r/tok1")
    assert resp.status_code == 302 and resp.headers["Location"] == "https://cia.test/buy"
    assert client.get("/api/v1/r/nao-existe").headers["Location"] == "https://radar.test"

    body = client.get("/api/v1/admin/users?sort=cost", headers=admin).get_json()
    row = body["users"][0]
    assert row["email"] == "ana@example.com"
    assert row["radars"] == {"total": 1, "active": 1}
    assert row["usage"]["queries_month"] == 500 and row["usage"]["cost_month_usd"] == 1.0
    assert row["usage"]["notifications_sent"] == 1 and row["usage"]["clicks"] == 1
    assert row["usage"]["active_days_30d"] == 1
    assert client.get("/api/v1/admin/users?q=ANA", headers=admin).get_json()["users"][0]["id"] == ana.id

    detail = client.get(f"/api/v1/admin/users/{ana.id}", headers=admin).get_json()
    assert detail["radars"][0]["queries_30d"] == 500
    assert detail["usage"]["clicks"] == 1 and detail["usage"]["links_clicked"] == 1
    assert len(detail["days"]) == 30 and detail["days"][-1]["active"] is True
    assert client.get("/api/v1/admin/users/9999", headers=admin).status_code == 404

    ov = client.get("/api/v1/admin/overview", headers=admin).get_json()
    assert ov["users"]["total"] == 2 and ov["users"]["active_1d"] == 2
    assert [s["users"] for s in ov["funnel"]] == [2, 1, 1, 1, 1]
    assert ov["routes"]["routes"][0]["origin"] == payload()["origin"].upper() and ov["routes"]["routes"][0]["users"] == 1
    assert ov["notifications"]["channels"]["email"]["delivery_rate"] == 100.0
    assert ov["notifications"]["links"]["click_rate"] == 100.0
    assert ov["cost"]["top_users"][0]["email"] == "ana@example.com"


def test_block_unblock_and_worker_skips(app, client, login):
    admin = setup_admin(app, login)
    h = login(sub="g-ana", email="ana@example.com")
    client.post("/api/v1/radars", json=payload(), headers=h)
    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))

    me = db.session.scalar(db.select(User).where(User.email == ADMIN))
    assert client.post(f"/api/v1/admin/users/{me.id}/block", headers=admin).status_code == 409
    resp = client.post(f"/api/v1/admin/users/{ana.id}/block", headers=admin, json={"reason": "abuso"})
    assert resp.status_code == 200 and resp.get_json()["user"]["is_blocked"] is True

    blocked = client.get("/api/v1/radars", headers=h)
    assert blocked.status_code == 403 and blocked.get_json()["code"] == "blocked"
    relogin = client.post("/api/v1/auth/google", json={"credential": "g-ana:ana@example.com"})
    assert relogin.status_code == 403 and relogin.get_json()["code"] == "blocked"
    db.session.query(Radar).update({Radar.next_run_at: datetime.now(timezone.utc) - timedelta(minutes=1)})
    db.session.commit()
    assert claim_due_radars() == []

    assert client.post(f"/api/v1/admin/users/{ana.id}/unblock", headers=admin).status_code == 200
    assert client.get("/api/v1/radars", headers=h).status_code == 200
    assert len(claim_due_radars()) == 1

    paused = client.post(f"/api/v1/admin/users/{ana.id}/pause-radars", headers=admin).get_json()
    assert paused == {"paused": 1}
    actions = [e["action"] for e in client.get("/api/v1/admin/audit", headers=admin).get_json()["entries"]]
    assert actions == ["user.pause_radars", "user.unblock", "user.block"]


def test_per_user_radar_limit_and_admin_flag(app, client, login):
    admin = setup_admin(app, login)
    h = login(sub="g-ana", email="ana@example.com")
    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))
    resp = client.patch(f"/api/v1/admin/users/{ana.id}", headers=admin, json={"max_active_radars": 1})
    assert resp.get_json()["user"]["effective_max_active"] == 1
    assert client.post("/api/v1/radars", json=payload(), headers=h).status_code == 201
    over = client.post("/api/v1/radars", json=payload(), headers=h)
    assert over.status_code == 409 and over.get_json()["limit"] == 1
    assert client.get("/api/v1/radars", headers=h).get_json()["limits"]["max_active"] == 1
    assert client.patch(f"/api/v1/admin/users/{ana.id}", headers=admin,
                        json={"max_active_radars": 500}).status_code == 422
    client.patch(f"/api/v1/admin/users/{ana.id}", headers=admin, json={"max_active_radars": None})
    assert client.post("/api/v1/radars", json=payload(), headers=h).status_code == 201

    client.patch(f"/api/v1/admin/users/{ana.id}", headers=admin, json={"is_admin": True})
    assert client.get("/api/v1/admin/users", headers=h).status_code == 200
    me = db.session.scalar(db.select(User).where(User.email == ADMIN))
    assert client.patch(f"/api/v1/admin/users/{me.id}", headers=admin, json={"is_admin": False}).status_code == 409


def test_admin_deletes_user(app, client, login):
    admin = setup_admin(app, login)
    h = login(sub="g-ana", email="ana@example.com")
    rid = client.post("/api/v1/radars", json=payload(), headers=h).get_json()["radar"]["id"]
    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))
    db.session.add(TrackedLink(token="tok2", url="https://cia.test", user_id=ana.id, radar_id=rid))
    db.session.commit()
    assert client.delete(f"/api/v1/admin/users/{ana.id}", headers=admin, json={"confirm": "x"}).status_code == 400
    assert client.delete(f"/api/v1/admin/users/{ana.id}", headers=admin,
                         json={"confirm": "ANA@example.com"}).status_code == 204
    assert db.session.get(User, ana.id) is None
    assert db.session.query(TrackedLink).count() == 0 and db.session.query(UserActivityDay).filter_by(user_id=ana.id).count() == 0
    log = db.session.query(AdminAuditLog).filter_by(action="user.delete").one()
    assert log.target_user_id is None and log.detail["email"] == "ana@example.com"


def test_global_settings(app, client, login, fake_google):
    admin = setup_admin(app, login)
    bad = client.patch("/api/v1/admin/settings", headers=admin, json={"RADAR_FREQUENCIES_HOURS": "6, 24"})
    assert bad.status_code == 422 and "RADAR_DEFAULT_FREQUENCY_HOURS" in bad.get_json()["fields"]
    assert client.patch("/api/v1/admin/settings", headers=admin, json={"NOTIFY_MAX_OFFERS": 99}).status_code == 422

    resp = client.patch("/api/v1/admin/settings", headers=admin, json={
        "RADAR_FREQUENCIES_HOURS": "6, 12, 48", "RADAR_MAX_ACTIVE_PER_USER": 5, "SIGNUPS_OPEN": False,
    })
    assert resp.status_code == 200
    settings = {s["key"]: s for s in resp.get_json()["settings"]}
    assert settings["RADAR_FREQUENCIES_HOURS"]["value"] == [6, 12, 48]
    assert settings["RADAR_MAX_ACTIVE_PER_USER"]["overridden"] is True
    assert settings["RADAR_MAX_ACTIVE_PER_USER"]["env_value"] == 3
    assert app.config["RADAR_MAX_ACTIVE_PER_USER"] == 5

    # Cadastro fechado: conta nova não entra; administrador e contas existentes, sim.
    new = client.post("/api/v1/auth/google", json={"credential": "g-new:novo@example.com"})
    assert new.status_code == 403 and new.get_json()["code"] == "signups_closed"
    assert client.post("/api/v1/auth/google", json={"credential": f"g-admin:{ADMIN}"}).status_code == 200

    # Voltar ao padrão do ambiente.
    client.patch("/api/v1/admin/settings", headers=admin, json={"RADAR_MAX_ACTIVE_PER_USER": None, "SIGNUPS_OPEN": None})
    assert app.config["RADAR_MAX_ACTIVE_PER_USER"] == 3 and app.config["SIGNUPS_OPEN"] is True
    entries = client.get("/api/v1/admin/audit", headers=admin).get_json()["entries"]
    assert [e["action"] for e in entries] == ["settings.update", "settings.update"]


def test_activity_is_throttled(app, client, login):
    h = login()
    user = db.session.scalar(db.select(User))
    first = user.last_seen_at
    client.get("/api/v1/radars", headers=h)
    db.session.refresh(user)
    assert user.last_seen_at == first  # dentro do intervalo: não grava de novo
    reset_cache()
    client.get("/api/v1/radars", headers=h)
    db.session.refresh(user)
    assert user.last_seen_at >= first
    assert db.session.query(UserActivityDay).count() == 1
    assert isinstance(db.session.query(UserActivityDay).one().day, date)
