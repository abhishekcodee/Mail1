from flask import Blueprint, g, jsonify

from app.controllers.dashboard_controller import dashboard_stats
from app.utils.auth import admin_required

bp = Blueprint("dashboard", __name__)


@bp.get("/dashboard/stats")
@admin_required
def stats():
    return jsonify(dashboard_stats(g.user.id))
