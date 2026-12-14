"""SQLAlchemy ORM models.

Tables: users, smtp_settings, campaigns, campaign_settings, recipients, email_logs, campaign_jobs
"""
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from app.database import db


def utcnow() -> datetime:
    # Naive UTC timestamps are stored for SQLite/PostgreSQL portability.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


class CampaignStatus:
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ALL = [DRAFT, SCHEDULED, RUNNING, PAUSED, COMPLETED, FAILED, CANCELLED]
    ACTIVE = [SCHEDULED, RUNNING, PAUSED]


class RecipientStatus:
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    ALL = [PENDING, SENDING, SENT, FAILED]


class LogStatus:
    SENT = "sent"
    FAILED = "failed"
    RETRYING = "retrying"
    TEST = "test"
    ALL = [SENT, FAILED, RETRYING, TEST]


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    name = db.Column(db.String(120), nullable=False, default="Administrator")
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_login_at = db.Column(db.DateTime)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password, method="scrypt")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "is_admin": self.is_admin,
            "created_at": iso(self.created_at),
            "last_login_at": iso(self.last_login_at),
        }


class SmtpSettings(db.Model):
    __tablename__ = "smtp_settings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    host = db.Column(db.String(255), nullable=False, default="smtp.gmail.com")
    port = db.Column(db.Integer, nullable=False, default=587)
    username = db.Column(db.String(255), nullable=False, default="")
    password_encrypted = db.Column(db.Text)  # Fernet-encrypted, never returned by the API
    security = db.Column(db.String(10), nullable=False, default="starttls")  # starttls | ssl | none
    sender_name = db.Column(db.String(120), nullable=False, default="")
    sender_email = db.Column(db.String(255), nullable=False, default="")
    daily_limit = db.Column(db.Integer, nullable=False, default=450)
    verified_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        return {
            "host": self.host,
            "port": self.port,
            "username": self.username,
            "has_password": bool(self.password_encrypted),
            "security": self.security,
            "sender_name": self.sender_name,
            "sender_email": self.sender_email,
            "daily_limit": self.daily_limit,
            "verified_at": iso(self.verified_at),
            "updated_at": iso(self.updated_at),
            "source": "database",
        }


class Campaign(db.Model):
    __tablename__ = "campaigns"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    sender_name = db.Column(db.String(120), nullable=False, default="")
    sender_email = db.Column(db.String(255), nullable=False, default="")
    reply_to = db.Column(db.String(255), nullable=False, default="")
    subject = db.Column(db.String(500), nullable=False, default="")
    body_html = db.Column(db.Text, nullable=False, default="")
    body_text = db.Column(db.Text, nullable=False, default="")
    status = db.Column(db.String(20), nullable=False, default=CampaignStatus.DRAFT, index=True)
    status_message = db.Column(db.Text)
    scheduled_at = db.Column(db.DateTime, index=True)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    settings = db.relationship("CampaignSettings", uselist=False, back_populates="campaign",
                               cascade="all, delete-orphan", passive_deletes=True)
    recipients = db.relationship("Recipient", back_populates="campaign", lazy="dynamic",
                                 cascade="all, delete-orphan", passive_deletes=True)
    job = db.relationship("CampaignJob", uselist=False, back_populates="campaign",
                          cascade="all, delete-orphan", passive_deletes=True)


class CampaignSettings(db.Model):
    __tablename__ = "campaign_settings"

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, unique=True)
    send_delay_seconds = db.Column(db.Float, nullable=False, default=3.0)
    max_retries = db.Column(db.Integer, nullable=False, default=3)
    retry_backoff_seconds = db.Column(db.Integer, nullable=False, default=60)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    campaign = db.relationship("Campaign", back_populates="settings")

    def to_dict(self):
        return {
            "send_delay_seconds": self.send_delay_seconds,
            "max_retries": self.max_retries,
            "retry_backoff_seconds": self.retry_backoff_seconds,
        }


class Recipient(db.Model):
    __tablename__ = "recipients"
    __table_args__ = (
        db.UniqueConstraint("campaign_id", "email", name="uq_recipients_campaign_email"),
        db.Index("ix_recipients_campaign_status", "campaign_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    email = db.Column(db.String(320), nullable=False)
    name = db.Column(db.String(200), nullable=False, default="")
    status = db.Column(db.String(20), nullable=False, default=RecipientStatus.PENDING)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.Text)
    next_attempt_at = db.Column(db.DateTime)
    sent_at = db.Column(db.DateTime)
    message_id = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    campaign = db.relationship("Campaign", back_populates="recipients")

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "status": self.status,
            "attempts": self.attempts,
            "last_error": self.last_error,
            "sent_at": iso(self.sent_at),
            "next_attempt_at": iso(self.next_attempt_at),
            "created_at": iso(self.created_at),
        }


class EmailLog(db.Model):
    __tablename__ = "email_logs"
    __table_args__ = (
        db.Index("ix_email_logs_campaign_status", "campaign_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey("recipients.id", ondelete="SET NULL"), index=True)
    campaign_name = db.Column(db.String(200), nullable=False, default="")
    recipient_email = db.Column(db.String(320), nullable=False, index=True)
    subject = db.Column(db.String(500), nullable=False, default="")
    status = db.Column(db.String(20), nullable=False, index=True)
    retry_count = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.Text)
    message_id = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "campaign_id": self.campaign_id,
            "campaign_name": self.campaign_name,
            "recipient_email": self.recipient_email,
            "subject": self.subject,
            "status": self.status,
            "retry_count": self.retry_count,
            "error_message": self.error_message,
            "created_at": iso(self.created_at),
        }


class CampaignJob(db.Model):
    """Persistent job record for a campaign. The worker claims it with a time-limited lease,
    so a crashed/restarted process never blocks a campaign and two workers never send in parallel."""
    __tablename__ = "campaign_jobs"

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, unique=True)
    locked_by = db.Column(db.String(120))
    locked_until = db.Column(db.DateTime, index=True)
    heartbeat_at = db.Column(db.DateTime)
    run_count = db.Column(db.Integer, nullable=False, default=0)
    consecutive_failures = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    campaign = db.relationship("Campaign", back_populates="job")
