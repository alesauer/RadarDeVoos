import logging

from flask import Flask

from .config import Config
from .extensions import cors, db, jwt, migrate


def create_app(config_class: type = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if app.config["JWT_SECRET_KEY"].startswith("dev-") and app.config.get("APP_ENV") == "production":
        logging.getLogger(__name__).error(
            "JWT_SECRET_KEY está com o valor padrão: defina um segredo forte no ambiente antes de liberar o login."
        )

    _init_sentry(app)
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    _register_jwt_handlers()

    from . import models  # noqa: F401  (registra os modelos para o Alembic)
    from .routes import register_blueprints

    register_blueprints(app)
    return app


def _init_sentry(app: Flask) -> None:
    """Sentry é opcional: só liga com SENTRY_DSN, e qualquer problema aqui não impede o boot."""
    dsn = app.config.get("SENTRY_DSN")
    if not dsn:
        return
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=dsn,
            environment=app.config.get("SENTRY_ENVIRONMENT") or None,
            traces_sample_rate=float(app.config.get("SENTRY_TRACES_SAMPLE_RATE") or 0),
            send_default_pii=False,
        )
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Sentry não pôde ser iniciado; seguindo sem ele.")


def _register_jwt_handlers() -> None:
    """Respostas de autenticação em JSON e em português, sempre 401."""
    from flask import jsonify

    def unauthorized(reason: str):
        return jsonify(error="Sessão expirada ou inválida. Entre novamente.", code="unauthorized"), 401

    jwt.unauthorized_loader(unauthorized)
    jwt.invalid_token_loader(unauthorized)
    jwt.expired_token_loader(lambda header, payload: unauthorized("expired"))
    jwt.revoked_token_loader(lambda header, payload: unauthorized("revoked"))
    jwt.user_lookup_error_loader(lambda header, payload: unauthorized("user"))
