import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.integrations.google import GoogleIdentity, GoogleTokenError


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def fake_google(monkeypatch):
    """Substitui a validação do Google: o 'token' é 'sub:email'."""

    def verify(token, client_id):
        if not token or ":" not in token:
            raise GoogleTokenError("Não foi possível validar o login do Google.")
        sub, email = token.split(":", 1)
        return GoogleIdentity(sub=sub, email=email, name="Fulano", picture=None)

    monkeypatch.setattr("app.routes.auth.verify_google_id_token", verify)


@pytest.fixture
def login(client, fake_google):
    def do(sub="g-1", email="a@example.com"):
        resp = client.post("/api/v1/auth/google", json={"credential": f"{sub}:{email}"})
        assert resp.status_code == 200, resp.get_json()
        return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}

    return do


@pytest.fixture(autouse=True)
def _reset_activity_cache():
    from app.services.activity import reset_cache

    reset_cache()
    yield
    reset_cache()
