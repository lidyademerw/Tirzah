"""FastAPI router and WebSocket hub for TIRZAH Connect v2."""

from __future__ import annotations

import hmac
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

import app.db as app_db
from app.config import settings
from app.db import get_db
from services import connect_v2, roles

router = APIRouter(tags=["connect-v2"])


# Active WebSocket connections per conversation_id -> list of (websocket, actor_role)
_WS_ROOMS: dict[str, list[tuple[WebSocket, str]]] = {}


class MatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    need: str = Field(default="", max_length=48)
    language: str = Field(default="en", max_length=16)
    channel: str = Field(default="in_app_chat", max_length=24)
    for_minor: bool = False


class RespondIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accept: bool


class ConversationCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(min_length=8, max_length=40)
    volunteer_id: int
    seeker_alias: str = Field(default="", max_length=60)
    for_minor: bool = False


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=40)


class EndConversationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str | None = Field(default=None, max_length=40)
    block_volunteer: bool = False


class VolunteerRegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alias: str = Field(min_length=2, max_length=120)
    role: str = Field(max_length=32)
    languages: list[str] = Field(min_length=1, max_length=4)
    specialties: list[str] = Field(min_length=1, max_length=5)
    bio: str = Field(default="", max_length=400)
    organization_ref: str = Field(default="", max_length=160)
    availability_hours: str = Field(default="", max_length=120)
    contacts: dict[str, str] = Field(default_factory=dict)
    shareable_channels: list[str] = Field(default_factory=list)
    safeguarding_trained: bool = False
    conduct_agreed: bool
    confidentiality_agreed: bool


class VolunteerPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    availability: str | None = None
    instant_share: bool | None = None
    shareable_channels: dict[str, bool] | None = None


class AdminVolunteerPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(max_length=24)
    safeguarding_trained: bool | None = None


def _err(exc: Exception):
    msg = str(exc)
    if isinstance(exc, LookupError):
        return JSONResponse({"error": msg}, status_code=404)
    if isinstance(exc, PermissionError):
        if msg == "rate_limited":
            return JSONResponse({"error": msg}, status_code=429)
        if msg == "minor_safeguarding_required":
            return JSONResponse({"error": msg}, status_code=409)
        return JSONResponse({"error": msg}, status_code=403)
    if isinstance(exc, ValueError):
        if msg == "uploads_not_accepted":
            return JSONResponse({"error": msg}, status_code=415)
        return JSONResponse({"error": msg}, status_code=422)
    return JSONResponse({"error": "bad_request"}, status_code=400)


def _require_admin(
    db: Session,
    x_role_token: str | None,
    x_connect_token: str | None,
) -> str | None:
    """Return reviewer id or None if unauthorized."""
    if x_connect_token and settings.connect_admin:
        if hmac.compare_digest(x_connect_token.strip(), settings.connect_admin):
            return "connect_admin"
    if x_role_token:
        try:
            account = roles.current_account(db, x_role_token)
            if account.role == "admin":
                return f"admin_{account.id}"
        except (PermissionError, ValueError):
            return None
    return None


@router.get("/api/connect/volunteers")
def get_volunteers(
    need: str = Query(default=""),
    language: str = Query(default=""),
    channel: str = Query(default=""),
    for_minor: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return connect_v2.list_volunteers(
        db,
        need=need.strip() or None,
        language=language.strip() or None,
        channel=channel.strip() or None,
        for_minor=for_minor,
    )


@router.post("/api/connect/match")
def post_match(body: MatchIn, db: Session = Depends(get_db)):
    return connect_v2.match_volunteers(
        db,
        need=body.need,
        language=body.language,
        channel=body.channel,
        for_minor=body.for_minor,
    )


@router.post("/api/connect/requests/{request_id}/respond")
def respond_to_request(
    request_id: str,
    body: RespondIn,
    db: Session = Depends(get_db),
    x_volunteer_token: str | None = Header(default=None),
):
    vol = connect_v2.volunteer_from_token(db, x_volunteer_token or "")
    if vol is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    try:
        return connect_v2.respond_contact_request(
            db,
            volunteer=vol,
            request_id=request_id,
            accept=body.accept,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)


@router.get("/api/connect/requests/{request_id}/contact")
def get_revealed_contact(
    request_id: str,
    session_id: str = Query(default=""),
    x_session_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    sid = (x_session_id or session_id or "").strip()
    if not sid:
        return JSONResponse({"error": "session_required"}, status_code=401)
    try:
        return connect_v2.reveal_contact_details(
            db,
            request_id=request_id,
            seeker_session_id=sid,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)


@router.post("/api/connect/conversations")
def create_chat_conversation(body: ConversationCreateIn, db: Session = Depends(get_db)):
    try:
        return connect_v2.create_conversation(
            db,
            seeker_session_id=body.session_id,
            volunteer_id=body.volunteer_id,
            seeker_alias=body.seeker_alias,
            for_minor=body.for_minor,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)


@router.get("/api/connect/conversations/{conversation_id}/messages")
def get_chat_messages(
    conversation_id: str,
    session_id: str = Query(default=""),
    x_session_id: str | None = Header(default=None),
    x_volunteer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    sid = (x_session_id or session_id or "").strip() or None
    try:
        return connect_v2.list_conversation_messages(
            db,
            conversation_id=conversation_id,
            seeker_session_id=sid,
            volunteer_token=x_volunteer_token,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)


async def _broadcast(
    conversation_id: str,
    payload: dict,
    *,
    exclude_ws: WebSocket | None = None,
) -> None:
    peers = list(_WS_ROOMS.get(conversation_id, []))
    dead: list[tuple[WebSocket, str]] = []
    text = json.dumps(payload)
    for ws, role in peers:
        if exclude_ws is not None and ws is exclude_ws:
            continue
        try:
            await ws.send_text(text)
        except Exception:
            dead.append((ws, role))
    if dead and conversation_id in _WS_ROOMS:
        _WS_ROOMS[conversation_id] = [entry for entry in _WS_ROOMS[conversation_id] if entry not in dead]


@router.post("/api/connect/conversations/{conversation_id}/messages")
async def post_chat_message(
    conversation_id: str,
    body: MessageIn,
    x_session_id: str | None = Header(default=None),
    x_volunteer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    sid = (x_session_id or body.session_id or "").strip() or None
    try:
        result = connect_v2.send_chat_message(
            db,
            conversation_id=conversation_id,
            body=body.body,
            seeker_session_id=sid,
            volunteer_token=x_volunteer_token,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)

    await _broadcast(
        conversation_id,
        {
            "type": "message",
            "message": result["message"],
            "crisis_alert": result["crisis_alert"],
            "crisis_guidance": result["crisis_guidance"],
            "volunteer_prompt": result["volunteer_prompt"],
        },
    )
    return result


@router.post("/api/connect/conversations/{conversation_id}/end")
async def post_end_conversation(
    conversation_id: str,
    body: EndConversationIn,
    x_session_id: str | None = Header(default=None),
    x_volunteer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    sid = (x_session_id or body.session_id or "").strip() or None
    try:
        data = connect_v2.end_conversation(
            db,
            conversation_id=conversation_id,
            seeker_session_id=sid,
            volunteer_token=x_volunteer_token,
            block_volunteer=body.block_volunteer,
        )
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)
    await _broadcast(conversation_id, {"type": "status", "status": data["status"]})
    return data


@router.delete("/api/connect/conversations/{conversation_id}")
async def delete_chat_conversation(
    conversation_id: str,
    session_id: str = Query(default=""),
    x_session_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    sid = (x_session_id or session_id or "").strip()
    if not sid:
        return JSONResponse({"error": "session_required"}, status_code=401)
    try:
        connect_v2.delete_conversation(db, conversation_id=conversation_id, seeker_session_id=sid)
    except (LookupError, PermissionError, ValueError) as exc:
        return _err(exc)
    await _broadcast(conversation_id, {"type": "deleted"})
    return {"deleted": True, "id": conversation_id}


@router.websocket("/ws/connect/{conversation_id}")
async def ws_connect_chat(websocket: WebSocket, conversation_id: str):
    session_id = websocket.query_params.get("session_id", "").strip() or None
    volunteer_token = websocket.query_params.get("volunteer_token", "").strip() or None
    app_db.get_engine()
    db = app_db.SessionLocal()
    try:
        try:
            _conv, actor_role = connect_v2.authorize_conversation_actor(
                db,
                conversation_id=conversation_id,
                seeker_session_id=session_id,
                volunteer_token=volunteer_token,
            )
        except (LookupError, PermissionError):
            await websocket.close(code=4403)
            return
    finally:
        db.close()

    await websocket.accept()
    room = _WS_ROOMS.setdefault(conversation_id, [])
    entry = (websocket, actor_role)
    room.append(entry)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                frame = json.loads(raw)
            except ValueError:
                await websocket.send_text(json.dumps({"type": "error", "error": "invalid_json"}))
                continue

            kind = frame.get("type")
            if kind == "typing":
                await _broadcast(
                    conversation_id,
                    {"type": "typing", "sender_role": actor_role, "active": bool(frame.get("active", True))},
                    exclude_ws=websocket,
                )
            elif kind == "read":
                app_db.get_engine()
                db = app_db.SessionLocal()
                try:
                    connect_v2.list_conversation_messages(
                        db,
                        conversation_id=conversation_id,
                        seeker_session_id=session_id,
                        volunteer_token=volunteer_token,
                    )
                finally:
                    db.close()
                await _broadcast(
                    conversation_id,
                    {"type": "read", "reader_role": actor_role, "read_at": datetime.now(timezone.utc).isoformat()},
                    exclude_ws=websocket,
                )
            elif kind == "message":
                app_db.get_engine()
                db = app_db.SessionLocal()
                try:
                    res = connect_v2.send_chat_message(
                        db,
                        conversation_id=conversation_id,
                        body=str(frame.get("body") or ""),
                        seeker_session_id=session_id,
                        volunteer_token=volunteer_token,
                    )
                except (LookupError, PermissionError, ValueError) as exc:
                    await websocket.send_text(json.dumps({"type": "error", "error": str(exc)}))
                    continue
                finally:
                    db.close()

                await _broadcast(
                    conversation_id,
                    {
                        "type": "message",
                        "message": res["message"],
                        "crisis_alert": res["crisis_alert"],
                        "crisis_guidance": res["crisis_guidance"],
                        "volunteer_prompt": res["volunteer_prompt"],
                    },
                )
    except WebSocketDisconnect:
        pass
    finally:
        if conversation_id in _WS_ROOMS:
            _WS_ROOMS[conversation_id] = [item for item in _WS_ROOMS[conversation_id] if item != entry]
            if not _WS_ROOMS[conversation_id]:
                _WS_ROOMS.pop(conversation_id, None)


@router.post("/api/volunteers/register")
def register_volunteer_route(body: VolunteerRegisterIn, db: Session = Depends(get_db)):
    try:
        return connect_v2.register_volunteer(
            db,
            alias=body.alias,
            role=body.role,
            languages=body.languages,
            specialties=body.specialties,
            bio=body.bio,
            organization_ref=body.organization_ref,
            availability_hours=body.availability_hours,
            contacts=body.contacts,
            shareable_channels=body.shareable_channels,
            safeguarding_trained=body.safeguarding_trained,
            conduct_agreed=body.conduct_agreed,
            confidentiality_agreed=body.confidentiality_agreed,
        )
    except (ValueError, PermissionError) as exc:
        return _err(exc)


@router.get("/api/volunteers/me")
def get_volunteer_me(
    x_volunteer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    vol = connect_v2.volunteer_from_token(db, x_volunteer_token or "")
    if vol is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    return connect_v2.get_volunteer_dashboard(db, vol)


@router.patch("/api/volunteers/me")
def patch_volunteer_me(
    body: VolunteerPatchIn,
    x_volunteer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    vol = connect_v2.volunteer_from_token(db, x_volunteer_token or "")
    if vol is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    try:
        return connect_v2.update_volunteer_settings(
            db,
            vol,
            availability=body.availability,
            instant_share=body.instant_share,
            shareable_channels=body.shareable_channels,
        )
    except ValueError as exc:
        return _err(exc)


@router.get("/api/admin/volunteers")
def admin_get_volunteers(
    x_role_token: str | None = Header(default=None),
    x_connect_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    reviewer = _require_admin(db, x_role_token, x_connect_token)
    if reviewer is None:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    return connect_v2.admin_list_volunteers_and_reports(db)


@router.patch("/api/admin/volunteers/{volunteer_id}")
def admin_patch_volunteer(
    volunteer_id: int,
    body: AdminVolunteerPatchIn,
    x_role_token: str | None = Header(default=None),
    x_connect_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    reviewer = _require_admin(db, x_role_token, x_connect_token)
    if reviewer is None:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    try:
        return connect_v2.admin_decide_volunteer(
            db,
            volunteer_id=volunteer_id,
            action=body.action,
            safeguarding_trained=body.safeguarding_trained,
            reviewer=reviewer,
        )
    except (LookupError, ValueError) as exc:
        return _err(exc)


@router.post("/api/admin/conversations/{conversation_id}/freeze")
async def admin_freeze_chat(
    conversation_id: str,
    x_role_token: str | None = Header(default=None),
    x_connect_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    reviewer = _require_admin(db, x_role_token, x_connect_token)
    if reviewer is None:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    try:
        data = connect_v2.admin_freeze_conversation(db, conversation_id=conversation_id, reviewer=reviewer)
    except LookupError as exc:
        return _err(exc)
    await _broadcast(conversation_id, {"type": "status", "status": "frozen"})
    return data
