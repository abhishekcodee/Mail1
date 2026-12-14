from datetime import datetime, timedelta

from sqlalchemy import func, or_, select

from app.database import db
from app.models import EmailLog, LogStatus
from app.utils.errors import APIError


def _date(value: str | None, end: bool = False):
    if not value:
        return None
    try:
        d = datetime.strptime(value[:10], "%Y-%m-%d")
    except ValueError:
        raise APIError("Dates must use the YYYY-MM-DD format", 422)
    return d + timedelta(days=1) if end else d


def filtered_query(user_id: int, args):
    q = select(EmailLog).where(EmailLog.user_id == user_id)
    campaign_id = args.get("campaign_id", type=int)
    if campaign_id:
        q = q.where(EmailLog.campaign_id == campaign_id)
    status = args.get("status")
    if status in LogStatus.ALL:
        q = q.where(EmailLog.status == status)
    search = (args.get("search") or "").strip()
    if search:
        like = f"%{search}%"
        q = q.where(or_(EmailLog.recipient_email.ilike(like), EmailLog.subject.ilike(like),
                        EmailLog.campaign_name.ilike(like), EmailLog.error_message.ilike(like)))
    start, end = _date(args.get("date_from")), _date(args.get("date_to"), end=True)
    if start:
        q = q.where(EmailLog.created_at >= start)
    if end:
        q = q.where(EmailLog.created_at < end)
    return q.order_by(EmailLog.created_at.desc(), EmailLog.id.desc())


def list_logs(user_id: int, args, page: int, per_page: int) -> dict:
    q = filtered_query(user_id, args)
    total = db.session.execute(select(func.count()).select_from(q.order_by(None).subquery())).scalar()
    items = db.session.scalars(q.offset((page - 1) * per_page).limit(per_page)).all()
    return {"items": [l.to_dict() for l in items], "total": total, "page": page, "per_page": per_page}


EXPORT_HEADERS = ["Log ID", "Campaign ID", "Campaign", "Recipient Email", "Email Subject", "Sending Date (UTC)",
                  "Sending Time (UTC)", "Status", "Retry Count", "Error Message"]


def export_rows(user_id: int, args):
    q = filtered_query(user_id, args).limit(200_000)
    for l in db.session.scalars(q).yield_per(1000):
        yield [l.id, l.campaign_id or "", l.campaign_name, l.recipient_email, l.subject,
               l.created_at.strftime("%Y-%m-%d"), l.created_at.strftime("%H:%M:%S"), l.status, l.retry_count,
               l.error_message or ""]
