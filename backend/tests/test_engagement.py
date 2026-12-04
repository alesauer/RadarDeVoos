from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import EngagementRule, EngagementTrigger, MessageTemplate, Notification, User
from app.services import engagement
from tests.test_admin_area import setup_admin
from tests.test_radars import payload

# 15h em Brasília: dentro da janela padrão de envio (9 às 21).
NOON = datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)


def rule(trigger):
    engagement.ensure_defaults()
    return db.session.scalar(db.select(EngagementRule).where(EngagementRule.trigger == trigger))


def make_user(client, login, sub, email, created_hours_ago, phone=None):
    h = login(sub=sub, email=email)
    if phone:
        client.patch("/api/v1/me/preferences", headers=h, json={"whatsapp_phone": phone})
    user = db.session.scalar(db.select(User).where(User.email == email))
    user.created_at = NOON - timedelta(hours=created_hours_ago)
    user.last_seen_at = user.created_at
    db.session.commit()
    return user, h


def test_defaults_are_created_once_and_only_trial_expired_is_on(app):
    engagement.ensure_defaults()
    engagement.ensure_defaults()
    rules = db.session.scalars(db.select(EngagementRule)).all()
    assert len(rules) == len(engagement.DEFAULT_RULES)
    assert {r.trigger for r in rules if r.enabled} == {EngagementTrigger.TRIAL_EXPIRED}
    assert all(r.template_id for r in rules)


def test_no_radar_after_24h_sends_whatsapp_once_with_link(app, client, login):
    r = rule(EngagementTrigger.NO_RADAR)
    r.enabled = True
    db.session.commit()
    ana, _ = make_user(client, login, "g-ana", "ana@example.com", 30, phone="(11) 98765-4321")
    make_user(client, login, "g-bia", "bia@example.com", 10)  # só 10h: ainda não
    _, h_caio = make_user(client, login, "g-caio", "caio@example.com", 30)
    client.post("/api/v1/radars", json=payload(), headers=h_caio)  # já criou radar
    make_user(client, login, "g-duda", "duda@example.com", 24 * 10)  # passou da janela de 72h

    engagement.run_engagement(app.config, NOON)
    notes = db.session.scalars(db.select(Notification).where(Notification.engagement_rule_id == r.id)).all()
    assert [(n.user_id, n.channel) for n in notes] == [(ana.id, "whatsapp")]
    assert "https://radar.test/radares/novo" in notes[0].body_text
    assert "Oi, Fulano!" in notes[0].body_text

    # Rodar de novo (ou mais tarde) não duplica.
    engagement.run_engagement(app.config, NOON + timedelta(hours=1))
    engagement.run_engagement(app.config, NOON + timedelta(days=3))
    assert db.session.query(Notification).filter_by(engagement_rule_id=r.id, user_id=ana.id).count() == 1
    # Bia completou 24h depois e recebe a dela.
    assert db.session.query(Notification).filter_by(engagement_rule_id=r.id).count() == 2


def test_falls_back_to_email_and_respects_send_window(app, client, login):
    r = rule(EngagementTrigger.NO_RADAR)
    r.enabled = True
    db.session.commit()
    make_user(client, login, "g-ana", "ana@example.com", 30)
    night = datetime(2026, 12, 5, 4, 0, tzinfo=timezone.utc)  # 1h da manhã em Brasília
    assert engagement.run_engagement(app.config, night) == []
    assert db.session.query(Notification).count() == 0
    engagement.run_engagement(app.config, NOON)
    note = db.session.scalar(db.select(Notification))
    assert note.channel == "email" and note.body_html and "radar.test" in note.body_html


def test_inactive_repeats_and_resets_when_user_returns(app, client, login):
    app.config["ENGAGEMENT_MIN_GAP_HOURS"] = 0
    r = rule(EngagementTrigger.INACTIVE)
    r.enabled, r.delay_hours, r.repeat_every_hours, r.max_sends = True, 72, 48, 2
    db.session.commit()
    ana, _ = make_user(client, login, "g-ana", "ana@example.com", 24 * 5)

    def count():
        return db.session.query(Notification).filter_by(engagement_rule_id=r.id).count()

    engagement.run_engagement(app.config, NOON)
    assert count() == 1
    engagement.run_engagement(app.config, NOON + timedelta(hours=24))
    assert count() == 1  # ainda não passou o intervalo de repetição
    engagement.run_engagement(app.config, NOON + timedelta(hours=49))
    assert count() == 2
    engagement.run_engagement(app.config, NOON + timedelta(days=10))
    assert count() == 2  # chegou ao máximo do ciclo
    # Voltou ao app: novo ciclo depois de mais 72h sumida.
    ana.last_seen_at = NOON + timedelta(days=10)
    db.session.commit()
    engagement.run_engagement(app.config, NOON + timedelta(days=11))
    assert count() == 2
    engagement.run_engagement(app.config, NOON + timedelta(days=13, hours=1))
    assert count() == 3


def test_min_gap_between_rules(app, client, login):
    app.config["ENGAGEMENT_MIN_GAP_HOURS"] = 24
    for trig in (EngagementTrigger.NO_RADAR, EngagementTrigger.INACTIVE):
        r = rule(trig)
        r.enabled, r.delay_hours, r.max_age_hours = True, 24, None
    db.session.commit()
    make_user(client, login, "g-ana", "ana@example.com", 48)
    engagement.run_engagement(app.config, NOON)
    assert db.session.query(Notification).count() == 1
    engagement.run_engagement(app.config, NOON + timedelta(hours=25))
    assert db.session.query(Notification).count() == 2


def test_trial_expired_uses_rule_text_and_switch(app, client, login):
    from app.services import billing

    app.config.update(STRIPE_SECRET_KEY="sk_test_x", STRIPE_PRICE_ID_PRO="price_pro")
    r = rule(EngagementTrigger.TRIAL_EXPIRED)
    r.template.body = "Acabou, {primeiro_nome}. Assine: {link_assinar}"
    r.enabled = False
    db.session.commit()
    login()
    user = db.session.scalar(db.select(User))
    user.trial_ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()
    assert billing.notify_expired_trials(app.config) == []
    assert user.trial_expired_notified_at is None
    r.enabled = True
    db.session.commit()
    billing.notify_expired_trials(app.config)
    note = db.session.scalar(db.select(Notification))
    assert note.body_text == "Acabou, Fulano. Assine: https://radar.test/assinar"
    assert note.engagement_rule_id == r.id


def test_admin_api_rules_templates_preview_and_test(app, client, login):
    admin = setup_admin(app, login)
    h = login(sub="g-ana", email="ana@example.com")
    assert client.get("/api/v1/admin/engagement", headers=h).status_code == 403

    data = client.get("/api/v1/admin/engagement", headers=admin).get_json()
    assert {t for t in data["triggers"]} >= {"no_radar", "inactive"}
    assert any(v["key"] == "link" and v["example"] == "https://radar.test" for v in data["variables"])

    resp = client.post("/api/v1/admin/engagement/templates", headers=admin,
                       json={"name": "Promo", "subject": "Oi {primeiro_nome}", "body": "Veja {link} {xyz}"})
    assert resp.status_code == 422 and "xyz" in resp.get_json()["fields"]["body"]
    tpl = client.post("/api/v1/admin/engagement/templates", headers=admin,
                      json={"name": "Promo", "subject": "Oi {primeiro_nome}", "body": "Veja {link}"}).get_json()["template"]

    resp = client.post("/api/v1/admin/engagement/rules", headers=admin, json={
        "name": "Sumidos 3 dias", "trigger": "inactive", "delay_hours": 72, "repeat_every_hours": 168,
        "max_sends": 3, "channel": "email", "send_hour_start": 10, "send_hour_end": 20, "template_id": tpl["id"],
    })
    assert resp.status_code == 201, resp.get_json()
    rid = resp.get_json()["rule"]["id"]
    bad = client.patch(f"/api/v1/admin/engagement/rules/{rid}", headers=admin,
                       json={"send_hour_start": 20, "send_hour_end": 10})
    assert bad.status_code == 422
    assert client.patch(f"/api/v1/admin/engagement/rules/{rid}", headers=admin, json={"enabled": True}).status_code == 200

    # Template em uso não pode ser excluído.
    assert client.delete(f"/api/v1/admin/engagement/templates/{tpl['id']}", headers=admin).status_code == 409

    ana = db.session.scalar(db.select(User).where(User.email == "ana@example.com"))
    ana.last_seen_at = datetime.now(timezone.utc) - timedelta(days=4)
    db.session.commit()
    prev = client.get(f"/api/v1/admin/engagement/rules/{rid}/preview", headers=admin).get_json()
    assert prev["count"] == 1 and prev["users"][0]["email"] == "ana@example.com"
    assert prev["sample"]["text"] == "Veja https://radar.test"

    test = client.post(f"/api/v1/admin/engagement/rules/{rid}/test", headers=admin).get_json()
    assert test["results"][0]["recipient"] == ADMIN_EMAIL and test["results"][0]["status"] == "skipped"

    system = next(r for r in data["rules"] if r["trigger"] == "trial_expired")
    assert client.delete(f"/api/v1/admin/engagement/rules/{system['id']}", headers=admin).status_code == 409
    assert client.delete(f"/api/v1/admin/engagement/rules/{rid}", headers=admin).status_code == 204
    assert client.get("/api/v1/admin/engagement/sends", headers=admin).status_code == 200


ADMIN_EMAIL = "chefe@example.com"
