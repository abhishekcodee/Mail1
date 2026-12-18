from sqlalchemy import select

from app.database import db
from app.models import EmailLog, LogStatus, SmtpSettings
from app.services.smtp_service import (BREVO, BREVO_HOST, PermanentSendError, SmtpConfig, SmtpSender,
                                       TemporarySendError, get_smtp_config, mark_verified, test_connection)
from app.utils.crypto import encrypt
from app.utils.errors import APIError
from app.utils.validation import html_to_text, number, require_email, require_str, sanitize_html

SECURITY_MODES = {"starttls", "ssl", "none", BREVO}


def _config_from_payload(user_id: int, data: dict) -> SmtpConfig:
    security = data.get("security") or ""
    if security == BREVO:  # HTTPS API: no SMTP host/port/username, the "password" is the API key
        host, port, username = BREVO_HOST, 443, ""
    else:
        host = require_str(data, "host", max_len=255)
        port = number(data, "port", default=587, minimum=1, maximum=65535, cast=int)
        username = require_str(data, "username", max_len=255, required=False)
        security = security or ("ssl" if port == 465 else "starttls")
    if security not in SECURITY_MODES:
        raise APIError("security must be one of starttls, ssl, none, brevo", 422)
    password = data.get("password") or ""
    if not isinstance(password, str) or len(password) > 512:
        raise APIError("Invalid password", 422)
    password = password.strip()
    password = password.replace(" ", "") if host.endswith("gmail.com") else password  # Gmail shows app passwords in groups of 4
    if not password:
        saved = get_smtp_config(user_id)
        # keep the saved secret when the field is left blank, but never reuse a Gmail app password as a
        # Brevo API key (or the reverse) after switching the sending method
        if (saved.security == BREVO) == (security == BREVO):
            password = saved.password
    sender_email = require_str(data, "sender_email", required=False) or username
    if sender_email:
        sender_email = require_email(sender_email, "sender email")
    return SmtpConfig(host=host, port=port, username=username, password=password, security=security,
                      sender_name=require_str(data, "sender_name", max_len=120, required=False),
                      sender_email=sender_email,
                      daily_limit=number(data, "daily_limit", default=450, minimum=0, maximum=100000, cast=int),
                      source="payload")


def save_settings(user_id: int, data: dict) -> SmtpSettings:
    cfg = _config_from_payload(user_id, data)
    if not cfg.sender_email:
        raise APIError("Sender email (or SMTP username) is required", 422)
    if cfg.security == BREVO and not cfg.password:
        raise APIError("Brevo API key is required", 422)
    if cfg.username and not cfg.password:
        raise APIError("SMTP app password is required", 422)
    row = db.session.scalars(select(SmtpSettings).where(SmtpSettings.user_id == user_id)).first()
    if not row:
        row = SmtpSettings(user_id=user_id)
        db.session.add(row)
    switched_method = (row.security == BREVO) != (cfg.security == BREVO)
    changed = (row.host, row.port, row.username, row.security) != (cfg.host, cfg.port, cfg.username, cfg.security) \
        or bool(data.get("password"))
    row.host, row.port, row.username, row.security = cfg.host, cfg.port, cfg.username, cfg.security
    row.sender_name, row.sender_email, row.daily_limit = cfg.sender_name, cfg.sender_email, cfg.daily_limit
    if data.get("password") or not row.password_encrypted or switched_method:
        row.password_encrypted = encrypt(cfg.password) if cfg.password else None
    if changed:
        row.verified_at = None
    db.session.commit()
    return row


def test_settings(user_id: int, data: dict | None) -> None:
    custom = bool(data and (data.get("host") or data.get("security") == BREVO))
    cfg = _config_from_payload(user_id, data) if custom else get_smtp_config(user_id)
    if cfg.security == BREVO and not cfg.password:
        raise APIError("Brevo API key is required", 422)
    if cfg.username and not cfg.password:
        raise APIError("SMTP app password is required", 422)
    try:
        test_connection(cfg)
    except (TemporarySendError, PermanentSendError) as exc:
        raise APIError(str(exc), 400)
    if not custom:
        mark_verified(user_id)


def send_test_email(user_id: int, data: dict) -> dict:
    to = require_email(data.get("to"), "test recipient")
    cfg = get_smtp_config(user_id)
    if not cfg.is_complete:
        raise APIError("Save your sending settings before sending a test email.", 422)
    subject = require_str(data, "subject", max_len=500, required=False) or "Test email from Sendwise"
    html = sanitize_html(data.get("body_html") or "<p>This is a test email. Your SMTP settings work.</p>")
    sender_email = require_str(data, "sender_email", required=False)
    reply_to = require_str(data, "reply_to", required=False)
    with SmtpSender(cfg) as sender:
        msg = sender.build_message(to_email=to, subject="[TEST] " + subject, html=html, text=html_to_text(html),
                                   sender_name=require_str(data, "sender_name", max_len=120, required=False),
                                   sender_email=require_email(sender_email, "sender email") if sender_email else "",
                                   reply_to=require_email(reply_to, "reply-to") if reply_to else "")
        try:
            sender.send(msg)
        except (TemporarySendError, PermanentSendError) as exc:
            db.session.add(EmailLog(user_id=user_id, campaign_id=data.get("campaign_id"), recipient_email=to,
                                    subject="[TEST] " + subject, status=LogStatus.FAILED, error_message=str(exc)[:2000]))
            db.session.commit()
            raise APIError(str(exc), 400)
    db.session.add(EmailLog(user_id=user_id, campaign_id=data.get("campaign_id"), recipient_email=to,
                            subject="[TEST] " + subject, status=LogStatus.TEST))
    db.session.commit()
    mark_verified(user_id)
    return {"to": to}
