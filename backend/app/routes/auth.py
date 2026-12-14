from flask import Blueprint, g, jsonify
from flask_jwt_extended import create_access_token
from sqlalchemy import func, select

from app.database import db
from app.extensions import limiter
from app.models import User, utcnow
from app.routes import json_body
from app.utils.auth import admin_required
from app.utils.errors import APIError
from app.utils.validation import require_str

bp = Blueprint("auth", __name__)


@bp.post("/auth/login")
@limiter.limit("10 per minute; 50 per hour")
def login():
    data = json_body()
    email = require_str(data, "email", max_len=255).lower()
    password = require_str(data, "password", max_len=256)
    user = db.session.scalars(select(User).where(func.lower(User.email) == email)).first()
    if not user or not user.check_password(password) or not user.is_active:
        raise APIError("Invalid email or password", 401)
    user.last_login_at = utcnow()
    db.session.commit()
    token = create_access_token(identity=str(user.id), additional_claims={"admin": user.is_admin})
    return jsonify({"access_token": token, "user": user.to_dict()})


@bp.get("/auth/me")
@admin_required
def me():
    return jsonify({"user": g.user.to_dict()})


@bp.post("/auth/change-password")
@admin_required
@limiter.limit("5 per minute")
def change_password():
    data = json_body()
    current = require_str(data, "current_password", max_len=256)
    new = require_str(data, "new_password", max_len=256)
    if not g.user.check_password(current):
        raise APIError("Current password is incorrect", 400)
    if len(new) < 10:
        raise APIError("New password must be at least 10 characters", 422)
    g.user.set_password(new)
    db.session.commit()
    return jsonify({"ok": True})
