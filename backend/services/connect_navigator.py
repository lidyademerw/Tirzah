"""Tirzah Connect Navigator: 3-step, low-latency, channel-aware center referrals.

Implements the strict Connect Navigator workflow:
1. Identify topic (GBV Support, Child Protection, or General Aid) without topic drift.
2. Identify location (sub-city, neighborhood, city, or region); ask immediately if missing.
3. Return up to 3 database-grounded centers in strict format, or National Hotline fallback.
Supports Web Markdown, SMS (Name + Phone only), and Telegram (Name + tg:// or @username).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

import app.db as app_db
from app.models import ServiceProvider
from services.areas import CANONICAL, canonical_name, load_areas
from services.directory import haversine_km, is_stale, public_service, support_categories_for
from services.legal_kb import is_legal_query

NAVIGATOR_ASK_LOCATION = (
    "To find the nearest center, please tell me your current city or region."
)

NATIONAL_HOTLINE = {
    "name": "Ethiopian National Emergency Police Hotline",
    "focus": {
        "gbv": "Emergency & GBV Police Protection (24/7)",
        "child_protection": "Emergency Child Protection & Police Desk (24/7)",
        "general_aid": "National Emergency Protection & Dispatch (24/7)",
    },
    "what_they_do": "Connects callers nationwide to emergency police protection and local support units.",
    "phone": "991",
    "contact": "991 (Toll-free National Emergency Line)",
}

_TG_LINK_RE = re.compile(r"tg://user\?id=\d+", re.IGNORECASE)
_TG_USER_RE = re.compile(r"(?<!\w)@([A-Za-z0-9_]{3,32})\b")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-()]{5,18}\d|\b991\b)")

_CHILD_KEYWORDS = re.compile(
    r"\b(child(?:ren)?|minor|minors|underage|child abuse|child protection|child labou?r|teen(?:ager)?|kid|kids|orphan)\b",
    re.IGNORECASE,
)
_GBV_KEYWORDS = re.compile(
    r"\b(gbv|gender[- ]based|domestic violence|sexual assault|sexual violence|rape|harassment|stalking|fgm|forced marriage|sextortion|women'?s? support|women'?s? shelter|one[- ]stop|battered|intimate partner)\b",
    re.IGNORECASE,
)
_LEGAL_KEYWORDS = re.compile(r"\b(legal aid|legal|lawyer|attorney|court|rights|protection order)\b", re.IGNORECASE)
_COUNSEL_KEYWORDS = re.compile(r"\b(counsel(?:l)?ing|psychosocial|therapy|therapist|mental health|trauma|listen(?:ing)?)\b", re.IGNORECASE)
_HEALTH_KEYWORDS = re.compile(r"\b(health(?:care)?|clinic|hospital|medical|doctor|pharmacy|pep|contraception)\b", re.IGNORECASE)

_REFERRAL_TRIGGERS = re.compile(
    r"\b(cent(?:er|re)s?|clinics?|hospitals?|shelters?|one[- ]stop|hotlines?|helplines?|referrals?|nearest|closest|help desk|support desk|legal aid office|find help|where can i go|connect navigator|places? near)\b",
    re.IGNORECASE,
)
_SEEKING_WITH_LOC_RE = re.compile(
    r"\b(need|find|looking for|search|where|help|support|aid|gbv|legal|counsel(?:l)?ing|shelter|protection|abuse)\b",
    re.IGNORECASE,
)

_NEIGHBORHOODS: dict[str, str] = {
    "bole medhanialem": "Bole",
    "gerji": "Bole",
    "kazanchis": "Kirkos",
    "meskel square": "Kirkos",
    "sarbet": "Nifas Silk-Lafto",
    "mexico": "Lideta",
    "megenagna": "Yeka",
    "ayat": "Yeka",
    "cmc": "Yeka",
    "piazza": "Arada",
    "piassa": "Arada",
    "4 kilo": "Arada",
    "arat kilo": "Arada",
    "6 kilo": "Gullele",
    "sidist kilo": "Gullele",
    "merkato": "Addis Ketema",
}

_AREA_ALIASES: dict[str, str] = {
    "nifas silk": "Nifas Silk-Lafto",
    "kolfe": "Kolfe Keranio",
    "akaki": "Akaki Kaliti",
    "gulele": "Gullele",
    "lemi kura": "Lemi Kura",
}

_NON_ADDIS_PLACES: tuple[str, ...] = (
    "Adama",
    "Nazret",
    "Hawassa",
    "Bahir Dar",
    "Mekelle",
    "Dire Dawa",
    "Gondar",
    "Jimma",
    "Dessie",
    "Shashamane",
    "Bishoftu",
    "Debre Berhan",
    "Jijiga",
    "Semera",
    "Assosa",
    "Gambela",
    "Harar",
    "Wolaita Sodo",
    "Arba Minch",
    "Hossana",
    "Dilla",
    "Nekemte",
    "Asella",
    "Axum",
    "Oromia",
    "Amhara",
    "Tigray",
    "Sidama",
    "Somali",
    "Afar",
    "Benishangul-Gumuz",
    "Harari",
    "South Ethiopia",
    "Central Ethiopia",
    "South West Ethiopia",
)

_SERVICE_LABELS: dict[str, str] = {
    "post_exposure_medication": "Post-assault medical care",
    "emergency_contraception": "Emergency contraception",
    "listening": "Confidential crisis support",
    "information": "Confidential referral coordination",
    "counseling": "Trauma counseling",
}

_CATEGORY_FUNCTIONAL_SERVICES: dict[str, str] = {
    "one_stop_center": "Post-assault medical care, emergency forensic support, confidential counseling",
    "shelter": "Temporary safe accommodation, confidential support",
    "hospital": "Emergency medical care, forensic examination",
    "health_center": "Primary healthcare, time-sensitive medical care",
    "pharmacy": "Emergency medication, health guidance",
    "police_unit": "Emergency protection, safety response",
    "legal_aid": "Legal information, rights guidance",
    "counseling": "Confidential trauma counseling",
    "university_office": "Campus guidance, support referrals",
}

_DISPLAY_CATEGORY: dict[tuple[str, str], str] = {
    ("gbv", "one_stop_center"): "Medical / GBV One-Stop Center",
    ("general_aid", "one_stop_center"): "Medical / One-Stop Center",
    ("general_aid", "hospital"): "Medical",
    ("general_aid", "health_center"): "Medical",
    ("general_aid", "pharmacy"): "Medical / Pharmacy",
    ("general_aid", "legal_aid"): "Legal",
    ("general_aid", "counseling"): "Counseling",
    ("child_protection", "police_unit"): "Child Protection / Police Unit",
    ("child_protection", "counseling"): "Child Protection / Counseling",
    ("child_protection", "legal_aid"): "Child Protection / Legal",
}


@dataclass(frozen=True)
class LocationMatch:
    label: str
    sub_city: str | None = None
    is_addis: bool = True
    area_query: str | None = None


def _limit_words(text: str, max_words: int = 19) -> str:
    words = " ".join((text or "").split()).split(" ")
    if len(words) <= max_words:
        return " ".join(words)
    clipped = " ".join(words[: max_words - 1]).rstrip(",.;:")
    return f"{clipped}."


def identify_topic(message: str, prior_topic: str | None = None) -> tuple[str, str]:
    """Classify referral topic strictly without merging GBV and Child Protection."""
    text = (message or "").strip()
    has_gbv = bool(_GBV_KEYWORDS.search(text))
    has_child = bool(_CHILD_KEYWORDS.search(text))

    # Strict separation: if user asks about GBV, stay on GBV only.
    if has_gbv:
        topic = "gbv"
    elif has_child:
        topic = "child_protection"
    elif _LEGAL_KEYWORDS.search(text) or _COUNSEL_KEYWORDS.search(text) or _HEALTH_KEYWORDS.search(text):
        topic = "general_aid"
    elif prior_topic in {"gbv", "child_protection", "general_aid"}:
        topic = prior_topic
    else:
        topic = "general_aid"

    subtype = "general"
    if _LEGAL_KEYWORDS.search(text):
        subtype = "legal_aid"
    elif _COUNSEL_KEYWORDS.search(text):
        subtype = "counseling"
    elif _HEALTH_KEYWORDS.search(text):
        subtype = "healthcare"

    return topic, subtype


def extract_location(message: str, *, allow_bare_reply: bool = False) -> LocationMatch | None:
    """Extract an Ethiopian sub-city, neighborhood, city, or region from user text."""
    text = " ".join((message or "").split())
    lower = text.casefold()

    for place in _NON_ADDIS_PLACES:
        if re.search(rf"\b{re.escape(place.casefold())}\b", lower):
            return LocationMatch(label=place, sub_city=None, is_addis=False, area_query=place)

    for neighborhood, sub_city in _NEIGHBORHOODS.items():
        if re.search(rf"\b{re.escape(neighborhood)}\b", lower):
            return LocationMatch(
                label=neighborhood.title(),
                sub_city=sub_city,
                is_addis=True,
                area_query=neighborhood.title(),
            )

    for name in CANONICAL:
        if re.search(rf"\b{re.escape(name.casefold())}\b", lower):
            return LocationMatch(label=name, sub_city=name, is_addis=True, area_query=None)

    for alias, canon in _AREA_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower):
            return LocationMatch(label=canon, sub_city=canon, is_addis=True, area_query=None)

    if "addis ababa" in lower or re.search(r"\baddis\b", lower) or "አዲስ አበባ" in text:
        return LocationMatch(label="Addis Ababa", sub_city=None, is_addis=True, area_query=None)

    # Catch "in <City>" / "near <City>" phrases not in the fixed city list.
    prep = re.search(r"\b(?:in|near|around|at)\s+([A-Za-z][A-Za-z\- ]{2,28})\b", text)
    if prep:
        candidate = prep.group(1).strip(" .,?!")
        if candidate.casefold() not in {"this", "that", "area", "ethiopia", "school", "home", "danger", "english"}:
            canon = canonical_name(candidate)
            if canon:
                return LocationMatch(label=canon, sub_city=canon, is_addis=True, area_query=None)
            return LocationMatch(label=candidate.title(), sub_city=None, is_addis=False, area_query=candidate.title())

    if allow_bare_reply and 1 <= len(text.split()) <= 4 and len(text) <= 45:
        cleaned = text.strip(" .,?!")
        if cleaned and not _GBV_KEYWORDS.search(cleaned) and not _CHILD_KEYWORDS.search(cleaned):
            canon = canonical_name(cleaned)
            if canon:
                return LocationMatch(label=canon, sub_city=canon, is_addis=True, area_query=None)
            return LocationMatch(label=cleaned.title(), sub_city=None, is_addis=False, area_query=cleaned.title())

    return None


def is_center_referral_query(
    message: str,
    *,
    prior_pending_location: bool = False,
) -> bool:
    """Return True when the user is seeking a help center / location referral."""
    text = (message or "").strip()
    if not text:
        return False

    if prior_pending_location and extract_location(text, allow_bare_reply=True) is not None:
        return True

    if _REFERRAL_TRIGGERS.search(text):
        return True

    # Phrases like "I need GBV help in Bole" or "legal aid in Adama" carry a location + aid request,
    # unless the user is asking an abstract Ethiopian law question (Constitution / Article / Criminal Code).
    loc = extract_location(text, allow_bare_reply=False)
    if loc is not None and _SEEKING_WITH_LOC_RE.search(text) and not is_legal_query(text):
        return True

    return False


def _matches_topic(row: dict, topic: str, subtype: str) -> bool:
    category = row.get("category") or ""
    support_cats = set(row.get("support_categories") or support_categories_for(category, row.get("services")))
    name_low = (row.get("name") or "").casefold()

    # Anti-fusing: never surface child-protection facilities unless user explicitly asks about child/minor issues.
    if topic != "child_protection" and ("child" in name_low or "minor" in name_low):
        return False

    # If the user asks for Medical or GBV help, only show One-Stop Centers (OSCs).
    if topic == "gbv":
        return category == "one_stop_center"

    if topic == "child_protection":
        if "child" in name_low or "minor" in name_low:
            return True
        return "child_family_support" in support_cats and category == "police_unit"

    # General Aid
    if subtype == "legal_aid":
        return "legal_assistance" in support_cats or category == "legal_aid"
    if subtype == "counseling":
        return "counseling_psychosocial" in support_cats or category == "counseling"
    if subtype == "healthcare":
        return category == "one_stop_center"
    return True


def _topic_rank(row: dict, topic: str, subtype: str) -> int:
    cat = row.get("category") or ""
    if topic == "gbv" or subtype == "healthcare":
        return 0 if cat == "one_stop_center" else 1
    if topic == "child_protection":
        return 0 if "child" in (row.get("name") or "").casefold() else 1
    if subtype == "legal_aid":
        return 0 if cat == "legal_aid" else 1
    if subtype == "counseling":
        return 0 if cat == "counseling" else 1
    return 0


def _distance_to_subcity(row: dict, sub_city: str, areas_by_name: dict[str, dict]) -> float:
    area_info = areas_by_name.get(sub_city)
    if not area_info or "center_lat" not in area_info or "center_lng" not in area_info:
        return 0.0
    lat = row.get("latitude")
    lng = row.get("longitude")
    if lat is None or lng is None:
        return 9999.0
    return round(haversine_km(area_info["center_lat"], area_info["center_lng"], float(lat), float(lng)), 2)


def find_centers(
    db_rows: list[ServiceProvider],
    location: LocationMatch,
    topic: str,
    subtype: str,
    *,
    limit: int = 2,
) -> list[dict]:
    """Query DB service providers filtered strictly by topic and location."""
    moment = datetime.now(timezone.utc)
    if not location.is_addis:
        # Non-Addis city/region requested: only match if DB actually stores a record in that city.
        needle = (location.area_query or location.label).casefold()
        matched_outside: list[dict] = []
        for provider in db_rows:
            serialized = public_service(
                provider,
                stale=is_stale(provider.last_verified_at, moment),
                now=moment,
            )
            if serialized.get("is_fictional"):
                continue
            haystack = " ".join(
                filter(None, [serialized.get("sub_city"), serialized.get("address_text"), serialized.get("name")])
            ).casefold()
            if needle in haystack and _matches_topic(serialized, topic, subtype):
                matched_outside.append(serialized)
        matched_outside.sort(key=lambda r: (r.get("verification_status") != "verified", r.get("name") or ""))
        return matched_outside[:limit]

    candidates = [
        public_service(
            row,
            stale=is_stale(row.last_verified_at, moment),
            now=moment,
        )
        for row in db_rows
    ]
    candidates = [
        row
        for row in candidates
        if not row.get("is_fictional") and _matches_topic(row, topic, subtype)
    ]

    if location.sub_city:
        sub_matches = [
            row
            for row in candidates
            if (row.get("sub_city") or "").casefold() == location.sub_city.casefold()
            or canonical_name(row.get("sub_city")) == location.sub_city
        ]
        if location.area_query and sub_matches:
            q_low = location.area_query.casefold()
            addr_matches = [
                row
                for row in sub_matches
                if q_low in (row.get("address_text") or "").casefold()
                or q_low in (row.get("name") or "").casefold()
            ]
            pool = addr_matches or sub_matches
        elif sub_matches:
            pool = sub_matches
        else:
            # Nearest matching centers in Addis Ababa if none exist in this specific sub-city.
            pool = list(candidates)

        areas_by_name = {item["name"]: item for item in load_areas() if isinstance(item, dict) and "name" in item}
        pool.sort(
            key=lambda r: (
                bool(r.get("is_fictional")),
                r.get("verification_status") != "verified",
                bool(r.get("stale")),
                _topic_rank(r, topic, subtype),
                _distance_to_subcity(r, location.sub_city, areas_by_name),
                r.get("name") or "",
            )
        )
        return pool[:limit]

    # General "Addis Ababa" request
    candidates.sort(
        key=lambda r: (
            bool(r.get("is_fictional")),
            r.get("verification_status") != "verified",
            bool(r.get("stale")),
            _topic_rank(r, topic, subtype),
            r.get("name") or "",
        )
    )
    return candidates[:limit]


def _extract_contact_parts(raw_contact: str, *, is_fictional: bool = False) -> tuple[str, str | None, str | None]:
    """Return (phone_or_label, tg_link, tg_username) without inventing fake contacts."""
    raw = (raw_contact or "").strip()
    tg_link_match = _TG_LINK_RE.search(raw)
    tg_user_match = _TG_USER_RE.search(raw)
    phone_match = _PHONE_RE.search(raw)

    tg_link = tg_link_match.group(0) if tg_link_match else None
    tg_username = f"@{tg_user_match.group(1)}" if tg_user_match else None

    if is_fictional or raw == "DEMO-NOT-A-REAL-LINE":
        return ("DEMO-NOT-A-REAL-LINE (Emergency Hotline: 991)", tg_link, tg_username)
    if phone_match:
        return (phone_match.group(0).strip(), tg_link, tg_username)
    if tg_link or tg_username:
        return (raw, tg_link, tg_username)
    return (raw or NATIONAL_HOTLINE["phone"], None, None)


def _format_hours(hours) -> str:
    if not isinstance(hours, dict) or not hours:
        return "Hours not listed (call before visiting)"
    if hours.get("is_24h"):
        return "Open 24 hours"
    mon = hours.get("mon")
    if isinstance(mon, dict) and mon.get("open") and mon.get("close"):
        return f"Mon–Fri {mon['open']}–{mon['close']}"
    return "Hours not listed (call before visiting)"


def _format_services_functional(row: dict) -> str:
    category = row.get("category") or ""
    raw_services = row.get("services") or []
    mapped = [_SERVICE_LABELS.get(item, item.replace("_", " ").capitalize()) for item in raw_services if item]
    if category in {"one_stop_center", "legal_aid"}:
        return _CATEGORY_FUNCTIONAL_SERVICES[category]
    if mapped:
        return ", ".join(mapped[:3])
    return _CATEGORY_FUNCTIONAL_SERVICES.get(category, "Confidential support services")


def _format_center_web(row: dict, topic: str) -> str:
    name = row.get("name") or "Support Center"
    category = row.get("category") or ""
    display_category = _DISPLAY_CATEGORY.get((topic, category), "Support Center")

    if row.get("is_fictional"):
        status_line = "Fictional demo record (test data only)"
    elif row.get("verification_status") == "verified":
        status_line = "✅ Verified Center"
    else:
        status_line = "Unverified (call before visiting)"

    raw_contact = (row.get("contact") or "").strip()
    contact_str, tg_link, tg_username = _extract_contact_parts(
        raw_contact, is_fictional=bool(row.get("is_fictional"))
    )
    if tg_link:
        phone_out = f"{contact_str} | [Telegram]({tg_link})"
    elif tg_username:
        phone_out = f"{contact_str} | {tg_username}"
    elif "hotline" in raw_contact.casefold() and not row.get("is_fictional"):
        phone_out = raw_contact
    else:
        phone_out = contact_str

    sub_city = (row.get("sub_city") or "").strip()
    street = (row.get("address_text") or "").strip()
    parts = [bit for bit in (sub_city, street) if bit]
    if "addis ababa" not in " ".join(parts).casefold():
        parts.append("Addis Ababa")
    address = ", ".join(parts)
    hours_text = _format_hours(row.get("hours"))
    services_text = _format_services_functional(row)

    return (
        f"**{name}**\n"
        f"{status_line}\n"
        f"• **Category:** {display_category}\n"
        f"• **Address:** {address}\n"
        f"• **Phone:** {phone_out}\n"
        f"• **Hours:** {hours_text}\n"
        f"• **Services:** {services_text}"
    )


def _format_center_sms(row: dict) -> str:
    name = row.get("name") or "Support Center"
    phone, _tg_link, _tg_user = _extract_contact_parts(
        row.get("contact") or "", is_fictional=bool(row.get("is_fictional"))
    )
    return f"{name}: {phone}"


def _format_center_telegram(row: dict) -> str:
    name = row.get("name") or "Support Center"
    contact_str, tg_link, tg_username = _extract_contact_parts(
        row.get("contact") or "", is_fictional=bool(row.get("is_fictional"))
    )
    if tg_link:
        return f"[{name}]({tg_link})"
    if tg_username:
        return f"{name} ({tg_username})"
    return f"{name} — {contact_str}"


def _format_hotline(location_label: str, topic: str, *, channel: str) -> str:
    cat_label = "Child Protection / Police Hotline" if topic == "child_protection" else "Emergency & Police Protection"
    if channel == "sms":
        return f"{NATIONAL_HOTLINE['name']}: {NATIONAL_HOTLINE['phone']}"
    if channel == "telegram":
        return (
            f"🏥 Support Centers ({location_label})\n"
            f"{NATIONAL_HOTLINE['name']} — {NATIONAL_HOTLINE['phone']}"
        )
    return (
        f"🏥 **Support Centers ({location_label})**\n\n"
        f"**{NATIONAL_HOTLINE['name']}**\n"
        f"✅ Verified Center\n"
        f"• **Category:** {cat_label}\n"
        f"• **Address:** Nationwide, Ethiopia (covers {location_label})\n"
        f"• **Phone:** {NATIONAL_HOTLINE['contact']}\n"
        f"• **Hours:** Open 24 hours\n"
        f"• **Services:** Emergency police dispatch, safety response, local unit connection"
    )


def format_navigator_reply(
    centers: list[dict],
    *,
    location_label: str,
    topic: str,
    channel: str = "web",
) -> str:
    """Render up to 2 centers strictly matching Web, SMS, or Telegram rules."""
    if not centers:
        return _format_hotline(location_label, topic, channel=channel)

    capped = centers[:2]
    if channel == "sms":
        return "\n".join(_format_center_sms(row) for row in capped)

    if channel == "telegram":
        header = f"🏥 Support Centers ({location_label})"
        items = "\n".join(_format_center_telegram(row) for row in capped)
        return f"{header}\n{items}"

    header = f"🏥 **Support Centers ({location_label})**"
    cards = "\n\n---\n\n".join(_format_center_web(row, topic) for row in capped)
    return f"{header}\n\n{cards}"


def load_all_service_rows() -> list[ServiceProvider]:
    """Read ServiceProvider rows safely from the active database."""
    app_db.get_engine()
    db = app_db.SessionLocal()
    try:
        return db.query(ServiceProvider).all()
    finally:
        db.close()


def run_connect_navigator(
    message: str,
    *,
    channel: str = "web",
    prior_pending_location: bool = False,
    prior_topic: str | None = None,
    db_rows: list[ServiceProvider] | None = None,
) -> dict:
    """Execute the 3-step Tirzah Connect Navigator workflow."""
    topic, subtype = identify_topic(message, prior_topic=prior_topic)
    location = extract_location(message, allow_bare_reply=prior_pending_location)

    if location is None:
        return {
            "reply": NAVIGATOR_ASK_LOCATION,
            "topic": topic,
            "pending_location": True,
            "location": None,
            "centers": [],
        }

    rows = db_rows if db_rows is not None else load_all_service_rows()
    centers = find_centers(rows, location, topic, subtype, limit=2)
    reply = format_navigator_reply(
        centers,
        location_label=location.label,
        topic=topic,
        channel=channel,
    )
    return {
        "reply": reply,
        "topic": topic,
        "pending_location": False,
        "location": location.label,
        "centers": centers,
    }


def build_navigator_prompt_block(
    location_label: str | None,
    topic: str,
    centers: list[dict],
    *,
    channel: str = "web",
) -> str:
    """Build strict Tirzah Connect Navigator grounding instructions for Grok."""
    lines = [
        "TIRZAH CONNECT SUPPORT LOCATOR MODE:",
        "- NEVER invent a support center, phone number, street address, or hours.",
        "- If verified real data is present, use '✅ Verified Center'; if fictional/demo data, do NOT say 'Verified Demo' or claim it is a real center.",
        "- If no center exists in the specific Addis Ababa sub-city, provide the nearest matching center in Addis Ababa from VERIFIED_CENTERS_DATA.",
        "- If user asks for Medical or GBV help, show ONLY One-Stop Centers (OSCs).",
        "- Do NOT mention Child Protection services unless the user explicitly asks about a minor or child abuse.",
        "- Keep service descriptions purely functional. Do NOT write conversational intros or outros.",
        f"- Limit output to at most 2 centers ({channel.upper()}).",
        f"ACTIVE_TOPIC: {topic}",
        f"LOCATION: {location_label or '[Location]'}",
    ]
    if channel == "sms":
        lines.append("SMS RULE: Output ONLY the Center Name and Phone Number.")
    elif channel == "telegram":
        lines.append("TELEGRAM RULE: Output Center Name and clickable tg://user?id=... link or @username if present in VERIFIED_CENTERS_DATA.")
    else:
        lines.append(
            "STRICT TEMPLATE:\n"
            f"🏥 **Support Centers ({location_label or '[User Location]'})**\n\n"
            "**[Center Name]**\n"
            "✅ Verified Center\n"
            "• **Category:** [Medical/Legal/Counseling]\n"
            "• **Address:** [Sub-City, Street Address]\n"
            "• **Phone:** [Number]\n"
            "• **Hours:** [Operating Hours]\n"
            "• **Services:** [Comma-separated functional services]"
        )
    if centers:
        lines.append(f"VERIFIED_CENTERS_DATA: {centers}")
    else:
        lines.append("VERIFIED_CENTERS_DATA: [] (Use Ethiopian National Emergency Police Hotline: 991)")
    return "\n".join(lines)
