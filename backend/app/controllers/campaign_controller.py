"""Campaign business logic: CRUD, lifecycle actions and recipient management."""
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.database import db
from app.models import (Campaign, CampaignSettings, CampaignStatus, EmailLog, Recipient, RecipientStatus, iso,
                        utcnow)
from app.services.smtp_service import get_smtp_config
from app.utils.errors import APIError
from app.utils.validation import html_to_text, normalize_email, number, require_email, require_str, sanitize_html
from app.workers.engine import campaign_counts, ensure_job

CONTENT_EDITABLE = {CampaignStatus.DRAFT, CampaignStatus.SCHEDULED}
RECIPIENTS_EDITABLE = {CampaignStatus.DRAFT, CampaignStatus.SCHEDULED, CampaignStatus.PAUSED}


def get_campaign(user_id: int, campaign_id: int) -> Campaign:
    campaign = db.session.scalars(select(Campaign).where(Campaign.id == campaign_id, Campaign.user_id == user_id)).first()
    if not campaign:
        raise APIError("Campaign not found", 404)
    return campaign


def serialize(campaign: Campaign, counts: dict | None = None, full: bool = False) -> dict:
    counts = counts or campaign_counts([campaign.id])[campaign.id]
    total = counts.get("total", 0)
    done = counts.get(RecipientStatus.SENT, 0) + counts.get(RecipientStatus.FAILED, 0)
    data = {
        "id": campaign.id,
        "name": campaign.name,
        "subject": campaign.subject,
        "sender_name": campaign.sender_name,
        "sender_email": campaign.sender_email,
        "reply_to": campaign.reply_to,
        "status": campaign.status,
        "status_message": campaign.status_message,
        "scheduled_at": iso(campaign.scheduled_at),
        "started_at": iso(campaign.started_at),
        "completed_at": iso(campaign.completed_at),
        "created_at": iso(campaign.created_at),
        "updated_at": iso(campaign.updated_at),
        "stats": {
            "total": total,
            "pending": counts.get(RecipientStatus.PENDING, 0) + counts.get(RecipientStatus.SENDING, 0),
            "sent": counts.get(RecipientStatus.SENT, 0),
            "failed": counts.get(RecipientStatus.FAILED, 0),
            "progress": round(done * 100 / total, 1) if total else 0,
        },
        "settings": campaign.settings.to_dict() if campaign.settings else None,
    }
    if full:
        data["body_html"] = campaign.body_html
        data["body_text"] = campaign.body_text
        job = campaign.job
        data["job"] = {
            "locked_by": job.locked_by,
            "locked_until": iso(job.locked_until),
            "heartbeat_at": iso(job.heartbeat_at),
            "last_error": job.last_error,
        } if job else None
    return data


def list_campaigns(user_id: int, status: str | None, search: str | None, page: int, per_page: int) -> dict:
    q = select(Campaign).where(Campaign.user_id == user_id)
    if status and status in CampaignStatus.ALL:
        q = q.where(Campaign.status == status)
    if search:
        like = f"%{search.strip()}%"
        q = q.where(or_(Campaign.name.ilike(like), Campaign.subject.ilike(like)))
    total = db.session.execute(select(func.count()).select_from(q.subquery())).scalar()
    items = db.session.scalars(q.order_by(Campaign.created_at.desc(), Campaign.id.desc())
                               .offset((page - 1) * per_page).limit(per_page)).all()
    counts = campaign_counts([c.id for c in items])
    return {"items": [serialize(c, counts[c.id]) for c in items], "total": total, "page": page, "per_page": per_page}


def _apply_content(campaign: Campaign, data: dict, partial: bool):
    if not partial or "name" in data:
        campaign.name = require_str(data, "name", max_len=200)
    if not partial or "subject" in data:
        campaign.subject = require_str(data, "subject", max_len=500, required=False)
        if "\n" in campaign.subject or "\r" in campaign.subject:
            raise APIError("Subject cannot contain line breaks", 422)
    if not partial or "sender_name" in data:
        campaign.sender_name = require_str(data, "sender_name", max_len=120, required=False)
    if not partial or "sender_email" in data:
        value = require_str(data, "sender_email", required=False)
        campaign.sender_email = require_email(value, "sender email") if value else ""
    if not partial or "reply_to" in data:
        value = require_str(data, "reply_to", required=False)
        campaign.reply_to = require_email(value, "reply-to address") if value else ""
    if not partial or "body_html" in data:
        html = data.get("body_html") or ""
        if not isinstance(html, str) or len(html) > 500_000:
            raise APIError("Email body is too large", 422)
        campaign.body_html = sanitize_html(html)
        campaign.body_text = html_to_text(campaign.body_html)


def _apply_settings(campaign: Campaign, data: dict):
    s = data.get("settings")
    if s is None:
        return
    if not isinstance(s, dict):
        raise APIError("'settings' must be an object", 422)
    settings = campaign.settings
    if "send_delay_seconds" in s:
        settings.send_delay_seconds = number(s, "send_delay_seconds", default=3, minimum=0, maximum=600)
    if "max_retries" in s:
        settings.max_retries = number(s, "max_retries", default=3, minimum=0, maximum=10, cast=int)
    if "retry_backoff_seconds" in s:
        settings.retry_backoff_seconds = number(s, "retry_backoff_seconds", default=60, minimum=5, maximum=3600, cast=int)


def create_campaign(user_id: int, data: dict) -> Campaign:
    cfg = current_app.config
    campaign = Campaign(user_id=user_id, status=CampaignStatus.DRAFT)
    _apply_content(campaign, data, partial=False)
    campaign.settings = CampaignSettings(send_delay_seconds=cfg["DEFAULT_SEND_DELAY_SECONDS"],
                                         max_retries=cfg["DEFAULT_MAX_RETRIES"], retry_backoff_seconds=60)
    _apply_settings(campaign, data)
    db.session.add(campaign)
    db.session.commit()
    return campaign


def update_campaign(campaign: Campaign, data: dict) -> Campaign:
    content_keys = {"name", "subject", "sender_name", "sender_email", "reply_to", "body_html"}
    touches_content = any(k in data for k in content_keys - {"name"})
    if touches_content and campaign.status not in CONTENT_EDITABLE:
        raise APIError("Email content can only be edited while the campaign is a draft or scheduled, so every "
                       "recipient receives identical content. Duplicate the campaign to send a new version.", 409)
    if "settings" in data and campaign.status == CampaignStatus.RUNNING:
        raise APIError("Pause the campaign before changing its sending settings.", 409)
    _apply_content(campaign, data, partial=True)
    _apply_settings(campaign, data)
    db.session.commit()
    return campaign


def delete_campaign(campaign: Campaign):
    if campaign.status == CampaignStatus.RUNNING:
        raise APIError("Pause or stop the campaign before deleting it.", 409)
    db.session.execute(update(EmailLog).where(EmailLog.campaign_id == campaign.id)
                       .values(campaign_id=None, recipient_id=None))
    db.session.delete(campaign)
    db.session.commit()


def _parse_when(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise APIError("Invalid scheduled_at date", 422)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _ensure_sendable(campaign: Campaign):
    if not campaign.subject:
        raise APIError("Add a subject before starting the campaign.", 422)
    if not campaign.body_text.strip() and not campaign.body_html.strip():
        raise APIError("Write the email body before starting the campaign.", 422)
    pending = db.session.execute(select(func.count(Recipient.id)).where(
        Recipient.campaign_id == campaign.id, Recipient.status == RecipientStatus.PENDING)).scalar()
    if not pending:
        raise APIError("This campaign has no pending recipients.", 422)
    if not get_smtp_config(campaign.user_id).is_complete:
        raise APIError("Configure and save your SMTP settings before starting a campaign.", 422)


def start_campaign(campaign: Campaign, data: dict) -> Campaign:
    if campaign.status not in {CampaignStatus.DRAFT, CampaignStatus.SCHEDULED, CampaignStatus.FAILED}:
        raise APIError(f"A {campaign.status} campaign cannot be started.", 409)
    _ensure_sendable(campaign)
    when = _parse_when(data.get("scheduled_at"))
    now = utcnow()
    if when and when > now:
        campaign.status = CampaignStatus.SCHEDULED
        campaign.scheduled_at = when
        campaign.status_message = None
    else:
        campaign.status = CampaignStatus.RUNNING
        campaign.scheduled_at = None
        campaign.started_at = campaign.started_at or now
        campaign.completed_at = None
        campaign.status_message = None
        ensure_job(campaign)
    db.session.commit()
    return campaign


def pause_campaign(campaign: Campaign) -> Campaign:
    if campaign.status not in {CampaignStatus.RUNNING, CampaignStatus.SCHEDULED}:
        raise APIError(f"A {campaign.status} campaign cannot be paused.", 409)
    campaign.status = CampaignStatus.PAUSED
    campaign.status_message = "Paused by administrator."
    db.session.commit()
    return campaign


def resume_campaign(campaign: Campaign) -> Campaign:
    if campaign.status != CampaignStatus.PAUSED:
        raise APIError("Only paused campaigns can be resumed.", 409)
    if not get_smtp_config(campaign.user_id).is_complete:
        raise APIError("Configure and save your SMTP settings first.", 422)
    if campaign.scheduled_at and campaign.scheduled_at > utcnow() and not campaign.started_at:
        campaign.status = CampaignStatus.SCHEDULED
    else:
        campaign.status = CampaignStatus.RUNNING
        campaign.started_at = campaign.started_at or utcnow()
        ensure_job(campaign)
    campaign.status_message = None
    db.session.commit()
    return campaign


def stop_campaign(campaign: Campaign) -> Campaign:
    if campaign.status not in {CampaignStatus.RUNNING, CampaignStatus.PAUSED, CampaignStatus.SCHEDULED}:
        raise APIError(f"A {campaign.status} campaign cannot be stopped.", 409)
    campaign.status = CampaignStatus.CANCELLED
    campaign.completed_at = utcnow()
    campaign.status_message = "Stopped by administrator. Remaining recipients were not emailed."
    db.session.commit()
    return campaign


def retry_failed(campaign: Campaign) -> int:
    if campaign.status not in {CampaignStatus.COMPLETED, CampaignStatus.FAILED, CampaignStatus.PAUSED}:
        raise APIError("Failed emails can be retried once the campaign is completed, failed or paused.", 409)
    result = db.session.execute(
        update(Recipient).where(Recipient.campaign_id == campaign.id, Recipient.status == RecipientStatus.FAILED)
        .values(status=RecipientStatus.PENDING, attempts=0, next_attempt_at=None, last_error=None)
    )
    if result.rowcount == 0:
        db.session.rollback()
        raise APIError("There are no failed recipients to retry.", 422)
    if campaign.status != CampaignStatus.PAUSED:
        if not get_smtp_config(campaign.user_id).is_complete:
            db.session.rollback()
            raise APIError("Configure and save your SMTP settings first.", 422)
        campaign.status = CampaignStatus.RUNNING
        campaign.completed_at = None
        campaign.status_message = f"Retrying {result.rowcount} failed email(s)."
        ensure_job(campaign)
    db.session.commit()
    return result.rowcount


def duplicate_campaign(campaign: Campaign) -> Campaign:
    copy = Campaign(user_id=campaign.user_id, name=f"{campaign.name} (copy)"[:200], sender_name=campaign.sender_name,
                    sender_email=campaign.sender_email, reply_to=campaign.reply_to, subject=campaign.subject,
                    body_html=campaign.body_html, body_text=campaign.body_text, status=CampaignStatus.DRAFT)
    s = campaign.settings
    copy.settings = CampaignSettings(send_delay_seconds=s.send_delay_seconds if s else 3,
                                     max_retries=s.max_retries if s else 3,
                                     retry_backoff_seconds=s.retry_backoff_seconds if s else 60)
    db.session.add(copy)
    db.session.flush()
    rows = db.session.execute(select(Recipient.email, Recipient.name).where(Recipient.campaign_id == campaign.id)
                              .order_by(Recipient.id)).all()
    if rows:
        db.session.execute(Recipient.__table__.insert(), [
            {"campaign_id": copy.id, "email": e, "name": n, "status": RecipientStatus.PENDING, "attempts": 0,
             "created_at": utcnow(), "updated_at": utcnow()} for e, n in rows
        ])
    db.session.commit()
    return copy


# ---------------------------------------------------------------- recipients

def list_recipients(campaign: Campaign, status: str | None, search: str | None, page: int, per_page: int) -> dict:
    q = select(Recipient).where(Recipient.campaign_id == campaign.id)
    if status in RecipientStatus.ALL:
        q = q.where(Recipient.status == status)
    if search:
        like = f"%{search.strip().lower()}%"
        q = q.where(or_(Recipient.email.ilike(like), Recipient.name.ilike(like)))
    total = db.session.execute(select(func.count()).select_from(q.subquery())).scalar()
    items = db.session.scalars(q.order_by(Recipient.id).offset((page - 1) * per_page).limit(per_page)).all()
    return {"items": [r.to_dict() for r in items], "total": total, "page": page, "per_page": per_page}


def add_recipients(campaign: Campaign, items) -> dict:
    if campaign.status not in RECIPIENTS_EDITABLE:
        raise APIError(f"Recipients cannot be added to a {campaign.status} campaign.", 409)
    if not isinstance(items, list) or not items:
        raise APIError("Provide a non-empty 'recipients' list.", 422)
    limit = current_app.config["MAX_RECIPIENTS_PER_UPLOAD"]
    if len(items) > limit:
        raise APIError(f"At most {limit} recipients can be imported at once.", 422)

    existing = set(db.session.scalars(select(Recipient.email).where(Recipient.campaign_id == campaign.id)).all())
    to_insert, invalid, duplicates = [], [], 0
    now = utcnow()
    for item in items:
        raw = item.get("email") if isinstance(item, dict) else item
        name = (item.get("name") or "") if isinstance(item, dict) else ""
        email, err = normalize_email(raw)
        if not email:
            invalid.append({"value": str(raw)[:320], "reason": err})
            continue
        if email in existing:
            duplicates += 1
            continue
        existing.add(email)
        to_insert.append({"campaign_id": campaign.id, "email": email, "name": str(name).strip()[:200],
                          "status": RecipientStatus.PENDING, "attempts": 0, "created_at": now, "updated_at": now})
    try:
        for i in range(0, len(to_insert), 1000):
            db.session.execute(Recipient.__table__.insert(), to_insert[i:i + 1000])
        campaign.updated_at = now
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise APIError("Some recipients were added concurrently. Please retry the import.", 409)
    return {"added": len(to_insert), "duplicates": duplicates, "invalid": invalid}


def remove_recipient(campaign: Campaign, recipient_id: int):
    r = db.session.scalars(select(Recipient).where(Recipient.id == recipient_id, Recipient.campaign_id == campaign.id)).first()
    if not r:
        raise APIError("Recipient not found", 404)
    if r.status in {RecipientStatus.SENT, RecipientStatus.SENDING}:
        raise APIError("A recipient that was already emailed cannot be removed.", 409)
    if campaign.status == CampaignStatus.RUNNING:
        raise APIError("Pause the campaign before removing recipients.", 409)
    db.session.execute(update(EmailLog).where(EmailLog.recipient_id == r.id).values(recipient_id=None))
    db.session.delete(r)
    db.session.commit()


def clear_pending(campaign: Campaign) -> int:
    if campaign.status not in RECIPIENTS_EDITABLE:
        raise APIError(f"Recipients cannot be removed from a {campaign.status} campaign.", 409)
    ids = select(Recipient.id).where(Recipient.campaign_id == campaign.id, Recipient.status == RecipientStatus.PENDING)
    db.session.execute(update(EmailLog).where(EmailLog.recipient_id.in_(ids)).values(recipient_id=None))
    result = db.session.execute(Recipient.__table__.delete().where(
        Recipient.campaign_id == campaign.id, Recipient.status == RecipientStatus.PENDING))
    db.session.commit()
    return result.rowcount
