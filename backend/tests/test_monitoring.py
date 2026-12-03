from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
import responses as responses_lib

from app.extensions import db
from app.models import (
    Notification,
    NotificationStatus,
    Opportunity,
    PriceDailySummary,
    PriceObservation,
    Radar,
    RadarRun,
    RadarStatus,
    RunStatus,
    User,
)
from app.services import fare_cache
from app.services.fare_cache import build_monitoring_ignav
from app.services.monitoring import (
    categorize,
    comparison_key,
    date_combinations,
    execute_radar,
    lead_band,
    purge_old_data,
)
from app.services.notifications import RetryLater, create_run_notifications, deliver
from app.tasks.radars import claim_due_radars

IGNAV = "https://ignav.test/api"
RESEND = "https://resend.test"
EVO = "https://evo.test"
NOW = datetime.now(timezone.utc)
DEP = date.today() + timedelta(days=40)


@pytest.fixture
def cfg(app):
    app.config.update(
        IGNAV_API_KEY="ignav-key", IGNAV_API_BASE_URL=IGNAV, FARE_CACHE_SECONDS=0,
        RESEND_API_KEY="re-key", RESEND_FROM_EMAIL="Radar <avisos@radar.test>", RESEND_API_URL=RESEND,
        EVOLUTION_API_URL=EVO, EVOLUTION_API_KEY="evo-key", EVOLUTION_INSTANCE="radar",
    )
    fare_cache._memory_cache = fare_cache.MemoryCache()
    return app.config


@pytest.fixture
def mocked():
    with responses_lib.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


def make_user(**kw):
    user = User(google_sub="g-1", email="ana@example.com", name="Ana", **kw)
    db.session.add(user)
    db.session.commit()
    return user


def make_radar(user, **kw):
    fields = dict(
        user_id=user.id, origin="GRU", destination="SDU", trip_type="one_way",
        departure_start=DEP, departure_end=DEP, adults=1, children=0, infants_on_lap=0,
        cabin_class="economy", checked_bag=False, max_price=Decimal("500"), frequency_hours=12,
        status=RadarStatus.ACTIVE, next_run_at=NOW,
    )
    fields.update(kw)
    radar = Radar(**fields)
    db.session.add(radar)
    db.session.commit()
    return radar


def itinerary(price, *, flight="1234", currency="BRL", ignav_id="ig_1"):
    dep_time = f"{DEP.isoformat()}T08:00"
    return {
        "price": {"amount": price, "currency": currency, "status": "verified"},
        "outbound": {
            "carrier": "LATAM", "duration_minutes": 65,
            "segments": [{
                "marketing_carrier_code": "LA", "flight_number": flight,
                "departure_airport": "GRU", "departure_time_local": dep_time,
                "arrival_airport": "SDU", "arrival_time_local": f"{DEP.isoformat()}T09:05",
            }],
        },
        "ignav_id": ignav_id,
    }


def one_way_response(*items):
    return {"origin": "GRU", "destination": "SDU", "departure_date": DEP.isoformat(), "itineraries": list(items)}


def run(radar, cfg, now=None):
    service, billing = build_monitoring_ignav(cfg)
    result = execute_radar(radar, service, cfg, billing=billing, now=now)
    return result, service, billing


# Regras puras -------------------------------------------------------------------


def test_date_combinations_respects_limit_and_today():
    radar = Radar(trip_type="round_trip", departure_start=date(2027, 1, 1), departure_end=date(2027, 1, 5),
                  return_start=date(2027, 1, 3), return_end=date(2027, 1, 10))
    combos = date_combinations(radar, date(2027, 1, 2), 7)
    assert len(combos) == 7
    assert combos[0] == (date(2027, 1, 2), date(2027, 1, 3))
    assert all(ret >= dep for dep, ret in combos)


def test_lead_band_and_category():
    today = date(2027, 1, 1)
    assert lead_band(date(2027, 1, 10), today, [14, 30, 60]) == "0-14"
    assert lead_band(date(2027, 1, 31), today, [14, 30, 60]) == "15-30"
    assert lead_band(date(2027, 6, 1), today, [14, 30, 60]) == "61+"
    avg = Decimal("1000")
    assert categorize(Decimal("700"), avg, [30, 20, 10]) == "excellent"
    assert categorize(Decimal("750"), avg, [30, 20, 10]) == "great"
    assert categorize(Decimal("900"), avg, [30, 20, 10]) == "good"
    assert categorize(Decimal("950"), avg, [30, 20, 10]) == "regular"
    assert categorize(Decimal("1001"), avg, [30, 20, 10]) == "above"
    assert categorize(Decimal("500"), None, [30, 20, 10]) is None


# Execução -------------------------------------------------------------------------


def test_run_without_ignav_key_is_skipped(app, cfg):
    app.config["IGNAV_API_KEY"] = ""
    radar = make_radar(make_user())
    result, _, _ = run(radar, cfg)
    assert result.run.status == RunStatus.SKIPPED
    assert "IGNAV_API_KEY" in result.run.message
    assert result.notify == []


def test_run_detects_offer_by_max_price_and_dedupes(app, cfg, mocked):
    radar = make_radar(make_user())
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(
        itinerary(450.0), itinerary(620.0, flight="99", ignav_id="ig_2"), itinerary(100, currency="USD"),
    ))
    result, _, billing = run(radar, cfg)
    assert result.run.status == RunStatus.SUCCESS
    assert result.run.queries == 1
    assert result.run.offers_found == 1
    assert [float(o.price) for o in result.notify] == [450.0]
    obs = db.session.query(PriceObservation).all()
    assert len(obs) == 1 and obs[0].price == Decimal("450.00") and obs[0].currency == "BRL"
    assert db.session.query(PriceDailySummary).count() == 1

    # Marca como avisada; a mesma oferta no mesmo preço não gera novo aviso.
    opp = result.notify[0]
    opp.last_notified_at, opp.last_notified_price = NOW, opp.price
    db.session.commit()
    result2, _, _ = run(radar, cfg)
    assert result2.notify == []

    # Queda menor que 5%: não avisa. Queda de 5% ou mais: avisa de novo.
    mocked.replace(responses_lib.POST, f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(440.0)))
    assert run(radar, cfg)[0].notify == []
    mocked.replace(responses_lib.POST, f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(427.5)))
    assert [float(o.price) for o in run(radar, cfg)[0].notify] == [427.5]
    assert db.session.query(Opportunity).count() == 1


def test_discount_needs_reliable_reference(app, cfg, mocked):
    radar = make_radar(make_user(), max_price=None, discount_percent=20)
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(700.0)))

    # Sem histórico: média insuficiente, nada é aderente.
    result, _, _ = run(radar, cfg)
    assert result.notify == []
    db.session.query(PriceObservation).delete()

    today = date.today()
    key = comparison_key(radar, lead_band(DEP, today, cfg["PRICE_LEAD_BANDS_DAYS"]))
    for i in range(10):
        db.session.add(PriceObservation(
            comparison_key=key, origin="GRU", destination="SDU", trip_type="one_way", departure_date=DEP,
            lead_band="x", passengers=1, cabin_class="economy", price=Decimal("1000"), currency="BRL",
            observed_at=NOW - timedelta(days=i % 8, hours=i),
        ))
    db.session.commit()
    result, _, _ = run(radar, cfg)
    assert len(result.notify) == 1
    opp = result.notify[0]
    assert opp.category == "excellent" and opp.matched_by == "discount"
    assert opp.reference_price == Decimal("1000.00") and opp.discount_percent == Decimal("30.00")


def test_ignav_errors_are_recorded(app, cfg, mocked):
    radar = make_radar(make_user())
    mocked.post(f"{IGNAV}/fares/one-way", status=503, json={"error": "down"})
    result, _, _ = run(radar, cfg)
    assert result.run.status == RunStatus.FAILED
    assert result.run.failed_queries == 1
    assert result.run.errors


def test_past_dates_pause_radar(app, cfg):
    radar = make_radar(make_user(), departure_start=date.today() - timedelta(days=3),
                       departure_end=date.today() - timedelta(days=1))
    result, _, _ = run(radar, cfg)
    assert result.run.status == RunStatus.SKIPPED
    assert radar.status == RadarStatus.PAUSED


def test_budget_cap_skips_run(app, cfg):
    app.config["IGNAV_MONTHLY_BUDGET_USD"] = 1.0
    radar = make_radar(make_user())
    db.session.add(RadarRun(radar_id=radar.id, started_at=NOW, queries=600, status=RunStatus.SUCCESS))
    db.session.commit()
    result, _, _ = run(radar, cfg)
    assert result.run.status == RunStatus.SKIPPED
    assert "Teto" in result.run.message


def test_cache_reuses_identical_query_without_new_observation(app, cfg, mocked):
    app.config["FARE_CACHE_SECONDS"] = 3600
    user = make_user()
    r1, r2 = make_radar(user), make_radar(user)
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(450.0)))
    a, _, _ = run(r1, cfg)
    b, _, _ = run(r2, cfg)
    assert a.run.queries == 1 and b.run.queries == 0 and b.run.cached_queries == 1
    assert len(b.notify) == 1  # a oferta vale para o segundo radar
    assert db.session.query(PriceObservation).count() == 1


# Avisos ---------------------------------------------------------------------------


def test_notifications_email_and_whatsapp(app, cfg, mocked):
    user = make_user(notify_whatsapp=True, whatsapp_phone="5511987654321")
    radar = make_radar(user)
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(450.0)))
    mocked.post(f"{IGNAV}/fares/booking-links", status=404, json={"error": "not found"})
    mocked.post(f"{RESEND}/emails", json={"id": "re_123"})
    mocked.post(f"{EVO}/message/sendText/radar", json={"key": {"id": "wa_1"}})

    result, service, billing = run(radar, cfg)
    ids = create_run_notifications(radar, result.run, result.notify, service, cfg, billing=billing)
    assert len(ids) == 2
    notes = db.session.query(Notification).order_by(Notification.channel).all()
    assert {n.channel for n in notes} == {"email", "whatsapp"}
    assert "Link indisponível" in notes[0].body_text
    assert "R$ 450,00" in notes[0].subject

    for nid in ids:
        assert deliver(nid, cfg) == NotificationStatus.SENT
    email_call = [c for c in mocked.calls if c.request.url.startswith(RESEND)][0]
    assert email_call.request.headers["Idempotency-Key"].startswith("radar-notification-")
    wa_call = [c for c in mocked.calls if c.request.url.startswith(EVO)][0]
    assert wa_call.request.headers["apikey"] == "evo-key"
    assert b'"number": "5511987654321"' in wa_call.request.body

    # Já enviado: nova chamada não reenvia; execução seguinte com mesmo preço não cria aviso.
    assert deliver(ids[0], cfg) == NotificationStatus.SENT
    assert len([c for c in mocked.calls if c.request.url.startswith(RESEND)]) == 1
    result2, service, billing = run(radar, cfg)
    assert create_run_notifications(radar, result2.run, result2.notify, service, cfg, billing=billing) == []
    assert result.run.offers_notified == 1


def test_one_channel_failing_does_not_block_other(app, cfg, mocked):
    user = make_user(notify_whatsapp=True, whatsapp_phone="5511987654321")
    radar = make_radar(user)
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(450.0)))
    mocked.post(f"{IGNAV}/fares/booking-links", json={"booking_options": [
        {"legs": ["outbound"], "links": [{"provider_name": "LATAM", "url": "https://latam.test/buy",
                                         "specificity": "exact_flight"}]}]})
    mocked.post(f"{RESEND}/emails", status=500, json={"message": "boom"})
    mocked.post(f"{EVO}/message/sendText/radar", json={"key": {"id": "wa_1"}})
    result, service, billing = run(radar, cfg)
    ids = create_run_notifications(radar, result.run, result.notify, service, cfg, billing=billing)
    email = db.session.query(Notification).filter_by(channel="email").one()
    # O link de compra passa pelo contador de cliques do app.
    from app.models import TrackedLink

    link = db.session.query(TrackedLink).one()
    assert link.url == "https://latam.test/buy"
    assert f"https://radar.test/api/v1/r/{link.token}" in email.body_text
    assert "https://latam.test/buy" not in email.body_text
    with pytest.raises(RetryLater):
        deliver(email.id, cfg)
    wa = db.session.query(Notification).filter_by(channel="whatsapp").one()
    assert deliver(wa.id, cfg) == NotificationStatus.SENT
    # Erro definitivo depois das tentativas.
    mocked.replace(responses_lib.POST, f"{RESEND}/emails", status=422, json={"message": "invalid"})
    assert deliver(email.id, cfg) == NotificationStatus.FAILED
    assert set(ids) == {email.id, wa.id}


def test_channel_not_configured_is_skipped(app, cfg, mocked):
    app.config["RESEND_API_KEY"] = ""
    radar = make_radar(make_user())
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(450.0)))
    mocked.post(f"{IGNAV}/fares/booking-links", status=404, json={})
    result, service, billing = run(radar, cfg)
    assert create_run_notifications(radar, result.run, result.notify, service, cfg, billing=billing) == []
    assert db.session.query(Notification).one().status == NotificationStatus.SKIPPED


# Agendamento e retenção ----------------------------------------------------------------


def test_claim_due_radars_pushes_next_run(app, cfg):
    user = make_user()
    due = make_radar(user, next_run_at=NOW - timedelta(minutes=1), frequency_hours=6)
    make_radar(user, next_run_at=NOW + timedelta(hours=1))
    make_radar(user, status=RadarStatus.PAUSED, next_run_at=None)
    assert claim_due_radars(NOW) == [due.id]
    assert claim_due_radars(NOW) == []
    db.session.refresh(due)
    assert due.next_run_at.replace(tzinfo=timezone.utc) >= NOW + timedelta(hours=5, minutes=59)


def test_purge_old_data(app, cfg):
    radar = make_radar(make_user())
    old = NOW - timedelta(days=100)
    db.session.add(PriceObservation(
        comparison_key="k", origin="GRU", destination="SDU", trip_type="one_way", departure_date=DEP,
        lead_band="x", passengers=1, cabin_class="economy", price=Decimal("1"), currency="BRL", observed_at=old,
    ))
    db.session.add(RadarRun(radar_id=radar.id, started_at=old, status=RunStatus.FAILED))
    db.session.commit()
    counts = purge_old_data(cfg, NOW)
    assert counts["price_observations"] == 1 and counts["radar_runs"] == 1


def test_whatsapp_summary_every_run(app, cfg, mocked):
    from app.services.notifications import create_run_summary

    user = make_user(notify_whatsapp_every_run=True, whatsapp_phone="5531995041816")
    radar = make_radar(user, max_price=Decimal("100"))
    mocked.post(f"{IGNAV}/fares/one-way", json=one_way_response(itinerary(450.0), itinerary(520.0, flight="9")))
    mocked.post(f"{EVO}/message/sendText/radar", json={"key": {"id": "wa_1"}})
    result, service, billing = run(radar, cfg)
    assert result.notify == []  # sem oferta no critério
    nid = create_run_summary(radar, result.run, result.prices, cfg)
    note = db.session.get(Notification, nid)
    assert "R$ 450,00" in note.body_text and "até R$ 100,00" in note.body_text
    assert create_run_summary(radar, result.run, result.prices, cfg) is None  # não duplica
    assert deliver(nid, cfg) == NotificationStatus.SENT

    user.notify_whatsapp_every_run = False
    db.session.commit()
    result2, _, _ = run(radar, cfg)
    assert create_run_summary(radar, result2.run, result2.prices, cfg) is None


def test_purge_keeps_runs_of_current_month_and_respects_config(app, cfg):
    radar = make_radar(make_user())
    now = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
    # 30 dias e meio atrás, mas ainda dentro de dezembro: conta no consumo do mês.
    db.session.add(RadarRun(radar_id=radar.id, started_at=datetime(2026, 12, 1, 1, tzinfo=timezone.utc),
                            status=RunStatus.SUCCESS, queries=5))
    db.session.add(RadarRun(radar_id=radar.id, started_at=datetime(2026, 11, 20, tzinfo=timezone.utc),
                            status=RunStatus.SUCCESS))
    db.session.add(PriceDailySummary(comparison_key="k", day=date(2024, 6, 1), min_price=1, median_price=1,
                                     observations=1, currency="BRL"))
    db.session.add(PriceDailySummary(comparison_key="k", day=date(2025, 6, 1), min_price=1, median_price=1,
                                     observations=1, currency="BRL"))
    db.session.commit()
    counts = purge_old_data(cfg, now)
    assert counts["radar_runs"] == 1
    assert db.session.query(RadarRun).count() == 1
    assert counts["price_daily_summaries"] == 1  # 2 anos
    cfg["RETENTION_SUMMARY_DAYS"] = 100
    assert purge_old_data(cfg, now)["price_daily_summaries"] == 1
