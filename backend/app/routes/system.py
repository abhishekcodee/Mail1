import hmac

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import text

from app.database import db
from app.extensions import limiter
from app.utils.auth import admin_required
from app.utils.errors import APIError
from app.workers import runner
from app.workers.engine import run_once

bp = Blueprint("system", __name__)


@bp.get("/health")
@limiter.exempt
def health():
    try:
        db.session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db.session.rollback()
        db_ok = False
    body = {"status": "ok" if db_ok else "degraded", "database": db_ok, "worker": runner.is_running()}
    return jsonify(body), 200 if db_ok else 503


@bp.route("/cron/tick", methods=["GET", "POST"])
@limiter.limit("30 per minute")
def tick():
    """Wake-up endpoint for an external scheduler (GitHub Actions / cron-job.org).

    On Render's free plan the service sleeps after ~15 minutes without traffic; a periodic request
    here wakes it so the background worker continues pending campaigns. If the worker thread is not
    running (WORKER_ENABLED=false), a bounded slice of sending is done synchronously instead."""
    secret = current_app.config["CRON_SECRET"]
    supplied = request.headers.get("X-Cron-Secret") or request.args.get("secret") or ""
    if not secret or not hmac.compare_digest(secret, supplied):
        raise APIError("Forbidden", 403)
    if runner.is_running():
        return jsonify({"ok": True, "mode": "background-worker"})
    outcomes = run_once(f"cron:{runner.WORKER_ID}", time_budget=20)
    return jsonify({"ok": True, "mode": "inline", "outcomes": outcomes})


@bp.get("/system/info")
@admin_required
def info():
    cfg = current_app.config
    return jsonify({
        "environment": cfg["ENV_NAME"],
        "database": db.engine.dialect.name,
        "worker_running": runner.is_running(),
        "worker_id": runner.WORKER_ID,
        "max_upload_mb": cfg["MAX_CONTENT_LENGTH"] // (1024 * 1024),
        "max_recipients_per_upload": cfg["MAX_RECIPIENTS_PER_UPLOAD"],
        "default_daily_limit": cfg["DEFAULT_DAILY_LIMIT"],
    })
