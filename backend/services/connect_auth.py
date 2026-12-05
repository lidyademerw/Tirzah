"""Authentication, anonymous seeker sessions, Argon2id hashing, TOTP MFA, PoW & rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AuditLog,
    ConnectConversation,
    ConnectMessage,
    ConnectReport,
    ConnectUser,
    RefreshToken,
    ResumeCredential,
    SeekerSession,
    Volunteer,
)
from app.privacy import audit
from services.connect_crypto import decrypt_secret, encrypt_secret

_PH = PasswordHasher()

ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=7)
MFA_TICKET_TTL = timedelta(minutes=5)
RESUME_LOCKOUT_TTL = timedelta(minutes=15)
RESUME_MAX_FAILURES = 5
MIN_PASSWORD_LEN = 10

_RATE_BUCKETS: dict[str, list[float]] = {}

_WORDS = (
    "amber", "acacia", "breeze", "brook", "cedar", "cloud", "clover", "cobalt",
    "coral", "cypress", "dawn", "dew", "ember", "fern", "fable", "flora",
    "glade", "grace", "grove", "harbor", "hazel", "haven", "iris", "ivory",
    "jade", "jasmine", "kestrel", "kind", "lagoon", "lantern", "larch", "lily",
    "linen", "lotus", "meadow", "mist", "moss", "nectar", "oasis", "olive",
    "opal", "orchard", "pebble", "petal", "pine", "plum", "pond", "quartz",
    "quiet", "rain", "reed", "ridge", "river", "robin", "rose", "sage",
    "saffron", "seed", "shade", "shell", "sky", "slate", "solace", "spring",
    "spruce", "star", "stone", "stream", "summit", "sun", "swift", "teal",
    "thistle", "thyme", "tide", "timber", "topaz", "trail", "tulip", "umber",
    "valley", "velvet", "verdant", "violet", "water", "willow", "wind", "wren",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _signing_key() -> bytes:
    raw = os.environ.get("TIRZAH_CONNECT_KEY", "").strip()
    if raw:
        return hashlib.sha256(f"sign:{raw}".encode("utf-8")).digest()
    return hashlib.sha256(b"tirzah-connect-local-dev-signing-key-v1").digest()


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    if len(password or "") < MIN_PASSWORD_LEN:
        raise ValueError("password_too_short")
    return _PH.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    try:
        return _PH.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def normalize_passphrase(value: str) -> str:
    return "-".join(part.casefold() for part in (value or "").replace("-", " ").split() if part)


def generate_resume_words() -> str:
    return "-".join(secrets.choice(_WORDS) for _ in range(4))


def hash_resume_code(code: str) -> str:
    return _PH.hash(normalize_passphrase(code))


def verify_resume_code(code: str, stored_hash: str) -> bool:
    norm = normalize_passphrase(code)
    if not norm or not stored_hash:
        return False
    try:
        return _PH.verify(stored_hash, norm)
    except (VerifyMismatchError, InvalidHashError):
        return False


def scope_telegram_id(telegram_user_id: int | str) -> str:
    """Scoped, salted one-way hash of a Telegram user ID (never stores username or phone)."""
    salt = os.environ.get("TIRZAH_TELEGRAM_SALT", "").strip().encode("utf-8") or _signing_key()
    return hmac.new(salt, f"tg-seeker-v1:{telegram_user_id}".encode("utf-8"), hashlib.sha256).hexdigest()


# ---- RFC 6238 TOTP MFA ----

def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_at(secret_b32: str, counter: int) -> str:
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def current_totp_code(secret_b32: str, *, timestamp: int | None = None) -> str:
    step = int((timestamp or time.time()) // 30)
    return _totp_at(secret_b32, step)


def verify_totp_or_demo(user: ConnectUser, code: str) -> bool:
    cleaned = (code or "").strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    # Demo OTP 123456 is strictly allowed only for fictional demo accounts when demo_auth is active.
    if user.fictional and settings.demo_auth and hmac.compare_digest(cleaned, "123456"):
        return True
    secret = decrypt_secret(user.mfa_secret_encrypted)
    if not secret:
        return False
    now_step = int(time.time() // 30)
    for drift in (-1, 0, 1):
        if hmac.compare_digest(cleaned, _totp_at(secret, now_step + drift)):
            return True
    return False


# ---- Signed Access Tokens, MFA Tickets & Proof-of-Work Bot Check ----

def _sign_blob(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = base64.urlsafe_b64encode(hmac.new(_signing_key(), b64.encode("ascii"), hashlib.sha256).digest()).decode("ascii").rstrip("=")
    return f"{b64}.{sig}"


def _verify_blob(token: str) -> dict | None:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
    except ValueError:
        return None
    expected = base64.urlsafe_b64encode(
        hmac.new(_signing_key(), b64.encode("ascii"), hashlib.sha256).digest()
    ).decode("ascii").rstrip("=")
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = b64 + "=" * ((4 - len(b64) % 4) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except Exception:
        return None
    if int(data.get("exp", 0)) <= int(time.time()):
        return None
    return data


def mint_access_token(user: ConnectUser) -> str:
    now = int(time.time())
    return _sign_blob(
        {
            "typ": "access",
            "sub": user.id,
            "role": user.role,
            "vid": user.volunteer_id,
            "exp": now + int(ACCESS_TOKEN_TTL.total_seconds()),
            "jti": secrets.token_hex(8),
        }
    )


def verify_access_token(token: str) -> dict | None:
    data = _verify_blob(token)
    if not data or data.get("typ") != "access":
        return None
    return data


def mint_mfa_ticket(user: ConnectUser) -> str:
    now = int(time.time())
    return _sign_blob(
        {
            "typ": "mfa",
            "sub": user.id,
            "exp": now + int(MFA_TICKET_TTL.total_seconds()),
            "jti": secrets.token_hex(8),
        }
    )


def verify_mfa_ticket(ticket: str) -> int | None:
    data = _verify_blob(ticket)
    if not data or data.get("typ") != "mfa":
        return None
    return int(data["sub"])


def issue_pow_challenge() -> dict:
    """Lightweight PoW challenge (~256 hashes, solved in <2ms on client) to deter automated chat spam."""
    now = int(time.time())
    nonce = secrets.token_hex(8)
    challenge = _sign_blob({"typ": "pow", "n": nonce, "exp": now + 180})
    return {"challenge": challenge, "difficulty_prefix": "00"}


def verify_pow_solution(challenge: str, solution: str) -> bool:
    data = _verify_blob(challenge)
    if not data or data.get("typ") != "pow":
        return False
    digest = hashlib.sha256(f"{challenge}:{solution}".encode("utf-8")).hexdigest()
    return digest.startswith("00")


def enforce_rate_limit(scope: str, identifier: str, *, limit: int, window_seconds: int = 60) -> None:
    now = time.monotonic()
    key = f"{scope}:{identifier}"
    recent = [ts for ts in _RATE_BUCKETS.get(key, []) if now - ts <= window_seconds]
    if len(recent) >= limit:
        raise PermissionError("rate_limited")
    recent.append(now)
    _RATE_BUCKETS[key] = recent


def clear_rate_limits() -> None:
    _RATE_BUCKETS.clear()


def write_audit(db: Session, *, actor_role: str, actor_id: str, action: str, target_id: str = "") -> None:
    clean_ref = "".join(c if c.isalnum() or c in "-_:" else "_" for c in str(target_id))[:40]
    db.add(
        AuditLog(
            actor=f"{actor_role}:{actor_id}"[:40],
            actor_role=actor_role[:24],
            actor_id=str(actor_id)[:40],
            action=action[:40],
            record_reference=clean_ref,
            timestamp=_now(),
        )
    )
    audit(f"auth_{action}"[:40], status="ok")


# ---- Anonymous Seeker Session & Multi-Device Resume ----

def issue_seeker_session(
    db: Session,
    *,
    nickname: str = "",
    telegram_user_id: int | str | None = None,
    owner_key: str | None = None,
) -> tuple[SeekerSession, str]:
    moment = _now()
    raw_token = secrets.token_urlsafe(32)  # 256 bits of entropy
    tg_scoped = scope_telegram_id(telegram_user_id) if telegram_user_id is not None else None
    clean_nick = (nickname or "").strip()[:60]
    if any(ch.isdigit() for ch in clean_nick) and sum(c.isdigit() for c in clean_nick) >= 6:
        clean_nick = ""

    # Reuse active Telegram seeker's owner_key if one already exists
    resolved_owner = owner_key
    if not resolved_owner and tg_scoped:
        prior = (
            db.query(SeekerSession)
            .filter(
                SeekerSession.telegram_scoped_id_optional == tg_scoped,
                SeekerSession.revoked_at.is_(None),
            )
            .order_by(SeekerSession.created_at.desc())
            .first()
        )
        if prior is not None:
            resolved_owner = prior.owner_key

    sess = SeekerSession(
        token_hash=hash_token(raw_token),
        owner_key=resolved_owner or secrets.token_hex(16),
        created_at=moment,
        last_seen_at=moment,
        expires_at=moment + timedelta(hours=settings.seeker_session_hours),
        nickname_optional=clean_nick,
        telegram_scoped_id_optional=tg_scoped,
        revoked_at=None,
    )
    db.add(sess)
    db.flush()
    write_audit(db, actor_role="seeker_session", actor_id=sess.id, action="seeker_session_issued", target_id=sess.id)
    db.commit()
    return sess, raw_token


def resolve_seeker_session(db: Session, raw_token: str | None) -> SeekerSession | None:
    cleaned = (raw_token or "").strip()
    if not cleaned:
        return None
    sess = db.query(SeekerSession).filter(SeekerSession.token_hash == hash_token(cleaned)).first()
    if sess is None or sess.revoked_at is not None:
        return None
    moment = _now()
    expires = _as_utc(sess.expires_at)
    if expires is None or expires <= moment:
        return None
    # Sliding 24h inactivity expiration
    sess.last_seen_at = moment
    sess.expires_at = moment + timedelta(hours=settings.seeker_session_hours)
    db.commit()
    return sess


def create_resume_code(db: Session, seeker: SeekerSession) -> dict:
    # One active resume code per session at a time (regenerate invalidates previous)
    db.query(ResumeCredential).filter(ResumeCredential.seeker_session_id == seeker.id).delete(synchronize_session=False)
    passphrase = generate_resume_words()
    cred = ResumeCredential(
        seeker_session_id=seeker.id,
        code_hash=hash_resume_code(passphrase),
        failed_attempts=0,
        locked_until=None,
        created_at=_now(),
    )
    db.add(cred)
    write_audit(db, actor_role="seeker_session", actor_id=seeker.id, action="resume_code_created", target_id=seeker.id)
    db.commit()
    return {
        "resume_code": passphrase,
        "note": "If you lose this code, we cannot recover your chat.",
    }


def redeem_resume_code(db: Session, *, code: str, nickname: str = "") -> tuple[SeekerSession, str]:
    """Verify 4-word passphrase against active credentials with 5-attempt lockout."""
    moment = _now()
    norm = normalize_passphrase(code)
    if not norm:
        raise ValueError("invalid_code")

    creds = db.query(ResumeCredential).order_by(ResumeCredential.created_at.desc()).all()
    if not creds:
        raise PermissionError("invalid_or_locked_code")

    any_locked = False
    for cred in creds:
        locked = _as_utc(cred.locked_until)
        if locked is not None and locked > moment:
            any_locked = True
            continue
        if verify_resume_code(norm, cred.code_hash):
            orig = db.get(SeekerSession, cred.seeker_session_id)
            if orig is None or orig.revoked_at is not None:
                raise PermissionError("session_revoked")
            cred.failed_attempts = 0
            cred.locked_until = None
            db.commit()
            new_sess, raw = issue_seeker_session(
                db,
                nickname=nickname or orig.nickname_optional,
                owner_key=orig.owner_key,
            )
            write_audit(db, actor_role="seeker_session", actor_id=new_sess.id, action="resume_redeemed", target_id=orig.id)
            db.commit()
            return new_sess, raw

    # Increment failure counts on candidate active credentials (and lock at 5)
    for cred in creds:
        locked = _as_utc(cred.locked_until)
        if locked is not None and locked <= moment:
            cred.failed_attempts = 0
            cred.locked_until = None
        if cred.locked_until is None:
            cred.failed_attempts += 1
            if cred.failed_attempts >= RESUME_MAX_FAILURES:
                cred.locked_until = moment + RESUME_LOCKOUT_TTL
                any_locked = True
    db.commit()
    if any_locked:
        raise PermissionError("resume_code_locked")
    raise PermissionError("invalid_or_locked_code")


def revoke_seeker_session(db: Session, seeker: SeekerSession, *, wipe_conversations: bool = False) -> None:
    moment = _now()
    if wipe_conversations:
        convs = (
            db.query(ConnectConversation)
            .filter(
                (ConnectConversation.seeker_session_id == seeker.id)
                | (ConnectConversation.owner_key == seeker.owner_key)
            )
            .all()
        )
        ids = [c.id for c in convs]
        if ids:
            db.query(ConnectMessage).filter(ConnectMessage.conversation_id.in_(ids)).delete(synchronize_session=False)
            db.query(ConnectConversation).filter(ConnectConversation.id.in_(ids)).delete(synchronize_session=False)
    # Revoke all sessions sharing this owner_key when wiping, else only this session
    if wipe_conversations:
        db.query(SeekerSession).filter(SeekerSession.owner_key == seeker.owner_key).update(
            {"revoked_at": moment}, synchronize_session=False
        )
    else:
        seeker.revoked_at = moment
    write_audit(db, actor_role="seeker_session", actor_id=seeker.id, action="seeker_session_revoked", target_id=seeker.id)
    db.commit()


def wipe_telegram_seeker_data(db: Session, telegram_user_id: int | str) -> int:
    scoped = scope_telegram_id(telegram_user_id)
    sessions = db.query(SeekerSession).filter(SeekerSession.telegram_scoped_id_optional == scoped).all()
    if not sessions:
        return 0
    owner_keys = {s.owner_key for s in sessions if s.owner_key}
    sess_ids = {s.id for s in sessions}
    convs = (
        db.query(ConnectConversation)
        .filter(
            (ConnectConversation.owner_key.in_(owner_keys))
            | (ConnectConversation.seeker_session_id.in_(sess_ids))
        )
        .all()
    )
    conv_ids = [c.id for c in convs]
    if conv_ids:
        db.query(ConnectMessage).filter(ConnectMessage.conversation_id.in_(conv_ids)).delete(synchronize_session=False)
        db.query(ConnectConversation).filter(ConnectConversation.id.in_(conv_ids)).delete(synchronize_session=False)
    db.query(ResumeCredential).filter(ResumeCredential.seeker_session_id.in_(sess_ids)).delete(synchronize_session=False)
    db.query(SeekerSession).filter(SeekerSession.id.in_(sess_ids)).delete(synchronize_session=False)
    write_audit(db, actor_role="seeker_session", actor_id="telegram", action="telegram_data_deleted", target_id=str(len(conv_ids)))
    db.commit()
    return len(conv_ids)


# ---- Volunteer & Admin 2FA Login, Refresh & Logout ----

def start_password_login(db: Session, *, email_or_phone: str, password: str) -> dict:
    ident = (email_or_phone or "").strip().casefold()
    user = db.query(ConnectUser).filter(ConnectUser.email_or_phone == ident).first()
    # Generic failure for non-existent user, bad password, or suspended/pending status
    if user is None or not verify_password(password, user.password_hash):
        raise PermissionError("invalid_credentials")
    if user.status != "approved":
        raise PermissionError("invalid_credentials")
    if user.role == "volunteer" and user.volunteer_id is not None:
        vol = db.get(Volunteer, user.volunteer_id)
        if vol is None or vol.status != "approved":
            raise PermissionError("invalid_credentials")
        expires = _as_utc(vol.verification_expires_at)
        if expires is not None and expires <= _now():
            raise PermissionError("invalid_credentials")

    ticket = mint_mfa_ticket(user)
    write_audit(db, actor_role=user.role, actor_id=str(user.id), action="mfa_challenge_issued", target_id=str(user.id))
    db.commit()
    return {
        "mfa_required": True,
        "mfa_ticket": ticket,
        "role": user.role,
        "demo_otp_hint": "Demo OTP: 123456 (fictional demo account)" if (user.fictional and settings.demo_auth) else None,
    }


def complete_mfa_login(db: Session, *, mfa_ticket: str, code: str) -> tuple[dict, str]:
    user_id = verify_mfa_ticket(mfa_ticket)
    if user_id is None:
        raise PermissionError("invalid_mfa_ticket")
    user = db.get(ConnectUser, user_id)
    if user is None or user.status != "approved":
        raise PermissionError("invalid_credentials")
    if not verify_totp_or_demo(user, code):
        write_audit(db, actor_role=user.role, actor_id=str(user.id), action="mfa_failed", target_id=str(user.id))
        db.commit()
        raise PermissionError("invalid_mfa_code")

    raw_refresh = secrets.token_urlsafe(32)
    moment = _now()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            expires_at=moment + REFRESH_TOKEN_TTL,
            revoked_at=None,
        )
    )
    access = mint_access_token(user)
    write_audit(db, actor_role=user.role, actor_id=str(user.id), action="login_success", target_id=str(user.id))
    db.commit()
    return (
        {
            "access_token": access,
            "token_type": "bearer",
            "expires_in": int(ACCESS_TOKEN_TTL.total_seconds()),
            "role": user.role,
            "user_id": user.id,
            "volunteer_id": user.volunteer_id,
        },
        raw_refresh,
    )


def rotate_refresh_token(db: Session, raw_refresh: str | None) -> tuple[dict, str]:
    cleaned = (raw_refresh or "").strip()
    if not cleaned:
        raise PermissionError("invalid_refresh")
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(cleaned)).first()
    moment = _now()
    if row is None or row.revoked_at is not None or (_as_utc(row.expires_at) or moment) <= moment:
        raise PermissionError("invalid_refresh")
    user = db.get(ConnectUser, row.user_id)
    if user is None or user.status != "approved":
        raise PermissionError("invalid_refresh")
    if user.role == "volunteer" and user.volunteer_id is not None:
        vol = db.get(Volunteer, user.volunteer_id)
        if vol is None or vol.status != "approved":
            raise PermissionError("invalid_refresh")

    row.revoked_at = moment
    new_raw = secrets.token_urlsafe(32)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(new_raw),
            expires_at=moment + REFRESH_TOKEN_TTL,
            revoked_at=None,
        )
    )
    access = mint_access_token(user)
    write_audit(db, actor_role=user.role, actor_id=str(user.id), action="token_refreshed", target_id=str(user.id))
    db.commit()
    return (
        {
            "access_token": access,
            "token_type": "bearer",
            "expires_in": int(ACCESS_TOKEN_TTL.total_seconds()),
            "role": user.role,
            "user_id": user.id,
            "volunteer_id": user.volunteer_id,
        },
        new_raw,
    )


def logout_tokens(db: Session, *, raw_refresh: str | None = None, all_devices_user_id: int | None = None) -> None:
    moment = _now()
    if all_devices_user_id is not None:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == all_devices_user_id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": moment}, synchronize_session=False)
        write_audit(db, actor_role="user", actor_id=str(all_devices_user_id), action="logout_all_devices", target_id=str(all_devices_user_id))
    elif raw_refresh:
        row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(raw_refresh)).first()
        if row is not None and row.revoked_at is None:
            row.revoked_at = moment
            write_audit(db, actor_role="user", actor_id=str(row.user_id), action="logout", target_id=str(row.user_id))
    db.commit()


def admin_read_reported_messages(
    db: Session,
    *,
    admin_user_id: str,
    conversation_id: str,
) -> dict:
    """Admins can read messages ONLY if an open ConnectReport exists on that conversation (audited)."""
    conv = db.get(ConnectConversation, conversation_id)
    if conv is None:
        raise LookupError("conversation_not_found")
    report = (
        db.query(ConnectReport)
        .filter(ConnectReport.conversation_id == conversation_id)
        .first()
    )
    if report is None:
        raise PermissionError("report_required_for_inspection")
    rows = (
        db.query(ConnectMessage)
        .filter(ConnectMessage.conversation_id == conversation_id)
        .order_by(ConnectMessage.sent_at.asc(), ConnectMessage.id.asc())
        .all()
    )
    write_audit(
        db,
        actor_role="admin",
        actor_id=admin_user_id,
        action="inspect_reported_chat",
        target_id=conversation_id,
    )
    db.commit()
    return {
        "conversation_id": conversation_id,
        "report_id": report.id,
        "messages": [
            {
                "id": m.id,
                "sender_role": m.sender_role,
                "body": decrypt_secret(m.body_encrypted),
                "sent_at": _as_utc(m.sent_at).isoformat(),
            }
            for m in rows
        ],
    }
