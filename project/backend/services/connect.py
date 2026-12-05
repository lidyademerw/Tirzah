"""TIRZAH Connect: public fictional profiles and moderated requests.

Survivors do not get an account. A supporter cannot list sessions.
Documents are not accepted. An application stays pending until a desk
reviewer approves it. Volunteers cannot receive legal-info requests.
"""

import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import BACKEND, settings
from app.models import (
    AuditLog,
    ConnectApplication,
    ConnectOrganization,
    ConnectReport,
    ConnectRequestRow,
    ConnectSupporter,
    new_scoped_id,
)
from app.privacy import audit, scrub
from app.repo import get_active

CATEGORIES = ("mental_health", "legal", "organization", "volunteer")
LEVELS = ("none", "identity", "credentials", "organization", "training")
AVAILABILITY = ("weekdays", "evenings", "limited")
SUPPORT_TYPES = ("listening", "information", "referral_intro")
REASONS = ("safety", "spam", "other")
_DIGITS = re.compile(r"\d{6,}")
_EMAIL = re.compile(r"^[\w.+-]+@[\w.-]+\.\w+$")
_PHONE = re.compile(r"^\+?[0-9][0-9\s-]{6,18}$")

_TOKENS: dict[str, dict] = {}
_HITS: dict[str, list[datetime]] = {}
_DEMO_HASH = ""
_SEED = BACKEND / "data" / "connect_seed.json"


def seed_connect(db: Session) -> None:
    """Insert the fictional directory once. Real names are not in the file."""
    global _DEMO_HASH
    raw = json.loads(_SEED.read_text(encoding="utf-8"))
    if raw.get("fictional") is not True:
        raise RuntimeError("connect seed")
    pass_hash = _hash(raw["demo_pass"])
    _DEMO_HASH = pass_hash
    if db.query(ConnectSupporter).filter(ConnectSupporter.fictional.is_(True)).count():
        return
    orgs = {}
    for item in raw["organizations"]:
        row = ConnectOrganization(
            display_name=item["display_name"],
            summary=item["summary"],
            area_code=item["area_code"],
            languages_json=json.dumps(item["languages"]),
            support_areas_json=json.dumps(item["support_areas"]),
            status="active",
            fictional=True,
        )
        db.add(row)
        db.flush()
        orgs[item["key"]] = row.id
    for item in raw["supporters"]:
        category = item["category"]
        listening = bool(item["allow_listening"]) and category != "legal"
        legal = bool(item["allow_legal_info"]) and category == "legal"
        if category == "volunteer":
            listening, legal = True, False
        db.add(
            ConnectSupporter(
                organization_id=orgs.get(item["organization"]) if item["organization"] else None,
                display_name=item["display_name"],
                category=category,
                role_title=item["role_title"],
                verification_level=item["verification_level"],
                verification_status="approved",
                qualifications=item["qualifications"],
                languages_json=json.dumps(item["languages"]),
                support_areas_json=json.dumps(item["support_areas"]),
                availability=item["availability"],
                pass_hash=pass_hash,
                allow_listening=listening,
                allow_legal_info=legal,
                fictional=True,
                suspended=False,
            )
        )
    db.commit()


def list_public(db: Session, category: str | None, query: str | None) -> list[dict]:
    rows = (
        db.query(ConnectSupporter)
        .filter(
            ConnectSupporter.verification_status == "approved",
            ConnectSupporter.suspended.is_(False),
            ConnectSupporter.availability != "unavailable",
        )
        .all()
    )
    needle = (query or "").casefold().strip()
    found = []
    for row in rows:
        if category and row.category != category:
            continue
        if needle and needle not in row.display_name.casefold() and needle not in row.role_title.casefold():
            continue
        found.append(public_profile(db, row))
    found.sort(key=lambda item: item["display_name"])
    return found


def public_profile(db: Session, row: ConnectSupporter) -> dict:
    org = db.get(ConnectOrganization, row.organization_id) if row.organization_id else None
    return {
        "id": row.id,
        "display_name": row.display_name,
        "role_title": row.role_title,
        "category": row.category,
        "organization": org.display_name if org and org.status == "active" else "",
        "verification_level": row.verification_level,
        "qualifications": row.qualifications,
        "languages": json.loads(row.languages_json or "[]"),
        "support_areas": json.loads(row.support_areas_json or "[]"),
        "availability": row.availability,
        "contact_methods": ["request_only"],
        "fictional": row.fictional,
        "volunteer_limit": row.category == "volunteer",
    }


def submit_application(db: Session, payload: dict) -> dict:
    _check_summary(payload["summary"])
    if payload["category"] not in CATEGORIES or payload["verification_type"] not in LEVELS:
        raise ValueError("code")
    if payload["category"] == "volunteer" and payload["verification_type"] == "credentials":
        raise ValueError("volunteer")
    row = ConnectApplication(
        display_name=payload["display_name"][:160],
        category=payload["category"],
        role_title=payload["role_title"][:120],
        organization_name=payload.get("organization_name", "")[:160],
        verification_type=payload["verification_type"],
        summary=payload["summary"][:400],
        languages_json=json.dumps(_codes(payload.get("languages") or [])),
        support_areas_json=json.dumps(_areas(payload.get("support_areas") or [])),
        availability=payload.get("availability") or "limited",
        status="pending",
        created_at=_now(),
    )
    if row.availability not in AVAILABILITY:
        raise ValueError("availability")
    db.add(row)
    db.commit()
    audit("connect_apply", status="pending")
    return {"id": row.id, "status": "pending"}


def preview_or_create_request(db: Session, payload: dict) -> dict:
    if payload["for_minor"]:
        audit("connect_request", status="minor")
        raise PermissionError("minor")
    supporter = db.get(ConnectSupporter, payload["supporter_id"])
    if (
        supporter is None
        or supporter.suspended
        or supporter.verification_status != "approved"
        or supporter.availability == "unavailable"
    ):
        raise ValueError("supporter")
    if not _allows(supporter, payload["support_type"]):
        raise ValueError("type")
    note = _clean_note(payload.get("note") or "")
    kind, value = _contact(payload.get("contact_kind") or "none", payload.get("contact_value") or "")
    preview = {
        "supporter_id": supporter.id,
        "support_type": payload["support_type"],
        "note": note,
        "contact_kind": kind,
        "contact_shared": bool(value),
        "status": "preview",
    }
    if not payload["confirmed"]:
        return preview
    session = get_active(db, payload["session_id"])
    if session is None:
        raise ValueError("session")
    _limit(payload["session_id"])
    row = ConnectRequestRow(
        id=new_scoped_id(),
        session_id=session.id,
        supporter_id=supporter.id,
        support_type=payload["support_type"],
        note=note,
        contact_kind=kind,
        contact_value=value,
        status="pending",
        user_id=payload.get("user_id"),
        created_at=_now(),
        expires_at=_now() + timedelta(hours=72),
    )
    db.add(row)
    db.commit()
    audit("connect_request", status="pending")
    preview["id"] = row.id
    preview["status"] = "pending"
    return preview


def withdraw_request(db: Session, request_id: str, session_id: str) -> dict:
    row = db.get(ConnectRequestRow, request_id)
    if row is None or row.session_id != session_id:
        raise ValueError("request")
    if row.status != "pending":
        raise ValueError("status")
    row.status = "withdrawn"
    row.contact_value = ""
    row.note = ""
    db.commit()
    audit("connect_request", status="withdrawn")
    return {"id": row.id, "status": "withdrawn"}


def report_supporter(db: Session, session_id: str, supporter_id: int, reason: str) -> dict:
    if reason not in REASONS or get_active(db, session_id) is None:
        raise ValueError("report")
    if db.get(ConnectSupporter, supporter_id) is None:
        raise ValueError("supporter")
    row = ConnectReport(session_id=session_id, supporter_id=supporter_id, reason=reason, status="open", created_at=_now())
    db.add(row)
    db.commit()
    audit("connect_report", status=reason if reason != "other" else "other")
    return {"id": row.id, "status": "open"}


def login_supporter(db: Session, display_name: str, password: str) -> dict:
    row = (
        db.query(ConnectSupporter)
        .filter(ConnectSupporter.display_name == display_name, ConnectSupporter.suspended.is_(False))
        .one_or_none()
    )
    if row is None or not _matches(password, row.pass_hash):
        audit("connect_login", status="rejected")
        raise PermissionError("login")
    token = secrets.token_urlsafe(24)
    _TOKENS[token] = {"role": "supporter", "supporter_id": row.id}
    audit("connect_login", status="ok")
    return {"token": token, "profile": public_profile(db, row)}


def login_admin(password: str) -> dict:
    secret = settings.connect_admin
    if not secret or not hmac.compare_digest(_hash(password), _hash(secret)):
        audit("connect_admin", status="rejected")
        raise PermissionError("login")
    token = secrets.token_urlsafe(24)
    _TOKENS[token] = {"role": "admin", "supporter_id": None}
    audit("connect_admin", status="ok")
    return {"token": token}


def supporter_home(db: Session, token: str) -> dict:
    row = _supporter(db, token)
    requests = db.query(ConnectRequestRow).filter(ConnectRequestRow.supporter_id == row.id).all()
    return {
        "profile": public_profile(db, row),
        "verification_status": row.verification_status,
        "availability": row.availability,
        "requests": [_supporter_request(item) for item in requests],
    }


def set_availability(db: Session, token: str, availability: str) -> dict:
    if availability not in AVAILABILITY:
        raise ValueError("availability")
    row = _supporter(db, token)
    row.availability = availability
    db.commit()
    audit("connect_availability", status="ok")
    return {"availability": row.availability}


def decide_request(db: Session, token: str, request_id: str, accept: bool) -> dict:
    supporter = _supporter(db, token)
    row = db.get(ConnectRequestRow, request_id)
    if row is None or row.supporter_id != supporter.id or row.status != "pending":
        raise ValueError("request")
    row.status = "accepted" if accept else "declined"
    if not accept:
        row.contact_value = ""
        row.note = ""
    _trail(db, "supporter", "connect_request", row.id)
    db.commit()
    audit("connect_request", status=row.status)
    return _supporter_request(row)


def admin_queue(db: Session, token: str) -> dict:
    _admin(token)
    return {
        "applications": [_application_admin(row) for row in db.query(ConnectApplication).all()],
        "supporters": [public_profile(db, row) | {"suspended": row.suspended, "status": row.verification_status} for row in db.query(ConnectSupporter).all()],
        "organizations": [
            {"id": row.id, "display_name": row.display_name, "status": row.status, "fictional": row.fictional}
            for row in db.query(ConnectOrganization).all()
        ],
        "reports": [
            {"id": row.id, "supporter_id": row.supporter_id, "reason": row.reason, "status": row.status}
            for row in db.query(ConnectReport).all()
        ],
        "audit": [
            {"actor": row.actor, "action": row.action, "record_reference": row.record_reference}
            for row in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(20).all()
        ],
    }


def decide_application(db: Session, token: str, application_id: int, approve: bool) -> dict:
    _admin(token)
    row = db.get(ConnectApplication, application_id)
    if row is None or row.status != "pending":
        raise ValueError("application")
    moment = _now()
    row.status = "approved" if approve else "rejected"
    row.reviewer = "desk"
    row.decided_at = moment
    row.retain_until = moment + timedelta(days=7)
    if not approve:
        row.summary = ""
        row.retain_until = moment
    else:
        listening = row.category in {"mental_health", "volunteer"}
        legal = row.category == "legal"
        if row.category == "volunteer":
            listening, legal = True, False
        db.add(
            ConnectSupporter(
                display_name=row.display_name,
                category=row.category,
                role_title=row.role_title,
                verification_level=row.verification_type,
                verification_status="approved",
                qualifications=row.summary,
                languages_json=row.languages_json,
                support_areas_json=row.support_areas_json,
                availability=row.availability,
                pass_hash=_DEMO_HASH,
                allow_listening=listening,
                allow_legal_info=legal,
                fictional=True,
                suspended=False,
            )
        )
    _trail(db, "desk", "connect_review", str(row.id))
    db.commit()
    audit("connect_review", status="approved" if approve else "rejected")
    return {"id": row.id, "status": row.status}


def suspend_supporter(db: Session, token: str, supporter_id: int, suspended: bool) -> dict:
    _admin(token)
    row = db.get(ConnectSupporter, supporter_id)
    if row is None:
        raise ValueError("supporter")
    row.suspended = suspended
    _trail(db, "desk", "connect_suspend", str(row.id))
    db.commit()
    audit("connect_suspend", status="suspended" if suspended else "ok")
    return {"id": row.id, "suspended": row.suspended}


def close_report(db: Session, token: str, report_id: int) -> dict:
    _admin(token)
    row = db.get(ConnectReport, report_id)
    if row is None:
        raise ValueError("report")
    row.status = "reviewed"
    _trail(db, "desk", "connect_report", str(row.id))
    db.commit()
    audit("connect_report", status="reviewed")
    return {"id": row.id, "status": "reviewed"}


def purge_connect(db: Session, moment: datetime) -> dict[str, int]:
    """Drop expired contact details and application summaries past their keep date."""
    expired = 0
    for row in db.query(ConnectRequestRow).filter(ConnectRequestRow.expires_at <= moment).all():
        if row.contact_value or row.status == "pending":
            row.contact_value = ""
            row.note = ""
            if row.status == "pending":
                row.status = "expired"
            expired += 1
    cleared = 0
    for row in db.query(ConnectApplication).filter(ConnectApplication.retain_until.is_not(None), ConnectApplication.retain_until <= moment).all():
        if row.summary:
            row.summary = ""
            cleared += 1
    return {"connect_requests": expired, "connect_applications": cleared}


def _supporter_request(row: ConnectRequestRow) -> dict:
    show_contact = row.status == "accepted" and bool(row.contact_value)
    return {
        "id": row.id,
        "support_type": row.support_type,
        "note": row.note,
        "status": row.status,
        "contact_kind": row.contact_kind if show_contact else "none",
        "contact_value": row.contact_value if show_contact else "",
    }


def _application_admin(row: ConnectApplication) -> dict:
    return {
        "id": row.id,
        "display_name": row.display_name,
        "category": row.category,
        "role_title": row.role_title,
        "organization_name": row.organization_name,
        "verification_type": row.verification_type,
        "summary": row.summary,
        "status": row.status,
    }


def _allows(row: ConnectSupporter, support_type: str) -> bool:
    if support_type not in SUPPORT_TYPES:
        return False
    if row.category == "volunteer" and support_type != "listening":
        return False
    if support_type == "listening":
        return row.allow_listening
    if support_type == "referral_intro" and row.category == "volunteer":
        return False
    if support_type == "information" and row.category == "legal":
        return row.allow_legal_info
    return support_type in json.loads(row.support_areas_json or "[]")


def _contact(kind: str, value: str) -> tuple[str, str]:
    value = value.strip()
    if kind == "none" or not value:
        return "none", ""
    if kind == "email" and _EMAIL.fullmatch(value):
        return "email", value[:80]
    if kind == "phone" and _PHONE.fullmatch(value):
        return "phone", re.sub(r"\s+", " ", value)[:80]
    raise ValueError("contact")


def _clean_note(note: str) -> str:
    if len(note) > 280:
        raise ValueError("note")
    return scrub(note)[:280]


def _check_summary(summary: str) -> None:
    if not summary.strip() or len(summary) > 400 or _DIGITS.search(summary):
        raise ValueError("summary")


def _codes(values: list) -> list[str]:
    allowed = {"am", "en", "ti", "om"}
    picked = [item for item in values if item in allowed]
    if not picked:
        raise ValueError("languages")
    return picked


def _areas(values: list) -> list[str]:
    picked = [item for item in values if item in SUPPORT_TYPES]
    if not picked:
        raise ValueError("areas")
    return picked


def _limit(session_id: str) -> None:
    moment = _now()
    recent = [item for item in _HITS.get(session_id, []) if moment - item < timedelta(hours=1)]
    if len(recent) >= 5:
        raise PermissionError("rate")
    recent.append(moment)
    _HITS[session_id] = recent


def _supporter(db: Session, token: str) -> ConnectSupporter:
    auth = _TOKENS.get(token) or {}
    if auth.get("role") != "supporter":
        raise PermissionError("auth")
    row = db.get(ConnectSupporter, auth.get("supporter_id"))
    if row is None or row.suspended:
        raise PermissionError("auth")
    return row


def _admin(token: str) -> None:
    if (_TOKENS.get(token) or {}).get("role") != "admin":
        raise PermissionError("auth")


def _trail(db: Session, actor: str, action: str, reference: str) -> None:
    """Store an action code and a record id. Never a note or a contact value."""
    db.add(AuditLog(actor=actor[:40], action=action[:40], record_reference=str(reference)[:40], timestamp=_now()))


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _matches(password: str, hashed: str) -> bool:
    if not hashed:
        return False
    return hmac.compare_digest(_hash(password), hashed)


def _now() -> datetime:
    return datetime.now(timezone.utc)
