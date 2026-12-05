"""TIRZAH Connect v2 core service: matching, consent contact reveal, encrypted chat & safeguarding."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AuditLog,
    ConnectConversation,
    ConnectMessage,
    ConnectReport,
    ConnectUser,
    ConsentRecord,
    ContactRequest,
    Volunteer,
    VolunteerContact,
)
from app.privacy import audit
from services.connect_auth import generate_totp_secret, hash_password
from services.connect_crypto import decrypt_secret, encrypt_secret, hash_volunteer_token, mint_volunteer_token
from services.legal_kb import assess_chat_safety

ALLOWED_NEEDS = {
    "emotional_support",
    "legal_information",
    "online_abuse",
    "accompaniment",
    "helping_someone",
}
ALLOWED_LANGUAGES = {"am", "om", "en"}
ALLOWED_CHANNELS = {"in_app_chat", "phone", "telegram", "sms"}
ALLOWED_ROLES = {"counsellor", "peer_supporter", "legal_aid", "community_idir"}
ALLOWED_SHARED_FIELDS = {"alias", "need", "language", "for_minor"}
REPORT_REASONS = {"safety", "harassment", "profanity", "boundary_violation", "spam", "other"}

HONEST_LIMITATIONS = (
    "TIRZAH Connect does not guarantee response times, legal or medical outcomes, "
    "or end-to-end encryption on Telegram, phone calls, or SMS."
)
SAFE_DEVICE_NOTE = "Use a safe device and number. Quick exit is available."
MINOR_SAFEGUARDING_NOTICE = (
    "Safeguarding notice: Because this request may involve someone under 18, "
    "TIRZAH matches only volunteers flagged as safeguarding-trained, suppresses "
    "instant contact sharing, and does not require any personal details."
)

_IMAGE_UPLOAD_HINT = re.compile(r"(data:image/|data:video/|base64,)", re.IGNORECASE)
_PROFANITY_CHECK = re.compile(r"\b(fuck|bitch|slut|whore|kill yourself)\b", re.IGNORECASE)
_DIGITS = re.compile(r"\d{7,}")
_VERIFICATION_WINDOW = timedelta(days=90)
_RATE_WINDOW = timedelta(seconds=60)
_MSG_RATE_BUCKETS: dict[str, list[datetime]] = {}
MAX_MESSAGES_PER_MIN = 30


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _log_audit(db: Session, *, actor: str, action: str, target_id: str) -> None:
    """Record a metadata-only audit entry with zero message content."""
    clean_target = "".join(c if c.isalnum() or c in "-_:" else "_" for c in str(target_id))[:40]
    db.add(
        AuditLog(
            actor=actor[:40],
            action=action[:40],
            record_reference=clean_target,
            timestamp=_now(),
        )
    )
    audit(f"connect_{action}"[:40], status="ok")


def is_volunteer_active(vol: Volunteer, *, now: datetime | None = None) -> bool:
    """True only when approved, non-offline, and within 90-day verification window."""
    moment = _as_utc(now or _now())
    if vol.status != "approved":
        return False
    if vol.availability == "offline":
        return False
    expires = _as_utc(vol.verification_expires_at)
    if expires is None and vol.last_verified_at is not None:
        expires = _as_utc(vol.last_verified_at) + _VERIFICATION_WINDOW
    if expires is None or expires <= moment:
        return False
    return True


def public_volunteer_card(vol: Volunteer, *, now: datetime | None = None) -> dict:
    """Serialize safe public volunteer card — NEVER exposes contact numbers/handles."""
    verified_dt = _as_utc(vol.last_verified_at)
    expires_dt = _as_utc(vol.verification_expires_at)
    return {
        "id": vol.id,
        "alias": vol.alias,
        "role": vol.role,
        "languages": list(vol.languages or []),
        "specialties": list(vol.specialties or []),
        "channels": list(vol.channels or []),
        "bio": vol.bio,
        "availability": vol.availability,
        "availability_hours": vol.availability_hours,
        "verified": vol.status == "approved" and is_volunteer_active(vol, now=now),
        "last_verified_at": verified_dt.isoformat() if verified_dt else None,
        "verification_expires_at": expires_dt.isoformat() if expires_dt else None,
        "instant_share": bool(vol.instant_share),
        "safeguarding_trained": bool(vol.safeguarding_trained),
        "fictional": bool(vol.fictional),
        "demo_label": "Demo data: fictional" if vol.fictional else None,
    }


def list_volunteers(
    db: Session,
    *,
    need: str | None = None,
    language: str | None = None,
    channel: str | None = None,
    for_minor: bool = False,
    now: datetime | None = None,
) -> dict:
    """List approved, non-expired, available volunteers matching optional filters."""
    moment = now or _now()
    rows = db.query(Volunteer).order_by(Volunteer.id).all()
    active: list[Volunteer] = []
    for row in rows:
        if not is_volunteer_active(row, now=moment):
            continue
        if for_minor and not row.safeguarding_trained:
            continue
        if need and need not in (row.specialties or []):
            continue
        if language and language not in (row.languages or []):
            continue
        if channel and channel not in (row.channels or []):
            continue
        active.append(row)

    cards = [public_volunteer_card(row, now=moment) for row in active]
    return {
        "volunteers": cards,
        "for_minor": for_minor,
        "safeguarding_notice": MINOR_SAFEGUARDING_NOTICE if for_minor else None,
        "safeguarding_review_hook": settings.safeguarding_review_hook or "configurable_legal_review_hook",
        "limitations": HONEST_LIMITATIONS,
    }


def match_volunteers(
    db: Session,
    *,
    need: str,
    language: str,
    channel: str,
    for_minor: bool = False,
    limit: int = 3,
    now: datetime | None = None,
) -> dict:
    """Rank best-fit approved, non-expired volunteers without exposing everyone."""
    moment = now or _now()
    rows = db.query(Volunteer).all()
    scored: list[tuple[int, Volunteer]] = []
    for row in rows:
        if not is_volunteer_active(row, now=moment):
            continue
        if for_minor and not row.safeguarding_trained:
            continue
        score = 0
        if need and need in (row.specialties or []):
            score += 4
        if language and language in (row.languages or []):
            score += 3
        if channel and channel in (row.channels or []):
            score += 2
        if row.availability == "available":
            score += 2
        elif row.availability == "limited":
            score += 1
        if for_minor and row.safeguarding_trained:
            score += 3
        if score >= 3 or (for_minor and row.safeguarding_trained):
            scored.append((score, row))

    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    best = [public_volunteer_card(vol, now=moment) for _, vol in scored[:limit]]
    return {
        "matches": best,
        "for_minor": for_minor,
        "safeguarding_notice": MINOR_SAFEGUARDING_NOTICE if for_minor else None,
        "safeguarding_review_hook": settings.safeguarding_review_hook or "configurable_legal_review_hook",
        "limitations": HONEST_LIMITATIONS,
    }


def create_contact_request(
    db: Session,
    *,
    seeker_session_id: str,
    volunteer_id: int,
    need: str = "",
    preferred_language: str = "en",
    preferred_channel: str = "in_app_chat",
    shared_fields: list[str] | None = None,
    note: str = "",
    for_minor: bool = False,
    consent_confirmed: bool = False,
) -> dict:
    if not consent_confirmed:
        raise ValueError("consent_required")
    vol = db.get(Volunteer, volunteer_id)
    if vol is None or not is_volunteer_active(vol):
        raise LookupError("volunteer_unavailable")
    if for_minor and not vol.safeguarding_trained:
        raise PermissionError("minor_safeguarding_required")

    clean_fields = [f for f in (shared_fields or ["need", "language"]) if f in ALLOWED_SHARED_FIELDS]
    clean_note = "" if for_minor else (note or "").strip()[:280]
    if clean_note and _IMAGE_UPLOAD_HINT.search(clean_note):
        raise ValueError("uploads_not_accepted")

    moment = _now()
    consent = ConsentRecord(
        channel="web",
        scope="connect_contact_reveal",
        purpose="seeker_confirmed_contact_request",
        granted_at=moment,
    )
    db.add(consent)
    db.flush()

    # Safety rule: instant_share is NEVER honored on under-18 / minor sessions.
    instant = bool(vol.instant_share) and not for_minor and vol.availability == "available"
    status = "revealed" if instant else "pending"
    req = ContactRequest(
        seeker_session_id=seeker_session_id,
        volunteer_id=vol.id,
        need=need[:48],
        preferred_language=preferred_language[:16],
        preferred_channel=preferred_channel[:24],
        status=status,
        shared_fields=clean_fields,
        note=clean_note,
        for_minor=for_minor,
        consent_id=consent.id,
        revealed_at=moment if instant else None,
        created_at=moment,
    )
    db.add(req)
    _log_audit(db, actor="seeker", action="contact_requested", target_id=req.id)
    if instant:
        _log_audit(db, actor="seeker", action="contact_instant_reveal", target_id=req.id)
    db.commit()

    return {
        "id": req.id,
        "volunteer_id": req.volunteer_id,
        "volunteer_alias": vol.alias,
        "status": req.status,
        "instant_share_available": instant,
        "for_minor": req.for_minor,
        "safeguarding_notice": MINOR_SAFEGUARDING_NOTICE if for_minor else None,
        "consent_id": req.consent_id,
        "shared_fields": req.shared_fields,
        "safety_note": SAFE_DEVICE_NOTE,
    }


def respond_contact_request(
    db: Session,
    *,
    volunteer: Volunteer,
    request_id: str,
    accept: bool,
) -> dict:
    req = db.get(ContactRequest, request_id)
    if req is None or req.volunteer_id != volunteer.id:
        raise LookupError("request_not_found")
    if req.status not in {"pending", "accepted", "revealed"}:
        raise ValueError("invalid_state")
    req.status = "accepted" if accept else "declined"
    _log_audit(db, actor=f"vol_{volunteer.id}", action="request_accepted" if accept else "request_declined", target_id=req.id)
    db.commit()
    return {
        "id": req.id,
        "status": req.status,
        "volunteer_id": req.volunteer_id,
    }


def reveal_contact_details(
    db: Session,
    *,
    request_id: str,
    seeker_session_id: str,
) -> dict:
    """Return decrypted shareable volunteer channels strictly after consent + acceptance/instant_share."""
    req = db.get(ContactRequest, request_id)
    if req is None:
        raise LookupError("request_not_found")
    if req.seeker_session_id != seeker_session_id:
        raise PermissionError("forbidden")
    if not req.consent_id:
        raise PermissionError("consent_required")
    consent = db.get(ConsentRecord, req.consent_id)
    if consent is None or consent.revoked_at is not None:
        raise PermissionError("consent_revoked")
    if req.status not in {"accepted", "revealed"}:
        raise PermissionError("awaiting_volunteer_acceptance")

    vol = db.get(Volunteer, req.volunteer_id)
    if vol is None or not is_volunteer_active(vol):
        raise LookupError("volunteer_unavailable")

    contact_rows = (
        db.query(VolunteerContact)
        .filter(VolunteerContact.volunteer_id == vol.id, VolunteerContact.shareable.is_(True))
        .all()
    )
    contacts = [
        {"channel": item.channel, "value": decrypt_secret(item.value_encrypted)}
        for item in contact_rows
        if item.value_encrypted
    ]
    if req.status == "accepted":
        req.status = "revealed"
    if req.revealed_at is None:
        req.revealed_at = _now()
    _log_audit(db, actor="seeker", action="contact_revealed", target_id=req.id)
    db.commit()

    return {
        "request_id": req.id,
        "volunteer_id": vol.id,
        "volunteer_alias": vol.alias,
        "role": vol.role,
        "status": req.status,
        "contacts": contacts,
        "safety_note": SAFE_DEVICE_NOTE,
        "limitations": HONEST_LIMITATIONS,
        "fictional": vol.fictional,
    }


def create_conversation(
    db: Session,
    *,
    seeker_session_id: str,
    volunteer_id: int,
    seeker_alias: str = "",
    for_minor: bool = False,
    owner_key: str | None = None,
) -> dict:
    vol = db.get(Volunteer, volunteer_id)
    if vol is None or not is_volunteer_active(vol):
        raise LookupError("volunteer_unavailable")
    if for_minor and not vol.safeguarding_trained:
        raise PermissionError("minor_safeguarding_required")

    clean_alias = (seeker_alias or "").strip()[:60] or "Seeker"
    if _DIGITS.search(clean_alias):
        clean_alias = "Seeker"

    effective_owner = (owner_key or seeker_session_id).strip()
    existing = (
        db.query(ConnectConversation)
        .filter(
            (ConnectConversation.seeker_session_id == seeker_session_id)
            | (ConnectConversation.owner_key == effective_owner),
            ConnectConversation.volunteer_id == vol.id,
            ConnectConversation.status == "active",
        )
        .first()
    )
    if existing is not None:
        return serialize_conversation(db, existing)

    conv = ConnectConversation(
        seeker_session_id=seeker_session_id,
        owner_key=effective_owner,
        volunteer_id=vol.id,
        seeker_alias=clean_alias,
        for_minor=for_minor,
        crisis_flagged=False,
        status="active",
        fictional=bool(vol.fictional),
        created_at=_now(),
    )
    db.add(conv)
    _log_audit(db, actor="seeker", action="conversation_started", target_id=conv.id)
    db.commit()
    return serialize_conversation(db, conv)


def serialize_conversation(db: Session, conv: ConnectConversation) -> dict:
    vol = db.get(Volunteer, conv.volunteer_id)
    return {
        "id": conv.id,
        "volunteer_id": conv.volunteer_id,
        "volunteer_alias": vol.alias if vol else "Volunteer",
        "volunteer_role": vol.role if vol else "",
        "seeker_alias": conv.seeker_alias,
        "status": conv.status,
        "for_minor": bool(conv.for_minor),
        "crisis_flagged": bool(conv.crisis_flagged),
        "safeguarding_notice": MINOR_SAFEGUARDING_NOTICE if conv.for_minor else None,
        "fictional": bool(conv.fictional),
        "created_at": _as_utc(conv.created_at).isoformat(),
        "ended_at": _as_utc(conv.ended_at).isoformat() if conv.ended_at else None,
        "delete_after": _as_utc(conv.delete_after).isoformat() if conv.delete_after else None,
        "limitations": HONEST_LIMITATIONS,
    }


def authorize_conversation_actor(
    db: Session,
    *,
    conversation_id: str,
    seeker_session_id: str | None = None,
    seeker_owner_key: str | None = None,
    volunteer_token: str | None = None,
    auth_volunteer_id: int | None = None,
) -> tuple[ConnectConversation, str]:
    conv = db.get(ConnectConversation, conversation_id)
    if conv is None:
        raise LookupError("conversation_not_found")
    if auth_volunteer_id is not None and conv.volunteer_id == auth_volunteer_id:
        vol = db.get(Volunteer, auth_volunteer_id)
        if vol is not None and vol.status == "approved":
            return conv, "volunteer"
    if volunteer_token:
        vol = volunteer_from_token(db, volunteer_token)
        if vol is not None and vol.id == conv.volunteer_id and vol.status == "approved":
            return conv, "volunteer"
    if seeker_owner_key and conv.owner_key and conv.owner_key == seeker_owner_key:
        return conv, "seeker"
    if seeker_session_id and conv.seeker_session_id == seeker_session_id:
        return conv, "seeker"
    raise PermissionError("forbidden")


def list_conversation_messages(
    db: Session,
    *,
    conversation_id: str,
    seeker_session_id: str | None = None,
    seeker_owner_key: str | None = None,
    volunteer_token: str | None = None,
    auth_volunteer_id: int | None = None,
) -> dict:
    conv, actor_role = authorize_conversation_actor(
        db,
        conversation_id=conversation_id,
        seeker_session_id=seeker_session_id,
        seeker_owner_key=seeker_owner_key,
        volunteer_token=volunteer_token,
        auth_volunteer_id=auth_volunteer_id,
    )
    rows = (
        db.query(ConnectMessage)
        .filter(ConnectMessage.conversation_id == conv.id)
        .order_by(ConnectMessage.sent_at.asc(), ConnectMessage.id.asc())
        .all()
    )
    moment = _now()
    other_role = "volunteer" if actor_role == "seeker" else "seeker"
    changed = False
    for msg in rows:
        if msg.sender_role == other_role and msg.read_at is None:
            msg.read_at = moment
            changed = True
    if changed:
        db.commit()

    return {
        "conversation": serialize_conversation(db, conv),
        "actor_role": actor_role,
        "messages": [
            {
                "id": msg.id,
                "conversation_id": msg.conversation_id,
                "sender_role": msg.sender_role,
                "body": decrypt_secret(msg.body_encrypted),
                "sent_at": _as_utc(msg.sent_at).isoformat(),
                "read_at": _as_utc(msg.read_at).isoformat() if msg.read_at else None,
            }
            for msg in rows
        ],
    }


def _check_rate_limit(key: str) -> None:
    now = _now()
    recent = [ts for ts in _MSG_RATE_BUCKETS.get(key, []) if now - ts <= _RATE_WINDOW]
    if len(recent) >= MAX_MESSAGES_PER_MIN:
        raise PermissionError("rate_limited")
    recent.append(now)
    _MSG_RATE_BUCKETS[key] = recent


def send_chat_message(
    db: Session,
    *,
    conversation_id: str,
    body: str,
    seeker_session_id: str | None = None,
    seeker_owner_key: str | None = None,
    volunteer_token: str | None = None,
    auth_volunteer_id: int | None = None,
) -> dict:
    conv, sender_role = authorize_conversation_actor(
        db,
        conversation_id=conversation_id,
        seeker_session_id=seeker_session_id,
        seeker_owner_key=seeker_owner_key,
        volunteer_token=volunteer_token,
        auth_volunteer_id=auth_volunteer_id,
    )
    if conv.status in {"frozen", "ended", "blocked"}:
        raise PermissionError(f"conversation_{conv.status}")

    trimmed = (body or "").strip()
    if not trimmed:
        raise ValueError("empty_message")
    if len(trimmed) > 1000:
        raise ValueError("message_too_long")
    if _IMAGE_UPLOAD_HINT.search(trimmed):
        raise ValueError("uploads_not_accepted")

    _check_rate_limit(f"{conv.id}:{sender_role}")

    crisis_type = assess_chat_safety(trimmed) if sender_role == "seeker" else None
    profanity = bool(_PROFANITY_CHECK.search(trimmed))
    if crisis_type:
        conv.crisis_flagged = True

    moment = _now()
    msg = ConnectMessage(
        conversation_id=conv.id,
        sender_role=sender_role,
        body_encrypted=encrypt_secret(trimmed),
        sent_at=moment,
    )
    db.add(msg)
    db.flush()
    _log_audit(db, actor=sender_role, action="message_sent", target_id=conv.id)
    db.commit()

    crisis_guidance = None
    volunteer_prompt = None
    if crisis_type:
        crisis_guidance = (
            "If there is immediate danger, call Ethiopian Emergency Police (991) or go to a trusted place. "
            "TIRZAH does not diagnose and is not an emergency service."
        )
        volunteer_prompt = (
            "Safety alert: Crisis keywords appeared in the message. Offer calm emergency options (991) "
            "without diagnosing or requesting identifying details."
        )

    return {
        "message": {
            "id": msg.id,
            "conversation_id": conv.id,
            "sender_role": sender_role,
            "body": trimmed,
            "sent_at": moment.isoformat(),
            "read_at": None,
        },
        "crisis_alert": crisis_type,
        "crisis_guidance": crisis_guidance,
        "volunteer_prompt": volunteer_prompt,
        "profanity_flagged": profanity,
    }


def end_conversation(
    db: Session,
    *,
    conversation_id: str,
    seeker_session_id: str | None = None,
    seeker_owner_key: str | None = None,
    volunteer_token: str | None = None,
    auth_volunteer_id: int | None = None,
    block_volunteer: bool = False,
) -> dict:
    conv, actor_role = authorize_conversation_actor(
        db,
        conversation_id=conversation_id,
        seeker_session_id=seeker_session_id,
        seeker_owner_key=seeker_owner_key,
        volunteer_token=volunteer_token,
        auth_volunteer_id=auth_volunteer_id,
    )
    moment = _now()
    conv.status = "blocked" if (block_volunteer and actor_role == "seeker") else "ended"
    conv.ended_at = moment
    conv.delete_after = moment + timedelta(days=settings.connect_retention_days)
    _log_audit(db, actor=actor_role, action="conversation_blocked" if block_volunteer else "conversation_ended", target_id=conv.id)
    db.commit()
    return serialize_conversation(db, conv)


def delete_conversation(
    db: Session,
    *,
    conversation_id: str,
    seeker_session_id: str,
    seeker_owner_key: str | None = None,
) -> bool:
    conv, actor_role = authorize_conversation_actor(
        db,
        conversation_id=conversation_id,
        seeker_session_id=seeker_session_id,
        seeker_owner_key=seeker_owner_key,
    )
    if actor_role != "seeker":
        raise PermissionError("forbidden")
    db.query(ConnectMessage).filter(ConnectMessage.conversation_id == conv.id).delete(synchronize_session=False)
    db.delete(conv)
    _log_audit(db, actor="seeker", action="conversation_deleted", target_id=conversation_id)
    db.commit()
    return True


def create_safety_report(
    db: Session,
    *,
    session_id: str,
    reason: str,
    conversation_id: str | None = None,
    volunteer_id: int | None = None,
    details: str = "",
) -> dict:
    if reason not in REPORT_REASONS:
        raise ValueError("invalid_reason")
    if not conversation_id and volunteer_id is None:
        raise ValueError("target_required")
    row = ConnectReport(
        session_id=session_id,
        conversation_id=conversation_id,
        volunteer_id=volunteer_id,
        reason=reason,
        details=(details or "").strip()[:280],
        status="open",
        created_at=_now(),
    )
    db.add(row)
    db.flush()
    _log_audit(db, actor="seeker", action="safety_report_filed", target_id=conversation_id or str(volunteer_id))
    db.commit()
    return {"id": row.id, "status": row.status, "reason": row.reason}


def register_volunteer(
    db: Session,
    *,
    alias: str,
    role: str,
    languages: list[str],
    specialties: list[str],
    bio: str,
    organization_ref: str,
    availability_hours: str,
    contacts: dict[str, str],
    shareable_channels: list[str],
    safeguarding_trained: bool,
    conduct_agreed: bool,
    confidentiality_agreed: bool,
    email_or_phone: str = "",
    password: str = "",
) -> dict:
    if not conduct_agreed or not confidentiality_agreed:
        raise ValueError("agreements_required")
    if role not in ALLOWED_ROLES:
        raise ValueError("invalid_role")
    clean_langs = [l for l in languages if l in ALLOWED_LANGUAGES]
    clean_specs = [s for s in specialties if s in ALLOWED_NEEDS]
    if not clean_langs or not clean_specs:
        raise ValueError("languages_and_specialties_required")

    pw_hash = ""
    totp_secret = ""
    ident = (email_or_phone or "").strip().casefold()
    if ident or password:
        if not ident or len(password or "") < 10:
            raise ValueError("password_too_short")
        if db.query(ConnectUser).filter(ConnectUser.email_or_phone == ident).first() is not None:
            raise ValueError("account_exists")
        pw_hash = hash_password(password)
        totp_secret = generate_totp_secret()

    raw_token, tok_hash = mint_volunteer_token()
    channels = ["in_app_chat"] + [ch for ch in contacts if ch in {"phone", "telegram", "sms"} and contacts[ch].strip()]
    vol = Volunteer(
        alias=alias.strip()[:120],
        role=role,
        languages=clean_langs,
        specialties=clean_specs,
        channels=list(dict.fromkeys(channels)),
        bio=bio.strip()[:400],
        organization_ref=organization_ref.strip()[:160],
        availability_hours=availability_hours.strip()[:120],
        status="pending",
        availability="available",
        instant_share=False,
        safeguarding_trained=bool(safeguarding_trained),
        conduct_agreed=True,
        confidentiality_agreed=True,
        token_hash=tok_hash,
        fictional=False,
        created_at=_now(),
    )
    db.add(vol)
    db.flush()

    if ident and pw_hash:
        db.add(
            ConnectUser(
                role="volunteer",
                email_or_phone=ident,
                password_hash=pw_hash,
                mfa_secret_encrypted=encrypt_secret(totp_secret),
                status="pending",
                volunteer_id=vol.id,
                fictional=False,
                created_at=_now(),
            )
        )

    share_set = set(shareable_channels or [])
    for ch in ("phone", "telegram", "sms"):
        val = (contacts.get(ch) or "").strip()
        if val:
            db.add(
                VolunteerContact(
                    volunteer_id=vol.id,
                    channel=ch,
                    value_encrypted=encrypt_secret(val),
                    shareable=(ch in share_set),
                )
            )
    _log_audit(db, actor=f"vol_{vol.id}", action="volunteer_registered", target_id=str(vol.id))
    db.commit()
    return {
        "volunteer": public_volunteer_card(vol),
        "status": vol.status,
        "volunteer_token": raw_token,
        "totp_secret": totp_secret or None,
    }


def volunteer_from_token(db: Session, token: str) -> Volunteer | None:
    cleaned = (token or "").strip()
    if not cleaned:
        return None
    target_hash = hash_volunteer_token(cleaned)
    return db.query(Volunteer).filter(Volunteer.token_hash == target_hash).first()


def get_volunteer_dashboard(db: Session, vol: Volunteer) -> dict:
    requests = (
        db.query(ContactRequest)
        .filter(ContactRequest.volunteer_id == vol.id)
        .order_by(ContactRequest.created_at.desc())
        .limit(25)
        .all()
    )
    conversations = (
        db.query(ConnectConversation)
        .filter(ConnectConversation.volunteer_id == vol.id, ConnectConversation.status != "blocked")
        .order_by(ConnectConversation.created_at.desc())
        .limit(25)
        .all()
    )
    contacts = db.query(VolunteerContact).filter(VolunteerContact.volunteer_id == vol.id).all()
    return {
        "profile": {
            **public_volunteer_card(vol),
            "status": vol.status,
            "organization_ref": vol.organization_ref,
            "contacts": [
                {
                    "id": c.id,
                    "channel": c.channel,
                    "value": decrypt_secret(c.value_encrypted),
                    "shareable": bool(c.shareable),
                }
                for c in contacts
            ],
        },
        "requests": [
            {
                "id": r.id,
                "status": r.status,
                "need": r.need if "need" in (r.shared_fields or []) else "",
                "preferred_language": r.preferred_language if "language" in (r.shared_fields or []) else "",
                "preferred_channel": r.preferred_channel,
                "note": "" if r.for_minor else r.note,
                "for_minor": bool(r.for_minor),
                "created_at": _as_utc(r.created_at).isoformat(),
            }
            for r in requests
        ],
        "conversations": [serialize_conversation(db, c) for c in conversations],
    }


def update_volunteer_settings(
    db: Session,
    vol: Volunteer,
    *,
    availability: str | None = None,
    instant_share: bool | None = None,
    shareable_channels: dict[str, bool] | None = None,
) -> dict:
    if availability is not None:
        if availability not in {"available", "limited", "offline"}:
            raise ValueError("invalid_availability")
        vol.availability = availability
    if instant_share is not None:
        vol.instant_share = bool(instant_share)
    if shareable_channels is not None:
        contacts = db.query(VolunteerContact).filter(VolunteerContact.volunteer_id == vol.id).all()
        for c in contacts:
            if c.channel in shareable_channels:
                c.shareable = bool(shareable_channels[c.channel])
    _log_audit(db, actor=f"vol_{vol.id}", action="volunteer_updated", target_id=str(vol.id))
    db.commit()
    return get_volunteer_dashboard(db, vol)


def admin_list_volunteers_and_reports(db: Session) -> dict:
    moment = _now()
    vols = db.query(Volunteer).order_by(Volunteer.id).all()
    reports = (
        db.query(ConnectReport)
        .filter(ConnectReport.volunteer_id.is_not(None) | ConnectReport.conversation_id.is_not(None))
        .order_by(ConnectReport.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "volunteers": [
            {
                **public_volunteer_card(v, now=moment),
                "status": v.status,
                "organization_ref": v.organization_ref,
                "expired": not is_volunteer_active(v, now=moment) and v.status == "approved",
            }
            for v in vols
        ],
        "reports": [
            {
                "id": r.id,
                "conversation_id": r.conversation_id,
                "volunteer_id": r.volunteer_id,
                "reason": r.reason,
                "details": r.details,
                "status": r.status,
                "created_at": _as_utc(r.created_at).isoformat(),
            }
            for r in reports
        ],
    }


def admin_decide_volunteer(
    db: Session,
    *,
    volunteer_id: int,
    action: str,
    safeguarding_trained: bool | None = None,
    reviewer: str = "admin",
) -> dict:
    vol = db.get(Volunteer, volunteer_id)
    if vol is None:
        raise LookupError("volunteer_not_found")
    moment = _now()
    if action in {"approve", "reverify"}:
        vol.status = "approved"
        vol.last_verified_at = moment
        vol.verification_expires_at = moment + _VERIFICATION_WINDOW
    elif action in {"suspend", "reject"}:
        vol.status = "suspended"
        vol.availability = "offline"
    else:
        raise ValueError("invalid_action")
    if safeguarding_trained is not None:
        vol.safeguarding_trained = bool(safeguarding_trained)

    linked_users = db.query(ConnectUser).filter(ConnectUser.volunteer_id == vol.id).all()
    for u in linked_users:
        u.status = vol.status
        if vol.status == "approved":
            u.last_verified_at = moment

    _log_audit(db, actor=reviewer, action=f"admin_{action}", target_id=str(vol.id))
    db.commit()
    return {
        **public_volunteer_card(vol, now=moment),
        "status": vol.status,
    }


def admin_freeze_conversation(db: Session, *, conversation_id: str, reviewer: str = "admin") -> dict:
    conv = db.get(ConnectConversation, conversation_id)
    if conv is None:
        raise LookupError("conversation_not_found")
    conv.status = "frozen"
    _log_audit(db, actor=reviewer, action="conversation_frozen", target_id=conv.id)
    db.commit()
    return serialize_conversation(db, conv)


def purge_connect_conversations(db: Session, moment: datetime | None = None) -> int:
    """Auto-delete Connect v2 conversations (and messages via cascade) past delete_after."""
    now = moment or _now()
    expired = (
        db.query(ConnectConversation.id)
        .filter(ConnectConversation.delete_after.is_not(None), ConnectConversation.delete_after <= now)
        .all()
    )
    ids = [row[0] for row in expired]
    if not ids:
        return 0
    db.query(ConnectMessage).filter(ConnectMessage.conversation_id.in_(ids)).delete(synchronize_session=False)
    removed = (
        db.query(ConnectConversation)
        .filter(ConnectConversation.id.in_(ids))
        .delete(synchronize_session=False)
    )
    return removed
