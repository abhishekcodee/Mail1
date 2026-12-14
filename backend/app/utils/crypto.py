"""Symmetric encryption for secrets stored in the database (SMTP app password)."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app


def _fernet() -> Fernet:
    key = current_app.config.get("ENCRYPTION_KEY") or ""
    if key:
        try:
            return Fernet(key.encode())
        except (ValueError, TypeError):
            pass  # not a Fernet key: derive one from it below
    material = key or current_app.config["SECRET_KEY"]
    derived = base64.urlsafe_b64encode(hashlib.sha256(("bulkmail-smtp:" + material).encode()).digest())
    return Fernet(derived)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str | None) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return ""
