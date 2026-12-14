from datetime import timedelta

from sqlalchemy import case, func, select

from app.database import db
from app.models import Campaign, CampaignStatus, EmailLog, LogStatus, Recipient, RecipientStatus, iso, utcnow
from app.controllers.campaign_controller import serialize
from app.workers.engine import campaign_counts, sent_last_24h
from app.services.smtp_service import get_smtp_config


def dashboard_stats(user_id: int, days: int = 14) -> dict:
    campaign_status = dict(db.session.execute(
        select(Campaign.status, func.count(Campaign.id)).where(Campaign.user_id == user_id).group_by(Campaign.status)
    ).all())
    recipient_status = dict(db.session.execute(
        select(Recipient.status, func.count(Recipient.id)).join(Campaign, Campaign.id == Recipient.campaign_id)
        .where(Campaign.user_id == user_id).group_by(Recipient.status)
    ).all())

    since = (utcnow() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day = func.date(EmailLog.created_at)
    daily_rows = db.session.execute(
        select(day, func.sum(case((EmailLog.status == LogStatus.SENT, 1), else_=0)),
               func.sum(case((EmailLog.status == LogStatus.FAILED, 1), else_=0)))
        .where(EmailLog.user_id == user_id, EmailLog.created_at >= since).group_by(day)
    ).all()
    by_day = {str(d): (int(s or 0), int(f or 0)) for d, s, f in daily_rows}
    daily = []
    for i in range(days):
        d = (since + timedelta(days=i)).date().isoformat()
        s, f = by_day.get(d, (0, 0))
        daily.append({"date": d, "sent": s, "failed": f})

    active = db.session.scalars(select(Campaign).where(Campaign.user_id == user_id,
                                                       Campaign.status.in_(CampaignStatus.ACTIVE))
                                .order_by(Campaign.updated_at.desc()).limit(6)).all()
    recent = db.session.scalars(select(Campaign).where(Campaign.user_id == user_id)
                                .order_by(Campaign.created_at.desc()).limit(6)).all()
    counts = campaign_counts(list({c.id for c in active + recent}))
    activity = db.session.scalars(select(EmailLog).where(EmailLog.user_id == user_id)
                                  .order_by(EmailLog.created_at.desc(), EmailLog.id.desc()).limit(10)).all()

    smtp = get_smtp_config(user_id)
    # Recipients still waiting in live campaigns (stopped campaigns will never send theirs).
    pending = db.session.execute(
        select(func.count(Recipient.id)).join(Campaign, Campaign.id == Recipient.campaign_id)
        .where(Campaign.user_id == user_id, Campaign.status != CampaignStatus.CANCELLED,
               Recipient.status.in_([RecipientStatus.PENDING, RecipientStatus.SENDING]))
    ).scalar() or 0
    return {
        "totals": {
            "campaigns": sum(campaign_status.values()),
            "recipients": sum(recipient_status.values()),
            "sent": recipient_status.get(RecipientStatus.SENT, 0),
            "failed": recipient_status.get(RecipientStatus.FAILED, 0),
            "pending": pending,
            "active_campaigns": sum(campaign_status.get(s, 0) for s in (CampaignStatus.RUNNING, CampaignStatus.SCHEDULED)),
        },
        "campaigns_by_status": {s: campaign_status.get(s, 0) for s in CampaignStatus.ALL},
        "daily": daily,
        "active_campaigns": [serialize(c, counts[c.id]) for c in active],
        "recent_campaigns": [serialize(c, counts[c.id]) for c in recent],
        "recent_activity": [l.to_dict() for l in activity],
        "quota": {"sent_last_24h": sent_last_24h(user_id), "daily_limit": smtp.daily_limit,
                  "smtp_configured": smtp.is_complete},
        "generated_at": iso(utcnow()),
    }
