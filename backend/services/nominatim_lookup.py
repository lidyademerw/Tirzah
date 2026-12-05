"""One reverse lookup for a verified place that has no address.

The result is cached by facility id. The cache does not store the coordinates,
and this module never walks the whole directory.
"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import BACKEND
from app.models import ServiceProvider

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "TIRZAH-directory/1.0 (one verified place; local prototype)"
CACHE_PATH = BACKEND / "data" / "nominatim_cache.json"

_last_request: float | None = None


def reset_rate_limit() -> None:
    global _last_request
    _last_request = None


def _read_cache(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_cache(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def http_fetch(latitude: float, longitude: float) -> str:
    params = urllib.parse.urlencode({"format": "jsonv2", "lat": latitude, "lon": longitude})
    request = urllib.request.Request(
        f"{NOMINATIM_URL}?{params}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.loads(response.read().decode("utf-8"))
    display = body.get("display_name") if isinstance(body, dict) else ""
    return display if isinstance(display, str) else ""


def lookup_verified_address(
    db: Session,
    service_id: int,
    *,
    cache_path: Path = CACHE_PATH,
    fetch=http_fetch,
    sleep=time.sleep,
    now=time.monotonic,
) -> str | None:
    """Fill one missing address. Returns the address, or None when no request is made."""
    global _last_request
    row = db.get(ServiceProvider, service_id)
    if row is None or row.verification_status != "verified":
        return None
    if row.address_text:
        return row.address_text
    cache = _read_cache(cache_path)
    cached = cache.get(str(service_id))
    if isinstance(cached, str) and cached:
        row.address_text = cached[:240]
        db.commit()
        return row.address_text
    if _last_request is not None:
        wait = 1.0 - (now() - _last_request)
        if wait > 0:
            sleep(wait)
    address = fetch(row.latitude, row.longitude)
    _last_request = now()
    address = " ".join(address.split())[:240]
    if not address:
        return None
    cache[str(service_id)] = address
    _write_cache(cache_path, cache)
    row.address_text = address
    db.commit()
    return address
