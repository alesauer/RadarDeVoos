from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, jwt_required

from ..integrations.google import GoogleTokenError, verify_google_id_token
from ..services.auth import LoginRefused, is_admin, issue_tokens, login_with_google
from .utils import current_user_or_404, error

auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/config")
def auth_config():
    """Configuração pública para o frontend (o client_id do Google não é segredo)."""
    client_id = current_app.config.get("GOOGLE_CLIENT_ID") or None
    return jsonify(google_enabled=bool(client_id), google_client_id=client_id)


@auth_bp.post("/google")
def google_login():
    client_id = current_app.config.get("GOOGLE_CLIENT_ID")
    if not client_id:
        return error("Login com Google ainda não foi configurado.", 503, code="google_disabled")
    credential = (request.get_json(silent=True) or {}).get("credential")
    try:
        identity = verify_google_id_token(credential or "", client_id)
    except GoogleTokenError as exc:
        return error(str(exc), 401, code="invalid_google_token")
    try:
        user = login_with_google(identity)
    except LoginRefused as exc:
        return error(str(exc), 403, code=exc.code)
    from ..services.activity import touch_user

    touch_user(user.id, current_app.config.get("APP_TIMEZONE", "America/Sao_Paulo"), force=True)
    return jsonify(issue_tokens(user))


@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user = current_user_or_404()
    return jsonify(access_token=create_access_token(identity=str(user.id)))


@auth_bp.get("/me")
@jwt_required()
def me():
    user = current_user_or_404()
    return jsonify(user={**user.to_dict(), "is_admin": is_admin(user)})


@auth_bp.post("/logout")
def logout():
    # Sessão sem estado: o cliente descarta os tokens, que expiram sozinhos.
    return "", 204
