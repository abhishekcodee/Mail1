"""Campaign sending engine.

Design (works on a single free Render instance, survives restarts):

* All state lives in the database: campaign status, one ``campaign_jobs`` row per campaign and a
  status per recipient. Nothing important is held only in memory.
* A worker claims a job with an atomic conditional UPDATE that sets a time-limited lease
  (``locked_by`` / ``locked_until``). If the process dies, the lease expires and any worker
  picks the campaign up again -> automatic recovery after a restart or a Render spin-down.
* Each recipient is moved ``pending -> sending`` in its own committed transaction *before* the
  SMTP call and ``sending -> sent`` right after, so a recipient is never sent twice. A recipient
  found in ``sending`` after a crash is marked failed ("delivery unknown") instead of re-sent.
* Pause / Stop are just status changes in the database; the worker re-reads the status before
  every message and during the delay between messages.
* Temporary failures (network, SMTP 4xx) are retried with back-off up to ``max_retries``;
  permanent failures (SMTP 5xx, rejected address) fail immediately.
"""
import logging
import time
from datetime import timedelta

from flask import current_app
from sqlalchemy import and_, func, or_, select, update

from app.database import db
from app.models import (Campaign, CampaignJob, CampaignStatus, EmailLog, LogStatus, Recipient,
                        RecipientStatus, utcnow)
from app.services.smtp_service import (PermanentSendError, SmtpAuthError, SmtpConnectError, SmtpSender,
                                       TemporarySendError, get_smtp_config)

log = logging.getLogger("bulkmail.engine")

EMAILS_PER_CLAIM = 50          # release the job periodically so several campaigns take turns
MAX_CONNECT_FAILURES = 5       # consecutive SMTP connection failures before a campaign is marked failed
CONNECT_RETRY_SECONDS = 60
DAILY_LIMIT_RECHECK_MINUTES = 15
INTERRUPTED_MSG = ("Delivery status unknown: the server stopped while this email was being sent. "
                   "It was not re-sent automatically to avoid a duplicate.")


def ensure_job(campaign: Campaign) -> CampaignJob:
    job = campaign.job
    if job is None:
        job = CampaignJob(campaign_id=campaign.id)
        db.session.add(job)
    job.locked_by = None
    job.locked_until = None
    job.consecutive_failures = 0
    job.last_error = None
    return job


def promote_scheduled() -> int:
    """Move scheduled campaigns whose time has come to running."""
    now = utcnow()
    due = db.session.scalars(
        select(Campaign).where(Campaign.status == CampaignStatus.SCHEDULED, Campaign.scheduled_at <= now)
    ).all()
    for c in due:
        c.status = CampaignStatus.RUNNING
        c.started_at = c.started_at or now
        c.status_message = None
        ensure_job(c)
    db.session.commit()
    return len(due)


def claim_job(worker_id: str) -> int | None:
    """Atomically lease the next runnable campaign job. Returns the job id or None."""
    now = utcnow()
    lease = timedelta(seconds=current_app.config["WORKER_LEASE_SECONDS"])
    candidates = db.session.execute(
        select(CampaignJob.id)
        .join(Campaign, Campaign.id == CampaignJob.campaign_id)
        .where(Campaign.status == CampaignStatus.RUNNING)
        .where(or_(CampaignJob.locked_until.is_(None), CampaignJob.locked_until < now))
        .order_by(CampaignJob.updated_at.asc())
        .limit(5)
    ).scalars().all()
    for job_id in candidates:
        result = db.session.execute(
            update(CampaignJob)
            .where(CampaignJob.id == job_id)
            .where(or_(CampaignJob.locked_until.is_(None), CampaignJob.locked_until < now))
            .values(locked_by=worker_id, locked_until=now + lease, heartbeat_at=now,
                    run_count=CampaignJob.run_count + 1, updated_at=now)
        )
        db.session.commit()
        if result.rowcount == 1:
            return job_id
    return None


def _renew(job_id: int, worker_id: str) -> bool:
    now = utcnow()
    lease = timedelta(seconds=current_app.config["WORKER_LEASE_SECONDS"])
    result = db.session.execute(
        update(CampaignJob).where(CampaignJob.id == job_id, CampaignJob.locked_by == worker_id)
        .values(locked_until=now + lease, heartbeat_at=now)
    )
    db.session.commit()
    return result.rowcount == 1


def _release(job_id: int, worker_id: str, defer_until=None, error: str | None = None, reset_failures=False):
    values = {"locked_by": None, "locked_until": defer_until, "updated_at": utcnow()}
    if error is not None:
        values["last_error"] = error
    if reset_failures:
        values["consecutive_failures"] = 0
    db.session.execute(update(CampaignJob).where(CampaignJob.id == job_id, CampaignJob.locked_by == worker_id).values(**values))
    db.session.commit()


def _status(campaign_id: int) -> str | None:
    db.session.commit()  # end any open read transaction so we see other threads' commits
    return db.session.execute(select(Campaign.status).where(Campaign.id == campaign_id)).scalar()


def sent_last_24h(user_id: int) -> int:
    since = utcnow() - timedelta(hours=24)
    return db.session.execute(
        select(func.count(EmailLog.id)).where(EmailLog.user_id == user_id, EmailLog.status.in_([LogStatus.SENT, LogStatus.TEST]),
                                              EmailLog.created_at >= since)
    ).scalar() or 0


def _recover_interrupted(campaign: Campaign):
    """We hold the lease, so any 'sending' row was left by a process that died mid-send."""
    rows = db.session.scalars(select(Recipient).where(Recipient.campaign_id == campaign.id,
                                                      Recipient.status == RecipientStatus.SENDING)).all()
    for r in rows:
        r.status = RecipientStatus.FAILED
        r.last_error = INTERRUPTED_MSG
        db.session.add(EmailLog(user_id=campaign.user_id, campaign_id=campaign.id, recipient_id=r.id,
                                campaign_name=campaign.name, recipient_email=r.email, subject=campaign.subject,
                                status=LogStatus.FAILED, retry_count=max(r.attempts - 1, 0), error_message=INTERRUPTED_MSG))
    if rows:
        log.warning("Campaign %s: %d interrupted recipient(s) marked failed", campaign.id, len(rows))
    db.session.commit()


def _next_recipient(campaign_id: int) -> Recipient | None:
    now = utcnow()
    return db.session.scalars(
        select(Recipient).where(
            Recipient.campaign_id == campaign_id,
            Recipient.status == RecipientStatus.PENDING,
            or_(Recipient.next_attempt_at.is_(None), Recipient.next_attempt_at <= now),
        ).order_by(Recipient.id.asc()).limit(1)
    ).first()


def _lock_recipient(recipient_id: int) -> bool:
    """pending -> sending, committed before the SMTP call (duplicate-send protection)."""
    result = db.session.execute(
        update(Recipient).where(Recipient.id == recipient_id, Recipient.status == RecipientStatus.PENDING)
        .values(status=RecipientStatus.SENDING, attempts=Recipient.attempts + 1, updated_at=utcnow())
    )
    db.session.commit()
    return result.rowcount == 1


def finalize_if_done(campaign: Campaign) -> bool:
    counts = dict(db.session.execute(
        select(Recipient.status, func.count(Recipient.id)).where(Recipient.campaign_id == campaign.id)
        .group_by(Recipient.status)
    ).all())
    if counts.get(RecipientStatus.PENDING, 0) or counts.get(RecipientStatus.SENDING, 0):
        return False
    sent, failed = counts.get(RecipientStatus.SENT, 0), counts.get(RecipientStatus.FAILED, 0)
    campaign.completed_at = utcnow()
    if sent == 0 and failed > 0:
        campaign.status = CampaignStatus.FAILED
        campaign.status_message = f"All {failed} email(s) failed. Check the logs and SMTP settings."
    else:
        campaign.status = CampaignStatus.COMPLETED
        campaign.status_message = f"Sent {sent} email(s)" + (f", {failed} failed." if failed else ".")
    db.session.commit()
    return True


def _sleep(seconds: float, campaign_id: int, job_id: int, worker_id: str, stop_event) -> bool:
    """Sleep between emails while watching for pause/stop. Returns False if we must stop processing."""
    deadline = time.monotonic() + seconds
    last_check = 0.0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        if stop_event is not None and stop_event.is_set():
            return False
        time.sleep(min(remaining, 0.5))
        if time.monotonic() - last_check >= 2:
            last_check = time.monotonic()
            if _status(campaign_id) != CampaignStatus.RUNNING or not _renew(job_id, worker_id):
                return False


def process_job(job_id: int, worker_id: str, stop_event=None, time_budget: float | None = None) -> str:
    """Send emails for a leased job until done, paused, deferred or the per-claim quota is used.
    Returns a short outcome string (useful for logs and tests)."""
    started = time.monotonic()
    job = db.session.get(CampaignJob, job_id)
    campaign = job.campaign if job else None
    if not campaign or campaign.status != CampaignStatus.RUNNING:
        if job:
            _release(job_id, worker_id)
        return "not-running"

    _recover_interrupted(campaign)
    settings = campaign.settings
    delay = settings.send_delay_seconds if settings else current_app.config["DEFAULT_SEND_DELAY_SECONDS"]
    max_retries = settings.max_retries if settings else current_app.config["DEFAULT_MAX_RETRIES"]
    backoff = settings.retry_backoff_seconds if settings else 60

    smtp_cfg = get_smtp_config(campaign.user_id)
    if not smtp_cfg.is_complete:
        campaign.status = CampaignStatus.FAILED
        campaign.status_message = "SMTP is not configured. Add your SMTP settings, then start the campaign again."
        db.session.commit()
        _release(job_id, worker_id)
        return "no-smtp"

    sender = SmtpSender(smtp_cfg)
    sent_this_claim = 0
    outcome = "quota"
    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                outcome = "shutdown"
                break
            if time_budget is not None and time.monotonic() - started > time_budget:
                outcome = "budget"
                break
            if sent_this_claim >= EMAILS_PER_CLAIM:
                outcome = "quota"
                break
            status = _status(campaign.id)
            if status != CampaignStatus.RUNNING:
                outcome = status or "deleted"
                break
            if not _renew(job_id, worker_id):
                outcome = "lease-lost"
                return outcome

            if smtp_cfg.daily_limit and sent_last_24h(campaign.user_id) >= smtp_cfg.daily_limit:
                campaign.status_message = (f"Daily sending limit of {smtp_cfg.daily_limit} reached. "
                                           "Sending resumes automatically when the 24-hour window allows.")
                db.session.commit()
                _release(job_id, worker_id, defer_until=utcnow() + timedelta(minutes=DAILY_LIMIT_RECHECK_MINUTES))
                return "daily-limit"

            recipient = _next_recipient(campaign.id)
            if recipient is None:
                db.session.refresh(campaign)
                if finalize_if_done(campaign):
                    _release(job_id, worker_id, reset_failures=True)
                    return "completed"
                # Only retries scheduled in the future remain: come back then.
                next_at = db.session.execute(
                    select(func.min(Recipient.next_attempt_at)).where(
                        Recipient.campaign_id == campaign.id, Recipient.status == RecipientStatus.PENDING)
                ).scalar()
                _release(job_id, worker_id, defer_until=next_at)
                return "waiting-retry"

            if not _lock_recipient(recipient.id):
                continue
            db.session.refresh(recipient)

            msg = sender.build_message(
                to_email=recipient.email, to_name=recipient.name, subject=campaign.subject,
                html=campaign.body_html, text=campaign.body_text,
                sender_name=campaign.sender_name, sender_email=campaign.sender_email, reply_to=campaign.reply_to,
            )
            try:
                message_id = sender.send(msg)
            except SmtpAuthError as exc:
                _revert(recipient)
                campaign.status = CampaignStatus.FAILED
                campaign.status_message = str(exc)
                db.session.commit()
                _release(job_id, worker_id, error=str(exc))
                return "auth-failed"
            except SmtpConnectError as exc:
                _revert(recipient)
                job = db.session.get(CampaignJob, job_id)
                job.consecutive_failures += 1
                if job.consecutive_failures >= MAX_CONNECT_FAILURES:
                    campaign.status = CampaignStatus.FAILED
                    campaign.status_message = f"SMTP server unreachable after {job.consecutive_failures} attempts: {exc}"
                    db.session.commit()
                    _release(job_id, worker_id, error=str(exc), reset_failures=True)
                    return "connect-failed"
                campaign.status_message = f"SMTP connection problem, retrying in {CONNECT_RETRY_SECONDS}s: {exc}"
                db.session.commit()
                _release(job_id, worker_id, error=str(exc),
                         defer_until=utcnow() + timedelta(seconds=CONNECT_RETRY_SECONDS))
                return "connect-retry"
            except TemporarySendError as exc:
                _handle_failure(campaign, recipient, str(exc), retryable=True, max_retries=max_retries, backoff=backoff)
            except PermanentSendError as exc:
                _handle_failure(campaign, recipient, str(exc), retryable=False, max_retries=max_retries, backoff=backoff)
            else:
                now = utcnow()
                recipient.status = RecipientStatus.SENT
                recipient.sent_at = now
                recipient.message_id = (message_id or "")[:255]
                recipient.last_error = None
                recipient.next_attempt_at = None
                db.session.add(EmailLog(user_id=campaign.user_id, campaign_id=campaign.id, recipient_id=recipient.id,
                                        campaign_name=campaign.name, recipient_email=recipient.email,
                                        subject=campaign.subject, status=LogStatus.SENT,
                                        retry_count=recipient.attempts - 1, message_id=recipient.message_id))
                if campaign.status_message and campaign.status_message.startswith(("SMTP connection", "Daily sending")):
                    campaign.status_message = None
                db.session.execute(update(CampaignJob).where(CampaignJob.id == job_id).values(consecutive_failures=0))
                db.session.commit()
                sent_this_claim += 1

            if delay > 0 and not _sleep(delay, campaign.id, job_id, worker_id, stop_event):
                outcome = "interrupted"
                break
    finally:
        sender.close()

    _release(job_id, worker_id)
    return outcome


def _revert(recipient: Recipient):
    recipient.status = RecipientStatus.PENDING
    recipient.attempts = max(recipient.attempts - 1, 0)
    db.session.commit()


def _handle_failure(campaign, recipient, error, *, retryable, max_retries, backoff):
    error = (error or "Unknown error")[:2000]
    will_retry = retryable and recipient.attempts <= max_retries
    recipient.last_error = error
    if will_retry:
        recipient.status = RecipientStatus.PENDING
        recipient.next_attempt_at = utcnow() + timedelta(seconds=backoff * (2 ** (recipient.attempts - 1)))
    else:
        recipient.status = RecipientStatus.FAILED
        recipient.next_attempt_at = None
    db.session.add(EmailLog(user_id=campaign.user_id, campaign_id=campaign.id, recipient_id=recipient.id,
                            campaign_name=campaign.name, recipient_email=recipient.email, subject=campaign.subject,
                            status=LogStatus.RETRYING if will_retry else LogStatus.FAILED,
                            retry_count=recipient.attempts - 1, error_message=error))
    db.session.commit()


def run_once(worker_id: str, stop_event=None, time_budget: float | None = None) -> list[str]:
    """One scheduler pass: promote due scheduled campaigns, then process leased jobs."""
    outcomes = []
    started = time.monotonic()
    promote_scheduled()
    while True:
        if stop_event is not None and stop_event.is_set():
            break
        remaining = None if time_budget is None else time_budget - (time.monotonic() - started)
        if remaining is not None and remaining <= 0:
            break
        job_id = claim_job(worker_id)
        if job_id is None:
            break
        try:
            outcomes.append(process_job(job_id, worker_id, stop_event, remaining))
        except Exception as exc:  # noqa: BLE001 - never let one campaign kill the worker
            db.session.rollback()
            log.exception("Job %s crashed", job_id)
            _release(job_id, worker_id, error=f"Worker error: {exc}",
                     defer_until=utcnow() + timedelta(seconds=CONNECT_RETRY_SECONDS))
            outcomes.append("error")
    return outcomes


def campaign_counts(campaign_ids: list[int]) -> dict[int, dict]:
    result = {cid: {s: 0 for s in RecipientStatus.ALL} for cid in campaign_ids}
    if not campaign_ids:
        return result
    rows = db.session.execute(
        select(Recipient.campaign_id, Recipient.status, func.count(Recipient.id))
        .where(Recipient.campaign_id.in_(campaign_ids)).group_by(Recipient.campaign_id, Recipient.status)
    ).all()
    for cid, status, n in rows:
        result[cid][status] = n
    for cid in result:
        result[cid]["total"] = sum(result[cid][s] for s in RecipientStatus.ALL)
    return result
