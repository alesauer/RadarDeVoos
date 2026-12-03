from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from .airports import airports_bp
from .auth import auth_bp
from .health import health_bp
from .me import me_bp
from .radars import radars_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(radars_bp, url_prefix="/api/v1/radars")
    app.register_blueprint(me_bp, url_prefix="/api/v1/me")
    app.register_blueprint(airports_bp, url_prefix="/api/v1/airports")

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        # Erros da API sempre em JSON.
        messages = {401: "Sessão expirada. Entre novamente.", 404: "Não encontrado."}
        return jsonify(error=messages.get(exc.code, exc.description), code=exc.name.lower().replace(" ", "_")), exc.code
