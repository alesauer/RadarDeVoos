"""Área financeira do administrador: receita, assinantes, pagamentos e sincronização com o Stripe."""
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, jsonify, request
from flask_jwt_extended import jwt_required

from ..extensions import db
from ..models import PaymentStatus
from ..services import admin as admin_service
from ..services import finance
from ..services.auth import is_admin
from .utils import current_user_or_404, error

finance_bp = Blueprint("finance", __name__)


def _admin():
    user = current_user_or_404()
    return user if is_admin(user) else None


def _forbidden():
    return error("Somente administradores.", 403, code="forbidden")


@finance_bp.get("")
@jwt_required()
def report():
    if not _admin():
        return _forbidden()
    try:
        months = min(max(int(request.args.get("months") or 12), 1), 36)
    except ValueError:
        months = 12
    return jsonify(finance.finance_report(current_app.config, months=months))


def _payment_filters():
    status = request.args.get("status") or None
    if status and status not in PaymentStatus.ALL:
        status = None
    return status, (request.args.get("q") or "").strip()[:100] or None


@finance_bp.get("/payments")
@jwt_required()
def payments():
    if not _admin():
        return _forbidden()
    status, q = _payment_filters()
    try:
        limit = int(request.args.get("limit") or 200)
    except ValueError:
        limit = 200
    return jsonify(payments=finance.list_payments(status, q, limit))


@finance_bp.get("/payments.csv")
@jwt_required()
def payments_csv():
    if not _admin():
        return _forbidden()
    status, q = _payment_filters()
    body = finance.payments_csv(finance.list_payments(status, q, 2000))
    name = f"pagamentos-{datetime.now(timezone.utc):%Y-%m-%d}.csv"
    return Response(body, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@finance_bp.post("/sync")
@jwt_required()
def sync():
    admin = _admin()
    if not admin:
        return _forbidden()
    if not current_app.config.get("STRIPE_SECRET_KEY"):
        return error("O Stripe não está configurado (STRIPE_SECRET_KEY).", 503, code="billing_disabled")
    try:
        result = finance.sync_payments(current_app.config)
    except Exception:  # noqa: BLE001
        db.session.rollback()
        current_app.logger.warning("sincronização financeira falhou", exc_info=True)
        return error("Não foi possível falar com o Stripe agora. Tente de novo em instantes.", 502, code="stripe_error")
    admin_service.audit(admin, "finance.sync", detail={k: result[k] for k in ("invoices", "charges")})
    db.session.commit()
    return jsonify(result=result, report=finance.finance_report(current_app.config))
