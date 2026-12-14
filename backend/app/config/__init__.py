"""Environment-based configuration.

Local development: copy .env.example to .env (SQLite is used when DATABASE_URL is unset).
Production (Render): set the variables in the Render dashboard / render.yaml.
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def normalize_database_url(url: str | None) -> str:
    if not url:
        os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)
        return "sqlite:///" + os.path.join(BASE_DIR, "instance", "bulkmail.db")
    # Supabase / Heroku style URLs use "postgres://", SQLAlchemy needs "postgresql://"
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    return url


class Config:
    ENV_NAME = os.getenv("APP_ENV", "development")
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    # Key used to encrypt the SMTP password at rest. Falls back to a key derived from SECRET_KEY.
    ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "")

    SQLALCHEMY_DATABASE_URI = normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # pre_ping/recycle: Supabase's pooler closes idle connections; avoids "server closed the connection".
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=_int("JWT_EXPIRES_HOURS", 12))
    JWT_TOKEN_LOCATION = ["headers"]

    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
    # Extra allowed CORS origins, comma separated (e.g. Vercel preview URLs)
    CORS_EXTRA_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_EXTRA_ORIGINS", "").split(",") if o.strip()]

    MAX_CONTENT_LENGTH = _int("MAX_UPLOAD_MB", 5) * 1024 * 1024
    MAX_RECIPIENTS_PER_UPLOAD = _int("MAX_RECIPIENTS_PER_UPLOAD", 20000)

    # Default SMTP settings (used when nothing has been saved in the SMTP settings page)
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = _int("SMTP_PORT", 587)
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_SENDER_NAME = os.getenv("SMTP_SENDER_NAME", "")
    SMTP_SENDER_EMAIL = os.getenv("SMTP_SENDER_EMAIL", "")
    SMTP_TIMEOUT = _int("SMTP_TIMEOUT", 30)

    # Sending engine
    WORKER_ENABLED = _bool("WORKER_ENABLED", True)
    WORKER_POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "5"))
    WORKER_LEASE_SECONDS = _int("WORKER_LEASE_SECONDS", 90)
    DEFAULT_SEND_DELAY_SECONDS = float(os.getenv("DEFAULT_SEND_DELAY_SECONDS", "3"))
    DEFAULT_MAX_RETRIES = _int("DEFAULT_MAX_RETRIES", 3)
    # Gmail consumer accounts allow ~500 messages / rolling 24h, Workspace ~2000.
    DEFAULT_DAILY_LIMIT = _int("DEFAULT_DAILY_LIMIT", 450)
    CRON_SECRET = os.getenv("CRON_SECRET", "")

    # Optional first-run admin bootstrap
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Administrator")

    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_DEFAULT = os.getenv("RATELIMIT_DEFAULT", "600 per minute")
    RATELIMIT_HEADERS_ENABLED = True

    @property
    def is_production(self) -> bool:
        return self.ENV_NAME == "production"


class DevelopmentConfig(Config):
    DEBUG = True
    SECRET_KEY = Config.SECRET_KEY or "dev-secret-key-change-me"
    JWT_SECRET_KEY = Config.JWT_SECRET_KEY or "dev-jwt-secret-change-me-please-0123456789"


class ProductionConfig(Config):
    DEBUG = False


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret"
    JWT_SECRET_KEY = "test-jwt-secret-key-that-is-long-enough-123"
    SQLALCHEMY_DATABASE_URI = normalize_database_url(os.getenv("TEST_DATABASE_URL") or "sqlite://")
    WORKER_ENABLED = False
    RATELIMIT_ENABLED = False
    ADMIN_EMAIL = ""
    ADMIN_PASSWORD = ""


def get_config(name: str | None = None):
    name = name or os.getenv("APP_ENV", "development")
    return {"production": ProductionConfig, "testing": TestingConfig}.get(name, DevelopmentConfig)
