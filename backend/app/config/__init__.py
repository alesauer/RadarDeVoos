import os

from sqlalchemy.engine import URL


def _database_url() -> str:
    """Usa DATABASE_URL se definido; senão monta a URL a partir das variáveis POSTGRES_*.

    Montar via URL.create evita problemas com caracteres especiais na senha.
    """
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit.replace("postgresql://", "postgresql+psycopg://", 1)
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "radar"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        host=os.getenv("POSTGRES_HOST", "database"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "radar"),
    ).render_as_string(hide_password=False)


class Config:
    APP_ENV = os.getenv("APP_ENV", "development")
    APP_URL = os.getenv("APP_URL", "http://localhost:8080")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret-change-me")

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/1")
    CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/2")

    # Ignav (busca de voos). Sem chave, a integração fica desabilitada sem impedir o boot.
    # IGNAV_API_URL é aceito por compatibilidade com o .env.example antigo.
    IGNAV_API_BASE_URL = os.getenv("IGNAV_API_BASE_URL") or os.getenv("IGNAV_API_URL") or "https://ignav.com/api"
    IGNAV_API_KEY = os.getenv("IGNAV_API_KEY", "")
    IGNAV_MARKET = os.getenv("IGNAV_MARKET", "BR")
    IGNAV_TIMEOUT_SECONDS = float(os.getenv("IGNAV_TIMEOUT_SECONDS") or 20)

    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", APP_URL).split(",") if o.strip()]


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    IGNAV_API_KEY = ""
