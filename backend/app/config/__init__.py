import os
from datetime import timedelta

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

    # Autenticação. Sem GOOGLE_CLIENT_ID o login Google fica desabilitado, mas o app sobe.
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=int(os.getenv("JWT_ACCESS_MINUTES") or 60))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=int(os.getenv("JWT_REFRESH_DAYS") or 30))

    # Limites do MVP (requisitos.md, seção 13). Ajustáveis sem alterar código.
    # Novos cadastros pelo Google (administradores entram sempre). Editável na área admin.
    SIGNUPS_OPEN = (os.getenv("SIGNUPS_OPEN") or "true").strip().lower() not in ("0", "false", "no", "nao", "não")
    RADAR_MAX_ACTIVE_PER_USER = int(os.getenv("RADAR_MAX_ACTIVE_PER_USER") or 3)
    RADAR_FREQUENCIES_HOURS = [
        int(h) for h in (os.getenv("RADAR_FREQUENCIES_HOURS") or "6,12,24").split(",") if h.strip()
    ]
    RADAR_DEFAULT_FREQUENCY_HOURS = int(os.getenv("RADAR_DEFAULT_FREQUENCY_HOURS") or 12)
    RADAR_MAX_DATE_COMBINATIONS = int(os.getenv("RADAR_MAX_DATE_COMBINATIONS") or 7)
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "America/Sao_Paulo")

    # Monitoramento (worker + Beat). Valores da seção 13 do requisitos.md.
    RADAR_DISPATCH_INTERVAL_SECONDS = int(os.getenv("RADAR_DISPATCH_INTERVAL_SECONDS") or 60)
    RADAR_MANUAL_RUN_COOLDOWN_MINUTES = int(os.getenv("RADAR_MANUAL_RUN_COOLDOWN_MINUTES") or 10)
    FARE_CACHE_SECONDS = int(os.getenv("FARE_CACHE_SECONDS") or 3600)
    PRICE_REFERENCE_WINDOW_DAYS = int(os.getenv("PRICE_REFERENCE_WINDOW_DAYS") or 60)
    PRICE_REFERENCE_MIN_OBSERVATIONS = int(os.getenv("PRICE_REFERENCE_MIN_OBSERVATIONS") or 10)
    PRICE_REFERENCE_MIN_DAYS = int(os.getenv("PRICE_REFERENCE_MIN_DAYS") or 7)
    # Faixas de antecedência em dias (limites superiores); acima do último = faixa aberta.
    PRICE_LEAD_BANDS_DAYS = [int(d) for d in (os.getenv("PRICE_LEAD_BANDS_DAYS") or "14,30,60,120,240").split(",") if d.strip()]
    # RN011/RN012: % abaixo da média para Excelente, Ótima e Boa (Regular = 0% até a Boa).
    OFFER_CATEGORY_THRESHOLDS = [int(p) for p in (os.getenv("OFFER_CATEGORY_THRESHOLDS") or "30,20,10").split(",") if p.strip()]
    NOTIFY_MIN_PRICE_DROP_PERCENT = float(os.getenv("NOTIFY_MIN_PRICE_DROP_PERCENT") or 5)
    # Régua de engajamento: intervalo mínimo entre duas mensagens para a mesma pessoa.
    ENGAGEMENT_MIN_GAP_HOURS = int(os.getenv("ENGAGEMENT_MIN_GAP_HOURS") or 24)
    NOTIFY_MAX_OFFERS = int(os.getenv("NOTIFY_MAX_OFFERS") or 3)
    # Custo da Ignav e teto mensal (0 = sem teto). Alerta em IGNAV_BUDGET_ALERT_PERCENT.
    IGNAV_COST_PER_1000_USD = float(os.getenv("IGNAV_COST_PER_1000_USD") or 2)
    IGNAV_MONTHLY_BUDGET_USD = float(os.getenv("IGNAV_MONTHLY_BUDGET_USD") or 30)
    IGNAV_BUDGET_ALERT_PERCENT = float(os.getenv("IGNAV_BUDGET_ALERT_PERCENT") or 80)

    # E-mail (Resend). Sem chave ou remetente, o canal fica desligado sem impedir o boot.
    RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
    RESEND_FROM_EMAIL = os.getenv("RESEND_FROM_EMAIL", "").strip()
    RESEND_API_URL = os.getenv("RESEND_API_URL", "https://api.resend.com").rstrip("/")

    # WhatsApp (Evolution API v2). Sem as três variáveis, o canal fica desligado.
    EVOLUTION_API_URL = os.getenv("EVOLUTION_API_URL", "").strip().rstrip("/")
    EVOLUTION_API_KEY = os.getenv("EVOLUTION_API_KEY", "").strip()
    EVOLUTION_INSTANCE = os.getenv("EVOLUTION_INSTANCE", "").strip()

    NOTIFY_TIMEOUT_SECONDS = float(os.getenv("NOTIFY_TIMEOUT_SECONDS") or 15)

    # Retenção (requisitos.md, seção 13, item 6), em dias.
    RETENTION_OBSERVATION_DAYS = int(os.getenv("RETENTION_OBSERVATION_DAYS") or 90)
    RETENTION_SUMMARY_DAYS = int(os.getenv("RETENTION_SUMMARY_DAYS") or 730)
    RETENTION_NOTIFICATION_DAYS = int(os.getenv("RETENTION_NOTIFICATION_DAYS") or 365)
    RETENTION_LOG_DAYS = int(os.getenv("RETENTION_LOG_DAYS") or 30)
    RETENTION_OPPORTUNITY_DAYS = int(os.getenv("RETENTION_OPPORTUNITY_DAYS") or 90)

    # Monitoramento de erros: alerta aos administradores (no máximo um a cada N minutos).
    ADMIN_ALERT_INTERVAL_MINUTES = int(os.getenv("ADMIN_ALERT_INTERVAL_MINUTES") or 60)
    # Backup: horas sem backup bem-sucedido até a tela de saúde e o alerta reclamarem.
    BACKUP_MAX_AGE_HOURS = int(os.getenv("BACKUP_MAX_AGE_HOURS") or 30)
    # Sentry (opcional). Sem DSN, nada é enviado para fora.
    SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
    SENTRY_ENVIRONMENT = os.getenv("SENTRY_ENVIRONMENT", "").strip() or APP_ENV
    SENTRY_TRACES_SAMPLE_RATE = float(os.getenv("SENTRY_TRACES_SAMPLE_RATE") or 0)

    # Pagamentos (Stripe). Sem chave secreta e preço, a assinatura fica desligada sem impedir o boot.
    STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "").strip()
    STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    STRIPE_PRICE_ID_PRO = os.getenv("STRIPE_PRICE_ID_PRO", "").strip()
    #: Radares ativos de quem assina o Pro (o limite individual na ficha do usuário ainda vale mais).
    STRIPE_PRO_MAX_ACTIVE_RADARS = int(os.getenv("STRIPE_PRO_MAX_ACTIVE_RADARS") or 10)
    #: Dias de teste grátis contados do primeiro acesso, sem cartão. Depois o app pede a assinatura.
    STRIPE_TRIAL_DAYS = int(os.getenv("STRIPE_TRIAL_DAYS") or 7)
    #: Preço mensal do Pro (R$), usado no MRR de quem ainda não tem fatura paga registrada.
    PRO_PRICE_MONTHLY_BRL = float(os.getenv("PRO_PRICE_MONTHLY_BRL") or 19.90)
    #: Cotação do dólar para comparar o custo da Ignav (US$) com a receita (R$).
    USD_BRL_RATE = float(os.getenv("USD_BRL_RATE") or 5.40)

    # E-mails com acesso de administrador (consumo da Ignav), separados por vírgula.
    ADMIN_EMAILS = [e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()]

    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", APP_URL).split(",") if o.strip()]


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    IGNAV_API_KEY = ""
    RESEND_API_KEY = ""
    RESEND_FROM_EMAIL = ""
    EVOLUTION_API_URL = ""
    EVOLUTION_API_KEY = ""
    EVOLUTION_INSTANCE = ""
    APP_URL = "https://radar.test"
    GOOGLE_CLIENT_ID = "test-client.apps.googleusercontent.com"
    JWT_SECRET_KEY = "test-jwt-secret-with-at-least-32-bytes!!"
    SENTRY_DSN = ""
    STRIPE_SECRET_KEY = ""
    STRIPE_WEBHOOK_SECRET = ""
    STRIPE_PRICE_ID_PRO = ""
