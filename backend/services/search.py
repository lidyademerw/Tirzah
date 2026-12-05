"""One search used by the website, Telegram, and USSD.

A request coordinate is a sort key for this call. It is not written to a
table and it is not passed to the audit log. Verified places come first.
Unverified places are only the last fallback, and they do not carry hours
or a list of services.
"""

from datetime import datetime

from services.areas import area_by_name, canonical_name, locate, place_area
from services.directory import (
    ADDIS,
    UNVERIFIED_LABEL,
    _as_utc,
    available_support_categories,
    haversine_km,
    has_valid_coordinates,
    is_stale,
    matches_text_query,
    pharmacy_allowed,
    public_service,
    support_categories_for,
)

MEDICAL_CARE = {"post_exposure_medication", "emergency_contraception"}
NEEDS = {"medical", "legal", "counselling", "counseling", "emergency_contraception"}
WIDEN_NEXT = {None: "5", "5": "10", "10": "city", "city": None}
RESULT_CAP = 8
EMERGENCY = ({"name_key": "emergency.number_name", "phone": "991"},)


def _known_area(value: str | None, areas: list[dict]) -> str:
    named = canonical_name(value)
    if named:
        return named
    folded = " ".join((value or "").casefold().split())
    if not folded:
        return ""
    for area in areas:
        if area["name"].casefold() == folded:
            return area["name"]
    return ""


def round_km(distance: float) -> float:
    """Nearest half kilometre. A shared point stays at zero."""
    return round(float(distance) * 2) / 2


def _offers_medical(row) -> bool:
    services = set(row.services or [])
    if services & MEDICAL_CARE:
        return True
    return row.category in {"hospital", "one_stop_center"}


def _open_all_day(row) -> bool:
    hours = row.hours or {}
    return isinstance(hours, dict) and hours.get("is_24h") is True


def _boosted(row, need: str | None) -> bool:
    return (
        need == "medical"
        and row.verification_status == "verified"
        and _open_all_day(row)
        and _offers_medical(row)
    )


def _eligible(
    row,
    *,
    category: str | None,
    support_category: str | None = None,
    query: str | None = None,
    need: str | None,
    include_stale: bool,
    now: datetime,
) -> bool:
    if category and row.category != category:
        return False
    if support_category and support_category != "all":
        eff_cat = (
            "health_center"
            if (row.verification_status != "verified" and row.category == "one_stop_center")
            else row.category
        )
        if support_category not in support_categories_for(row, effective_category=eff_cat):
            return False
    if query and not matches_text_query(row, query):
        return False
    if need == "legal" and row.category != "legal_aid":
        return False
    pharmacy_need = "emergency_contraception" if need == "emergency_contraception" else None
    if not pharmacy_allowed(row.category, row.verification_status, pharmacy_need):
        return False
    if is_stale(row.last_verified_at, now) and not include_stale:
        return False
    return True


def _verified(rows: list) -> list:
    return [row for row in rows if row.verification_status == "verified"]


def _named(rows: list, names: set[str], areas: list[dict]) -> list:
    return [row for row in rows if place_area(row.latitude, row.longitude, row.sub_city, areas) in names]


def _km(lat, lng, row) -> float:
    if not has_valid_coordinates(lat, lng) or not has_valid_coordinates(row.latitude, row.longitude):
        return 10000.0
    return haversine_km(lat, lng, row.latitude, row.longitude)


def _within(rows: list, lat: float, lng: float, km: float) -> list:
    kept = []
    for row in rows:
        if _km(lat, lng, row) <= km:
            kept.append(row)
    return kept


def _choose(eligible: list, *, area: str, areas: list[dict], lat: float, lng: float, outside: bool, widen: str | None):
    if outside:
        verified = _verified(eligible)
        chosen = verified or eligible
        if not chosen:
            return [], "none"
        return chosen, "outside"
    if widen in {"5", "10"}:
        near = _within(eligible, lat, lng, float(widen))
        verified = _verified(near)
        if verified:
            return verified, "radius"
        if near:
            return near, "unverified"
        return [], "none"
    if widen == "city" or not area:
        verified = _verified(eligible)
        if verified:
            return verified, "citywide"
        if eligible:
            return eligible, "unverified"
        return [], "none"
    local_names = {area}
    neighbour_names = set((area_by_name(area, areas) or {}).get("neighbours") or [])
    local = _named(eligible, local_names, areas)
    neighbouring = _named(eligible, neighbour_names, areas)
    verified_local = _verified(local)
    if verified_local:
        return verified_local, "sub_city"
    verified_near = _verified(neighbouring)
    if verified_near:
        return verified_near, "neighbouring"
    verified_all = _verified(eligible)
    if verified_all:
        return verified_all, "citywide"
    if local or neighbouring or eligible:
        return (local or neighbouring or eligible), "unverified"
    return [], "none"


def _days(row, now: datetime) -> int | None:
    if row.verification_status != "verified" or row.verification_method != "phone" or row.last_verified_at is None:
        return None
    verified = _as_utc(row.last_verified_at)
    current = _as_utc(now)
    if verified is None or current is None:
        return None
    return max(0, (current - verified).days)


def _summary(level: str, area: str, services: list[dict]) -> tuple[str, dict]:
    distances = [item["distance_km"] for item in services]
    places = []
    for item in services:
        if item["sub_city"] and item["sub_city"] not in places:
            places.append(item["sub_city"])
    if level == "sub_city":
        return "search.summary.near", {"count": len(services), "area": area}
    if level == "neighbouring":
        key = "search.summary.neighbours_one" if len(set(distances)) <= 1 else "search.summary.neighbours"
        return key, {
            "area": area,
            "places": " and ".join(places[:3]),
            "near_km": min(distances) if distances else 0,
            "far_km": max(distances) if distances else 0,
        }
    if level == "citywide":
        return "search.summary.city", {"area": area, "count": len(services)}
    if level == "outside":
        return "search.summary.outside", {"count": len(services)}
    if level == "radius":
        return "search.summary.radius", {"count": len(services)}
    if level == "unverified":
        return "search.summary.unverified", {"area": area}
    return "search.summary.none", {}


def search_services(
    rows,
    areas: list[dict],
    *,
    sub_city: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    category: str | None = None,
    support_category: str | None = None,
    query: str | None = None,
    need: str | None = None,
    widen: str | None = None,
    include_stale: bool = False,
    now: datetime | None = None,
) -> dict:
    """Rank places for one search. The coordinate arguments are not stored."""
    moment = now or datetime.now(ADDIS)
    area = ""
    outside = False
    manual_query = (query or "").strip() or None
    if lat is not None and lng is not None:
        area = locate(lng, lat, areas)
        outside = area == ""
        if not outside and sub_city:
            area = canonical_name(sub_city) or area
    elif sub_city:
        area = canonical_name(sub_city) or _known_area(sub_city, areas)
        found = area_by_name(area, areas)
        if found is not None:
            lat = found["center_lat"]
            lng = found["center_lng"]
    elif manual_query:
        matched_area = canonical_name(manual_query) or _known_area(manual_query, areas)
        if matched_area:
            area = matched_area
            found = area_by_name(area, areas)
            if found is not None:
                lat = found["center_lat"]
                lng = found["center_lng"]
            manual_query = None  # Resolved cleanly to canonical sub-city polygon.

    eligible = [
        row
        for row in rows
        if _eligible(
            row,
            category=category,
            support_category=support_category,
            query=manual_query,
            need=need,
            include_stale=include_stale,
            now=moment,
        )
    ]
    chosen, level = _choose(
        eligible,
        area=area,
        areas=areas,
        lat=lat if lat is not None else 0.0,
        lng=lng if lng is not None else 0.0,
        outside=outside,
        widen=widen,
    )
    # A medical need puts a verified 24 hour place that offers that care first.
    chosen.sort(
        key=lambda row: (
            0 if _boosted(row, need) else 1,
            haversine_km(lat, lng, row.latitude, row.longitude)
            if (has_valid_coordinates(lat, lng) and has_valid_coordinates(row.latitude, row.longitude))
            else 0,
            (row.name or "").casefold(),
        )
    )
    if level == "none" and widen is None:
        # Nothing anywhere. The caller shows the emergency lines.
        pass
    elif not chosen and widen in {"5", "10"}:
        # An empty ring still offers the next wider step. The city list fills it
        # when the ring itself has no place, so the screen is not blank.
        wider, wider_level = _choose(
            eligible,
            area=area,
            areas=areas,
            lat=lat or 0.0,
            lng=lng or 0.0,
            outside=outside,
            widen="city",
        )
        chosen, level = wider, wider_level
    chosen = chosen[:RESULT_CAP]
    services = []
    for row in chosen:
        distance = _km(lat, lng, row) if lat is not None and lng is not None else 0
        stale = is_stale(row.last_verified_at, moment)
        payload = public_service(row, stale=stale, now=moment)
        payload["sub_city"] = place_area(row.latitude, row.longitude, row.sub_city, areas) or payload["sub_city"]
        payload["distance_km"] = round_km(distance) if (lat is not None and lng is not None and payload["coordinates_valid"]) else None
        payload["reason_key"] = "search.open_24h" if _boosted(row, need) else None
        payload["confirmed_days"] = _days(row, moment)
        payload["message_key"] = {
            "sub_city": "search.level.area",
            "neighbouring": "search.level.neighbouring",
            "citywide": "search.level.citywide",
            "unverified": "search.level.unverified",
            "outside": "search.level.outside",
            "radius": "search.level.radius",
        }.get(level)
        if payload["verification_status"] != "verified":
            payload["unverified_label"] = UNVERIFIED_LABEL
            payload["open_now"] = None
            payload["services"] = []
            payload["hours"] = {}
            payload["reason_key"] = None
            payload["confirmed_days"] = None
        services.append(payload)
    summary_key, summary_values = _summary(level, area, services)
    emergency = []
    if not services:
        level = "none"
        summary_key, summary_values = "search.summary.none", {}
        emergency = [dict(item) for item in EMERGENCY]
    next_widen = None if level in {"none", "outside"} and widen in {None, "city"} else WIDEN_NEXT.get(widen)
    if level == "citywide" and widen is None:
        next_widen = None
    return {
        "fallback_level": level,
        "summary_key": summary_key,
        "summary_values": summary_values,
        "area": area,
        "outside": outside,
        "widen": widen,
        "next_widen": next_widen,
        "available_support_categories": available_support_categories(
            rows, include_stale=include_stale, need=need, now=moment
        ),
        "services": services,
        "emergency": emergency,
    }
