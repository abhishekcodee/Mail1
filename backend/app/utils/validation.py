import re

import nh3
from email_validator import EmailNotValidError, validate_email

from app.utils.errors import APIError

_SIMPLE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(raw) -> tuple[str | None, str | None]:
    """Return (normalized_email, error). Domain is lower-cased; local part is kept but compared case-insensitively."""
    if raw is None:
        return None, "Empty value"
    value = str(raw).strip().strip("<>").strip().replace("mailto:", "")
    if not value:
        return None, "Empty value"
    if not _SIMPLE_EMAIL.match(value):
        return None, "Not an email address"
    try:
        result = validate_email(value, check_deliverability=False)
    except EmailNotValidError as exc:
        return None, str(exc)
    return result.normalized.lower(), None


def require_email(raw, field: str = "email") -> str:
    email, err = normalize_email(raw)
    if not email:
        raise APIError(f"Invalid {field}: {err}", 422)
    return email


def require_str(data: dict, key: str, *, max_len: int = 255, required: bool = True, default: str = "") -> str:
    value = data.get(key, default)
    if value is None:
        value = default
    if not isinstance(value, str):
        raise APIError(f"'{key}' must be a string", 422)
    value = value.strip()
    if required and not value:
        raise APIError(f"'{key}' is required", 422)
    if len(value) > max_len:
        raise APIError(f"'{key}' must be at most {max_len} characters", 422)
    return value


def number(data: dict, key: str, *, default, minimum, maximum, cast=float):
    value = data.get(key, default)
    try:
        value = cast(value)
    except (TypeError, ValueError):
        raise APIError(f"'{key}' must be a number", 422)
    if value < minimum or value > maximum:
        raise APIError(f"'{key}' must be between {minimum} and {maximum}", 422)
    return value


ALLOWED_TAGS = {
    "a", "b", "blockquote", "br", "code", "div", "em", "h1", "h2", "h3", "h4", "hr", "i", "img", "li",
    "ol", "p", "pre", "s", "span", "strong", "sub", "sup", "table", "tbody", "td", "th", "thead", "tr",
    "u", "ul", "mark",
}
ALLOWED_ATTRS = {
    "*": {"style", "align"},
    "a": {"href", "title", "target"},
    "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
}


def sanitize_html(html: str) -> str:
    return nh3.clean(
        html or "",
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRS,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
    )


def html_to_text(html: str) -> str:
    text = re.sub(r"(?i)<br\s*/?>", "\n", html or "")
    text = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|blockquote)>", "\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = re.sub(r'(?i)<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", text)
    text = re.sub(r"<[^>]+>", "", text)
    import html as _html
    text = _html.unescape(text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
