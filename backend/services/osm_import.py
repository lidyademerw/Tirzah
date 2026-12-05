"""Map one Overpass response onto facility rows.

The network call happens in one place. A fresh cache file is reused, and a
row the team has already verified is left as they saved it.
"""

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import BACKEND
from app.models import ServiceProvider
from services.directory import haversine_km
from services.opening_hours import parse_opening_hours

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "TIRZAH-directory/1.0 (Addis Ababa facility list; local prototype)"
OSM_SOURCE = "OpenStreetMap contributors"
TEAM_SOURCE = "Phone verification by TIRZAH team"
# south, west, north, east
BBOX = (8.85, 38.65, 9.15, 38.90)
CACHE_PATH = BACKEND / "data" / "osm_addis.json"
CACHE_MAX_AGE = timedelta(days=7)
NEAR_KM = 0.1

_FILTERS = (
    '["amenity"="hospital"]',
    '["amenity"="clinic"]',
    '["amenity"="doctors"]',
    '["healthcare"]',
    '["amenity"="pharmacy"]',
    '["amenity"="police"]',
)


def overpass_query() -> str:
    south, west, north, east = BBOX
    box = f"({south:.2f},{west:.2f},{north:.2f},{east:.2f})"
    lines = ["[out:json][timeout:180];", "("]
    for filt in _FILTERS:
        for kind in ("node", "way", "relation"):
            lines.append(f"  {kind}{filt}{box};")
    lines.append(");")
    lines.append("out center tags;")
    return "\n".join(lines)


def category_for(tags: dict) -> str | None:
    amenity = tags.get("amenity") or ""
    healthcare = tags.get("healthcare") or ""
    if amenity == "pharmacy" or healthcare == "pharmacy":
        return "pharmacy"
    if amenity == "police":
        return "police_unit"
    if amenity == "hospital" or healthcare == "hospital":
        return "hospital"
    if amenity in {"clinic", "doctors"} or healthcare in {
        "clinic",
        "doctor",
        "centre",
        "center",
        "health_centre",
        "health_center",
    }:
        return "health_center"
    if healthcare:
        return "health_center"
    return None


def _coords(element: dict) -> tuple[float, float] | None:
    if element.get("type") == "node" and "lat" in element and "lon" in element:
        return float(element["lat"]), float(element["lon"])
    center = element.get("center") or {}
    if "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def _clip(value: str, limit: int) -> str:
    return " ".join(value.split())[:limit]


def _phone(tags: dict) -> str:
    for key in ("phone", "contact:phone", "contact:mobile"):
        value = tags.get(key)
        if value:
            return _clip(value, 80)
    return ""


def _address(tags: dict) -> str:
    parts = []
    for key in ("addr:housenumber", "addr:street", "addr:suburb", "addr:city"):
        value = tags.get(key)
        if value:
            parts.append(value.strip())
    return _clip(", ".join(parts), 240)


def map_element(element: dict) -> dict | None:
    """One facility, or None when the element has no name or no coordinates."""
    tags = element.get("tags") or {}
    coords = _coords(element)
    name_en = _clip(tags.get("name:en") or "", 200)
    name_local = _clip(tags.get("name") or "", 200)
    name_am = _clip(tags.get("name:am") or "", 200)
    name = name_en or name_local or name_am
    # A pin needs a name and a point. Either one missing, and the element is skipped.
    if not name or coords is None:
        return None
    category = category_for(tags)
    if category is None:
        return None
    osm_type = element.get("type") or ""
    osm_id = element.get("id")
    if osm_type not in {"node", "way", "relation"} or not isinstance(osm_id, int):
        return None
    latitude, longitude = coords
    return {
        "name": name,
        "name_en": name_en,
        "name_am": name_am,
        "category": category,
        "latitude": latitude,
        "longitude": longitude,
        "contact": _phone(tags),
        "hours": parse_opening_hours(tags.get("opening_hours")),
        "address_text": _address(tags),
        "osm_type": osm_type,
        "osm_id": osm_id,
        "osm_keys": [f"{osm_type}:{osm_id}"],
        "also_names": [value for value in (name_en, name_local, name_am) if value],
    }


def _names(item: dict) -> set[str]:
    found = set()
    for key in ("name", "name_en", "name_am"):
        value = item.get(key) or ""
        if value:
            found.add(" ".join(value.casefold().split()))
    for value in item.get("also_names") or []:
        if value:
            found.add(" ".join(value.casefold().split()))
    return found


def _compatible(left: str, right: str) -> bool:
    if left == right:
        return True
    return {left, right} <= {"hospital", "health_center"}


def _same_place(left: dict, right: dict) -> bool:
    if not _compatible(left["category"], right["category"]):
        return False
    if not (_names(left) & _names(right)):
        return False
    return haversine_km(left["latitude"], left["longitude"], right["latitude"], right["longitude"]) <= NEAR_KM


def _score(item: dict) -> tuple:
    return (
        1 if item.get("contact") else 0,
        1 if item.get("hours") else 0,
        1 if item.get("address_text") else 0,
        0 if item.get("osm_type") == "node" else 1,
    )


def _merge(keep: dict, extra: dict) -> None:
    keys = set(keep["osm_keys"]) | set(extra["osm_keys"])
    primary, secondary = (extra, keep) if _score(extra) > _score(keep) else (keep, extra)
    merged = dict(primary)
    for field in ("contact", "address_text", "name_en", "name_am"):
        if not merged.get(field) and secondary.get(field):
            merged[field] = secondary[field]
    if not merged.get("hours") and secondary.get("hours"):
        merged["hours"] = secondary["hours"]
    if "hospital" in {keep["category"], extra["category"]}:
        merged["category"] = "hospital"
    merged["osm_keys"] = sorted(keys)
    merged["also_names"] = sorted(
        {
            *(primary.get("also_names") or []),
            *(secondary.get("also_names") or []),
        }
    )
    keep.clear()
    keep.update(merged)


def dedupe(candidates: list[dict]) -> list[dict]:
    """Collapse the same name within about 100 metres, including a node and a way."""
    kept: list[dict] = []
    for item in candidates:
        match = next((other for other in kept if _same_place(item, other)), None)
        if match is None:
            kept.append(item)
        else:
            _merge(match, item)
    return kept


def prepare_elements(elements: list[dict]) -> list[dict]:
    mapped = [item for element in elements if (item := map_element(element))]
    return dedupe(mapped)


def _stored_keys(row) -> set[str]:
    keys = set(row.osm_keys or [])
    if row.osm_type and row.osm_id is not None:
        keys.add(f"{row.osm_type}:{row.osm_id}")
    return keys


def _as_candidate(row) -> dict:
    return {
        "name": row.name or "",
        "name_en": row.name_en or "",
        "name_am": row.name_am or "",
        "category": row.category,
        "latitude": row.latitude,
        "longitude": row.longitude,
    }


def _locked(row) -> bool:
    return (
        row.verification_status == "verified"
        or row.verification_method == "phone"
        or row.source == TEAM_SOURCE
    )


def _apply_osm(row, item: dict) -> None:
    row.name = item["name"]
    row.name_en = item["name_en"]
    row.name_am = item["name_am"]
    row.category = item["category"]
    row.latitude = item["latitude"]
    row.longitude = item["longitude"]
    row.contact = item["contact"]
    row.hours = item["hours"] or {}
    row.address_text = item["address_text"]
    row.osm_type = item["osm_type"]
    row.osm_id = item["osm_id"]
    row.osm_keys = sorted(set(item["osm_keys"]) | _stored_keys(row))
    row.source = OSM_SOURCE
    row.verification_status = "unverified"
    row.verification_method = "none"
    row.last_verified_at = None
    row.is_fictional = False


def _find(existing: list, item: dict):
    wanted = set(item["osm_keys"])
    for row in existing:
        if wanted & _stored_keys(row):
            return row
    for row in existing:
        if row.latitude is None or row.longitude is None:
            continue
        if _same_place(item, _as_candidate(row)):
            return row
    return None


def upsert(db: Session, candidates: list[dict]) -> dict:
    """Insert new places and refresh unverified ones. Verified rows stay as saved."""
    existing = db.query(ServiceProvider).all()
    created = updated = kept = 0
    for item in candidates:
        row = _find(existing, item)
        if row is None:
            row = ServiceProvider(
                name=item["name"],
                name_en=item["name_en"],
                name_am=item["name_am"],
                category=item["category"],
                sub_city="",
                latitude=item["latitude"],
                longitude=item["longitude"],
                address_text=item["address_text"],
                contact=item["contact"],
                services=[],
                hours=item["hours"] or {},
                female_provider_available=False,
                last_verified_at=None,
                verification_status="unverified",
                verification_method="none",
                source=OSM_SOURCE,
                is_fictional=False,
                osm_type=item["osm_type"],
                osm_id=item["osm_id"],
                osm_keys=list(item["osm_keys"]),
            )
            db.add(row)
            existing.append(row)
            created += 1
            continue
        if _locked(row):
            kept += 1
            continue
        _apply_osm(row, item)
        updated += 1
    return {"created": created, "updated": updated, "kept_verified": kept}


def read_cache(path: Path, now: datetime, max_age: timedelta = CACHE_MAX_AGE) -> dict | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched = datetime.fromisoformat(payload["fetched_at"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    if now - fetched > max_age:
        return None
    response = payload.get("response")
    return response if isinstance(response, dict) else None


def load_response(path: Path, *, refresh: bool, now: datetime, fetch) -> dict:
    """Return the cached Overpass body, or fetch it once and store the raw response."""
    if not refresh:
        cached = read_cache(path, now)
        if cached is not None:
            return cached
    response = fetch(overpass_query())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"fetched_at": now.isoformat(), "response": response}, ensure_ascii=False),
        encoding="utf-8",
    )
    return response


def http_fetch(query: str) -> dict:
    """One POST. The caller decides whether the cache is still fresh."""
    data = urllib.parse.urlencode({"data": query}).encode()
    request = urllib.request.Request(
        OVERPASS_URL,
        data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def import_into(db: Session, *, cache_path: Path, refresh: bool, fetch, now: datetime) -> dict:
    response = load_response(cache_path, refresh=refresh, now=now, fetch=fetch)
    return upsert(db, prepare_elements(response.get("elements") or []))
