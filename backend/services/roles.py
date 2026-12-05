"""Three-role access for the demo: user, volunteer, and admin.

The role is read from the account row after a password check. A request
body cannot set it. Demo one-click entry can open the user and the approved
volunteer only. The admin password stays in local configuration.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.config import BACKEND, settings
from app.models import (
    AuditLog,
    ConnectRequestRow,
    ConnectSupporter,
    RoleNotification,
    SupporterProfile,
    UserAccount,
    Verification,
    VolunteerApplication,
    new_scoped_id,
)
from app.privacy import audit
from services import connect

ROLES = ("user", "volunteer", "admin")
HANDLES = {
    "user": "demo.user",
    "volunteer": "demo.volunteer",
    "pending": "demo.pending",
    "admin": "demo.admin",
}
_HANDLE = re.compile(r"^[a-z][a-z0-9.]{2,32}$")
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_PHONE = re.compile(r"^\+?[0-9][0-9\s().-]{5,24}$")
VOLUNTEER_CATEGORIES = ("general_support", "digital_safety", "community_outreach")
VOLUNTEER_AVAILABILITY = (*connect.AVAILABILITY, "unavailable")
CONDUCT_VERSION = "tirzah-volunteer-code-v1"
_TOKENS: dict[str, int] = {}
_CREDENTIALS = BACKEND / ".demo-credentials"
_ROUNDS = 60_000


def seed_demo_accounts(db: Session) -> None:
    """Create the four fictional demo accounts when demo mode is on."""
    if not settings.demo_auth:
        return
    if db.query(UserAccount).filter(UserAccount.handle == HANDLES["user"]).one_or_none():
        return
    passwords = _passwords()
    user = _add_account(db, "user", "Lina Demo (fictional)", "user", "active", passwords["user"])
    volunteer = _add_account(
        db, "volunteer", "Hana Worku (fictional)", "volunteer", "active", passwords["volunteer"]
    )
    pending = _add_account(
        db, "pending", "Marta Pending (fictional)", "volunteer", "pending", passwords["pending"]
    )
    _add_account(db, "admin", "Desk Admin (fictional)", "admin", "active", passwords["admin"])
    _application(db, volunteer, "approved")
    _application(db, pending, "pending")
    _verification(db, volunteer.id, "verified")
    _verification(db, pending.id, "submitted")
    hana = (
        db.query(ConnectSupporter)
        .filter(ConnectSupporter.display_name.contains("Hana"))
        .one_or_none()
    )
    supporter_id = hana.id if hana else None
    if hana is not None:
        hana.account_id = volunteer.id
    db.add(
        SupporterProfile(
            user_id=volunteer.id,
            connect_supporter_id=supporter_id,
            display_name=volunteer.display_name,
            availability="limited",
            public=True,
        )
    )
    db.add(
        SupporterProfile(
            user_id=pending.id,
            connect_supporter_id=None,
            display_name=pending.display_name,
            availability="limited",
            public=False,
        )
    )
    db.add(
        AuditLog(actor="seed", action="role_seed", record_reference="demo", timestamp=_now())
    )
    db.commit()
    audit("role_seed", status="ok")
    _ = user


def public_demo() -> dict:
    return {
        "demo": settings.demo_auth,
        "user_handle": HANDLES["user"] if settings.demo_auth else "",
        "volunteer_handle": HANDLES["volunteer"] if settings.demo_auth else "",
    }


def demo_login(db: Session, kind: str) -> dict:
    if not settings.demo_auth or kind not in {"user", "volunteer", "admin"}:
        raise PermissionError("auth")
    account = db.query(UserAccount).filter(UserAccount.handle == HANDLES[kind]).one_or_none()
    if account is None or account.status != "active":
        raise PermissionError("auth")
    return _issue(account)


def login(db: Session, handle: str, password: str) -> dict:
    identifier = handle.strip().lower()
    candidates = (
        db.query(UserAccount)
        .filter(
            or_(
                func.lower(UserAccount.handle) == identifier,
                func.lower(UserAccount.display_name) == identifier,
            )
        )
        .all()
    )
    matching_accounts = [
        account for account in candidates
        if _check(password, account.pass_salt, account.pass_hash)
    ]
    if len(matching_accounts) != 1:
        audit("role_login", status="rejected")
        raise PermissionError("auth")
    account = matching_accounts[0]
    if account.status == "suspended":
        raise PermissionError("forbidden")
    audit("role_login", status="ok")
    return _issue(account)


def register_volunteer(db: Session, payload: dict) -> dict:
    payload = dict(payload)
    handle = payload["handle"].strip().lower()
    if not _HANDLE.fullmatch(handle) or handle.startswith("demo."):
        raise ValueError("handle")
    existing = db.query(UserAccount).filter(UserAccount.handle == handle).one_or_none()
    if existing is not None:
        password = payload.get("password", "")
        if (
            existing.role != "volunteer"
            or existing.status == "suspended"
            or not password
            or not _check(password, existing.pass_salt, existing.pass_hash)
        ):
            raise ValueError("handle")
        application = (
            db.query(VolunteerApplication)
            .filter(VolunteerApplication.user_id == existing.id)
            .order_by(VolunteerApplication.id.desc())
            .first()
        )
        if application is None:
            raise ValueError("handle")
        return {
            "id": existing.id,
            **_issue(existing),
            "status": application.status,
        }
    if payload["availability"] not in VOLUNTEER_AVAILABILITY:
        raise ValueError("availability")
    _check_summary(payload["summary"])
    if payload["category"] not in VOLUNTEER_CATEGORIES:
        raise ValueError("category")
    if payload.get("conduct_agreed") is not True:
        raise ValueError("conduct_consent")
    if payload.get("password") and len(payload["password"]) < 8:
        raise ValueError("password")
    if not payload.get("password"):
        payload = {**payload, "password": secrets.token_urlsafe(18)}
    languages = [item for item in payload["languages"] if item in {"am", "en", "ti", "om"}]
    if not languages:
        raise ValueError("languages")
    payload = {**payload, "languages": languages}
    name = payload["display_name"].strip()
    if len(name) < 2:
        raise ValueError("display_name")
    contact_kind, contact_value = _validate_contact(payload["contact_kind"], payload["contact_value"])
    reference = _validate_reference(
        payload.get("reference_name", ""),
        payload.get("reference_contact_kind", ""),
        payload.get("reference_contact_value", ""),
        payload.get("reference_permission", False),
    )
    account = UserAccount(
        handle=handle,
        display_name=name[:160],
        role="volunteer",
        status="pending",
        fictional=False,
        created_at=_now(),
        **_seal(payload["password"]),
    )
    db.add(account)
    db.flush()
    application = VolunteerApplication(
        user_id=account.id,
        display_name=account.display_name,
        summary=payload["summary"][:400],
        category=payload["category"],
        languages_json=json.dumps(payload["languages"]),
        availability=payload["availability"],
        contact_kind=contact_kind,
        contact_value=contact_value,
        reference_name=reference["name"],
        reference_contact_kind=reference["contact_kind"],
        reference_contact_value=reference["contact_value"],
        reference_permission=reference["permission"],
        conduct_agreed=True,
        conduct_version=CONDUCT_VERSION,
        conduct_agreed_at=_now(),
        status="pending",
        created_at=_now(),
    )
    db.add(application)
    db.flush()
    _verification(db, account.id, "submitted")
    db.add(
        SupporterProfile(
            user_id=account.id,
            connect_supporter_id=None,
            display_name=account.display_name,
            availability=payload["availability"],
            public=False,
        )
    )
    db.add(
        RoleNotification(
            recipient_role="admin",
            application_id=application.id,
            kind="application_submitted",
            created_at=_now(),
        )
    )
    db.commit()
    audit("role_apply", status="pending")
    return {"id": account.id, **_issue(account)}


def current(db: Session, token: str) -> dict:
    account = _account(db, token)
    return _public_account(db, account)


def require_admin(db: Session, token: str) -> None:
    _require(db, token, "admin")


def my_requests(db: Session, token: str) -> dict:
    account = _require(db, token, "user")
    rows = db.query(ConnectRequestRow).filter(ConnectRequestRow.user_id == account.id).all()
    return {"requests": [_user_request(db, row) for row in rows]}


def create_my_request(db: Session, token: str, payload: dict) -> dict:
    account = _require(db, token, "user")
    body = dict(payload)
    body["user_id"] = account.id
    body["confirmed"] = True
    result = connect.preview_or_create_request(db, body)
    audit("role_request", status="pending")
    return result


def withdraw_mine(db: Session, token: str, request_id: str) -> dict:
    account = _require(db, token, "user")
    row = db.get(ConnectRequestRow, request_id)
    if row is None or row.user_id != account.id:
        raise ValueError("request")
    return connect.withdraw_request(db, request_id, row.session_id)


def volunteer_home(db: Session, token: str) -> dict:
    account = _require(db, token, "volunteer")
    return _volunteer_payload(db, account, include_requests=True)


def volunteer_status(db: Session, token: str) -> dict:
    account = _account(db, token)
    if account.role != "volunteer":
        raise PermissionError("forbidden")
    return _volunteer_payload(db, account, include_requests=account.status == "active")


def set_availability(db: Session, token: str, availability: str) -> dict:
    if availability not in VOLUNTEER_AVAILABILITY:
        raise ValueError("availability")
    account = _require(db, token, "volunteer")
    profile = _profile(db, account.id)
    profile.availability = availability
    if profile.connect_supporter_id:
        supporter = db.get(ConnectSupporter, profile.connect_supporter_id)
        if supporter is not None:
            supporter.availability = availability
    db.commit()
    audit("role_availability", status="ok")
    return {"availability": availability}


def volunteer_decide(db: Session, token: str, request_id: str, accept: bool) -> dict:
    account = _require(db, token, "volunteer")
    profile = _profile(db, account.id)
    if not profile.public or profile.connect_supporter_id is None:
        raise PermissionError("forbidden")
    row = db.get(ConnectRequestRow, request_id)
    if row is None or row.supporter_id != profile.connect_supporter_id or row.status != "pending":
        raise ValueError("request")
    row.status = "accepted" if accept else "declined"
    if not accept:
        row.contact_value = ""
        row.note = ""
    _trail(db, "volunteer", "role_request", row.id)
    db.commit()
    audit("role_request", status=row.status)
    shown = row.status == "accepted" and bool(row.contact_value)
    return {
        "id": row.id,
        "status": row.status,
        "support_type": row.support_type,
        "note": row.note,
        "contact_kind": row.contact_kind if shown else "none",
        "contact_value": row.contact_value if shown else "",
    }


def admin_home(db: Session, token: str) -> dict:
    account = _require(db, token, "admin")
    applications = db.query(VolunteerApplication).order_by(VolunteerApplication.id.desc()).all()
    volunteers = db.query(UserAccount).filter(UserAccount.role == "volunteer").all()
    notifications = (
        db.query(RoleNotification, VolunteerApplication)
        .join(VolunteerApplication, RoleNotification.application_id == VolunteerApplication.id)
        .filter(
            RoleNotification.recipient_role == "admin",
            RoleNotification.kind == "application_submitted",
            VolunteerApplication.status == "pending",
        )
        .order_by(RoleNotification.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "actor": account.handle,
        "stats": {
            "users": db.query(UserAccount).filter(UserAccount.role == "user").count(),
            "pending_applications": db.query(VolunteerApplication).filter(VolunteerApplication.status == "pending").count(),
            "approved_volunteers": db.query(UserAccount).filter(UserAccount.role == "volunteer", UserAccount.status == "active").count(),
            "requests": db.query(ConnectRequestRow).count(),
        },
        "applications": [_application_view(db, row) for row in applications],
        "volunteers": [_volunteer_admin(db, row) for row in volunteers],
        "notifications": [
            {
                "id": notification.id,
                "kind": notification.kind,
                "application_id": application.id,
                "created_at": notification.created_at,
            }
            for notification, application in notifications
        ],
        "history": [
            {"actor": row.actor, "action": row.action, "record_reference": row.record_reference}
            for row in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(20).all()
        ],
    }


def decide_application(db: Session, token: str, application_id: int, approve: bool) -> dict:
    admin = _require(db, token, "admin")
    row = db.get(VolunteerApplication, application_id)
    if row is None or row.status != "pending":
        raise ValueError("application")
    account = db.get(UserAccount, row.user_id)
    if account is None or account.role != "volunteer":
        raise ValueError("application")
    moment = _now()
    if approve:
        row.status = "approved"
        account.status = "active"
        supporter = ConnectSupporter(
            display_name=account.display_name,
            category="volunteer",
            role_title="Volunteer",
            verification_level="none",
            verification_status="approved",
            qualifications="",
            languages_json=row.languages_json,
            support_areas_json=json.dumps(["listening"]),
            availability=row.availability,
            pass_hash="",
            allow_listening=True,
            allow_legal_info=False,
            fictional=False,
            suspended=False,
            account_id=account.id,
        )
        db.add(supporter)
        db.flush()
        profile = _profile(db, account.id)
        profile.public = True
        profile.connect_supporter_id = supporter.id
    else:
        row.status = "rejected"
        row.summary = ""
        account.status = "rejected"
        for item in db.query(Verification).filter(Verification.user_id == account.id).all():
            item.status = "rejected"
    row.reference_name = ""
    row.reference_contact_kind = ""
    row.reference_contact_value = ""
    row.reference_permission = False
    if not approve:
        row.contact_kind = ""
        row.contact_value = ""
    row.reviewer = admin.handle
    row.decided_at = moment
    db.add(
        RoleNotification(
            recipient_role="volunteer",
            recipient_id=account.id,
            application_id=row.id,
            kind=f"application_{row.status}",
            created_at=moment,
        )
    )
    _trail(db, admin.handle, "role_review", str(row.id))
    db.commit()
    audit("role_review", status="approved" if approve else "rejected")
    return {
        "id": row.id,
        "status": row.status,
        "reviewer": row.reviewer,
        "decided_at": row.decided_at,
    }


def suspend_account(db: Session, token: str, user_id: int) -> dict:
    admin = _require(db, token, "admin")
    account = db.get(UserAccount, user_id)
    if account is None or account.role == "admin" or account.id == admin.id:
        raise ValueError("account")
    account.status = "suspended"
    profile = db.query(SupporterProfile).filter(SupporterProfile.user_id == account.id).one_or_none()
    if profile is not None:
        profile.public = False
        if profile.connect_supporter_id:
            supporter = db.get(ConnectSupporter, profile.connect_supporter_id)
            if supporter is not None:
                supporter.suspended = True
    application = (
        db.query(VolunteerApplication)
        .filter(VolunteerApplication.user_id == account.id)
        .order_by(VolunteerApplication.id.desc())
        .first()
    )
    if application is not None and application.status == "approved":
        application.status = "suspended"
    _trail(db, "admin", "role_suspend", str(account.id))
    db.commit()
    audit("role_suspend", status="suspended")
    return {"id": account.id, "status": "suspended"}


def _volunteer_payload(db: Session, account: UserAccount, include_requests: bool) -> dict:
    profile = db.query(SupporterProfile).filter(SupporterProfile.user_id == account.id).one_or_none()
    application = (
        db.query(VolunteerApplication)
        .filter(VolunteerApplication.user_id == account.id)
        .order_by(VolunteerApplication.id.desc())
        .first()
    )
    supporter = db.get(ConnectSupporter, profile.connect_supporter_id) if profile and profile.connect_supporter_id else None
    checks = db.query(Verification).filter(Verification.user_id == account.id).all()
    requests = []
    if include_requests and profile and profile.connect_supporter_id:
        rows = db.query(ConnectRequestRow).filter(ConnectRequestRow.supporter_id == profile.connect_supporter_id).all()
        requests = [_supporter_request(row) for row in rows]
    return {
        "account": _public_account(db, account),
        "application_status": application.status if application else "",
        "notifications": [
            {
                "id": item.id,
                "kind": item.kind,
                "created_at": item.created_at,
            }
            for item in db.query(RoleNotification)
            .filter(
                RoleNotification.recipient_role == "volunteer",
                RoleNotification.recipient_id == account.id,
            )
            .order_by(RoleNotification.created_at.desc())
            .limit(20)
            .all()
        ],
        "application_profile": {
            "category": application.category,
            "languages": json.loads(application.languages_json or "[]"),
            "experience": application.summary,
            "support_areas": json.loads(supporter.support_areas_json or "[]") if supporter else [],
        } if application else None,
        "availability": profile.availability if profile else "limited",
        "verification": {item.kind: item.status for item in checks},
        "requests": requests,
        "dashboard": account.status == "active",
    }


def _application_view(db: Session, row: VolunteerApplication) -> dict:
    checks = db.query(Verification).filter(Verification.user_id == row.user_id).all()
    return {
        "id": row.id,
        "user_id": row.user_id,
        "display_name": row.display_name,
        "summary": row.summary,
        "category": row.category,
        "contact_kind": row.contact_kind,
        "contact_value": row.contact_value,
        "reference_name": row.reference_name,
        "reference_contact_kind": row.reference_contact_kind,
        "reference_contact_value": row.reference_contact_value,
        "reference_permission": row.reference_permission,
        "conduct_agreed": row.conduct_agreed,
        "conduct_version": row.conduct_version,
        "conduct_agreed_at": row.conduct_agreed_at,
        "status": row.status,
        "availability": row.availability,
        "languages": json.loads(row.languages_json or "[]"),
        "submitted_at": row.created_at,
        "reviewer": row.reviewer,
        "decided_at": row.decided_at,
        "verification": {item.kind: item.status for item in checks},
    }


def _volunteer_admin(db: Session, account: UserAccount) -> dict:
    profile = db.query(SupporterProfile).filter(SupporterProfile.user_id == account.id).one_or_none()
    return {
        "id": account.id,
        "display_name": account.display_name,
        "status": account.status,
        "public": bool(profile and profile.public),
    }


def _public_account(db: Session, account: UserAccount) -> dict:
    return {
        "id": account.id,
        "handle": account.handle,
        "display_name": account.display_name,
        "role": account.role,
        "status": account.status,
        "fictional": account.fictional,
    }


def _user_request(db: Session, row: ConnectRequestRow) -> dict:
    supporter = db.get(ConnectSupporter, row.supporter_id)
    return {
        "id": row.id,
        "supporter": supporter.display_name if supporter else "",
        "support_type": row.support_type,
        "note": row.note,
        "status": row.status,
        "contact_kind": row.contact_kind,
        "contact_shared": bool(row.contact_value),
    }


def _supporter_request(row: ConnectRequestRow) -> dict:
    shown = row.status == "accepted" and bool(row.contact_value)
    return {
        "id": row.id,
        "support_type": row.support_type,
        "note": row.note if row.status in {"pending", "accepted"} else "",
        "status": row.status,
        "contact_kind": row.contact_kind if shown else "none",
        "contact_value": row.contact_value if shown else "",
    }


def _application(db: Session, account: UserAccount, status: str, summary: str = "", availability: str = "limited", languages: list | None = None) -> None:
    db.add(
        VolunteerApplication(
            user_id=account.id,
            display_name=account.display_name,
            summary=summary or "Fictional safeguarding training summary. Not a clinician and not a lawyer.",
            languages_json=json.dumps(languages or ["am", "en"]),
            availability=availability,
            status=status,
            created_at=_now(),
            decided_at=_now() if status == "approved" else None,
            reviewer="seed" if status == "approved" else "",
        )
    )


def _verification(db: Session, user_id: int, status: str) -> None:
    for kind in ("identity", "safeguarding"):
        db.add(Verification(user_id=user_id, kind=kind, status=status))


def _add_account(db: Session, key: str, name: str, role: str, status: str, password: str) -> UserAccount:
    sealed = _seal(password)
    account = UserAccount(
        handle=HANDLES[key],
        display_name=name,
        role=role,
        status=status,
        fictional=True,
        created_at=_now(),
        pass_salt=sealed["pass_salt"],
        pass_hash=sealed["pass_hash"],
    )
    db.add(account)
    db.flush()
    return account


def _profile(db: Session, user_id: int) -> SupporterProfile:
    profile = db.query(SupporterProfile).filter(SupporterProfile.user_id == user_id).one_or_none()
    if profile is None:
        raise PermissionError("forbidden")
    return profile


def _require(db: Session, token: str, role: str) -> UserAccount:
    account = _account(db, token)
    if account.role != role or account.status != "active":
        raise PermissionError("forbidden")
    return account


def _account(db: Session, token: str) -> UserAccount:
    user_id = _TOKENS.get(token or "")
    account = db.get(UserAccount, user_id) if user_id else None
    if account is None:
        raise PermissionError("auth")
    return account


def _issue(account: UserAccount) -> dict:
    token = secrets.token_urlsafe(24)
    _TOKENS[token] = account.id
    return {
        "token": token,
        "role": account.role,
        "status": account.status,
        "display_name": account.display_name,
        "handle": account.handle,
    }


def _seal(password: str) -> dict:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ROUNDS)
    return {"pass_salt": salt.hex(), "pass_hash": digest.hex()}


def _check(password: str, salt_hex: str, digest_hex: str) -> bool:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), _ROUNDS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _check_summary(summary: str) -> None:
    if not summary.strip() or len(summary) > 400 or re.search(r"\d{6,}", summary):
        raise ValueError("summary")


def _validate_contact(kind: str, value: str) -> tuple[str, str]:
    kind = kind.strip().lower()
    value = value.strip()
    if kind == "email" and len(value) <= 120 and _EMAIL.fullmatch(value):
        return kind, value
    digits = re.sub(r"\D", "", value)
    if kind == "phone" and len(digits) in range(7, 16) and _PHONE.fullmatch(value):
        return kind, value
    raise ValueError("contact")


def _validate_reference(name: str, kind: str, value: str, permission: bool) -> dict:
    name = name.strip()
    value = value.strip()
    if not name and not value:
        return {"name": "", "contact_kind": "", "contact_value": "", "permission": False}
    if not permission or not name or len(name) > 160:
        raise ValueError("reference")
    contact_kind, contact_value = _validate_contact(kind, value)
    return {
        "name": name,
        "contact_kind": contact_kind,
        "contact_value": contact_value,
        "permission": True,
    }


def _passwords() -> dict[str, str]:
    found = {}
    for key in ("user", "volunteer", "pending", "admin"):
        value = os.environ.get(f"TIRZAH_DEMO_{key.upper()}_PASSWORD", "").strip()
        if value:
            found[key] = value
    if len(found) == 4:
        return found
    stored = _read_credentials()
    if len(stored) == 4:
        return stored
    created = {key: found.get(key) or secrets.token_urlsafe(12) for key in ("user", "volunteer", "pending", "admin")}
    try:
        _CREDENTIALS.write_text(
            "\n".join(f"{key}={created[key]}" for key in created) + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass
    return created


def _read_credentials() -> dict[str, str]:
    if not _CREDENTIALS.exists():
        return {}
    parsed = {}
    for line in _CREDENTIALS.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        if key.strip() in {"user", "volunteer", "pending", "admin"} and value.strip():
            parsed[key.strip()] = value.strip()
    return parsed


def _trail(db: Session, actor: str, action: str, reference: str) -> None:
    db.add(AuditLog(actor=actor, action=action, record_reference=str(reference)[:40], timestamp=_now()))


def _now() -> datetime:
    return datetime.now(timezone.utc)
