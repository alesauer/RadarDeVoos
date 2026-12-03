from flask import abort, jsonify
from flask_jwt_extended import get_jwt_identity

from ..extensions import db
from ..models import User


def error(message: str, status: int, *, code: str | None = None, **extra):
    body = {"error": message}
    if code:
        body["code"] = code
    body.update(extra)
    return jsonify(body), status


def current_user_or_404() -> User:
    try:
        user_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        abort(401)
    user = db.session.get(User, user_id)
    if user is None:
        abort(401)
    return user
