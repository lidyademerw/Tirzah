"""Directory ranking.

Coordinates on a request are used for one sort and then dropped. They are
not written to a table and they are not passed to the audit log.
"""

import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# Ethiopia does not use daylight saving. tzdata supplies this zone on Windows.
ADDIS = ZoneInfo("Africa/Addis_Ababa")
STALE_AFTER = timedelta(days=30)
PARTNER_LABEL = "potential partner, information to verify"
STALE_LABEL = "Stale: last verified more than 30 days ago"
UNVERIFIED_LABEL = "Not yet confirmed. Call before you go."
FICTIONAL_LABEL = "Fictional demo record — not a real organization."
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

SUPPORT_CATEGORIES = (
    "legal_assistance",
    "womens_support",
    "counseling_psychosocial",
    "healthcare",
    "emergency_protection",
    "child_family_support",
    "digital_safety",
)

_CATEGORY_TO_SUPPORT: dict[str, tuple[str, ...]] = {
    "legal_aid": ("legal_assistance",),
    "one_stop_center": ("emergency_protection", "healthcare", "counseling_psychosocial", "womens_support"),
    "hospital": ("healthcare",),
    "health_center": ("healthcare",),
    "pharmacy": ("healthcare",),
    "police_unit": ("emergency_protection",),
    "shelter": ("emergency_protection", "womens_support"),
    "counseling": ("counseling_psychosocial",),
    "university_office": ("counseling_psychosocial", "womens_support"),
}


def has_valid_coordinates(lat, lng) -> bool:
    """Return True when lat/lng are finite WGS84 coordinates (excluding null-island 0,0)."""
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
        return False
    if isinstance(lat, bool) or isinstance(lng, bool):
        return False
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return False
    if not (-90.0 <= float(lat) <= 90.0 and -180.0 <= float(lng) <= 180.0):
        return False
    if float(lat) == 0.0 and float(lng) == 0.0:
        return False
    return True


def support_categories_for(row, *, effective_category: str | None = None) -> list[str]:
    """Map a provider's primary category and verified tags into multi-category help buckets."""
    cat = effective_category or row.category
    ordered: list[str] = list(_CATEGORY_TO_SUPPORT.get(cat, ()))
    hours = getattr(row, "hours", None) or {}
    if cat == "hospital" and row.verification_status == "verified" and isinstance(hours, dict) and hours.get("is_24h"):
        if "emergency_protection" not in ordered:
            ordered.append("emergency_protection")
    if row.verification_status == "verified":
        for tag in getattr(row, "services", None) or []:
            if tag in SUPPORT_CATEGORIES and tag not in ordered:
                ordered.append(tag)
            elif tag == "counseling" and "counseling_psychosocial" not in ordered:
                ordered.append("counseling_psychosocial")
            elif tag in {"post_exposure_medication", "emergency_contraception"} and "healthcare" not in ordered:
                ordered.append("healthcare")
    return ordered


def matches_text_query(row, query: str | None) -> bool:
    if not query:
        return True
    needle = " ".join(query.casefold().split())
    if not needle:
        return True
    if needle in {"addis", "addis ababa", "addis abeba", "አዲስ አበባ"}:
        # Match any facility with an Addis sub-city or Addis coordinates.
        if getattr(row, "sub_city", ""):
            return True
    haystack = " ".join(
        part
        for part in (
            getattr(row, "name", "") or "",
            getattr(row, "name_en", "") or "",
            getattr(row, "name_am", "") or "",
            getattr(row, "sub_city", "") or "",
            getattr(row, "address_text", "") or "",
        )
        if part
    ).casefold()
    return needle in haystack


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lng / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def is_stale(last_verified_at: datetime | None, now: datetime) -> bool:
    """A check older than 30 days is stale. A missing date is not a past check."""
    verified = _as_utc(last_verified_at)
    if verified is None:
        return False
    return _as_utc(now) - verified > STALE_AFTER


def hours_are_structured(hours) -> bool:
    if not isinstance(hours, dict) or not isinstance(hours.get("is_24h"), bool):
        return False
    for day in _DAYS:
        slot = hours.get(day)
        if not isinstance(slot, dict) or "open" not in slot or "close" not in slot:
            return False
    return True


def _minutes(value: str) -> int | None:
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        return None
    hour, minute = value.split(":")
    if not (hour.isdigit() and minute.isdigit()):
        return None
    hour_i, minute_i = int(hour), int(minute)
    if hour_i > 23 or minute_i > 59:
        return None
    return hour_i * 60 + minute_i


def open_now(status: str, hours, moment: datetime):
    """True or false only for a verified desk with structured hours.

    Anything else is the string "unknown", including an unverified desk that
    happens to have hours on the row.
    """
    if status != "verified" or not hours_are_structured(hours):
        return "unknown"
    local = moment.astimezone(ADDIS)
    if hours["is_24h"]:
        return True
    slot = hours[_DAYS[local.weekday()]]
    start = _minutes(slot.get("open"))
    end = _minutes(slot.get("close"))
    if start is None or end is None or end <= start:
        # A closed day, or a range this demo does not interpret.
        return False if start is None and end is None else "unknown"
    current = local.hour * 60 + local.minute
    return start <= current < end


def pharmacy_allowed(category: str, status: str, need: str | None) -> bool:
    if category != "pharmacy":
        return True
    return need == "emergency_contraception" and status == "verified"


def _rank(row, distance: float | None):
    verified_rank = 0 if row.verification_status == "verified" else 1
    # An unverified row is never treated as a one-stop centre in the ordering.
    priority = row.category == "hospital" or (
        row.verification_status == "verified" and row.category == "one_stop_center"
    )
    priority_rank = 0 if priority else 1
    sub_city = (row.sub_city or "").casefold()
    if distance is None:
        return (verified_rank, priority_rank, sub_city, row.name.casefold())
    return (verified_rank, priority_rank, distance, row.name.casefold())


def available_support_categories(
    rows,
    *,
    include_stale: bool = False,
    need: str | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Return only SUPPORT_CATEGORIES that have at least one eligible service."""
    moment = now or datetime.now(ADDIS)
    found: set[str] = set()
    for row in rows:
        if not pharmacy_allowed(row.category, row.verification_status, need):
            continue
        if is_stale(row.last_verified_at, moment) and not include_stale:
            continue
        eff_cat = (
            "health_center"
            if (row.verification_status != "verified" and row.category == "one_stop_center")
            else row.category
        )
        found.update(support_categories_for(row, effective_category=eff_cat))
    return [cat for cat in SUPPORT_CATEGORIES if cat in found]


def select_services(
    rows,
    *,
    sub_city: str | None = None,
    category: str | None = None,
    support_category: str | None = None,
    query: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    include_stale: bool = False,
    need: str | None = None,
    now: datetime | None = None,
) -> list:
    moment = now or datetime.now(ADDIS)
    use_distance = has_valid_coordinates(lat, lng)
    chosen = []
    for row in rows:
        if sub_city and (row.sub_city or "").casefold() != sub_city.casefold():
            continue
        if category and row.category != category:
            continue
        if support_category and support_category != "all":
            eff_cat = "health_center" if (row.verification_status != "verified" and row.category == "one_stop_center") else row.category
            if support_category not in support_categories_for(row, effective_category=eff_cat):
                continue
        if query and not matches_text_query(row, query):
            continue
        if not pharmacy_allowed(row.category, row.verification_status, need):
            continue
        stale = is_stale(row.last_verified_at, moment)
        if stale and not include_stale:
            continue
        distance = (
            haversine_km(lat, lng, row.latitude, row.longitude)
            if (use_distance and has_valid_coordinates(row.latitude, row.longitude))
            else None
        )
        chosen.append((row, stale, distance))
    chosen.sort(key=lambda item: _rank(item[0], item[2]))
    verified = [item for item in chosen if item[0].verification_status == "verified"]
    # The default list is verified places. Unverified places are the fallback
    # when this filter matches none, and public_service labels that fallback.
    if verified:
        return verified
    return chosen


def public_service(row, *, stale: bool, now: datetime) -> dict:
    verified_at = _as_utc(row.last_verified_at)
    partner = row.verification_status == "potential_partner"
    verified = row.verification_status == "verified"
    category = row.category
    # A one-stop label is a team finding. The map import never sets it, and
    # an unverified row must not wear it.
    if not verified and category == "one_stop_center":
        category = "health_center"
    coords_ok = has_valid_coordinates(row.latitude, row.longitude)
    return {
        "id": row.id,
        "name": row.name,
        "name_en": row.name_en or "",
        "name_am": row.name_am or "",
        "category": category,
        "support_categories": support_categories_for(row, effective_category=category),
        "sub_city": row.sub_city or "",
        "latitude": row.latitude if coords_ok else None,
        "longitude": row.longitude if coords_ok else None,
        "coordinates_valid": coords_ok,
        "address_text": row.address_text or "",
        "contact": row.contact,
        "services": list(row.services or []) if verified else [],
        "hours": row.hours if verified else {},
        "female_provider_available": row.female_provider_available if verified else None,
        "verification_status": row.verification_status,
        "verified_real": verified and not bool(row.is_fictional),
        "verification_method": row.verification_method,
        "last_verified_at": verified_at.isoformat() if verified_at else None,
        "source": row.source,
        "is_fictional": row.is_fictional,
        "fictional_label": FICTIONAL_LABEL if row.is_fictional else None,
        "open_now": open_now(row.verification_status, row.hours, now) if verified else None,
        "stale": stale,
        "stale_label": STALE_LABEL if stale else None,
        "partner_label": PARTNER_LABEL if partner else None,
        "unverified_label": None if verified else UNVERIFIED_LABEL,
    }
