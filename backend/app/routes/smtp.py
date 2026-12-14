from flask import Blueprint, g, jsonify

from app.controllers import smtp_controller as sc
from app.controllers.campaign_controller import get_campaign
from app.extensions import limiter
from app.routes import json_body
from app.services.smtp_service import public_config
from app.utils.auth import admin_required

bp = Blueprint("smtp", __name__)


@bp.get("/smtp")
@admin_required
def get_settings():
    return jsonify(public_config(g.user.id))


@bp.put("/smtp")
@admin_required
def save():
    sc.save_settings(g.user.id, json_body())
    return jsonify(public_config(g.user.id))


@bp.post("/smtp/test")
@admin_required
@limiter.limit("10 per minute")
def test():
    sc.test_settings(g.user.id, json_body())
    return jsonify({"ok": True, "message": "SMTP connection and login succeeded."})


@bp.post("/smtp/test-email")
@admin_required
@limiter.limit("10 per minute")
def test_email():
    data = json_body()
    if data.get("campaign_id"):
        data["campaign_id"] = get_campaign(g.user.id, int(data["campaign_id"])).id
    else:
        data["campaign_id"] = None
    result = sc.send_test_email(g.user.id, data)
    return jsonify({"ok": True, "message": f"Test email sent to {result['to']}."})
