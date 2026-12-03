from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
import responses as responses_lib

from app.extensions import db
from app.models import (
    EventLevel,
    EventSource,
    Notification,
    NotificationStatus,
    PriceObservation,
    Radar,
    RadarRun,
    RunStatus,
    SystemEvent,
    User,
)
from app.services.events import create_admin_alerts, health_report, record_backup_check, record_event, record_run_problem
from app.services.notifications import deliver

RESEND = "https://resend.test"
NOW = datetime.now(timezone.utc)


@pytest.fixture
def cfg(app):
    app.config.update(
        RESEND_API_KEY="re-key", RESEND_FROM_EMAIL="Radar <avisos@radar.test>", RESEND_API_URL=RESEND,
        ADMIN_EMAILS=["admin@example.com"],
    )
    return app.config


@pytest.fixture
def mocked():
    with responses_lib.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


def make_admin():
    user = User(google_sub="g-admin", email="admin@example.com", name="Admin")
    db.session.add(user)
    db.session.commit()
    return user


def test_record_event_never_raises(app):
    record_event(EventLevel.ERROR, EventSource.API, "boom", detail={"a": 1})
    event = db.session.query(SystemEvent).one()
    assert event.level == "error" and event.detail == {"a": 1}


def test_admin_alert_digest_and_throttle(app, cfg):
    make_admin()
    record_event(EventLevel.ERROR, EventSource.RADAR_RUN, "Ignav fora do ar")
    record_event(EventLevel.ERROR, EventSource.NOTIFICATION, "WhatsApp não entregue")
    record_event(EventLevel.WARNING, EventSource.RADAR_RUN, "parcial")  # aviso não vira alerta
    ids = create_admin_alerts(cfg, NOW)
    assert len(ids) == 1
    notif = db.session.get(Notification, ids[0])
    assert notif.recipient == "admin@example.com"
    assert "2 erros" in notif.subject
    assert "Consultas de voos: 1" in notif.body_text and "Avisos: 1" in notif.body_text
    assert "https://radar.test/admin" in notif.body_text

    # Novo erro logo depois: espera o intervalo.
    record_event(EventLevel.ERROR, EventSource.API, "500")
    assert create_admin_alerts(cfg, NOW + timedelta(minutes=10)) == []
    assert len(create_admin_alerts(cfg, NOW + timedelta(minutes=61))) == 1
    # Nada pendente.
    assert create_admin_alerts(cfg, NOW + timedelta(minutes=200)) == []


def test_admin_can_opt_out_of_alerts(app, cfg):
    admin = make_admin()
    admin.notify_system_alerts = False
    db.session.commit()
    record_event(EventLevel.ERROR, EventSource.API, "500")
    assert create_admin_alerts(cfg, NOW) == []
    # Os eventos contam como alertados para não acumular.
    assert db.session.query(SystemEvent).filter(SystemEvent.alerted_at.is_(None)).count() == 0


def test_failed_notification_records_event(app, cfg, mocked):
    user = make_admin()
    notif = Notification(user_id=user.id, channel="email", dedupe_key="run:1:email", recipient=user.email,
                         subject="x", body_text="y")
    db.session.add(notif)
    db.session.commit()
    mocked.post(f"{RESEND}/emails", status=422, json={"message": "invalid"})
    assert deliver(notif.id, cfg) == NotificationStatus.FAILED
    event = db.session.query(SystemEvent).one()
    assert event.source == EventSource.NOTIFICATION and event.level == EventLevel.ERROR

    # Falha do próprio alerta não gera outro alerta.
    alert = Notification(user_id=user.id, channel="email", dedupe_key="alert:1:email", recipient=user.email,
                         subject="x", body_text="y")
    db.session.add(alert)
    db.session.commit()
    deliver(alert.id, cfg)
    last = db.session.query(SystemEvent).order_by(SystemEvent.id.desc()).first()
    assert last.source == EventSource.ALERT and last.level == EventLevel.WARNING


def test_run_problem_levels(app, cfg):
    user = make_admin()
    radar = Radar(user_id=user.id, origin="GRU", destination="SDU", trip_type="one_way",
                  departure_start=date.today(), departure_end=date.today(), adults=1, max_price=Decimal("1"))
    db.session.add(radar)
    db.session.commit()
    for status in (RunStatus.SUCCESS, RunStatus.PARTIAL, RunStatus.FAILED):
        run = RadarRun(radar_id=radar.id, status=status, message="m")
        db.session.add(run)
        db.session.commit()
        record_run_problem(run, radar)
    levels = [e.level for e in db.session.query(SystemEvent).order_by(SystemEvent.id)]
    assert levels == ["warning", "error"]


def test_backup_check(app, cfg):
    # Sem nenhum registro de backup, não cobra (serviço ainda não instalado).
    record_backup_check(cfg, NOW)
    assert db.session.query(SystemEvent).count() == 0
    record_event(EventLevel.INFO, EventSource.BACKUP, "ok")
    record_backup_check(cfg, NOW + timedelta(hours=1))
    assert db.session.query(SystemEvent).count() == 1
    record_backup_check(cfg, NOW + timedelta(hours=40))
    record_backup_check(cfg, NOW + timedelta(hours=41))  # um por dia
    errors = db.session.query(SystemEvent).filter_by(level="error").all()
    assert len(errors) == 1 and "backup" in errors[0].message


def test_health_endpoint_admin_only(app, cfg, client, login):
    h = login(sub="g-u", email="user@example.com")
    assert client.get("/api/v1/admin/health", headers=h).status_code == 403
    h = login(sub="g-a", email="admin@example.com")
    record_event(EventLevel.ERROR, EventSource.API, "500 teste")
    body = client.get("/api/v1/admin/health", headers=h).get_json()
    assert body["health"]["status"] == "attention"
    assert "Nenhum backup registrado ainda." in body["health"]["problems"]
    assert body["health"]["last_24h"]["errors"] == 1
    assert body["events"][0]["message"] == "500 teste"
    only = client.get("/api/v1/admin/events?level=warning", headers=h).get_json()
    assert only["events"] == []


def test_admin_alert_test_endpoint(app, cfg, client, login, mocked):
    h = login(sub="g-a", email="admin@example.com")
    mocked.post(f"{RESEND}/emails", json={"id": "re_1"})
    resp = client.post("/api/v1/admin/alerts/test", headers=h)
    assert resp.status_code == 200, resp.get_json()
    assert resp.get_json()["sent"] == 1


def test_unhandled_api_error_is_recorded(app, client, monkeypatch):
    def boom():
        raise RuntimeError("quebrou")

    app.add_url_rule("/api/boom", "boom", boom)
    resp = client.get("/api/boom")
    assert resp.status_code == 500
    assert resp.get_json()["code"] == "server_error"
    event = db.session.query(SystemEvent).one()
    assert event.source == EventSource.API and "quebrou" in event.message


def test_delete_account_keeps_anonymized_history(app, client, login):
    h = login()
    dep = (date.today() + timedelta(days=40)).isoformat()
    radar_id = client.post("/api/v1/radars", json={
        "origin": "GRU", "destination": "SDU", "trip_type": "one_way", "departure_start": dep,
        "departure_end": dep, "adults": 1, "max_price": 500,
    }, headers=h).get_json()["radar"]["id"]
    db.session.add(PriceObservation(
        radar_id=radar_id, comparison_key="k", origin="GRU", destination="SDU", trip_type="one_way",
        departure_date=date.today(), lead_band="x", passengers=1, cabin_class="economy", price=Decimal("1"),
        currency="BRL",
    ))
    db.session.commit()
    assert client.delete("/api/v1/me", headers=h).status_code == 400
    assert client.delete("/api/v1/me", json={"confirm": "EXCLUIR"}, headers=h).status_code == 204
    assert db.session.query(User).count() == 0
    assert db.session.query(Radar).count() == 0
    obs = db.session.query(PriceObservation).one()
    assert obs.radar_id is None
    assert client.get("/api/v1/radars", headers=h).status_code == 401
