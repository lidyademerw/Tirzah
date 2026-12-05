"""HTTP surface for TIRZAH Connect.

Public reads return approved profiles. A request is stored only after the
person confirms it. Desk and review routes require a token.
"""

import json

from fastapi import APIRouter, Body, Cookie, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ConnectOrganization
from routers.connect_auth import check_csrf_for_cookies, resolve_seeker_actor
from services import connect, connect_auth, connect_v2

router = APIRouter(prefix="/api/connect", tags=["connect"])


class ApplicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=2, max_length=160)
    category: str = Field(max_length=24)
    role_title: str = Field(min_length=2, max_length=120)
    organization_name: str = Field(default="", max_length=160)
    verification_type: str = Field(max_length=24)
    summary: str = Field(min_length=8, max_length=400)
    languages: list[str] = Field(min_length=1, max_length=4)
    support_areas: list[str] = Field(min_length=1, max_length=3)
    availability: str = Field(default="limited", max_length=24)


class RequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=8, max_length=40)
    supporter_id: int
    support_type: str = Field(max_length=24)
    note: str = Field(default="", max_length=280)
    contact_kind: str = Field(default="none", max_length=16)
    contact_value: str = Field(default="", max_length=80)
    confirmed: bool
    for_minor: bool = False


class WithdrawIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=8, max_length=40)


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=8, max_length=40)
    supporter_id: int
    reason: str = Field(max_length=24)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(default="", max_length=160)
    password: str = Field(min_length=1, max_length=80)


class AvailabilityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    availability: str = Field(max_length=24)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


class SuspendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suspended: bool = True


def _fail(exc: Exception):
    if isinstance(exc, PermissionError) and str(exc) == "minor":
        return JSONResponse({"error": "minor"}, status_code=409)
    if isinstance(exc, PermissionError) and str(exc) == "rate":
        return JSONResponse({"error": "rate"}, status_code=429)
    if isinstance(exc, PermissionError):
        return JSONResponse({"error": "auth"}, status_code=401)
    return JSONResponse({"error": "invalid"}, status_code=422)


@router.get("")
def directory(category: str | None = None, q: str | None = None, db: Session = Depends(get_db)):
    if category and category not in connect.CATEGORIES:
        return JSONResponse({"error": "invalid"}, status_code=422)
    if q and len(q) > 80:
        return JSONResponse({"error": "invalid"}, status_code=422)
    organizations = [
        {
            "id": row.id,
            "display_name": row.display_name,
            "summary": row.summary,
            "languages": json.loads(row.languages_json or "[]"),
            "support_areas": json.loads(row.support_areas_json or "[]"),
            "fictional": row.fictional,
        }
        for row in db.query(ConnectOrganization).filter(ConnectOrganization.status == "active").all()
    ]
    return {"profiles": connect.list_public(db, category, q), "organizations": organizations}


@router.post("/applications")
def apply(body: ApplicationIn, db: Session = Depends(get_db)):
    try:
        return connect.submit_application(db, body.model_dump())
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/requests")
def request_support(
    request: Request,
    raw: dict = Body(...),
    tirzah_seeker: str | None = Cookie(default=None),
    x_seeker_token: str | None = Header(default=None),
    x_session_id: str | None = Header(default=None),
    _=Depends(check_csrf_for_cookies),
    db: Session = Depends(get_db),
):
    if "volunteer_id" in raw:
        actor = resolve_seeker_actor(
            db,
            cookie_token=tirzah_seeker,
            header_token=x_seeker_token,
            legacy_session_id=x_session_id or raw.get("session_id"),
        )
        if actor is None:
            return JSONResponse({"error": "seeker_session_required"}, status_code=401)
        try:
            ip = (request.client.host if request.client else "") or "local"
            connect_auth.enforce_rate_limit("contact_req_ip", ip, limit=20, window_seconds=60)
            connect_auth.enforce_rate_limit("contact_req_sess", actor.session_id, limit=10, window_seconds=60)
            return connect_v2.create_contact_request(
                db,
                seeker_session_id=actor.session_id,
                volunteer_id=int(raw["volunteer_id"]),
                need=str(raw.get("need") or ""),
                preferred_language=str(raw.get("preferred_language") or "en"),
                preferred_channel=str(raw.get("preferred_channel") or "in_app_chat"),
                shared_fields=list(raw.get("shared_fields") or []),
                note=str(raw.get("note") or ""),
                for_minor=bool(raw.get("for_minor", False)),
                consent_confirmed=bool(raw.get("confirmed") or raw.get("consent_confirmed")),
            )
        except LookupError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        except PermissionError as exc:
            code = str(exc)
            if code == "rate_limited":
                return JSONResponse({"error": code}, status_code=429)
            return JSONResponse({"error": code}, status_code=409 if code == "minor_safeguarding_required" else 403)
        except ValueError as exc:
            code = str(exc)
            return JSONResponse({"error": code}, status_code=415 if code == "uploads_not_accepted" else 422)
    try:
        body = RequestIn(**raw)
        return connect.preview_or_create_request(db, body.model_dump())
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/requests/{request_id}/withdraw")
def withdraw(request_id: str, body: WithdrawIn, db: Session = Depends(get_db)):
    try:
        return connect.withdraw_request(db, request_id, body.session_id)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/reports")
def report(
    raw: dict = Body(...),
    tirzah_seeker: str | None = Cookie(default=None),
    x_seeker_token: str | None = Header(default=None),
    x_session_id: str | None = Header(default=None),
    _=Depends(check_csrf_for_cookies),
    db: Session = Depends(get_db),
):
    if "volunteer_id" in raw or "conversation_id" in raw:
        actor = resolve_seeker_actor(
            db,
            cookie_token=tirzah_seeker,
            header_token=x_seeker_token,
            legacy_session_id=x_session_id or raw.get("session_id"),
        )
        sid = actor.session_id if actor else str(raw.get("session_id") or "")
        if not sid:
            return JSONResponse({"error": "seeker_session_required"}, status_code=401)
        try:
            return connect_v2.create_safety_report(
                db,
                session_id=sid,
                reason=str(raw.get("reason") or ""),
                conversation_id=raw.get("conversation_id"),
                volunteer_id=raw.get("volunteer_id"),
                details=str(raw.get("details") or ""),
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
    try:
        body = ReportIn(**raw)
        return connect.report_supporter(db, body.session_id, body.supporter_id, body.reason)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/desk/login")
def desk_login(body: LoginIn, db: Session = Depends(get_db)):
    try:
        return connect.login_supporter(db, body.display_name, body.password)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/desk")
def desk_home(db: Session = Depends(get_db), x_connect_token: str | None = Header(default=None)):
    try:
        return connect.supporter_home(db, x_connect_token or "")
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/desk/availability")
def desk_availability(
    body: AvailabilityIn,
    db: Session = Depends(get_db),
    x_connect_token: str | None = Header(default=None),
):
    try:
        return connect.set_availability(db, x_connect_token or "", body.availability)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/desk/requests/{request_id}/accept")
def accept(
    request_id: str,
    db: Session = Depends(get_db),
    x_connect_token: str | None = Header(default=None),
):
    try:
        return connect.decide_request(db, x_connect_token or "", request_id, True)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/desk/requests/{request_id}/decline")
def decline(
    request_id: str,
    db: Session = Depends(get_db),
    x_connect_token: str | None = Header(default=None),
):
    try:
        return connect.decide_request(db, x_connect_token or "", request_id, False)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/admin/login")
def admin_login(body: LoginIn):
    try:
        return connect.login_admin(body.password)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/admin")
def admin_home(db: Session = Depends(get_db), x_connect_token: str | None = Header(default=None)):
    try:
        return connect.admin_queue(db, x_connect_token or "")
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/admin/applications/{application_id}")
def review(
    application_id: int,
    body: DecisionIn,
    db: Session = Depends(get_db),
    x_connect_token: str | None = Header(default=None),
):
    try:
        return connect.decide_application(db, x_connect_token or "", application_id, body.approve)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/admin/supporters/{supporter_id}")
def suspend(
    supporter_id: int,
    body: SuspendIn,
    db: Session = Depends(get_db),
    x_connect_token: str | None = Header(default=None),
):
    try:
        return connect.suspend_supporter(db, x_connect_token or "", supporter_id, body.suspended)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/admin/reports/{report_id}/close")
def close_report(
    report_id: int,
    db: Session = Depends(get_db),
    x_connect_token: str | None = Header(default=None),
):
    try:
        return connect.close_report(db, x_connect_token or "", report_id)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)
