from flask import Blueprint, g, jsonify, request

from app.controllers.log_controller import EXPORT_HEADERS, export_rows, list_logs
from app.routes import pagination
from app.services.export_service import export_response
from app.utils.auth import admin_required

bp = Blueprint("logs", __name__)


@bp.get("/logs")
@admin_required
def logs():
    page, per_page = pagination(25, 200)
    return jsonify(list_logs(g.user.id, request.args, page, per_page))


@bp.get("/logs/export")
@admin_required
def export():
    fmt = "xlsx" if request.args.get("format") == "xlsx" else "csv"
    return export_response(EXPORT_HEADERS, export_rows(g.user.id, request.args), "email-logs", fmt)
