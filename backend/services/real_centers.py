"""Loader for verified real Ethiopian support centers in Addis Ababa."""

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import BACKEND
from app.models import ServiceProvider
from app.schemas import weekday_hours

REGISTRY_PATH = BACKEND / "data" / "verified_ethiopia_centers.json"
REGISTRY_SOURCE = "Verified public registry & OpenStreetMap"


def load_verified_registry() -> list[dict]:
    if not REGISTRY_PATH.exists():
        return []
    raw = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return raw if isinstance(raw, list) else []


def seed_verified_centers(db: Session, now: datetime | None = None) -> int:
    """Idempotently load real verified Ethiopian support centers into ServiceProvider."""
    entries = load_verified_registry()
    if not entries:
        return 0
    moment = now or datetime.now(timezone.utc)
    count = 0
    for item in entries:
        hours = {} if item.get("hours_unknown") else weekday_hours(is_24h=bool(item.get("is_24h")))
        existing = (
            db.query(ServiceProvider)
            .filter(ServiceProvider.name == item["name"], ServiceProvider.is_fictional.is_(False))
            .first()
        )
        if existing is None:
            row = ServiceProvider(
                name=item["name"],
                name_en=item.get("name_en", item["name"]),
                name_am="",
                category=item["category"],
                sub_city=item["sub_city"],
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                address_text=item.get("address_text", ""),
                contact=item.get("contact", ""),
                services=list(item.get("services") or []),
                hours=hours,
                female_provider_available=bool(item.get("female_provider_available", False)),
                last_verified_at=moment,
                verification_status="verified",
                verification_method="public_registry",
                source=REGISTRY_SOURCE,
                is_fictional=False,
            )
            db.add(row)
        else:
            existing.category = item["category"]
            existing.sub_city = item["sub_city"]
            existing.latitude = float(item["latitude"])
            existing.longitude = float(item["longitude"])
            existing.address_text = item.get("address_text", "")
            existing.contact = item.get("contact", "")
            existing.services = list(item.get("services") or [])
            existing.hours = hours
            existing.female_provider_available = bool(item.get("female_provider_available", False))
            existing.last_verified_at = moment
            existing.verification_status = "verified"
            existing.verification_method = "public_registry"
            existing.source = REGISTRY_SOURCE
            existing.is_fictional = False
        count += 1
    db.commit()
    return count
