import logging

import click
from flask import Flask, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import get_config
from app.database import db, migrate
from app.extensions import cors, jwt, limiter
from app.utils.errors import register_error_handlers


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__)
    config = get_config(config_name)
    app.config.from_object(config)
    app.config["ENV_NAME"] = config.ENV_NAME if config_name != "testing" else "testing"
    _check_secrets(app)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # Render terminates TLS at its proxy

    db.init_app(app)
    from app import models as _models  # noqa: F401 - register models for migrations
    migrate.init_app(app, db, directory=_migrations_dir())
    jwt.init_app(app)
    limiter.init_app(app)

    origins = [app.config["FRONTEND_URL"].rstrip("/"), *app.config["CORS_EXTRA_ORIGINS"]]
    if app.config["ENV_NAME"] != "production":
        origins += ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173"]
    cors.init_app(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=False,
                  allow_headers=["Authorization", "Content-Type", "X-Cron-Secret"],
                  expose_headers=["Content-Disposition"], max_age=600)

    _register_jwt_handlers()
    register_error_handlers(app)
    from app.routes import register_blueprints
    register_blueprints(app)

    @app.after_request
    def _security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.get("/")
    def root():
        return jsonify({"service": "Sendwise Bulk Mail API", "health": "/api/health"})

    _register_cli(app)
    return app


def _migrations_dir() -> str:
    import os
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")


def _check_secrets(app: Flask):
    if app.config["ENV_NAME"] == "production":
        for key in ("SECRET_KEY", "JWT_SECRET_KEY"):
            if len(app.config.get(key) or "") < 32:
                raise RuntimeError(f"{key} must be set to a random value of at least 32 characters in production")
        if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
            raise RuntimeError("DATABASE_URL must point to PostgreSQL (e.g. Supabase) in production; "
                               "refusing to store production data in a local SQLite file")
        if app.config["FRONTEND_URL"].startswith("http://localhost"):
            logging.getLogger(__name__).warning("FRONTEND_URL is still localhost: CORS will block the deployed frontend")


def _register_jwt_handlers():
    @jwt.unauthorized_loader
    def _missing(reason):
        return jsonify({"error": "Authentication required"}), 401

    @jwt.invalid_token_loader
    def _invalid(reason):
        return jsonify({"error": "Invalid session, please sign in again"}), 401

    @jwt.expired_token_loader
    def _expired(header, payload):
        return jsonify({"error": "Your session has expired, please sign in again"}), 401


def ensure_admin(app: Flask) -> None:
    """Create the first administrator from ADMIN_EMAIL / ADMIN_PASSWORD if it does not exist yet."""
    email, password = app.config.get("ADMIN_EMAIL"), app.config.get("ADMIN_PASSWORD")
    if not email or not password:
        return
    from sqlalchemy import func, select
    from app.models import User
    with app.app_context():
        try:
            if db.session.scalars(select(User).where(func.lower(User.email) == email.lower())).first():
                return
            user = User(email=email.lower(), name=app.config.get("ADMIN_NAME") or "Administrator", is_admin=True)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            logging.getLogger(__name__).info("Created administrator %s", email)
        except Exception:  # noqa: BLE001 - tables may not exist before the first migration
            db.session.rollback()
            logging.getLogger(__name__).exception("Could not bootstrap the administrator account")


def _register_cli(app: Flask):
    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", default="Administrator")
    @click.password_option()
    def create_admin(email, name, password):
        """Create or reset an administrator account."""
        from sqlalchemy import func, select
        from app.models import User
        if len(password) < 10:
            raise click.ClickException("Password must be at least 10 characters")
        user = db.session.scalars(select(User).where(func.lower(User.email) == email.lower())).first()
        if user:
            user.set_password(password)
            user.is_admin = True
            user.is_active = True
            click.echo(f"Password reset for {email}")
        else:
            user = User(email=email.lower(), name=name, is_admin=True)
            user.set_password(password)
            db.session.add(user)
            click.echo(f"Administrator {email} created")
        db.session.commit()

    @app.cli.command("run-worker")
    def run_worker_cmd():
        """Run the sending worker in the foreground (optional separate process)."""
        import time
        from app.workers.runner import start_worker, stop_worker
        start_worker(app)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            stop_worker()
