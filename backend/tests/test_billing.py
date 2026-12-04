import hashlib
import hmac
import json
import time

import pytest

from app.extensions import db
from app.models import Radar, RadarStatus, User
from app.services import billing
from tests.test_radars import payload

SECRET = "whsec_test_secret"


@pytest.fixture
def stripe_on(app, monkeypatch):
    app.config.update(STRIPE_SECRET_KEY="sk_test_x", STRIPE_WEBHOOK_SECRET=SECRET,
                      STRIPE_PRICE_ID_PRO="price_pro", STRIPE_PRO_MAX_ACTIVE_RADARS=10,
                      RADAR_MAX_ACTIVE_PER_USER=3)
    calls = {"checkout": [], "portal": [], "customers": []}
    subs = {}

    def customer(cfg, params):
        calls["customers"].append(params)
        return {"id": f"cus_{params['metadata']['user_id']}"}

    def checkout(cfg, params):
        calls["checkout"].append(params)
        return {"id": "cs_1", "url": "https://checkout.stripe.test/cs_1"}

    def portal(cfg, params):
        calls["portal"].append(params)
        return {"url": "https://billing.stripe.test/p_1"}

    monkeypatch.setattr(billing, "stripe_create_customer", customer)
    monkeypatch.setattr(billing, "stripe_create_checkout", checkout)
    monkeypatch.setattr(billing, "stripe_create_portal", portal)
    monkeypatch.setattr(billing, "stripe_retrieve_subscription", lambda cfg, sid: subs[sid])
    monkeypatch.setattr(billing, "stripe_retrieve_checkout", lambda cfg, sid: app.extensions["_fake_session"])
    monkeypatch.setattr(billing, "stripe_list_subscriptions", lambda cfg, cus: [])
    return calls, subs


def sign(body: bytes, secret=SECRET, ts=None):
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def send(client, event, secret=SECRET):
    body = json.dumps(event).encode()
    return client.post("/api/v1/billing/webhook", data=body,
                       headers={"Stripe-Signature": sign(body, secret), "Content-Type": "application/json"})


def sub_obj(sid, customer, status="active", user_id=None, cancel=False):
    return {"id": sid, "object": "subscription", "customer": customer, "status": status,
            "cancel_at_period_end": cancel, "metadata": {"user_id": str(user_id)} if user_id else {},
            "items": {"data": [{"current_period_end": 1798761600}]}}


def test_disabled_without_keys(client, login):
    h = login()
    sub = client.get("/api/v1/billing", headers=h).get_json()["subscription"]
    assert sub["enabled"] is False and sub["plan"] == "free" and sub["max_active"] == 3
    assert client.post("/api/v1/billing/checkout", headers=h).status_code == 503
    assert client.post("/api/v1/billing/webhook", data=b"{}").status_code == 503


def test_checkout_creates_customer_and_session(app, client, login, stripe_on):
    calls, _ = stripe_on
    h = login()
    resp = client.post("/api/v1/billing/checkout", headers=h)
    assert resp.status_code == 200 and resp.get_json()["url"].startswith("https://checkout.stripe.test")
    params = calls["checkout"][0]
    assert params["mode"] == "subscription" and params["line_items"][0]["price"] == "price_pro"
    assert params["success_url"] == "https://radar.test/perfil?assinatura=ok&session_id={CHECKOUT_SESSION_ID}"
    assert "trial_period_days" not in params["subscription_data"]
    user = db.session.scalar(db.select(User))
    assert user.stripe_customer_id == f"cus_{user.id}" and params["customer"] == user.stripe_customer_id
    # Segunda vez reaproveita o cliente.
    client.post("/api/v1/billing/checkout", headers=h)
    assert len(calls["customers"]) == 1


def test_webhook_rejects_bad_signature(client, login, stripe_on):
    assert send(client, {"id": "evt", "type": "invoice.paid"}, secret="whsec_wrong").status_code == 400


def test_subscription_lifecycle_changes_limit_and_pauses_excess(app, client, login, stripe_on):
    calls, subs = stripe_on
    h = login()
    client.post("/api/v1/billing/checkout", headers=h)
    user = db.session.scalar(db.select(User))
    cus = user.stripe_customer_id

    subs["sub_1"] = sub_obj("sub_1", cus, "active", user.id)
    resp = send(client, {"id": "evt_1", "type": "checkout.session.completed",
                         "data": {"object": {"mode": "subscription", "subscription": "sub_1", "customer": cus,
                                             "client_reference_id": str(user.id)}}})
    assert resp.status_code == 200
    sub = client.get("/api/v1/billing", headers=h).get_json()["subscription"]
    assert sub["plan"] == "pro" and sub["max_active"] == 10 and sub["current_period_end"].startswith("2027-01-01")

    # Com o Pro, passa dos 3 radares ativos.
    ids = []
    for _ in range(5):
        r = client.post("/api/v1/radars", json=payload(), headers=h)
        assert r.status_code == 201, r.get_json()
        ids.append(r.get_json()["radar"]["id"])

    # Já assinante: checkout recusa e manda para o portal.
    assert client.post("/api/v1/billing/checkout", headers=h).status_code == 409
    resp = client.post("/api/v1/billing/portal", headers=h)
    assert resp.status_code == 200 and calls["portal"][0]["customer"] == cus

    # Cancelamento agendado: continua Pro.
    subs["sub_1"] = sub_obj("sub_1", cus, "active", user.id, cancel=True)
    send(client, {"id": "evt_2", "type": "customer.subscription.updated", "data": {"object": subs["sub_1"]}})
    sub = client.get("/api/v1/billing", headers=h).get_json()["subscription"]
    assert sub["plan"] == "pro" and sub["cancel_at_period_end"] is True

    # Fim da assinatura: volta ao grátis e pausa os mais novos.
    subs["sub_1"] = sub_obj("sub_1", cus, "canceled", user.id)
    send(client, {"id": "evt_3", "type": "customer.subscription.deleted", "data": {"object": subs["sub_1"]}})
    sub = client.get("/api/v1/billing", headers=h).get_json()["subscription"]
    assert sub["plan"] == "free" and sub["max_active"] == 3
    statuses = {r.id: r.status for r in db.session.scalars(db.select(Radar))}
    assert [statuses[i] for i in ids] == [RadarStatus.ACTIVE] * 3 + [RadarStatus.PAUSED] * 2


def test_admin_override_beats_plan_and_admin_sees_subscription(app, client, login, stripe_on):
    _, subs = stripe_on
    app.config["ADMIN_EMAILS"] = ["chefe@example.com"]
    admin = login(sub="g-admin", email="chefe@example.com")
    login(sub="g-ana", email="ana@example.com")
    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))
    ana.stripe_customer_id = "cus_ana"
    db.session.commit()
    subs["sub_a"] = sub_obj("sub_a", "cus_ana", "past_due")
    send(client, {"id": "evt_a", "type": "invoice.payment_failed",
                  "data": {"object": {"customer": "cus_ana", "subscription": "sub_a"}}})

    rows = client.get("/api/v1/admin/users?status=pro", headers=admin).get_json()["users"]
    assert [r["email"] for r in rows] == ["ana@example.com"]
    assert rows[0]["subscription"]["status"] == "past_due" and rows[0]["effective_max_active"] == 10
    overview = client.get("/api/v1/admin/overview", headers=admin).get_json()
    assert overview["subscriptions"]["pro"] == 1

    ana.max_active_radars = 5
    db.session.commit()
    assert billing.effective_max_active(ana, app.config) == 5


def test_unknown_user_and_unhandled_events_are_acknowledged(client, login, stripe_on):
    _, subs = stripe_on
    subs["sub_x"] = sub_obj("sub_x", "cus_nobody")
    assert send(client, {"id": "e1", "type": "customer.subscription.updated",
                         "data": {"object": subs["sub_x"]}}).status_code == 200
    assert send(client, {"id": "e2", "type": "charge.succeeded", "data": {"object": {}}}).status_code == 200



def expire_trial(user):
    from datetime import datetime, timedelta, timezone

    user.trial_ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()


def test_trial_starts_on_first_login_and_blocks_after(app, client, login, stripe_on):
    calls, subs = stripe_on
    h = login()
    access = client.get("/api/v1/billing", headers=h).get_json()["subscription"]["access"]
    assert access["state"] == "trial" and access["trial_days_left"] == 7 and access["has_access"]
    assert client.post("/api/v1/radars", json=payload(), headers=h).status_code == 201

    user = db.session.scalar(db.select(User))
    expire_trial(user)
    access = client.get("/api/v1/billing", headers=h).get_json()["subscription"]["access"]
    assert access["state"] == "expired" and not access["has_access"]
    resp = client.get("/api/v1/radars", headers=h)
    assert resp.status_code == 402 and resp.get_json()["code"] == "payment_required"
    # O worker não consulta quem está sem acesso.
    from datetime import datetime, timezone

    from app.tasks.radars import claim_due_radars

    radar = db.session.scalar(db.select(Radar))
    radar.next_run_at = datetime.now(timezone.utc)
    db.session.commit()
    assert claim_due_radars() == []

    # Pagou: libera na hora pelo sync, mesmo sem webhook.
    client.post("/api/v1/billing/checkout", headers=h)
    calls.setdefault("sessions", {})
    subs["sub_p"] = sub_obj("sub_p", user.stripe_customer_id, "active", user.id)
    app.extensions["_fake_session"] = {"id": "cs_1", "customer": user.stripe_customer_id,
                                       "client_reference_id": str(user.id), "subscription": "sub_p"}
    resp = client.post("/api/v1/billing/sync", headers=h, json={"session_id": "cs_1"})
    sub = resp.get_json()["subscription"]
    assert sub["plan"] == "pro" and sub["access"]["state"] == "subscribed"
    assert client.get("/api/v1/radars", headers=h).status_code == 200
    radar.next_run_at = datetime.now(timezone.utc)
    db.session.commit()
    assert claim_due_radars() == [radar.id]


def test_sync_rejects_other_users_session(app, client, login, stripe_on):
    h = login()
    app.extensions["_fake_session"] = {"id": "cs_x", "customer": "cus_other", "client_reference_id": "999",
                                       "subscription": "sub_x"}
    assert client.post("/api/v1/billing/sync", headers=h, json={"session_id": "cs_x"}).status_code == 403


def test_sync_without_session_lists_customer_subscriptions(app, client, login, stripe_on, monkeypatch):
    _, subs = stripe_on
    h = login()
    client.post("/api/v1/billing/checkout", headers=h)
    user = db.session.scalar(db.select(User))
    monkeypatch.setattr(billing, "stripe_list_subscriptions", lambda cfg, cus: [
        {**sub_obj("old", cus, "canceled"), "created": 1}, {**sub_obj("new", cus, "active"), "created": 2}])
    sub = client.post("/api/v1/billing/sync", headers=h, json={}).get_json()["subscription"]
    assert sub["plan"] == "pro"


def test_expired_trial_notification_once_with_link(app, client, login, stripe_on):
    from app.models import Notification

    h = login()
    client.patch("/api/v1/me/preferences", headers=h, json={"whatsapp_phone": "(11) 98765-4321"})
    user = db.session.scalar(db.select(User))
    assert billing.notify_expired_trials(app.config) == []
    expire_trial(user)
    billing.notify_expired_trials(app.config)
    notes = db.session.scalars(db.select(Notification)).all()
    assert {n.channel for n in notes} == {"email", "whatsapp"}
    assert all("https://radar.test/assinar" in n.body_text for n in notes)
    billing.notify_expired_trials(app.config)
    assert db.session.query(Notification).count() == 2


def test_admin_extends_trial_and_admins_never_expire(app, client, login, stripe_on):
    app.config["ADMIN_EMAILS"] = ["chefe@example.com"]
    admin = login(sub="g-admin", email="chefe@example.com")
    boss = db.session.scalar(db.select(User).where(User.email == "chefe@example.com"))
    expire_trial(boss)
    assert client.get("/api/v1/radars", headers=admin).status_code == 200
    h = login(sub="g-ana", email="ana@example.com")
    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))
    expire_trial(ana)
    assert client.get("/api/v1/radars", headers=h).status_code == 402
    resp = client.patch(f"/api/v1/admin/users/{ana.id}", headers=admin, json={"extend_trial_days": 3})
    assert resp.status_code == 200
    assert client.get("/api/v1/radars", headers=h).status_code == 200
    assert client.get("/api/v1/billing", headers=h).get_json()["subscription"]["access"]["trial_days_left"] == 3
    client.patch(f"/api/v1/admin/users/{ana.id}", headers=admin, json={"end_trial": True})
    assert client.get("/api/v1/radars", headers=h).status_code == 402


def test_everyone_has_access_without_stripe(app, client, login):
    h = login()
    expire_trial(db.session.scalar(db.select(User)))
    assert client.get("/api/v1/radars", headers=h).status_code == 200
    assert client.get("/api/v1/billing", headers=h).get_json()["subscription"]["access"]["state"] == "open"
