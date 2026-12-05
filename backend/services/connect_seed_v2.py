"""Seed data for TIRZAH Connect v2: 8 fictional volunteers and 2 fictional conversations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import ConnectConversation, ConnectMessage, ConnectUser, Volunteer, VolunteerContact
from services.connect_auth import generate_totp_secret, hash_password
from services.connect_crypto import encrypt_secret, hash_volunteer_token

DEMO_LABEL = "Demo data: fictional"

_DEMO_VOLUNTEERS = [
    {
        "alias": "Rahel T. (Demo data: fictional)",
        "role": "counsellor",
        "languages": ["am", "en"],
        "specialties": ["emotional_support", "helping_someone"],
        "channels": ["in_app_chat", "phone", "telegram"],
        "bio": "Fictional trained counsellor offering trauma-informed emotional support and safeguarding care.",
        "organization_ref": "Demo Community Wellness Hub",
        "availability_hours": "Mon-Fri 09:00-18:00 EAT",
        "status": "approved",
        "verified_days_ago": 10,
        "availability": "available",
        "instant_share": False,
        "safeguarding_trained": True,
        "demo_token": "demo-vol-rahel",
        "contacts": [
            ("phone", "+251 90 000 0101 (Demo)", True),
            ("telegram", "@tirzah_demo_rahel", True),
            ("sms", "+251 90 000 0101 (Demo)", False),
        ],
    },
    {
        "alias": "Dawit M. (Demo data: fictional)",
        "role": "legal_aid",
        "languages": ["am", "om", "en"],
        "specialties": ["legal_information", "online_abuse"],
        "channels": ["in_app_chat", "phone", "sms"],
        "bio": "Fictional legal-aid volunteer explaining Ethiopian rights options and protection pathways.",
        "organization_ref": "Demo Legal Information Desk",
        "availability_hours": "Mon-Sat 10:00-17:00 EAT",
        "status": "approved",
        "verified_days_ago": 18,
        "availability": "available",
        "instant_share": True,
        "safeguarding_trained": False,
        "demo_token": "demo-vol-dawit",
        "contacts": [
            ("phone", "+251 90 000 0102 (Demo)", True),
            ("sms", "+251 90 000 0102 (Demo)", True),
        ],
    },
    {
        "alias": "Betelhem K. (Demo data: fictional)",
        "role": "peer_supporter",
        "languages": ["am", "en"],
        "specialties": ["emotional_support", "online_abuse", "accompaniment"],
        "channels": ["in_app_chat", "telegram", "phone"],
        "bio": "Fictional peer supporter helping with digital safety steps and clinic accompaniment.",
        "organization_ref": "Demo Addis Peer Circle",
        "availability_hours": "Daily 12:00-21:00 EAT",
        "status": "approved",
        "verified_days_ago": 5,
        "availability": "available",
        "instant_share": True,
        "safeguarding_trained": False,
        "demo_token": "demo-vol-betelhem",
        "contacts": [
            ("telegram", "@tirzah_demo_betelhem", True),
            ("phone", "+251 90 000 0103 (Demo)", True),
        ],
    },
    {
        "alias": "Chaltu B. (Demo data: fictional)",
        "role": "community_idir",
        "languages": ["om", "am"],
        "specialties": ["emotional_support", "accompaniment", "helping_someone"],
        "channels": ["in_app_chat", "phone", "sms"],
        "bio": "Fictional community and idir supporter offering quiet listening and local escort.",
        "organization_ref": "Demo Bole Women's Idir",
        "availability_hours": "Mon-Sun 08:00-19:00 EAT",
        "status": "approved",
        "verified_days_ago": 24,
        "availability": "available",
        "instant_share": False,
        "safeguarding_trained": False,
        "demo_token": "demo-vol-chaltu",
        "contacts": [
            ("phone", "+251 90 000 0104 (Demo)", True),
            ("sms", "+251 90 000 0104 (Demo)", True),
        ],
    },
    {
        "alias": "Selamawit G. (Demo data: fictional)",
        "role": "counsellor",
        "languages": ["am", "en"],
        "specialties": ["emotional_support", "online_abuse", "helping_someone"],
        "channels": ["in_app_chat", "phone"],
        "bio": "Fictional safeguarding-trained counsellor focused on youth online harassment and safety.",
        "organization_ref": "Demo Youth Safeguarding Unit",
        "availability_hours": "Tue-Sat 09:00-16:00 EAT",
        "status": "approved",
        "verified_days_ago": 14,
        "availability": "limited",
        "instant_share": False,
        "safeguarding_trained": True,
        "demo_token": "demo-vol-selamawit",
        "contacts": [
            ("phone", "+251 90 000 0105 (Demo)", True),
        ],
    },
    {
        "alias": "Lensa F. (Demo data: fictional)",
        "role": "legal_aid",
        "languages": ["om", "en"],
        "specialties": ["legal_information", "helping_someone"],
        "channels": ["in_app_chat", "telegram", "sms"],
        "bio": "Fictional legal-aid volunteer supporting helpers and families in Afaan Oromo and English.",
        "organization_ref": "Demo Oromia Legal Volunteers",
        "availability_hours": "Mon-Fri 13:00-20:00 EAT",
        "status": "approved",
        "verified_days_ago": 30,
        "availability": "available",
        "instant_share": False,
        "safeguarding_trained": False,
        "demo_token": "demo-vol-lensa",
        "contacts": [
            ("telegram", "@tirzah_demo_lensa", True),
            ("sms", "+251 90 000 0106 (Demo)", True),
        ],
    },
    {
        "alias": "Tigest S. (Demo data: fictional)",
        "role": "peer_supporter",
        "languages": ["am", "en"],
        "specialties": ["emotional_support"],
        "channels": ["in_app_chat", "phone"],
        "bio": "Fictional suspended demo profile used to verify suspended accounts stay hidden.",
        "organization_ref": "Demo Peer Network",
        "availability_hours": "Weekdays",
        "status": "suspended",
        "verified_days_ago": 12,
        "availability": "offline",
        "instant_share": False,
        "safeguarding_trained": False,
        "demo_token": "demo-vol-tigest",
        "contacts": [
            ("phone", "+251 90 000 0107 (Demo)", False),
        ],
    },
    {
        "alias": "Meron A. (Demo data: fictional)",
        "role": "community_idir",
        "languages": ["am", "om"],
        "specialties": ["accompaniment", "helping_someone"],
        "channels": ["in_app_chat", "phone"],
        "bio": "Fictional expired-verification demo profile used to verify 90-day expiry hides entries.",
        "organization_ref": "Demo Idir Partners",
        "availability_hours": "Weekends",
        "status": "approved",
        "verified_days_ago": 120,  # Expired (> 90 days ago)
        "availability": "available",
        "instant_share": False,
        "safeguarding_trained": False,
        "demo_token": "demo-vol-meron",
        "contacts": [
            ("phone", "+251 90 000 0108 (Demo)", True),
        ],
    },
]


def _demo_email(demo_token: str) -> str:
    slug = demo_token.replace("demo-vol-", "")
    return f"{slug}@demo.tirzah.local"


def seed_connect_v2(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Idempotently seed 8 fictional volunteers, auth accounts, and 2 fictional demo conversations."""
    moment = now or datetime.now(timezone.utc)
    existing_vols = db.query(Volunteer).filter(Volunteer.fictional.is_(True)).order_by(Volunteer.id).all()
    if len(existing_vols) >= 8:
        _seed_demo_auth_users(db, existing_vols, moment)
        return {"volunteers": 0, "conversations": 0}

    created_volunteers: list[Volunteer] = []
    for item in _DEMO_VOLUNTEERS:
        verified_at = moment - timedelta(days=item["verified_days_ago"])
        expires_at = verified_at + timedelta(days=90)
        vol = Volunteer(
            alias=item["alias"],
            role=item["role"],
            languages=list(item["languages"]),
            specialties=list(item["specialties"]),
            channels=list(item["channels"]),
            bio=item["bio"],
            organization_ref=item["organization_ref"],
            availability_hours=item["availability_hours"],
            status=item["status"],
            last_verified_at=verified_at,
            verification_expires_at=expires_at,
            availability=item["availability"],
            instant_share=item["instant_share"],
            safeguarding_trained=item["safeguarding_trained"],
            conduct_agreed=True,
            confidentiality_agreed=True,
            token_hash=hash_volunteer_token(item["demo_token"]),
            fictional=True,
            created_at=verified_at,
        )
        db.add(vol)
        db.flush()
        for ch, val, shareable in item["contacts"]:
            db.add(
                VolunteerContact(
                    volunteer_id=vol.id,
                    channel=ch,
                    value_encrypted=encrypt_secret(val),
                    shareable=shareable,
                )
            )
        created_volunteers.append(vol)

    conv_count = 0
    if len(created_volunteers) >= 2 and not db.query(ConnectConversation).filter(ConnectConversation.fictional.is_(True)).count():
        c1 = ConnectConversation(
            id="demo-conv-emotional-01",
            seeker_session_id="demo-seeker-session-01",
            owner_key="demo-owner-01",
            volunteer_id=created_volunteers[0].id,
            seeker_alias="Demo Seeker A (Demo data: fictional)",
            for_minor=False,
            crisis_flagged=False,
            status="active",
            fictional=True,
            created_at=moment - timedelta(hours=2),
        )
        c2 = ConnectConversation(
            id="demo-conv-legal-02",
            seeker_session_id="demo-seeker-session-02",
            owner_key="demo-owner-02",
            volunteer_id=created_volunteers[1].id,
            seeker_alias="Demo Helper B (Demo data: fictional)",
            for_minor=False,
            crisis_flagged=False,
            status="ended",
            fictional=True,
            created_at=moment - timedelta(days=1),
            ended_at=moment - timedelta(hours=12),
            delete_after=moment + timedelta(days=6),
        )
        db.add_all([c1, c2])
        db.flush()

        db.add_all(
            [
                ConnectMessage(
                    conversation_id=c1.id,
                    sender_role="seeker",
                    body_encrypted=encrypt_secret("Selam, I want quiet emotional support before deciding what to do next."),
                    sent_at=moment - timedelta(hours=1, minutes=50),
                    read_at=moment - timedelta(hours=1, minutes=48),
                ),
                ConnectMessage(
                    conversation_id=c1.id,
                    sender_role="volunteer",
                    body_encrypted=encrypt_secret("Demo data: fictional — I am here to listen at your pace. You do not need to share your real name."),
                    sent_at=moment - timedelta(hours=1, minutes=45),
                    read_at=moment - timedelta(hours=1, minutes=44),
                ),
                ConnectMessage(
                    conversation_id=c2.id,
                    sender_role="seeker",
                    body_encrypted=encrypt_secret("Demo data: fictional — Helping a sister understand general legal aid steps in Ethiopia."),
                    sent_at=moment - timedelta(days=1, minutes=-10),
                    read_at=moment - timedelta(days=1, minutes=-12),
                ),
            ]
        )
        conv_count = 2

    _seed_demo_auth_users(db, created_volunteers, moment)
    db.commit()
    return {"volunteers": len(created_volunteers), "conversations": conv_count}


def _seed_demo_auth_users(db: Session, volunteers: list[Volunteer], moment: datetime) -> None:
    if db.query(ConnectUser).filter(ConnectUser.fictional.is_(True)).count():
        return
    vol_pw_hash = hash_password("TirzahDemo#2026")
    for item, vol in zip(_DEMO_VOLUNTEERS, volunteers):
        db.add(
            ConnectUser(
                role="volunteer",
                email_or_phone=_demo_email(item["demo_token"]),
                password_hash=vol_pw_hash,
                mfa_secret_encrypted=encrypt_secret(generate_totp_secret()),
                status=vol.status,
                last_verified_at=vol.last_verified_at,
                volunteer_id=vol.id,
                fictional=True,
                created_at=moment,
            )
        )
    db.add(
        ConnectUser(
            role="admin",
            email_or_phone="admin@demo.tirzah.local",
            password_hash=hash_password("TirzahAdmin#2026"),
            mfa_secret_encrypted=encrypt_secret(generate_totp_secret()),
            status="approved",
            last_verified_at=moment,
            volunteer_id=None,
            fictional=True,
            created_at=moment,
        )
    )
    db.commit()
