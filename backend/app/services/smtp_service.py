"""SMTP delivery. Every message is addressed to exactly ONE recipient (no CC / BCC)."""
import errno
import json
import smtplib
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate

from flask import current_app

from app.database import db
from app.models import SmtpSettings, utcnow
from app.utils.crypto import decrypt


@dataclass
class SmtpConfig:
    host: str
    port: int
    username: str
    password: str
    security: str  # starttls | ssl | none | brevo (HTTPS API, password = API key)
    sender_name: str
    sender_email: str
    daily_limit: int
    source: str

    @property
    def is_api(self) -> bool:
        return self.security == BREVO

    @property
    def is_complete(self) -> bool:
        if self.is_api:
            return bool(self.password and self.sender_email)
        return bool(self.host and self.port and self.sender_email and (self.username == "" or self.password))


BREVO = "brevo"
BREVO_HOST = "api.brevo.com"
BREVO_API = "https://api.brevo.com/v3"


class TemporarySendError(Exception):
    """Failure that may succeed later (network, 4xx, throttling)."""


class PermanentSendError(Exception):
    """Failure that will not succeed by retrying (5xx, rejected recipient)."""


class SmtpConnectError(TemporarySendError):
    """Could not reach / talk to the SMTP server: a job-level problem, not the recipient's."""


class SmtpAuthError(PermanentSendError):
    """Credentials rejected: stop the whole campaign instead of failing every recipient."""


def get_smtp_config(user_id: int) -> SmtpConfig:
    cfg = current_app.config
    row = db.session.query(SmtpSettings).filter_by(user_id=user_id).first()
    if row:
        return SmtpConfig(
            host=row.host, port=row.port, username=row.username, password=decrypt(row.password_encrypted),
            security=row.security, sender_name=row.sender_name, sender_email=row.sender_email or row.username,
            daily_limit=row.daily_limit, source="database",
        )
    return SmtpConfig(
        host=cfg["SMTP_HOST"], port=cfg["SMTP_PORT"], username=cfg["SMTP_USERNAME"], password=cfg["SMTP_PASSWORD"],
        security="ssl" if cfg["SMTP_PORT"] == 465 else "starttls", sender_name=cfg["SMTP_SENDER_NAME"],
        sender_email=cfg["SMTP_SENDER_EMAIL"] or cfg["SMTP_USERNAME"], daily_limit=cfg["DEFAULT_DAILY_LIMIT"],
        source="environment",
    )


def public_config(user_id: int) -> dict:
    """SMTP settings safe to return to the browser (password never included)."""
    row = db.session.query(SmtpSettings).filter_by(user_id=user_id).first()
    if row:
        return row.to_dict()
    c = get_smtp_config(user_id)
    return {
        "host": c.host, "port": c.port, "username": c.username, "has_password": bool(c.password),
        "security": c.security, "sender_name": c.sender_name, "sender_email": c.sender_email,
        "daily_limit": c.daily_limit, "verified_at": None, "updated_at": None, "source": "environment",
    }


class SmtpSender:
    """Keeps one SMTP connection open across a batch of individual sends."""

    def __init__(self, config: SmtpConfig, timeout: int | None = None):
        self.config = config
        self.timeout = timeout or current_app.config.get("SMTP_TIMEOUT", 30)
        self._conn: smtplib.SMTP | None = None

    def connect(self):
        c = self.config
        if c.is_api:
            _brevo_request(c.password, "GET", "/account", timeout=self.timeout)
            self._conn = _API_CONNECTION
            return self._conn
        try:
            if c.security == "ssl":
                conn = smtplib.SMTP_SSL(c.host, c.port, timeout=self.timeout, context=ssl.create_default_context())
            else:
                conn = smtplib.SMTP(c.host, c.port, timeout=self.timeout)
                conn.ehlo()
                if c.security == "starttls":
                    conn.starttls(context=ssl.create_default_context())
                    conn.ehlo()
            if c.username:
                conn.login(c.username, c.password)
        except smtplib.SMTPAuthenticationError as exc:
            raise SmtpAuthError(_smtp_err_text(exc, "Authentication failed. For Gmail use a 16-character App Password.")) from exc
        except (smtplib.SMTPException, OSError, socket.timeout, ssl.SSLError) as exc:
            raise SmtpConnectError(_connect_error_text(c, exc)) from exc
        self._conn = conn
        return conn

    def close(self):
        if self._conn is _API_CONNECTION:
            self._conn = None
            return
        if self._conn is not None:
            try:
                self._conn.quit()
            except Exception:  # noqa: BLE001 - closing a broken connection
                pass
            self._conn = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def build_message(self, *, to_email: str, to_name: str = "", subject: str, html: str, text: str,
                      sender_name: str = "", sender_email: str = "", reply_to: str = "") -> EmailMessage:
        c = self.config
        from_email = sender_email or c.sender_email or c.username
        msg = EmailMessage()
        msg["From"] = formataddr((sender_name or c.sender_name or "", from_email))
        msg["To"] = formataddr((to_name, to_email)) if to_name else to_email
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=False)
        msg["Message-ID"] = make_msgid(domain=from_email.split("@")[-1] if "@" in from_email else None)
        if reply_to:
            msg["Reply-To"] = reply_to
        msg["List-Unsubscribe"] = f"<mailto:{reply_to or from_email}?subject=unsubscribe>"
        msg.set_content(text or " ")
        if html:
            msg.add_alternative(_wrap_html(html), subtype="html")
        return msg

    def send(self, msg: EmailMessage) -> str:
        """Send one message to the single address in its To header. Returns the Message-ID."""
        to_addr = msg["To"]
        if self.config.is_api:
            return _brevo_send(self.config.password, msg, timeout=self.timeout)
        if self._conn is None:
            self.connect()
        try:
            refused = self._conn.send_message(msg, to_addrs=[_bare(to_addr)])
        except smtplib.SMTPRecipientsRefused as exc:
            codes = [code for code, _ in exc.recipients.values()]
            temporary = bool(codes) and all(400 <= c < 500 for c in codes)
            error_cls = TemporarySendError if temporary else PermanentSendError
            raise error_cls(_refused_text(exc.recipients)) from exc
        except smtplib.SMTPSenderRefused as exc:
            self.close()
            raise _classify(exc.smtp_code, _smtp_err_text(exc)) from exc
        except smtplib.SMTPDataError as exc:
            raise _classify(exc.smtp_code, _smtp_err_text(exc)) from exc
        except smtplib.SMTPServerDisconnected as exc:
            self._conn = None
            raise TemporarySendError(f"Server disconnected: {exc}") from exc
        except smtplib.SMTPResponseException as exc:
            self.close()
            raise _classify(exc.smtp_code, _smtp_err_text(exc)) from exc
        except (smtplib.SMTPException, OSError, socket.timeout) as exc:
            self.close()
            raise TemporarySendError(str(exc) or exc.__class__.__name__) from exc
        if refused:
            raise PermanentSendError(_refused_text(refused))
        return msg["Message-ID"]


def test_connection(config: SmtpConfig) -> None:
    sender = SmtpSender(config, timeout=20)
    try:
        conn = sender.connect()
        if not config.is_api:
            conn.noop()
    finally:
        sender.close()


def _bare(addr: str) -> str:
    from email.utils import parseaddr
    return parseaddr(addr)[1]


def _classify(code: int, text: str) -> Exception:
    if code and 400 <= code < 500:
        return TemporarySendError(text)
    return PermanentSendError(text)


def _smtp_err_text(exc, hint: str = "") -> str:
    code = getattr(exc, "smtp_code", None)
    raw = getattr(exc, "smtp_error", b"")
    msg = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw or "")
    msg = " ".join(msg.split())
    base = (f"{code} {msg}".strip() if code else msg) or str(exc)
    return f"{hint} ({base})" if hint else base


def _refused_text(recipients: dict) -> str:
    parts = []
    for addr, (code, resp) in recipients.items():
        resp = resp.decode(errors="replace") if isinstance(resp, bytes) else str(resp)
        parts.append(f"{addr}: {code} {' '.join(resp.split())}")
    return "Recipient refused - " + "; ".join(parts)


def _wrap_html(body: str) -> str:
    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"></head>"
        "<body style=\"margin:0;padding:0;\">"
        "<div style=\"font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.6;color:#1f2937;"
        "max-width:640px;margin:0 auto;padding:24px;\">"
        f"{body}</div></body></html>"
    )


def mark_verified(user_id: int):
    row = db.session.query(SmtpSettings).filter_by(user_id=user_id).first()
    if row:
        row.verified_at = utcnow()
        db.session.commit()


# --- Connection error wording ------------------------------------------------------------------

_BLOCKED_HINT = ("Outgoing SMTP looks blocked by the server's host (Render's free plan blocks ports 25, 465 "
                 "and 587). Choose \"Brevo (HTTPS API)\" in SMTP settings, or move the backend to a paid plan.")


def _connect_error_text(c: SmtpConfig, exc: BaseException) -> str:
    """socket.create_connection reports the FIRST address's error (often an IPv6 'Network is unreachable')
    even when the IPv4 attempt timed out, so name the likely cause instead of the raw errno."""
    blocked = isinstance(exc, (socket.timeout, TimeoutError)) or \
        (isinstance(exc, OSError) and exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ETIMEDOUT))
    text = f"Could not connect to {c.host}:{c.port} - {exc}"
    return f"{text}. {_BLOCKED_HINT}" if blocked else text


# --- Brevo transactional email over HTTPS ------------------------------------------------------

class _ApiConnection:
    def noop(self):
        return 250


_API_CONNECTION = _ApiConnection()


def _brevo_request(api_key: str, method: str, path: str, payload: dict | None = None, timeout: int = 30) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{BREVO_API}{path}", data=data, method=method, headers={
        "api-key": api_key, "accept": "application/json", "content-type": "application/json",
        "user-agent": "Sendwise/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read() or b"{}")
        except ValueError:
            detail = {}
        message = " ".join(str(detail.get("message") or exc.reason or "").split())
        code = exc.code
        text = f"Brevo {code}: {message}".strip(": ")
        if code == 401:
            raise SmtpAuthError(f"Brevo rejected the API key. Create a new key in Brevo > SMTP & API > API keys. ({text})") from exc
        if code == 403 and "ip" in message.lower():
            raise SmtpAuthError(f"{text}. In Brevo > Security > Authorised IPs, deactivate IP blocking "
                                "(Render's outgoing IPs change).") from exc
        if code in (402, 403):
            raise SmtpAuthError(text) from exc
        if code == 400 and "sender" in message.lower():
            raise SmtpAuthError(f"{text}. Add and verify this sender address in Brevo > Senders, domains & "
                                "dedicated IPs > Senders.") from exc
        if code == 429 or code >= 500:
            raise TemporarySendError(text) from exc
        raise PermanentSendError(text) from exc
    except (urllib.error.URLError, OSError, socket.timeout) as exc:
        reason = getattr(exc, "reason", exc)
        raise SmtpConnectError(f"Could not reach Brevo ({BREVO_HOST}) - {reason}") from exc


def _brevo_send(api_key: str, msg: EmailMessage, timeout: int = 30) -> str:
    from email.utils import parseaddr
    from_name, from_email = parseaddr(msg["From"])
    to_name, to_email = parseaddr(msg["To"])
    html_part, text_part = msg.get_body(("html",)), msg.get_body(("plain",))
    payload = {
        "sender": {"email": from_email, **({"name": from_name} if from_name else {})},
        "to": [{"email": to_email, **({"name": to_name} if to_name else {})}],  # exactly one recipient
        "subject": str(msg["Subject"] or ""),
        "headers": {"List-Unsubscribe": str(msg["List-Unsubscribe"])} if msg["List-Unsubscribe"] else {},
    }
    if html_part is not None:
        payload["htmlContent"] = html_part.get_content()
    if text_part is not None and text_part.get_content().strip():
        payload["textContent"] = text_part.get_content()
    if "htmlContent" not in payload and "textContent" not in payload:
        payload["textContent"] = " "
    if msg["Reply-To"]:
        payload["replyTo"] = {"email": parseaddr(msg["Reply-To"])[1]}
    result = _brevo_request(api_key, "POST", "/smtp/email", payload, timeout=timeout)
    return result.get("messageId") or msg["Message-ID"]
