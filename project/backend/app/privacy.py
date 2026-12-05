"""Logging backstop.

Callers must not log message text, links, or personal data. `audit` refuses
any field that is not a short code, so a URL or a phone number cannot be
written by accident. The filter is a second net for the process logger.
"""

import logging
import re

_URL = re.compile(r"https?://\S+", re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.\w+\b")
# Long digit runs are how phone numbers show up in a stray log line.
_DIGITS = re.compile(r"\d{6,}")
_DATA_URL = re.compile(r"data:[a-z]+/[a-z0-9.+-]+;base64,[a-z0-9+/=\s]+", re.IGNORECASE)
# A coordinate pair or a JSON body must not survive in an error line.
_PAIR = re.compile(r"-?\d{1,3}\.\d{2,}")
_BODY = re.compile(r"\{.*?\}", re.DOTALL)

_CODE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
_ALLOWED_FIELDS = {"channel", "flow", "status", "error"}

log = logging.getLogger("tirzah")


def scrub(text: str) -> str:
    cleaned = _DATA_URL.sub("[redacted]", text)
    cleaned = _BODY.sub("[body]", cleaned)
    cleaned = _URL.sub("[link]", cleaned)
    cleaned = _EMAIL.sub("[email]", cleaned)
    cleaned = _PAIR.sub("[area]", cleaned)
    cleaned = _DIGITS.sub("[number]", cleaned)
    return cleaned


class PrivacyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Scrub text only. Numbers must stay numbers so other libraries can format logs.
        if isinstance(record.msg, str):
            record.msg = scrub(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(scrub(item) if isinstance(item, str) else item for item in record.args)
        return True


def install_privacy_filter() -> None:
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=logging.INFO)
    for handler in root.handlers:
        if not any(isinstance(item, PrivacyFilter) for item in handler.filters):
            handler.addFilter(PrivacyFilter())
    if not any(isinstance(item, PrivacyFilter) for item in log.filters):
        log.addFilter(PrivacyFilter())


def audit(event: str, **fields: str) -> None:
    """Log an event code. Values must already be catalogue codes."""
    if not _CODE.fullmatch(event):
        raise RuntimeError("event code")
    if not set(fields) <= _ALLOWED_FIELDS:
        raise RuntimeError("log field")
    for value in fields.values():
        if not _CODE.fullmatch(str(value)):
            raise RuntimeError("log value")
    parts = " ".join(f"{key}={value}" for key, value in sorted(fields.items()))
    log.info("event=%s %s", event, parts)
