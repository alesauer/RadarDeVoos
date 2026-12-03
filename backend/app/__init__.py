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
    _register_request_hooks(app)
    return app


def _register_request_hooks(app: Flask) -> None:
    from flask import request
    from flask_jwt_extended import get_jwt, verify_jwt_in_request

    from .services.activity import touch_user
    from .services.settings import apply_settings

    @app.before_request
    def _before():
        if not request.path.startswith("/api/"):
            return
        apply_settings(app.config)
        # Último acesso: só com token de acesso válido; nunca bloqueia a requisição.
        if request.headers.get("Authorization", "").startswith("Bearer "):
            try:
                verify_jwt_in_request(optional=True)
                claims = get_jwt()
                if claims and claims.get("type") == "access":
                    touch_user(int(claims["sub"]), app.config.get("APP_TIMEZONE", "America/Sao_Paulo"))
            except Exception:  # noqa: BLE001
                pass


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
