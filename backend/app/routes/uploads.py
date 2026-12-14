from flask import Blueprint, current_app, jsonify, request
from werkzeug.utils import secure_filename

from app.extensions import limiter
from app.services.import_service import parse_recipients
from app.utils.auth import admin_required
from app.utils.errors import APIError

bp = Blueprint("uploads", __name__)


@bp.post("/recipients/parse")
@admin_required
@limiter.limit("30 per minute")
def parse():
    """Parse an uploaded CSV/XLSX/XLS file and return a preview. Nothing is stored on disk."""
    file = request.files.get("file")
    if not file or not file.filename:
        raise APIError("Choose a file to upload.", 422)
    filename = secure_filename(file.filename) or "upload"
    data = file.read(current_app.config["MAX_CONTENT_LENGTH"] + 1)
    if len(data) > current_app.config["MAX_CONTENT_LENGTH"]:
        raise APIError("File is too large.", 413)
    email_column = request.form.get("email_column", type=int)
    result = parse_recipients(filename, data, current_app.config["MAX_RECIPIENTS_PER_UPLOAD"], email_column)
    return jsonify(result)
