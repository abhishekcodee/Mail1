"""Brevo HTTPS transport (used where the host blocks outgoing SMTP, e.g. Render's free plan)."""
import io
import json
import urllib.error

import pytest

from app.database import db
from app.models import Campaign, Recipient, SmtpSettings
from app.services import smtp_service
from app.workers.engine import run_once
from tests.conftest import make_campaign

KEY = "xkeysib-test-key"


class FakeBrevo:
    def __init__(self):
        self.sent = []
        self.fail = {}  # recipient email -> (status, message)

    def __call__(self, req, timeout=None):
        if req.headers.get("Api-key") != KEY:
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {},
                                         io.BytesIO(b'{"code":"unauthorized","message":"Key not found"}'))
        if req.full_url.endswith("/account"):
            return _Resp({"email": "owner@example.com"})
        body = json.loads(req.data)
        to = body["to"][0]["email"]
        if to in self.fail:
            code, message = self.fail[to]
            raise urllib.error.HTTPError(req.full_url, code, "err", {},
                                         io.BytesIO(json.dumps({"message": message}).encode()))
        self.sent.append(body)
        return _Resp({"messageId": f"<{len(self.sent)}@brevo>"}, status=201)


class _Resp:
    def __init__(self, payload, status=200):
        self._b, self.status = json.dumps(payload).encode(), status

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def brevo(monkeypatch):
    fake = FakeBrevo()
    monkeypatch.setattr(smtp_service.urllib.request, "urlopen", fake)
    return fake


def _save(client, auth, **extra):
    body = {"security": "brevo", "password": KEY, "sender_name": "Team", "sender_email": "team@example.com",
            "daily_limit": 300, **extra}
    return client.put("/api/smtp", headers=auth, json=body)


def test_brevo_settings_test_and_test_email(client, auth, brevo):
    assert client.post("/api/smtp/test", headers=auth, json={"security": "brevo", "password": "wrong"}).status_code == 400
    assert client.post("/api/smtp/test", headers=auth,
                       json={"security": "brevo", "password": KEY, "sender_email": "team@example.com"}).status_code == 200
    res = _save(client, auth)
    assert res.status_code == 200, res.json
    assert res.json["security"] == "brevo" and res.json["host"] == "api.brevo.com" and res.json["has_password"]
    assert KEY not in res.get_data(as_text=True)
    assert client.post("/api/smtp/test", headers=auth, json={}).status_code == 200

    res = client.post("/api/smtp/test-email", headers=auth, json={"to": "me@example.com", "subject": "Hi"})
    assert res.status_code == 200, res.json
    sent = brevo.sent[-1]
    assert sent["to"] == [{"email": "me@example.com"}] and "cc" not in sent and "bcc" not in sent
    assert sent["subject"] == "[TEST] Hi" and sent["sender"] == {"email": "team@example.com", "name": "Team"}
    assert "This is a test email" in sent["htmlContent"]


def test_switching_method_never_reuses_other_secret(client, auth, brevo, smtp_configured):
    # Gmail-style settings are saved; switching to Brevo without a key must not reuse the app password
    assert _save(client, auth, password="").status_code == 422
    assert _save(client, auth).status_code == 200
    row = db.session.query(SmtpSettings).first()
    from app.utils.crypto import decrypt
    assert decrypt(row.password_encrypted) == KEY
    # and back to SMTP without a password is refused too
    res = client.put("/api/smtp", headers=auth, json={"host": "127.0.0.1", "port": smtp_configured.port,
                                                      "username": "sender@example.com", "security": "none",
                                                      "sender_email": "sender@example.com"})
    assert res.status_code == 422


def test_brevo_campaign_delivery_and_failures(client, auth, brevo, app):
    assert _save(client, auth).status_code == 200
    brevo.fail = {"bad@example.com": (400, "email is not valid")}
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com", "bad@example.com"], max_retries=0)
    assert client.post(f"/api/campaigns/{cid}/start", headers=auth, json={}).status_code == 200
    for _ in range(5):
        with app.app_context():
            run_once("w")
    assert sorted(m["to"][0]["email"] for m in brevo.sent) == ["a@example.com", "b@example.com"]
    statuses = {r.email: r.status for r in db.session.query(Recipient).filter_by(campaign_id=cid)}
    assert statuses == {"a@example.com": "sent", "b@example.com": "sent", "bad@example.com": "failed"}


def test_brevo_unverified_sender_stops_campaign(client, auth, brevo, app):
    assert _save(client, auth).status_code == 200
    brevo.fail = {"a@example.com": (400, "Sender team@example.com is not valid")}
    cid = make_campaign(client, auth, ["a@example.com", "b@example.com"])
    assert client.post(f"/api/campaigns/{cid}/start", headers=auth, json={}).status_code == 200
    with app.app_context():
        run_once("w")
    campaign = db.session.get(Campaign, cid)
    assert campaign.status == "failed" and "verify this sender" in campaign.status_message
    assert brevo.sent == []


def test_blocked_smtp_error_explains_cause(client, auth, monkeypatch):
    import smtplib
    import errno

    def unreachable(*a, **k):
        raise OSError(errno.ENETUNREACH, "Network is unreachable")
    monkeypatch.setattr(smtplib.SMTP, "__init__", unreachable)
    res = client.post("/api/smtp/test", headers=auth, json={"host": "smtp.gmail.com", "port": 587, "security": "starttls",
                                                             "username": "x@gmail.com", "password": "abcdabcdabcdabcd"})
    assert res.status_code == 400 and "Brevo" in res.json["error"]
