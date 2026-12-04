from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import Payment, User
from app.services import finance
from tests.test_billing import send, stripe_on, sub_obj  # noqa: F401  (fixture)

ADMIN = "chefe@example.com"


def invoice(iid, customer, status="paid", amount=1990, sub="sub_1", reason="subscription_cycle", created=None,
            attempts=1, paid_at=None, pi=None):
    created = created or int(datetime.now(timezone.utc).timestamp())
    inv = {"id": iid, "object": "invoice", "customer": customer, "status": status, "number": f"N-{iid}",
           "billing_reason": reason, "currency": "brl", "amount_due": amount,
           "amount_paid": amount if status == "paid" else 0, "attempt_count": attempts, "created": created,
           "customer_email": "a@example.com", "hosted_invoice_url": f"https://invoice.test/{iid}",
           "parent": {"subscription_details": {"subscription": sub}},
           "status_transitions": {"paid_at": paid_at or created if status == "paid" else None}}
    if pi:
        inv["payments"] = {"data": [{"payment": {"type": "payment_intent", "payment_intent": pi}}]}
    return inv


def _admin(app, login):
    app.config["ADMIN_EMAILS"] = [ADMIN]
    return login("g-admin", ADMIN)


def test_finance_requires_admin(client, login):
    h = login()
    assert client.get("/api/v1/admin/finance", headers=h).status_code == 403
    assert client.post("/api/v1/admin/finance/sync", headers=h).status_code == 403


def test_webhook_records_payments_and_report(app, client, login, stripe_on):
    _, subs = stripe_on
    login()
    user = db.session.scalar(db.select(User).where(User.email == "a@example.com"))
    user.stripe_customer_id = "cus_1"
    db.session.commit()
    subs["sub_1"] = {**sub_obj("sub_1", "cus_1", "active", user.id), "start_date": 1764000000}

    assert send(client, {"id": "evt_1", "type": "invoice.paid", "data": {"object": invoice("in_1", "cus_1", pi="pi_1")}}).status_code == 200
    p = db.session.scalar(db.select(Payment))
    assert p.status == "paid" and p.amount_paid == 1990 and p.user_id == user.id and p.stripe_payment_intent_id == "pi_1"
    assert user.subscription_status == "active" and user.subscription_started_at is not None

    # Falha numa segunda fatura
    send(client, {"id": "evt_2", "type": "invoice.payment_failed",
                  "data": {"object": invoice("in_2", "cus_1", status="open", attempts=2)}})
    failed = db.session.scalar(db.select(Payment).where(Payment.stripe_invoice_id == "in_2"))
    assert failed.status == "failed" and failed.attempt_count == 2

    # Reembolso parcial e taxa pela cobrança
    send(client, {"id": "evt_3", "type": "charge.refunded", "data": {"object": {
        "id": "ch_1", "payment_intent": "pi_1", "amount_refunded": 500, "status": "succeeded",
        "refunds": {"data": [{"created": int(datetime.now(timezone.utc).timestamp())}]}}}})
    db.session.refresh(p)
    assert p.amount_refunded == 500 and p.status == "paid" and p.stripe_charge_id == "ch_1"

    h = _admin(app, login)
    data = client.get("/api/v1/admin/finance", headers=h).get_json()
    assert data["kpis"]["mrr"] == 19.9 and data["kpis"]["paying"] == 1
    assert data["kpis"]["revenue_month"] == 19.9
    assert data["months"][-1]["refunds"] == 5.0 and data["months"][-1]["net"] == 14.9
    assert len(data["failed_payments"]) == 1 and data["failed_payments"][0]["email"] == "a@example.com"
    assert data["conversion"]["all_time"]["trial_ended"] == 0
    assert len(data["months"]) == 12

    rows = client.get("/api/v1/admin/finance/payments?status=failed", headers=h).get_json()["payments"]
    assert [r["invoice_id"] for r in rows] == ["in_2"]
    csv = client.get("/api/v1/admin/finance/payments.csv", headers=h)
    assert csv.status_code == 200 and "N-in_1" in csv.get_data(as_text=True)


def test_sync_imports_invoices_fees_and_refunds(app, client, login, stripe_on, monkeypatch):
    login()
    user = db.session.scalar(db.select(User).where(User.email == "a@example.com"))
    user.stripe_customer_id = "cus_1"
    user.stripe_subscription_id = "sub_1"
    user.subscription_status = "past_due"
    db.session.commit()
    month_ago = int((datetime.now(timezone.utc) - timedelta(days=35)).timestamp())
    invoices = [invoice("in_old", "cus_1", created=month_ago, amount=1490, reason="subscription_create"),
                invoice("in_new", "cus_1", status="open", attempts=3)]
    charges = [{"id": "ch_old", "invoice": "in_old", "amount_refunded": 1490, "status": "succeeded",
                "balance_transaction": {"fee": 99}}]
    monkeypatch.setattr(finance, "stripe_list_invoices", lambda cfg, since: invoices)
    monkeypatch.setattr(finance, "stripe_list_charges", lambda cfg, since: charges)

    h = _admin(app, login)
    resp = client.post("/api/v1/admin/finance/sync", headers=h)
    assert resp.status_code == 200, resp.get_json()
    report = resp.get_json()["report"]
    old = db.session.scalar(db.select(Payment).where(Payment.stripe_invoice_id == "in_old"))
    assert old.status == "refunded" and old.fee == 99
    assert report["last_sync"] is not None
    # MRR usa o último valor pago da assinatura (com cupom), não o preço de tabela
    assert report["kpis"]["mrr"] == 14.9
    assert report["subscribers"]["past_due"] == 1
    assert report["delinquent"][0]["last_payment"]["invoice_id"] == "in_new"
    # Sincronizar de novo não duplica
    client.post("/api/v1/admin/finance/sync", headers=h)
    assert db.session.scalar(db.select(db.func.count(Payment.id))) == 2


def test_conversion_counts_trial_end(app, client, login, stripe_on):
    login("g-1", "a@example.com")
    login("g-2", "b@example.com")
    past = datetime.now(timezone.utc) - timedelta(days=1)
    for u in db.session.scalars(db.select(User)):
        u.trial_ends_at = past
    paid_user = db.session.scalar(db.select(User).where(User.email == "b@example.com"))
    paid_user.subscription_status = "active"
    paid_user.stripe_subscription_id = "sub_9"
    db.session.commit()
    h = _admin(app, login)
    conv = client.get("/api/v1/admin/finance", headers=h).get_json()["conversion"]
    assert conv["all_time"] == {"trial_ended": 2, "converted": 1, "rate": 50.0}


def test_sync_without_stripe(app, client, login):
    h = _admin(app, login)
    assert client.post("/api/v1/admin/finance/sync", headers=h).status_code == 503
    data = client.get("/api/v1/admin/finance", headers=h).get_json()
    assert data["enabled"] is False and data["kpis"]["mrr"] == 0
