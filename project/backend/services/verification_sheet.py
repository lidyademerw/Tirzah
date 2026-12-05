"""Verification sheet.

The export is the list the team calls. The import accepts a row only when
someone records who checked it and on which date. The audit row stores that
action and the facility id, not the phone number or the note.
"""

import csv
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import AuditLog, ServiceProvider
from services.directory import ADDIS
from services.opening_hours import parse_opening_hours
from services.osm_import import TEAM_SOURCE

COLUMNS = (
    "id",
    "name",
    "category",
    "address_text",
    "latitude",
    "longitude",
    "phone_from_osm",
    "confirmed_phone",
    "sub_city",
    "services_offered",
    "post_exposure_medication",
    "emergency_contraception",
    "female_provider",
    "hours",
    "open_24h",
    "one_stop_center",
    "contact_person_role",
    "verified_by",
    "verified_on",
    "notes",
)

_SUB_CITY = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,40}$")
_PHONE = re.compile(r"^[0-9+(). \-]{6,40}$")
_TOKEN = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
_YES_NO = {"yes", "no"}
_YES_NO_UNKNOWN = {"yes", "no", "unknown"}


def _cell(row: dict, key: str) -> str:
    return (row.get(key) or "").strip()


def _actor(value: str) -> str:
    cleaned = "".join(char if char.isalnum() else "_" for char in value.strip())
    cleaned = "_".join(part for part in cleaned.split("_") if part)[:40]
    if not any(char.isalpha() for char in cleaned):
        return ""
    return cleaned


def export_sheet(db: Session, path: Path) -> int:
    """Write unverified real places. Team columns are left empty."""
    rows = (
        db.query(ServiceProvider)
        .filter(ServiceProvider.verification_status == "unverified", ServiceProvider.is_fictional.is_(False))
        .order_by(ServiceProvider.id)
        .all()
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "id": row.id,
                    "name": row.name,
                    "category": row.category,
                    "address_text": row.address_text or "",
                    "latitude": row.latitude,
                    "longitude": row.longitude,
                    "phone_from_osm": row.contact or "",
                    "confirmed_phone": "",
                    "sub_city": "",
                    "services_offered": "",
                    "post_exposure_medication": "",
                    "emergency_contraception": "",
                    "female_provider": "",
                    "hours": "",
                    "open_24h": "",
                    "one_stop_center": "",
                    "contact_person_role": "",
                    "verified_by": "",
                    "verified_on": "",
                    "notes": "",
                }
            )
    return len(rows)


def _choice(value: str, allowed: set[str]) -> str | None:
    if not value:
        return ""
    lowered = value.lower()
    if lowered not in allowed:
        return None
    return lowered


def _prepare(db: Session, raw: dict) -> tuple | str:
    if not _cell(raw, "verified_by"):
        return "verified_by"
    if not _cell(raw, "verified_on"):
        return "verified_on"
    actor = _actor(_cell(raw, "verified_by"))
    if not actor:
        return "verified_by"
    try:
        verified_on = datetime.strptime(_cell(raw, "verified_on"), "%Y-%m-%d").replace(hour=12, tzinfo=ADDIS)
    except ValueError:
        return "verified_on"
    try:
        provider_id = int(_cell(raw, "id"))
    except ValueError:
        return "id"
    provider = db.get(ServiceProvider, provider_id)
    if provider is None:
        return "missing"

    sub_city = _cell(raw, "sub_city")
    if sub_city and _SUB_CITY.fullmatch(sub_city) is None:
        return "sub_city"
    phone = _cell(raw, "confirmed_phone")
    digits = re.sub(r"\D", "", phone)
    if phone and (_PHONE.fullmatch(phone) is None or not 6 <= len(digits) <= 15):
        return "phone"
    role = _cell(raw, "contact_person_role")
    if len(role) > 40 or any(char in role for char in "\r\n"):
        return "role"

    services: list[str] = []
    offered = _cell(raw, "services_offered")
    if offered:
        for token in offered.split(","):
            token = token.strip()
            if not token:
                continue
            if _TOKEN.fullmatch(token) is None:
                return "services"
            if token not in services:
                services.append(token)

    medication = _choice(_cell(raw, "post_exposure_medication"), _YES_NO_UNKNOWN)
    contraception = _choice(_cell(raw, "emergency_contraception"), _YES_NO_UNKNOWN)
    female = _choice(_cell(raw, "female_provider"), _YES_NO_UNKNOWN)
    open_24h = _choice(_cell(raw, "open_24h"), _YES_NO)
    one_stop = _choice(_cell(raw, "one_stop_center"), _YES_NO)
    if None in {medication, contraception, female, open_24h, one_stop}:
        return "choice"
    if medication == "yes" and "post_exposure_medication" not in services:
        services.append("post_exposure_medication")
    if contraception == "yes" and "emergency_contraception" not in services:
        services.append("emergency_contraception")

    hours_text = _cell(raw, "hours")
    if hours_text:
        hours = parse_opening_hours(hours_text)
        if not hours:
            return "hours"
    elif open_24h == "yes":
        hours = parse_opening_hours("24/7")
    else:
        hours = {}

    category = provider.category
    if one_stop == "yes":
        category = "one_stop_center"
    elif category == "one_stop_center":
        category = "health_center"

    return provider, {
        "actor": actor,
        "verified_on": verified_on,
        "sub_city": sub_city,
        "phone": phone,
        "role": role,
        "services": services,
        "female": female == "yes",
        "hours": hours,
        "category": category,
        "address_text": _cell(raw, "address_text"),
    }


def _apply(provider: ServiceProvider, changes: dict) -> None:
    if changes["sub_city"]:
        provider.sub_city = changes["sub_city"]
    if changes["phone"]:
        provider.contact = changes["phone"]
    if changes["role"]:
        provider.contact_role = changes["role"]
    if changes["address_text"]:
        provider.address_text = changes["address_text"][:240]
    provider.services = changes["services"]
    provider.female_provider_available = changes["female"]
    provider.hours = changes["hours"]
    provider.category = changes["category"]
    provider.verification_status = "verified"
    provider.verification_method = "phone"
    provider.last_verified_at = changes["verified_on"]
    provider.source = TEAM_SOURCE
    provider.is_fictional = False


def import_sheet(db: Session, path: Path) -> dict:
    """Update valid rows. A row without verified_by and verified_on is rejected."""
    updated = 0
    rejected: list[str] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(column not in reader.fieldnames for column in COLUMNS):
            return {"updated": 0, "rejected": ["columns"]}
        pending = []
        for raw in reader:
            prepared = _prepare(db, raw)
            if isinstance(prepared, str):
                rejected.append(prepared)
                continue
            pending.append(prepared)
        for provider, changes in pending:
            _apply(provider, changes)
            db.add(
                AuditLog(
                    actor=changes["actor"],
                    action="facility_verified",
                    record_reference=str(provider.id),
                    timestamp=datetime.now(timezone.utc),
                )
            )
            updated += 1
    db.commit()
    return {"updated": updated, "rejected": rejected}
