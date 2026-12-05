"""String-only link check for Digital Guardian.

The link is not opened. Opening it would send it to another server and could
leave it in that server's logs. The link is not returned, stored, or logged.
A short list of shape checks is a triage aid: it can miss harm, and it can
flag something harmless.
"""

import ipaddress
from urllib.parse import urlparse

SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "cutt.ly",
    "is.gd",
    "ow.ly",
    "buff.ly",
    "rb.gy",
    "shorturl.at",
    "tiny.cc",
}


def assess_link(raw: str) -> dict:
    reasons: list[str] = []
    parsed = urlparse(raw.strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in {"http", "https"} or not host:
        reasons.append("unusual_scheme")
    if parsed.username or parsed.password:
        reasons.append("embedded_login")
    if host.startswith("xn--") or ".xn--" in host:
        reasons.append("punycode")
    if host in SHORTENERS:
        reasons.append("short_link")
    if host:
        try:
            ipaddress.ip_address(host)
            reasons.append("ip_host")
        except ValueError:
            labels = [label for label in host.split(".") if label]
            if len(labels) >= 4:
                reasons.append("many_subdomains")
    summary = "guardian.link_suspicious" if reasons else "guardian.link_no_indicator"
    return {
        "aid": "triage_aid",
        "uncertainty": True,
        "summary_content_id": summary,
        "uncertainty_content_id": "common.uncertainty",
        "reason_codes": reasons,
        "review_status": "TODO_REVIEW",
    }
