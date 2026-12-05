"""Role routes. The account row decides the role after the password check."""

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db import get_db
from services import roles

router = APIRouter(prefix="/api/roles", tags=["roles"])


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handle: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=1, max_length=80)


class DemoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(max_length=16)


class VolunteerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handle: str = Field(min_length=3, max_length=40)
    password: str = Field(default="", max_length=80)
    display_name: str = Field(min_length=2, max_length=160)
    summary: str = Field(min_length=8, max_length=400)
    languages: list[str] = Field(min_length=1, max_length=4)
    category: str = Field(max_length=32)
    availability: str = Field(default="limited", max_length=24)
    contact_kind: str = Field(max_length=16)
    contact_value: str = Field(min_length=3, max_length=120)
    reference_name: str = Field(default="", max_length=160)
    reference_contact_kind: str = Field(default="", max_length=16)
    reference_contact_value: str = Field(default="", max_length=120)
    reference_permission: bool = False
    conduct_agreed: bool


class RequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=8, max_length=40)
    supporter_id: int
    support_type: str = Field(max_length=24)
    note: str = Field(default="", max_length=280)
    contact_kind: str = Field(default="none", max_length=16)
    contact_value: str = Field(default="", max_length=80)
    for_minor: bool = False


class AvailabilityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    availability: str = Field(max_length=24)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


def _fail(exc: Exception):
    if isinstance(exc, PermissionError) and str(exc) == "forbidden":
        return JSONResponse({"error": "forbidden"}, status_code=403)
    if isinstance(exc, PermissionError) and str(exc) == "minor":
        return JSONResponse({"error": "minor"}, status_code=409)
    if isinstance(exc, PermissionError):
        return JSONResponse({"error": "auth"}, status_code=401)
    return JSONResponse({"error": "invalid"}, status_code=422)


def _token(header: str | None) -> str:
    return header or ""


@router.get("/demo")
def demo_info():
    return roles.public_demo()


@router.post("/demo")
def demo_enter(body: DemoIn, db: Session = Depends(get_db)):
    try:
        return roles.demo_login(db, body.kind)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/login")
def sign_in(body: LoginIn, db: Session = Depends(get_db)):
    try:
        return roles.login(db, body.handle, body.password)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/volunteers")
def apply(body: VolunteerIn, db: Session = Depends(get_db)):
    try:
        return roles.register_volunteer(db, body.model_dump())
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/me")
def me(db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.current(db, _token(x_role_token))
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/me/requests")
def mine(db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.my_requests(db, _token(x_role_token))
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/me/requests")
def send_request(body: RequestIn, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.create_my_request(db, _token(x_role_token), body.model_dump())
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/me/requests/{request_id}/withdraw")
def withdraw(request_id: str, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.withdraw_mine(db, _token(x_role_token), request_id)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/volunteer")
def volunteer(db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.volunteer_home(db, _token(x_role_token))
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/volunteer/status")
def volunteer_status(db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.volunteer_status(db, _token(x_role_token))
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/volunteer/availability")
def availability(body: AvailabilityIn, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.set_availability(db, _token(x_role_token), body.availability)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/volunteer/requests/{request_id}/accept")
def accept(request_id: str, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.volunteer_decide(db, _token(x_role_token), request_id, True)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/volunteer/requests/{request_id}/decline")
def decline(request_id: str, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.volunteer_decide(db, _token(x_role_token), request_id, False)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.get("/admin")
def admin(db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.admin_home(db, _token(x_role_token))
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/admin/applications/{application_id}")
def review(application_id: int, body: DecisionIn, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.decide_application(db, _token(x_role_token), application_id, body.approve)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)


@router.post("/admin/accounts/{user_id}/suspend")
def suspend(user_id: int, db: Session = Depends(get_db), x_role_token: str | None = Header(default=None)):
    try:
        return roles.suspend_account(db, _token(x_role_token), user_id)
    except (ValueError, PermissionError) as exc:
        return _fail(exc)
