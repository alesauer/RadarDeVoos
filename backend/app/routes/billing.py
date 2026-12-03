"""Assinatura do plano Pro: status, Checkout, portal do cliente e webhook do Stripe."""
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required

from ..services import billing
from .utils import current_user_or_404, error

billing_bp = Blueprint("billing", __name__)


@billing_bp.get("")
@jwt_required()
def status():
    return jsonify(subscription=billing.subscription_summary(current_user_or_404(), current_app.config))


@billing_bp.post("/checkout")
@jwt_required()
def checkout():
    user = current_user_or_404()
    try:
        url = billing.create_checkout_url(user, current_app.config)
    except billing.BillingError as exc:
        return error(exc.message, exc.status, code=exc.code)
    return jsonify(url=url)


@billing_bp.post("/portal")
@jwt_required()
def portal():
    user = current_user_or_404()
    try:
        url = billing.create_portal_url(user, current_app.config)
    except billing.BillingError as exc:
        return error(exc.message, exc.status, code=exc.code)
    return jsonify(url=url)


@billing_bp.post("/webhook")
def webhook():
    cfg = current_app.config
    secret = cfg.get("STRIPE_WEBHOOK_SECRET")
    if not secret or not cfg.get("STRIPE_SECRET_KEY"):
        return error("Webhook do Stripe não configurado.", 503, code="billing_disabled")
    try:
        event = billing.verify_webhook(request.get_data(), request.headers.get("Stripe-Signature", ""), secret)
    except billing.BillingError as exc:
        current_app.logger.warning("webhook do Stripe recusado: %s", exc.message)
        return error(exc.message, exc.status, code=exc.code)
    result = billing.handle_event(event, cfg)
    current_app.logger.info("webhook do Stripe %s: %s", event.get("id"), result)
    return jsonify(received=True)
