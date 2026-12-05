"""Authentication & RBAC router and dependencies for TIRZAH Connect."""

from __future__ import annotations

import hmac
import secrets
from dataclasses import dataclass

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import ConnectConversation, ConnectUser, SessionRow, Volunteer
from services import connect_auth, connect_v2, roles

router = APIRouter(tags=["connect-auth"])

SEEKER_COOKIE = "tirzah_seeker"
REFRESH_COOKIE = "tirzah_refresh"
CSRF_COOKIE = "tirzah_csrf"


@dataclass(frozen=True)
class SeekerActor:
    session_id: str
    owner_key: str
    nickname: str
    is_anonymous_v2: bool = True


def _client_ip(request: Request) -> str:
    return (request.client.host if request.client else "") or "local"


def _is_https(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    return proto == "https"


def _set_seeker_cookies(response: JSONResponse, request: Request, raw_token: str) -> None:
    secure = _is_https(request)
    max_age = settings.seeker_session_hours * 3600
    response.set_cookie(
        key=SEEKER_COOKIE,
        value=raw_token,
        httponly=True,
        secure=secure,
        samesite="strict",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=secrets.token_urlsafe(16),
        httponly=False,
        secure=secure,
        samesite="strict",
        max_age=max_age,
        path="/",
    )


def _set_refresh_cookie(response: JSONResponse, request: Request, raw_refresh: str) -> None:
    secure = _is_https(request)
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=raw_refresh,
        httponly=True,
        secure=secure,
        samesite="strict",
        max_age=7 * 24 * 3600,
        path="/api/auth",
    )


def _clear_auth_cookies(response: JSONResponse) -> None:
    response.delete_cookie(SEEKER_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


def check_csrf_for_cookies(
    request: Request,
    tirzah_seeker: str | None = Cookie(default=None),
    tirzah_csrf: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None),
) -> None:
    """Enforce CSRF double-submit or Same-Origin verification on cookie-based unsafe requests."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    if not tirzah_seeker:
        return
    # Allow explicit non-cookie header tokens too, otherwise verify double-submit CSRF or same-origin host
    if x_csrf_token and tirzah_csrf and hmac.compare_digest(x_csrf_token, tirzah_csrf):
        return
    origin = request.headers.get("origin") or request.headers.get("referer") or ""
    if origin:
        req_host = request.headers.get("host") or ""
        if req_host and req_host in origin:
            return
        if "127.0.0.1" in origin or "localhost" in origin:
            return
        raise HTTPException(status_code=403, detail="csrf_mismatch")


def resolve_seeker_actor(
    db: Session,
    *,
    cookie_token: str | None = None,
    header_token: str | None = None,
    legacy_session_id: str | None = None,
) -> SeekerActor | None:
    raw = (header_token or cookie_token or "").strip()
    if raw:
        sess = connect_auth.resolve_seeker_session(db, raw)
        if sess is not None:
            return SeekerActor(
                session_id=sess.id,
                owner_key=sess.owner_key,
                nickname=sess.nickname_optional,
                is_anonymous_v2=True,
            )
    if legacy_session_id:
        row = db.get(SessionRow, legacy_session_id.strip())
        if row is not None:
            return SeekerActor(
                session_id=row.id,
                owner_key=row.id,
                nickname="",
                is_anonymous_v2=False,
            )
    return None


def require_seeker_session(
    request: Request,
    db: Session = Depends(get_db),
    tirzah_seeker: str | None = Cookie(default=None),
    x_seeker_token: str | None = Header(default=None),
    x_session_id: str | None = Header(default=None),
    session_id: str | None = None,
    _=Depends(check_csrf_for_cookies),
) -> SeekerActor:
    actor = resolve_seeker_actor(
        db,
        cookie_token=tirzah_seeker,
        header_token=x_seeker_token,
        legacy_session_id=x_session_id or session_id,
    )
    if actor is None:
        raise HTTPException(status_code=401, detail="seeker_session_required")
    return actor


def require_volunteer(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_volunteer_token: str | None = Header(default=None),
) -> Volunteer:
    if authorization and authorization.lower().startswith("bearer "):
        claims = connect_auth.verify_access_token(authorization[7:].strip())
        if claims and claims.get("role") == "volunteer" and claims.get("vid") is not None:
            user = db.get(ConnectUser, int(claims["sub"]))
            vol = db.get(Volunteer, int(claims["vid"]))
            if (
                user is not None
                and user.status == "approved"
                and vol is not None
                and connect_v2.is_volunteer_active(vol)
            ):
                return vol
            raise HTTPException(status_code=403, detail="volunteer_unavailable")
        raise HTTPException(status_code=401, detail="invalid_access_token")

    if x_volunteer_token:
        vol = connect_v2.volunteer_from_token(db, x_volunteer_token)
        if vol is not None and connect_v2.is_volunteer_active(vol):
            return vol
        raise HTTPException(status_code=403, detail="volunteer_unavailable")

    raise HTTPException(status_code=401, detail="volunteer_auth_required")


def require_admin(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_role_token: str | None = Header(default=None),
    x_connect_token: str | None = Header(default=None),
) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        claims = connect_auth.verify_access_token(authorization[7:].strip())
        if claims and claims.get("role") == "admin":
            user = db.get(ConnectUser, int(claims["sub"]))
            if user is not None and user.status == "approved":
                return f"admin_{user.id}"
        raise HTTPException(status_code=403, detail="admin_required")

    if x_connect_token and settings.connect_admin:
        if hmac.compare_digest(x_connect_token.strip(), settings.connect_admin):
            return "connect_admin"

    if x_role_token:
        try:
            account = roles.current_account(db, x_role_token)
            if account.role == "admin":
                return f"admin_{account.id}"
        except (PermissionError, ValueError):
            pass

    raise HTTPException(status_code=403, detail="admin_required")


class SeekerSessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nickname: str = Field(default="", max_length=60)


class ResumeUseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resume_code: str = Field(min_length=4, max_length=120)
    nickname: str = Field(default="", max_length=60)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_or_phone: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class MfaVerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mfa_ticket: str = Field(min_length=10, max_length=512)
    code: str = Field(min_length=4, max_length=12)


class RefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str | None = Field(default=None, max_length=256)


@router.get("/api/auth/challenge")
def get_pow_challenge():
    return connect_auth.issue_pow_challenge()


@router.post("/api/auth/seeker/session")
def create_seeker_session(request: Request, body: SeekerSessionIn, db: Session = Depends(get_db)):
    try:
        connect_auth.enforce_rate_limit("seeker_session", _client_ip(request), limit=30, window_seconds=60)
    except PermissionError:
        return JSONResponse({"error": "rate_limited"}, status_code=429)

    sess, raw_token = connect_auth.issue_seeker_session(db, nickname=body.nickname)
    payload = {
        "session_id": sess.id,
        "seeker_token": raw_token,
        "nickname": sess.nickname_optional,
        "expires_at": sess.expires_at.isoformat(),
        "notice": "No account needed. We don't ask for your name, phone or email.",
    }
    resp = JSONResponse(payload)
    _set_seeker_cookies(resp, request, raw_token)
    return resp


@router.get("/api/auth/seeker/me")
def get_seeker_me(actor: SeekerActor = Depends(require_seeker_session), db: Session = Depends(get_db)):
    convs = (
        db.query(ConnectConversation)
        .filter(
            (ConnectConversation.owner_key == actor.owner_key)
            | (ConnectConversation.seeker_session_id == actor.session_id)
        )
        .order_by(ConnectConversation.created_at.desc())
        .all()
    )
    return {
        "session_id": actor.session_id,
        "nickname": actor.nickname,
        "conversations": [connect_v2.serialize_conversation(db, c) for c in convs],
    }


@router.post("/api/auth/seeker/resume-code")
def post_create_resume_code(
    request: Request,
    actor: SeekerActor = Depends(require_seeker_session),
    db: Session = Depends(get_db),
):
    if not actor.is_anonymous_v2:
        raise HTTPException(status_code=400, detail="anonymous_seeker_session_required")
    from app.models import SeekerSession

    sess = db.get(SeekerSession, actor.session_id)
    if sess is None:
        raise HTTPException(status_code=401, detail="seeker_session_required")
    try:
        connect_auth.enforce_rate_limit("resume_create", actor.session_id, limit=5, window_seconds=60)
    except PermissionError:
        return JSONResponse({"error": "rate_limited"}, status_code=429)
    return connect_auth.create_resume_code(db, sess)


@router.post("/api/auth/seeker/resume")
def post_use_resume_code(request: Request, body: ResumeUseIn, db: Session = Depends(get_db)):
    try:
        connect_auth.enforce_rate_limit("resume_use", _client_ip(request), limit=12, window_seconds=60)
        sess, raw_token = connect_auth.redeem_resume_code(db, code=body.resume_code, nickname=body.nickname)
    except PermissionError as exc:
        code = str(exc)
        status = 429 if code in {"rate_limited", "resume_code_locked"} else 401
        return JSONResponse(
            {"error": "Unable to resume chat with that code. Check the code or wait if locked."},
            status_code=status,
        )
    except ValueError:
        return JSONResponse({"error": "Invalid resume code."}, status_code=422)

    convs = (
        db.query(ConnectConversation)
        .filter(
            (ConnectConversation.owner_key == sess.owner_key)
            | (ConnectConversation.seeker_session_id == sess.id)
        )
        .order_by(ConnectConversation.created_at.desc())
        .all()
    )
    resp = JSONResponse(
        {
            "session_id": sess.id,
            "seeker_token": raw_token,
            "nickname": sess.nickname_optional,
            "expires_at": sess.expires_at.isoformat(),
            "conversations": [connect_v2.serialize_conversation(db, c) for c in convs],
        }
    )
    _set_seeker_cookies(resp, request, raw_token)
    return resp


@router.post("/api/auth/seeker/end-delete")
def post_seeker_end_and_delete(
    actor: SeekerActor = Depends(require_seeker_session),
    db: Session = Depends(get_db),
):
    if actor.is_anonymous_v2:
        from app.models import SeekerSession

        sess = db.get(SeekerSession, actor.session_id)
        if sess is not None:
            connect_auth.revoke_seeker_session(db, sess, wipe_conversations=True)
    resp = JSONResponse({"deleted": True, "session_revoked": True})
    _clear_auth_cookies(resp)
    return resp


@router.post("/api/auth/login")
def post_auth_login(request: Request, body: LoginIn, db: Session = Depends(get_db)):
    try:
        connect_auth.enforce_rate_limit("login", _client_ip(request), limit=15, window_seconds=60)
        return connect_auth.start_password_login(
            db, email_or_phone=body.email_or_phone, password=body.password
        )
    except PermissionError as exc:
        status = 429 if str(exc) == "rate_limited" else 401
        return JSONResponse({"error": "Invalid credentials or unapproved account."}, status_code=status)


@router.post("/api/auth/mfa/verify")
def post_auth_mfa_verify(request: Request, body: MfaVerifyIn, db: Session = Depends(get_db)):
    try:
        connect_auth.enforce_rate_limit("mfa_verify", _client_ip(request), limit=15, window_seconds=60)
        data, raw_refresh = connect_auth.complete_mfa_login(
            db, mfa_ticket=body.mfa_ticket, code=body.code
        )
    except PermissionError as exc:
        status = 429 if str(exc) == "rate_limited" else 401
        return JSONResponse({"error": "Invalid or expired verification code."}, status_code=status)

    resp = JSONResponse({**data, "refresh_token": raw_refresh})
    _set_refresh_cookie(resp, request, raw_refresh)
    return resp


@router.post("/api/auth/refresh")
def post_auth_refresh(
    request: Request,
    body: RefreshIn | None = None,
    tirzah_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    raw = (body.refresh_token if body and body.refresh_token else None) or tirzah_refresh
    try:
        data, new_refresh = connect_auth.rotate_refresh_token(db, raw)
    except PermissionError:
        return JSONResponse({"error": "Invalid or expired session."}, status_code=401)
    resp = JSONResponse({**data, "refresh_token": new_refresh})
    _set_refresh_cookie(resp, request, new_refresh)
    return resp


@router.post("/api/auth/logout")
def post_auth_logout(
    body: RefreshIn | None = None,
    tirzah_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    raw = (body.refresh_token if body and body.refresh_token else None) or tirzah_refresh
    connect_auth.logout_tokens(db, raw_refresh=raw)
    resp = JSONResponse({"logged_out": True})
    _clear_auth_cookies(resp)
    return resp


@router.post("/api/auth/logout-all")
def post_auth_logout_all(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not authorization or not authorization.lower().startswith("bearer "):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    claims = connect_auth.verify_access_token(authorization[7:].strip())
    if not claims:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    connect_auth.logout_tokens(db, all_devices_user_id=int(claims["sub"]))
    resp = JSONResponse({"logged_out_all": True})
    _clear_auth_cookies(resp)
    return resp


@router.get("/api/admin/conversations/{conversation_id}/messages")
def admin_inspect_reported_conversation(
    conversation_id: str,
    admin_id: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admins can inspect chat messages ONLY when a formal ConnectReport exists on that conversation."""
    try:
        return connect_auth.admin_read_reported_messages(
            db, admin_user_id=admin_id, conversation_id=conversation_id
        )
    except LookupError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except PermissionError as exc:
        return JSONResponse({"error": str(exc)}, status_code=403)
