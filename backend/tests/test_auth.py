from app.config import TestConfig
from app import create_app


def test_config_exposes_client_id(client):
    body = client.get("/api/v1/auth/config").get_json()
    assert body == {"google_enabled": True, "google_client_id": TestConfig.GOOGLE_CLIENT_ID}


def test_google_disabled_without_client_id():
    class NoGoogle(TestConfig):
        GOOGLE_CLIENT_ID = ""

    app = create_app(NoGoogle)
    c = app.test_client()
    assert c.get("/api/v1/auth/config").get_json()["google_enabled"] is False
    resp = c.post("/api/v1/auth/google", json={"credential": "x"})
    assert resp.status_code == 503
    assert resp.get_json()["code"] == "google_disabled"


def test_invalid_token_rejected(client, fake_google):
    resp = client.post("/api/v1/auth/google", json={"credential": "garbage"})
    assert resp.status_code == 401


def test_login_creates_user_once_and_me(client, login):
    headers = login("sub-1", "Ana@Example.com")
    me = client.get("/api/v1/auth/me", headers=headers).get_json()["user"]
    assert me["email"] == "Ana@Example.com"
    login("sub-1", "ana@example.com")
    from app.models import User
    from app.extensions import db

    assert db.session.query(User).count() == 1


def test_same_email_different_sub_is_not_linked(client, login):
    login("sub-1", "x@example.com")
    login("sub-2", "x@example.com")
    from app.models import User
    from app.extensions import db

    assert db.session.query(User).count() == 2


def test_refresh_and_protected_routes(client, fake_google):
    tokens = client.post("/api/v1/auth/google", json={"credential": "s:e@x.com"}).get_json()
    assert client.get("/api/v1/auth/me").status_code == 401
    # refresh token não serve como access token
    bad = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert bad.status_code == 401
    resp = client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert resp.status_code == 200
    new = resp.get_json()["access_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new}"}).status_code == 200


def test_real_verifier_rejects_garbage():
    import pytest

    from app.integrations.google import GoogleTokenError, verify_google_id_token

    for token in ("", "not-a-jwt", "a.b.c"):
        with pytest.raises(GoogleTokenError):
            verify_google_id_token(token, "client")
