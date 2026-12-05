"""Fictional desks in Addis Ababa sub-cities.

Every name contains FICTIONAL. Coordinates sit in the right sub-city, offset
from any real building. A "verified" status here means the demo row was
checked as fiction. It does not mean a real organisation is confirmed.
The two legal-aid rows stay potential_partner until a real review exists.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Referral, ReferralAccessLog, ServiceProvider, StaffUser
from app.schemas import weekday_hours

# Approximate sub-city areas, nudged so the pin is not a real gate.
_PLACES = [
    {
        "name": "FICTIONAL Blue Cedar One-Stop, Bole",
        "category": "one_stop_center",
        "sub_city": "Bole",
        "latitude": 8.998,
        "longitude": 38.804,
        "services": ["listening", "information"],
        "is_24h": True,
        "female_provider_available": True,
        "age_days": 12,
        "verification_status": "verified",
        "verification_method": "demo_record_check",
    },
    {
        "name": "FICTIONAL Kirkos Hill Hospital",
        "category": "hospital",
        "sub_city": "Kirkos",
        "latitude": 9.008,
        "longitude": 38.768,
        "services": ["information"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": 20,
        "verification_status": "verified",
        "verification_method": "demo_record_check",
    },
    {
        "name": "FICTIONAL Yeka East Health Center",
        "category": "health_center",
        "sub_city": "Yeka",
        "latitude": 9.052,
        "longitude": 38.856,
        "services": ["information"],
        "is_24h": False,
        "female_provider_available": False,
        "age_days": 40,
        "verification_status": "unverified",
        "verification_method": "",
    },
    {
        "name": "FICTIONAL Arada Piazza Pharmacy",
        "category": "pharmacy",
        "sub_city": "Arada",
        "latitude": 9.033,
        "longitude": 38.756,
        "services": ["information"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": 420,
        "verification_status": "stale",
        "verification_method": "old_demo_note",
    },
    {
        "name": "FICTIONAL Lideta Watch Police Unit",
        "category": "police_unit",
        "sub_city": "Lideta",
        "latitude": 9.014,
        "longitude": 38.728,
        "services": ["information"],
        "is_24h": True,
        "female_provider_available": True,
        "age_days": 15,
        "verification_status": "unverified",
        "verification_method": "",
    },
    {
        "name": "FICTIONAL Nifas Silk Legal Desk",
        "category": "legal_aid",
        "sub_city": "Nifas Silk-Lafto",
        "latitude": 8.958,
        "longitude": 38.726,
        "services": ["information"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": None,
        "verification_status": "potential_partner",
        "verification_method": "not_confirmed",
    },
    {
        "name": "FICTIONAL Kolfe Legal Desk",
        "category": "legal_aid",
        "sub_city": "Kolfe Keranio",
        "latitude": 9.018,
        "longitude": 38.688,
        "services": ["information"],
        "is_24h": False,
        "female_provider_available": False,
        "age_days": None,
        "verification_status": "potential_partner",
        "verification_method": "not_confirmed",
    },
    {
        "name": "FICTIONAL Gulele Shelter House",
        "category": "shelter",
        "sub_city": "Gullele",
        "latitude": 9.066,
        "longitude": 38.742,
        "services": ["listening", "information"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": 8,
        "verification_status": "verified",
        "verification_method": "demo_record_check",
    },
    {
        "name": "FICTIONAL Addis Ketema Counseling Room",
        "category": "counseling",
        "sub_city": "Addis Ketema",
        "latitude": 9.038,
        "longitude": 38.718,
        "services": ["listening"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": 500,
        "verification_status": "stale",
        "verification_method": "old_demo_note",
    },
    {
        "name": "FICTIONAL Akaki Kaliti Health Center",
        "category": "health_center",
        "sub_city": "Akaki Kaliti",
        "latitude": 8.886,
        "longitude": 38.768,
        "services": ["information"],
        "is_24h": True,
        "female_provider_available": False,
        "age_days": 380,
        "verification_status": "stale",
        "verification_method": "old_demo_note",
    },
    {
        "name": "FICTIONAL Bole Campus Office",
        "category": "university_office",
        "sub_city": "Bole",
        "latitude": 8.984,
        "longitude": 38.788,
        "services": ["information"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": 25,
        "verification_status": "unverified",
        "verification_method": "",
    },
    {
        "name": "FICTIONAL Yeka Counseling Room",
        "category": "counseling",
        "sub_city": "Yeka",
        "latitude": 9.041,
        "longitude": 38.842,
        "services": ["listening"],
        "is_24h": False,
        "female_provider_available": True,
        "age_days": 6,
        "verification_status": "verified",
        "verification_method": "demo_record_check",
    },
]

SEED_SOURCE = "fictional_demo_seed"


def delete_providers(db: Session, ids: list[int]) -> None:
    """Drop facility rows and the staff or referral rows that point at them."""
    if not ids:
        return
    referral_ids = [row[0] for row in db.query(Referral.id).filter(Referral.service_id.in_(ids)).all()]
    if referral_ids:
        db.query(ReferralAccessLog).filter(ReferralAccessLog.referral_id.in_(referral_ids)).delete(
            synchronize_session=False
        )
        db.query(Referral).filter(Referral.id.in_(referral_ids)).delete(synchronize_session=False)
    db.query(StaffUser).filter(StaffUser.service_id.in_(ids)).delete(synchronize_session=False)
    db.query(ServiceProvider).filter(ServiceProvider.id.in_(ids)).delete(synchronize_session=False)


def clear_fictional_facilities(db: Session) -> int:
    """Remove the demo desks. Real imported rows use another source."""
    ids = [row[0] for row in db.query(ServiceProvider.id).filter(ServiceProvider.source == SEED_SOURCE).all()]
    delete_providers(db, ids)
    return len(ids)


def seed_facilities(db: Session, now: datetime | None = None) -> int:
    """Replace the demo seed. Leaves any row from another source alone."""
    moment = now or datetime.now(timezone.utc)
    clear_fictional_facilities(db)
    for place in _PLACES:
        age = place["age_days"]
        verified_at = None if age is None else moment - timedelta(days=age)
        db.add(
            ServiceProvider(
                name=place["name"],
                category=place["category"],
                sub_city=place["sub_city"],
                latitude=place["latitude"],
                longitude=place["longitude"],
                contact="DEMO-NOT-A-REAL-LINE",
                services=list(place["services"]),
                hours=weekday_hours(is_24h=place["is_24h"]),
                female_provider_available=place["female_provider_available"],
                last_verified_at=verified_at,
                verification_status=place["verification_status"],
                verification_method=place["verification_method"],
                source=SEED_SOURCE,
                is_fictional=True,
            )
        )
    db.commit()
    return len(_PLACES)
