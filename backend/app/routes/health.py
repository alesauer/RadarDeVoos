import logging

import redis
from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from ..extensions import db

health_bp = Blueprint("health", __name__)
log = logging.getLogger(__name__)


@health_bp.get("/health")
def health():
    """Liveness: o processo HTTP está de pé."""
    return jsonify(status="ok"), 200


@health_bp.get("/health/ready")
def ready():
    """Readiness: verifica PostgreSQL e Redis."""
    checks = {}
    try:
        db.session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        log.exception("health: database check failed")
        checks["database"] = "error"
    try:
        redis.Redis.from_url(current_app.config["REDIS_URL"], socket_timeout=2).ping()
        checks["redis"] = "ok"
    except Exception:
        log.exception("health: redis check failed")
        checks["redis"] = "error"

    ok = all(v == "ok" for v in checks.values())
    # Integrações opcionais: só informam se estão configuradas, sem afetar o status.
    integrations = {"ignav": "configured" if current_app.config.get("IGNAV_API_KEY") else "disabled"}
    return jsonify(status="ok" if ok else "degraded", checks=checks, integrations=integrations), 200 if ok else 503
