from flask import Flask

from .health import health_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(health_bp, url_prefix="/api")
    # Rotas de negócio ficam sob /api/v1, ex.:
    # app.register_blueprint(radars_bp, url_prefix="/api/v1/radars")
