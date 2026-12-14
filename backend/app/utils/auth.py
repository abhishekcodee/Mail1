from functools import wraps

from flask import g
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from app.database import db
from app.models import User
from app.utils.errors import APIError


def admin_required(fn):
    """Require a valid JWT that belongs to an active administrator."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        user = db.session.get(User, int(get_jwt_identity()))
        if not user or not user.is_active or not user.is_admin:
            raise APIError("Administrator access required", 403)
        g.user = user
        return fn(*args, **kwargs)
    return wrapper
