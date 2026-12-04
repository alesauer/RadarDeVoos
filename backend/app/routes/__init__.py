import logging

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from .admin import admin_bp
from .airports import airports_bp
from .auth import auth_bp
from .billing import billing_bp
from .finance import finance_bp
from .health import health_bp
from .links import links_bp
from .me import me_bp
from .radars import radars_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(radars_bp, url_prefix="/api/v1/radars")
    app.register_blueprint(me_bp, url_prefix="/api/v1/me")
    app.register_blueprint(airports_bp, url_prefix="/api/v1/airports")
    app.register_blueprint(admin_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(finance_bp, url_prefix="/api/v1/admin/finance")
    app.register_blueprint(links_bp, url_prefix="/api/v1/r")
    app.register_blueprint(billing_bp, url_prefix="/api/v1/billing")

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        # Erros da API sempre em JSON.
        messages = {401: "Sessão expirada. Entre novamente.", 404: "Não encontrado."}
        return jsonify(error=messages.get(exc.code, exc.description), code=exc.name.lower().replace(" ", "_")), exc.code

    @app.errorhandler(Exception)
    def unexpected_error(exc: Exception):
        # Erro não tratado: registra para o administrador e responde em JSON.
        from ..extensions import db
        from ..models import EventLevel, EventSource
        from ..services.events import record_event

        if isinstance(exc, HTTPException):
            return http_error(exc)
        logging.getLogger("app.errors").exception("erro não tratado em %s %s", request.method, request.path)
        try:
            import sentry_sdk

            sentry_sdk.capture_exception(exc)  # sem SENTRY_DSN é um no-op
        except Exception:  # noqa: BLE001
            pass
        try:
            db.session.rollback()
        except Exception:  # noqa: BLE001
            pass
        record_event(
            EventLevel.ERROR, EventSource.API, f"{request.method} {request.path}: {type(exc).__name__}: {exc}"[:1000],
            detail={"method": request.method, "path": request.path},
        )
        return jsonify(error="Erro inesperado no servidor. Já fomos avisados; tente de novo em instantes.",
                       code="server_error"), 500
