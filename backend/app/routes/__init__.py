from flask import request

from app.utils.errors import APIError


def pagination(default_per_page: int = 25, max_per_page: int = 200) -> tuple[int, int]:
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", default_per_page, type=int) or default_per_page, 1), max_per_page)
    return page, per_page


def json_body() -> dict:
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise APIError("JSON object expected", 400)
    return data


def register_blueprints(app):
    from app.routes.auth import bp as auth_bp
    from app.routes.campaigns import bp as campaigns_bp
    from app.routes.dashboard import bp as dashboard_bp
    from app.routes.logs import bp as logs_bp
    from app.routes.smtp import bp as smtp_bp
    from app.routes.system import bp as system_bp
    from app.routes.uploads import bp as uploads_bp

    for bp in (auth_bp, campaigns_bp, dashboard_bp, logs_bp, smtp_bp, system_bp, uploads_bp):
        app.register_blueprint(bp, url_prefix="/api")
