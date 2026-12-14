import os
import socket
import threading

import pytest
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult, LoginPassword

os.environ["APP_ENV"] = "testing"

from app import create_app  # noqa: E402
from app.database import db  # noqa: E402
from app.models import User  # noqa: E402

SMTP_USER = "sender@example.com"
SMTP_PASS = "app-password-123"


class RecordingHandler:
    """In-process SMTP server. Addresses starting with 'perm' get 550, 'temp' get 451 on the first
    `temp_failures` attempts."""

    def __init__(self):
        self.messages = []
        self.temp_failures = 1
        self._temp_seen = {}
        self.lock = threading.Lock()

    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
        local = address.split("@")[0]
        if local.startswith("perm"):
            return "550 5.1.1 Mailbox does not exist"
        if local.startswith("temp"):
            with self.lock:
                n = self._temp_seen.get(address, 0)
                self._temp_seen[address] = n + 1
            if n < self.temp_failures:
                return "451 4.7.1 Try again later"
        envelope.rcpt_tos.append(address)
        return "250 OK"

    async def handle_DATA(self, server, session, envelope):
        with self.lock:
            self.messages.append({"rcpt_tos": list(envelope.rcpt_tos), "mail_from": envelope.mail_from,
                                  "data": envelope.content.decode("utf8", errors="replace")})
        return "250 Message accepted"


def _authenticator(server, session, envelope, mechanism, auth_data):
    ok = isinstance(auth_data, LoginPassword) and auth_data.login.decode() == SMTP_USER \
        and auth_data.password.decode() == SMTP_PASS
    return AuthResult(success=ok, handled=False)


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def smtp_server():
    handler = RecordingHandler()
    port = _free_port()
    controller = Controller(handler, hostname="127.0.0.1", port=port, authenticator=_authenticator,
                            auth_require_tls=False, auth_exclude_mechanism=["LOGIN"])
    controller.start()
    handler.port = port
    yield handler
    controller.stop()


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.drop_all()
        db.create_all()
        user = User(email="admin@example.com", name="Admin", is_admin=True)
        user.set_password("CorrectHorse123")
        db.session.add(user)
        db.session.commit()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth(client):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "CorrectHorse123"})
    assert res.status_code == 200, res.json
    return {"Authorization": f"Bearer {res.json['access_token']}"}


@pytest.fixture
def smtp_configured(client, auth, smtp_server):
    res = client.put("/api/smtp", headers=auth, json={
        "host": "127.0.0.1", "port": smtp_server.port, "username": SMTP_USER, "password": SMTP_PASS,
        "security": "none", "sender_name": "Test Sender", "sender_email": SMTP_USER, "daily_limit": 450,
    })
    assert res.status_code == 200, res.json
    return smtp_server


def make_campaign(client, auth, emails, delay=0, max_retries=2, backoff=5, **extra):
    body = {"name": "Spring update", "subject": "Hello from the team", "sender_name": "Team",
            "body_html": "<p>Hello <strong>there</strong></p><script>alert(1)</script>",
            "settings": {"send_delay_seconds": delay, "max_retries": max_retries, "retry_backoff_seconds": backoff}}
    body.update(extra)
    res = client.post("/api/campaigns", headers=auth, json=body)
    assert res.status_code == 201, res.json
    cid = res.json["id"]
    if emails:
        res = client.post(f"/api/campaigns/{cid}/recipients", headers=auth,
                          json={"recipients": [{"email": e} for e in emails]})
        assert res.status_code == 201, res.json
    return cid
