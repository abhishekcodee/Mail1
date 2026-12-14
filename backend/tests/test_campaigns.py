from email import message_from_string
from email.policy import default as default_policy

from app.database import db
from app.models import Campaign, CampaignJob, EmailLog, Recipient
from app.workers.engine import run_once
from tests.conftest import make_campaign

WORKER = "test-worker"


def _run(app):
    with app.app_context():
        return run_once(WORKER)


def test_campaign_crud_and_duplicate(client, auth):
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com"])
    detail = client.get(f"/api/campaigns/{cid}", headers=auth).json
    assert detail["status"] == "draft"
    assert "<script>" not in detail["body_html"]  # sanitized
    assert "Hello there" in detail["body_text"]
    assert detail["stats"]["total"] == 2

    res = client.put(f"/api/campaigns/{cid}", headers=auth, json={"subject": "New subject", "settings": {"send_delay_seconds": 1.5}})
    assert res.status_code == 200 and res.json["subject"] == "New subject"
    assert res.json["settings"]["send_delay_seconds"] == 1.5

    dup = client.post(f"/api/campaigns/{cid}/duplicate", headers=auth).json
    assert dup["name"].endswith("(copy)") and dup["stats"]["total"] == 2 and dup["status"] == "draft"

    listing = client.get("/api/campaigns?search=copy", headers=auth).json
    assert listing["total"] == 1
    assert client.delete(f"/api/campaigns/{dup['id']}", headers=auth).status_code == 200
    assert client.get(f"/api/campaigns/{dup['id']}", headers=auth).status_code == 404


def test_validation_errors(client, auth):
    assert client.post("/api/campaigns", headers=auth, json={}).status_code == 422
    assert client.post("/api/campaigns", headers=auth, json={"name": "x", "sender_email": "bad"}).status_code == 422
    assert client.post("/api/campaigns", headers=auth, json={"name": "x", "subject": "a\r\nBcc: x@y.z"}).status_code == 422


def test_start_requires_smtp_and_recipients(client, auth):
    cid = make_campaign(client, auth, [])
    res = client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    assert res.status_code == 422


def test_smtp_settings_never_expose_password(client, auth, smtp_configured):
    res = client.get("/api/smtp", headers=auth)
    assert res.json["has_password"] is True
    assert "password" not in res.json and "password_encrypted" not in res.json
    assert "app-password-123" not in res.get_data(as_text=True)
    from app.models import SmtpSettings
    row = db.session.query(SmtpSettings).first()
    assert row.password_encrypted and "app-password-123" not in row.password_encrypted
    # saving again without a password keeps the stored one
    res = client.put("/api/smtp", headers=auth, json={**{k: v for k, v in res.json.items() if k in
                     ("host", "port", "username", "security", "sender_name", "sender_email", "daily_limit")}})
    assert res.status_code == 200 and res.json["has_password"] is True


def test_smtp_connection_test(client, auth, smtp_configured):
    assert client.post("/api/smtp/test", headers=auth, json={}).status_code == 200
    bad = client.post("/api/smtp/test", headers=auth, json={"host": "127.0.0.1", "port": smtp_configured.port,
                                                             "username": "sender@example.com", "password": "wrong",
                                                             "security": "none"})
    assert bad.status_code == 400 and "Authentication failed" in bad.json["error"]


def test_send_test_email(client, auth, smtp_configured):
    res = client.post("/api/smtp/test-email", headers=auth, json={"to": "me@example.com", "subject": "Preview",
                                                                    "body_html": "<p>Hi</p>"})
    assert res.status_code == 200, res.json
    assert len(smtp_configured.messages) == 1
    assert smtp_configured.messages[0]["rcpt_tos"] == ["me@example.com"]
    assert "[TEST] Preview" in smtp_configured.messages[0]["data"]


def test_individual_delivery(client, auth, smtp_configured, app):
    emails = ["user1@gmail.com", "user2@gmail.com", "user3@gmail.com", "user4@gmail.com"]
    cid = make_campaign(client, auth, emails)
    res = client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    assert res.status_code == 200 and res.json["status"] == "running"

    _run(app)

    msgs = smtp_configured.messages
    assert len(msgs) == 4
    assert sorted(m["rcpt_tos"][0] for m in msgs) == emails
    bodies = set()
    for m in msgs:
        assert len(m["rcpt_tos"]) == 1                       # one envelope recipient per message
        parsed = message_from_string(m["data"], policy=default_policy)
        assert parsed["To"] == m["rcpt_tos"][0]               # To header is that recipient only
        assert parsed["Cc"] is None and parsed["Bcc"] is None
        assert parsed["Subject"] == "Hello from the team"
        bodies.add(parsed.get_body(("html",)).get_content())
    assert len(bodies) == 1                                    # identical content for everybody

    detail = client.get(f"/api/campaigns/{cid}", headers=auth).json
    assert detail["status"] == "completed"
    assert detail["stats"] == {"total": 4, "pending": 0, "sent": 4, "failed": 0, "progress": 100.0}

    # running the worker again never re-sends
    _run(app)
    assert len(smtp_configured.messages) == 4

    logs = client.get(f"/api/logs?campaign_id={cid}", headers=auth).json
    assert logs["total"] == 4 and {l["status"] for l in logs["items"]} == {"sent"}


def test_pause_resume_and_stop(client, auth, smtp_configured, app):
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com"])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    assert client.post(f"/api/campaigns/{cid}/pause", headers=auth).json["status"] == "paused"
    _run(app)
    assert smtp_configured.messages == []
    assert client.post(f"/api/campaigns/{cid}/resume", headers=auth).json["status"] == "running"
    _run(app)
    assert len(smtp_configured.messages) == 2

    cid2 = make_campaign(client, auth, ["c@example.com", "d@example.com"])
    client.post(f"/api/campaigns/{cid2}/start", headers=auth, json={})
    stopped = client.post(f"/api/campaigns/{cid2}/stop", headers=auth).json
    assert stopped["status"] == "cancelled"
    _run(app)
    assert len(smtp_configured.messages) == 2
    assert client.post(f"/api/campaigns/{cid2}/resume", headers=auth).status_code == 409
    assert client.post(f"/api/campaigns/{cid2}/start", headers=auth, json={}).status_code == 409


def test_pause_takes_effect_between_emails(client, auth, smtp_configured, app):
    """While the worker waits between two emails, a pause stops it before the next send."""
    import threading
    import time
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com", "c@example.com"], delay=3)
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    t = threading.Thread(target=_run, args=(app,))
    t.start()
    for _ in range(50):
        if smtp_configured.messages:
            break
        time.sleep(0.1)
    client.post(f"/api/campaigns/{cid}/pause", headers=auth)
    t.join(10)
    assert len(smtp_configured.messages) == 1
    stats = client.get(f"/api/campaigns/{cid}", headers=auth).json["stats"]
    assert stats["sent"] == 1 and stats["pending"] == 2


def test_failures_and_retries(client, auth, smtp_configured, app):
    cid = make_campaign(client, auth, ["ok@example.com", "perm@example.com", "temp@example.com"], max_retries=2)
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    _run(app)

    with app.app_context():
        rs = {r.email: r for r in db.session.query(Recipient).filter_by(campaign_id=cid)}
        assert rs["ok@example.com"].status == "sent"
        assert rs["perm@example.com"].status == "failed" and "550" in rs["perm@example.com"].last_error
        assert rs["temp@example.com"].status == "pending" and rs["temp@example.com"].attempts == 1
        assert rs["temp@example.com"].next_attempt_at is not None
        # make the scheduled retry due now
        rs["temp@example.com"].next_attempt_at = None
        db.session.query(CampaignJob).update({"locked_until": None})
        db.session.commit()

    assert client.get(f"/api/campaigns/{cid}", headers=auth).json["status"] == "running"
    _run(app)
    detail = client.get(f"/api/campaigns/{cid}", headers=auth).json
    assert detail["status"] == "completed"
    assert detail["stats"]["sent"] == 2 and detail["stats"]["failed"] == 1

    statuses = sorted(l["status"] for l in client.get(f"/api/logs?campaign_id={cid}", headers=auth).json["items"])
    assert statuses == ["failed", "retrying", "sent", "sent"]
    failed = client.get(f"/api/logs?status=failed&search=perm", headers=auth).json
    assert failed["total"] == 1 and "550" in failed["items"][0]["error_message"]


def test_retry_limit_exhausted(client, auth, smtp_configured, app):
    smtp_configured.temp_failures = 99
    cid = make_campaign(client, auth, ["temp2@example.com"], max_retries=1)
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    for _ in range(3):
        _run(app)
        with app.app_context():
            db.session.query(Recipient).update({"next_attempt_at": None})
            db.session.query(CampaignJob).update({"locked_until": None})
            db.session.commit()
    with app.app_context():
        r = db.session.query(Recipient).filter_by(campaign_id=cid).one()
        assert r.status == "failed" and r.attempts == 2  # 1 try + 1 retry
    assert client.get(f"/api/campaigns/{cid}", headers=auth).json["status"] == "failed"

    # manual "retry failed" re-queues them
    smtp_configured.temp_failures = 0
    res = client.post(f"/api/campaigns/{cid}/retry-failed", headers=auth)
    assert res.json["requeued"] == 1
    _run(app)
    assert client.get(f"/api/campaigns/{cid}", headers=auth).json["status"] == "completed"


def test_auth_failure_marks_campaign_failed(client, auth, smtp_configured, app):
    client.put("/api/smtp", headers=auth, json={"host": "127.0.0.1", "port": smtp_configured.port,
                                               "username": "sender@example.com", "password": "wrong-pass",
                                               "security": "none", "sender_email": "sender@example.com"})
    cid = make_campaign(client, auth, ["a@example.com"])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    _run(app)
    detail = client.get(f"/api/campaigns/{cid}", headers=auth).json
    assert detail["status"] == "failed" and "Authentication failed" in detail["status_message"]
    assert detail["stats"]["pending"] == 1  # recipient was not burned


def test_recovery_after_crash(client, auth, smtp_configured, app):
    """A campaign left 'running' with an expired lease is picked up again; a recipient caught
    mid-send is marked failed instead of being emailed twice."""
    from datetime import timedelta
    from app.models import utcnow
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com", "c@example.com"])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    with app.app_context():
        rs = db.session.query(Recipient).filter_by(campaign_id=cid).order_by(Recipient.id).all()
        rs[0].status, rs[0].attempts = "sent", 1
        rs[1].status, rs[1].attempts = "sending", 1         # crashed during this send
        job = db.session.query(CampaignJob).filter_by(campaign_id=cid).one()
        job.locked_by, job.locked_until = "dead-worker", utcnow() - timedelta(seconds=5)
        db.session.commit()

    _run(app)
    assert [m["rcpt_tos"] for m in smtp_configured.messages] == [["c@example.com"]]
    with app.app_context():
        statuses = {r.email: r.status for r in db.session.query(Recipient).filter_by(campaign_id=cid)}
    assert statuses == {"a@example.com": "sent", "b@example.com": "failed", "c@example.com": "sent"}


def test_lease_prevents_two_workers(client, auth, smtp_configured, app):
    from app.workers.engine import claim_job
    cid = make_campaign(client, auth, ["a@example.com"])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    with app.app_context():
        assert claim_job("worker-1") is not None
        assert claim_job("worker-2") is None
    _run(app)  # a third worker also cannot take it while the lease is held
    assert smtp_configured.messages == []


def test_daily_limit(client, auth, smtp_configured, app):
    client.put("/api/smtp", headers=auth, json={"host": "127.0.0.1", "port": smtp_configured.port,
                                               "username": "sender@example.com", "security": "none",
                                               "sender_email": "sender@example.com", "daily_limit": 2})
    cid = make_campaign(client, auth, [f"u{i}@example.com" for i in range(4)])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    assert _run(app) == ["daily-limit"]
    assert len(smtp_configured.messages) == 2
    detail = client.get(f"/api/campaigns/{cid}", headers=auth).json
    assert detail["status"] == "running" and "Daily sending limit" in detail["status_message"]


def test_schedule(client, auth, smtp_configured, app):
    from datetime import timedelta
    from app.models import utcnow
    cid = make_campaign(client, auth, ["a@example.com"])
    future = (utcnow() + timedelta(hours=1)).isoformat() + "Z"
    res = client.post(f"/api/campaigns/{cid}/start", headers=auth, json={"scheduled_at": future})
    assert res.json["status"] == "scheduled"
    _run(app)
    assert smtp_configured.messages == []
    with app.app_context():
        c = db.session.get(Campaign, cid)
        c.scheduled_at = utcnow() - timedelta(minutes=1)
        db.session.commit()
    _run(app)
    assert len(smtp_configured.messages) == 1


def test_content_locked_after_start(client, auth, smtp_configured, app):
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com"])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    client.post(f"/api/campaigns/{cid}/pause", headers=auth)
    assert client.put(f"/api/campaigns/{cid}", headers=auth, json={"subject": "changed"}).status_code == 409
    assert client.put(f"/api/campaigns/{cid}", headers=auth, json={"settings": {"send_delay_seconds": 5}}).status_code == 200


def test_logs_export_and_dashboard(client, auth, smtp_configured, app):
    cid = make_campaign(client, auth, ["a@example.com", "perm@example.com"])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    _run(app)
    csv_res = client.get("/api/logs/export?format=csv", headers=auth)
    text = csv_res.get_data(as_text=True)
    assert "Recipient Email" in text and "a@example.com" in text and "perm@example.com" in text
    xlsx = client.get("/api/logs/export?format=xlsx&status=sent", headers=auth)
    assert xlsx.data[:2] == b"PK"
    from openpyxl import load_workbook
    import io
    ws = load_workbook(io.BytesIO(xlsx.data)).active
    assert ws.max_row == 2 and ws.cell(2, 4).value == "a@example.com"

    page = client.get("/api/logs?per_page=1&page=2", headers=auth).json
    assert page["total"] == 2 and len(page["items"]) == 1

    stats = client.get("/api/dashboard/stats", headers=auth).json
    assert stats["totals"]["campaigns"] == 1 and stats["totals"]["sent"] == 1 and stats["totals"]["failed"] == 1
    assert stats["daily"][-1]["sent"] == 1 and stats["daily"][-1]["failed"] == 1
    assert len(stats["recent_activity"]) == 2


def test_other_users_cannot_access_campaign(client, auth, app):
    from app.models import User
    cid = make_campaign(client, auth, ["a@example.com"])
    with app.app_context():
        u = User(email="other@example.com", name="Other")
        u.set_password("OtherPass1234")
        db.session.add(u)
        db.session.commit()
    tok = client.post("/api/auth/login", json={"email": "other@example.com", "password": "OtherPass1234"}).json["access_token"]
    assert client.get(f"/api/campaigns/{cid}", headers={"Authorization": f"Bearer {tok}"}).status_code == 404


def test_background_worker_thread_end_to_end(client, auth, smtp_configured, app):
    import time
    from app.workers import runner
    app.config["WORKER_POLL_SECONDS"] = 0.2
    cid = make_campaign(client, auth, [f"bg{i}@example.com" for i in range(3)])
    client.post(f"/api/campaigns/{cid}/start", headers=auth, json={})
    runner.start_worker(app)
    try:
        for _ in range(100):
            if client.get(f"/api/campaigns/{cid}", headers=auth).json["status"] == "completed":
                break
            time.sleep(0.1)
    finally:
        runner.stop_worker()
    assert client.get(f"/api/campaigns/{cid}", headers=auth).json["status"] == "completed"
    assert len(smtp_configured.messages) == 3
