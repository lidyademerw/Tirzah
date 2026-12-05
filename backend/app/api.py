"""HTTP API shared by the website and the USSD/SMS simulator.

Request models use extra=forbid so a name, a phone number, a story, or a file
field is rejected instead of stored. Validation errors do not echo the value
that was sent.
"""

import json
import re

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.catalog import PILLARS
from app.config import SHARED, settings
from app.content_loader import is_draft_content, load_locales, public_content
from content.library import public_reviewed
from app.engine import FlowError, present, reduce
from app.links import assess_link
from app.privacy import audit
from app.repo import (
    create_session,
    get_active,
    get_slip,
    issue_slip,
    public_slip,
    save_state,
    to_state,
    wipe,
)
from app.sms import apply_keyword
from app.speed import apply_speed, clear_speed, path_for, render_speed
from app.ussd import apply_digit, render
from services.find_channel import (
    apply_ussd_find,
    begin_ussd,
    clear_find,
    render_ussd_find,
    ussd_finding,
)
from services import roles as role_auth

router = APIRouter(prefix="/api")

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_SLIP = re.compile(r"^TZ-[A-Z2-9]{6}$")
_CODE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_KEYWORD = re.compile(r"^[A-Z]{2,16}$")
_DIGIT = re.compile(r"^[0-9]{0,1}$")


def _db():
    from app.db import get_db

    yield from get_db()


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str
    lang: str = "en"

    @field_validator("channel")
    @classmethod
    def check_channel(cls, value: str) -> str:
        if value not in {"web", "telegram", "ussd", "sms"}:
            raise ValueError("channel")
        return value

    @field_validator("lang")
    @classmethod
    def check_lang(cls, value: str) -> str:
        if value not in {"am", "en", "ti", "om"}:
            raise ValueError("lang")
        return value


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    flow: str | None = None
    key: str | None = None
    values: list[str] | None = None
    lang: str | None = None
    page: int | None = None

    @field_validator("type")
    @classmethod
    def kind(cls, value: str) -> str:
        if value not in {"open", "choose", "back", "set_lang", "toggle", "issue", "page"}:
            raise ValueError("type")
        return value

    @field_validator("values")
    @classmethod
    def codes(cls, value):
        if value is None:
            return value
        if len(value) > 12 or any(not _CODE.fullmatch(item) for item in value):
            raise ValueError("code")
        return value

    @field_validator("key")
    @classmethod
    def key_code(cls, value):
        if value is not None and not _CODE.fullmatch(value):
            raise ValueError("key")
        return value

    @field_validator("flow")
    @classmethod
    def flow_code(cls, value):
        if value is not None and not _CODE.fullmatch(value):
            raise ValueError("flow")
        return value

    @field_validator("lang")
    @classmethod
    def check_lang(cls, value):
        if value is not None and value not in {"am", "en", "ti", "om"}:
            raise ValueError("lang")
        return value


class UssdIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_ref: str
    latest: str = ""
    lang: str = "en"

    @field_validator("session_ref")
    @classmethod
    def check_ref(cls, value: str) -> str:
        # A UUID cannot be a phone number. All-digit refs are rejected by the pattern.
        if not _UUID.fullmatch(value):
            raise ValueError("ref")
        return value

    @field_validator("latest")
    @classmethod
    def check_digit(cls, value: str) -> str:
        if not _DIGIT.fullmatch(value):
            raise ValueError("digit")
        return value

    @field_validator("lang")
    @classmethod
    def check_lang(cls, value: str) -> str:
        if value not in {"am", "en", "ti", "om"}:
            raise ValueError("lang")
        return value


class SmsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_ref: str
    keyword: str
    lang: str = "en"

    @field_validator("session_ref")
    @classmethod
    def check_ref(cls, value: str) -> str:
        if not _UUID.fullmatch(value):
            raise ValueError("ref")
        return value

    @field_validator("keyword")
    @classmethod
    def check_keyword(cls, value: str) -> str:
        if not (_KEYWORD.fullmatch(value) or re.fullmatch(r"[1-9]", value)):
            raise ValueError("keyword")
        return value

    @field_validator("lang")
    @classmethod
    def check_lang(cls, value: str) -> str:
        if value not in {"am", "en", "ti", "om"}:
            raise ValueError("lang")
        return value


class GuideIn(BaseModel):
    """A note for the guide. It is not written onto the session."""

    model_config = ConfigDict(extra="forbid")
    text: str = ""
    consent: bool = False
    menu_only: bool = False

    @field_validator("text")
    @classmethod
    def short_note(cls, value: str) -> str:
        if len(value) > 800 or "data:image" in value.lower() or "data:video" in value.lower():
            raise ValueError("text")
        return value


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=500)

    @field_validator("url")
    @classmethod
    def single_line(cls, value: str) -> str:
        if "\n" in value or "\r" in value or "data:image" in value.lower():
            raise ValueError("url")
        return value


def _present(db: Session, row) -> dict:
    state = to_state(row)
    body = present(state)
    body["session_id"] = row.id
    body["channel"] = row.channel
    body["draft"] = _draft(body, db)
    if body["view"] == "services":
        body["services"] = filter_services(state.choices.get("region", [None])[0], state.choices.get("category", ["any"])[0])
        body["fictional"] = True
    slips = _slips_for(db, row.id)
    body["has_referral"] = bool(slips)
    if body["view"] == "slip":
        body["slip"] = public_slip(slips[-1]) if slips else None
    return body


def _draft(body: dict, db: Session) -> bool:
    ids = [body.get("content_id"), *body.get("extra_content_ids", [])]
    triage = body.get("triage") or {}
    ids.append(triage.get("summary_content_id"))
    ids.append(triage.get("uncertainty_content_id"))
    draft = False
    for item_id in ids:
        if item_id and is_draft_content(item_id, body["lang"], db):
            draft = True
    if body["view"] in {"services", "slip", "slip_preview"}:
        draft = True
    return draft


def _slips_for(db: Session, session_id: str):
    from app.models import ReferralSlipRow

    return db.query(ReferralSlipRow).filter(ReferralSlipRow.session_id == session_id).all()


def load_services() -> list[dict]:
    raw = json.loads((SHARED / "services.json").read_text(encoding="utf-8"))
    for item in raw:
        if item.get("fictional") is not True:
            raise ValueError("service must be fictional")
        if item.get("partner_status") != "potential_partner":
            raise ValueError("partner status")
        if item.get("confirmation") != "information_to_verify":
            raise ValueError("confirmation")
        if item.get("review_status") != "TODO_REVIEW":
            raise ValueError("service review")
        if "phone" in item or "address" in item or "narrative" in item:
            raise ValueError("service field")
    return raw


def filter_services(region: str | None, category: str | None) -> list[dict]:
    found = []
    for item in load_services():
        if region and item["region"] != region:
            continue
        if category and category != "any" and item["category"] != category:
            continue
        found.append(
            {
                "id": item["id"],
                "fictional": True,
                "partner_status": "potential_partner",
                "confirmation": "information_to_verify",
                "review_status": "TODO_REVIEW",
                "region": item["region"],
                "category": item["category"],
                "name": item["name"],
                "lat": item["lat"],
                "lng": item["lng"],
            }
        )
    return found


@router.get("/health")
def health():
    return {"ok": True, "service": "tirzah"}


@router.get("/meta")
def meta():
    return {
        "default_lang": settings.default_lang,
        "fictional": True,
        "pillars": [{"id": pillar["id"], "flows": list(pillar["flows"])} for pillar in PILLARS],
        "limits_key": "limits.body",
    }


@router.get("/locales/{lang}")
def locales(lang: str):
    if lang not in {"am", "en", "ti", "om"}:
        return JSONResponse({"error": "lang"}, status_code=404)
    return load_locales()[lang]


@router.get("/content/{item_id}")
def content(item_id: str, lang: str = "en", db: Session = Depends(_db)):
    if lang not in {"am", "en", "ti", "om"} or not re.fullmatch(r"[a-z0-9_.]+", item_id):
        return JSONResponse({"error": "content"}, status_code=404)
    from app.models import ReviewedContent

    row = (
        db.query(ReviewedContent)
        .filter(ReviewedContent.topic == item_id, ReviewedContent.language == lang)
        .one_or_none()
    )
    if row is not None:
        return public_reviewed(row)
    try:
        body = public_content(item_id, lang)
    except KeyError:
        return JSONResponse({"error": "content"}, status_code=404)
    body["topic"] = item_id
    body["language"] = lang
    body["content"] = body["text"]
    body["reviewer_role"] = ""
    body["reviewed_at"] = None
    body["version"] = 1
    body["status"] = "draft" if body["draft"] else "reviewed"
    return body


@router.post("/sessions")
def open_session(payload: SessionIn, db: Session = Depends(_db)):
    row = create_session(db, payload.channel, payload.lang)
    audit("session_created", channel=payload.channel, status="ok")
    return _present(db, row)


@router.get("/sessions/{session_id}")
def read_session(session_id: str, db: Session = Depends(_db)):
    if not _UUID.fullmatch(session_id):
        return JSONResponse({"error": "session"}, status_code=404)
    row = get_active(db, session_id)
    if row is None:
        return JSONResponse({"error": "session"}, status_code=404)
    return _present(db, row)


@router.post("/sessions/{session_id}/actions")
def act(session_id: str, payload: ActionIn, db: Session = Depends(_db)):
    if not _UUID.fullmatch(session_id):
        return JSONResponse({"error": "session"}, status_code=404)
    row = get_active(db, session_id)
    if row is None:
        return JSONResponse({"error": "session"}, status_code=404)
    try:
        state = reduce(to_state(row), payload.model_dump(exclude_none=True))
    except FlowError as exc:
        audit("flow_rejected", channel=row.channel, error=_safe_error(exc.code))
        return JSONResponse({"error": "flow"}, status_code=400)
    if payload.type == "issue":
        issue_slip(db, row, state)
        audit("slip_issued", channel=row.channel, status="ok")
    save_state(db, row, state)
    return _present(db, row)


@router.post("/sessions/{session_id}/guide")
def guide_message(session_id: str, payload: GuideIn, db: Session = Depends(_db)):
    if not _UUID.fullmatch(session_id):
        return JSONResponse({"error": "session"}, status_code=404)
    row = get_active(db, session_id)
    if row is None:
        return JSONResponse({"error": "session"}, status_code=404)
    from app.guide import turn

    result = turn(
        db,
        row.id,
        to_state(row),
        row.channel,
        payload.text,
        consent=payload.consent,
        menu_only=payload.menu_only,
    )
    nxt = result.pop("state", None)
    if nxt is not None:
        save_state(db, row, nxt)
        result["screen"] = _present(db, row)
    return result


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str, db: Session = Depends(_db)):
    if not _UUID.fullmatch(session_id):
        return JSONResponse({"error": "session"}, status_code=404)
    wipe(db, session_id)
    audit("session_wiped", status="ok")
    return {"deleted": True}


@router.get("/referrals/{code}")
def read_referral(
    code: str,
    x_role_token: str | None = Header(default=None),
    db: Session = Depends(_db),
):
    try:
        role_auth.require_admin(db, x_role_token or "")
    except PermissionError as exc:
        status = 403 if str(exc) == "forbidden" else 401
        error = "forbidden" if status == 403 else "auth"
        return JSONResponse({"error": error}, status_code=status)
    if not _SLIP.fullmatch(code):
        return JSONResponse({"error": "slip"}, status_code=404)
    row = get_slip(db, code)
    if row is None:
        return JSONResponse({"error": "slip"}, status_code=404)
    return public_slip(row)


@router.post("/ussd")
def ussd(payload: UssdIn, db: Session = Depends(_db)):
    row = get_active(db, payload.session_ref)
    if row is None:
        row = create_session(db, "ussd", payload.lang, session_id=payload.session_ref)
    state = to_state(row)
    end = False
    # An empty entry is a screen refresh. The simulator uses it to apply the
    # language already chosen in the website chrome. A digit never carries text.
    if payload.latest == "" and payload.lang != state.lang:
        state.lang = payload.lang
    finding = state.flow == "services" and state.step == "region"
    speeding = state.flow == "home" or path_for(row.id) is not None
    if finding and not ussd_finding(row.id):
        begin_ussd(row.id)
    if payload.latest != "":
        try:
            if finding:
                outcome = apply_ussd_find(row.id, payload.latest)
                if outcome == "back":
                    state = reduce(state, {"type": "back"})
                    clear_find(row.id)
                elif outcome == "invalid":
                    raise FlowError("digit")
                else:
                    end = bool(outcome)
            elif speeding:
                outcome = apply_speed(row.id, payload.latest)
                if outcome == "invalid":
                    raise FlowError("digit")
                end = outcome == "end"
            else:
                state, end = apply_digit(state, payload.latest)
        except FlowError:
            audit("ussd_rejected", channel="ussd", error="digit")
            return JSONResponse({"error": "digit"}, status_code=400)
    if end:
        clear_find(row.id)
        clear_speed(row.id)
        wipe(db, row.id)
        audit("session_wiped", channel="ussd", status="ok")
        return {"end": True, "text": load_locales()[state.lang]["ussd.ended"]}
    issued = None
    if state.flow == "referral" and state.step == "issued" and not _slips_for(db, row.id):
        issued = issue_slip(db, row, state)
        audit("slip_issued", channel="ussd", status="ok")
    save_state(db, row, state)
    locales = load_locales()
    if state.flow == "services" and state.step == "region":
        reply = render_ussd_find(db, row.id, state.lang, locales[state.lang])
    elif state.flow == "home" or path_for(row.id) is not None:
        reply = render_speed(db, row.id, state.lang, locales[state.lang])
    else:
        reply = render(state, locales)
    if issued is not None:
        # The code is a handle for the selected categories, not a story.
        reply = f"{reply}\n{issued.code}"
    return {"end": False, "text": reply, "session_ref": row.id}


@router.post("/sms")
def sms(payload: SmsIn, db: Session = Depends(_db)):
    row = get_active(db, payload.session_ref)
    if row is None:
        row = create_session(db, "sms", payload.lang, session_id=payload.session_ref)
    locales = load_locales()
    if payload.keyword == "HELP":
        from app.speed import remember

        remember(row.id, phase="menu")
        return {"end": False, "text": render_speed(db, row.id, row.lang, locales[row.lang]), "session_ref": row.id}
    if path_for(row.id) is not None and len(payload.keyword) == 1 and payload.keyword.isdigit():
        outcome = apply_speed(row.id, payload.keyword)
        if outcome == "end":
            clear_speed(row.id)
            wipe(db, row.id)
            audit("session_wiped", channel="sms", status="ok")
            return {"end": True, "text": locales[row.lang]["ussd.ended"]}
        if outcome == "invalid":
            return {"end": False, "text": locales[row.lang]["sms.unknown"], "session_ref": row.id}
        return {"end": False, "text": render_speed(db, row.id, row.lang, locales[row.lang]), "session_ref": row.id}
    if payload.keyword == "FIND":
        begin_ussd(row.id)
        return {"end": False, "text": render_ussd_find(db, row.id, row.lang, locales[row.lang]), "session_ref": row.id}
    if ussd_finding(row.id) and len(payload.keyword) == 1 and payload.keyword.isdigit():
        outcome = apply_ussd_find(row.id, payload.keyword)
        if outcome is True:
            clear_find(row.id)
            wipe(db, row.id)
            audit("session_wiped", channel="sms", status="ok")
            return {"end": True, "text": locales[row.lang]["ussd.ended"]}
        if outcome == "invalid":
            return {"end": False, "text": locales[row.lang]["sms.unknown"], "session_ref": row.id}
        return {"end": False, "text": render_ussd_find(db, row.id, row.lang, locales[row.lang]), "session_ref": row.id}
    state, reply, do_wipe = apply_keyword(to_state(row), payload.keyword, locales)
    if do_wipe:
        clear_find(row.id)
        clear_speed(row.id)
        wipe(db, row.id)
        audit("session_wiped", channel="sms", status="ok")
        return {"end": True, "text": reply}
    save_state(db, row, state)
    return {"end": False, "text": reply, "session_ref": row.id}


@router.post("/guardian/link-check")
def link_check(payload: LinkIn):
    # The URL is an argument to a pure function. It is not logged or saved.
    result = assess_link(payload.url)
    audit("link_checked", channel="web", status="ok")
    return result


def _safe_error(code: str) -> str:
    if _CODE.fullmatch(code):
        return code
    return "rejected"


def reject_uploads(request: Request, body: bytes) -> JSONResponse | None:
    """Refuse images and any other upload before a handler can read them."""
    ctype = request.headers.get("content-type", "")
    base = ctype.split(";")[0].strip().lower()
    if base.startswith("image/") or base.startswith("video/") or base.startswith("audio/"):
        return JSONResponse({"error": "uploads_not_accepted"}, status_code=415)
    if base in {"multipart/form-data", "application/octet-stream"}:
        return JSONResponse({"error": "uploads_not_accepted"}, status_code=415)
    if len(body) > settings.max_body_bytes:
        return JSONResponse({"error": "uploads_not_accepted"}, status_code=413)
    lowered = body.lower()
    if b"data:image" in lowered or b"data:video" in lowered:
        return JSONResponse({"error": "uploads_not_accepted"}, status_code=415)
    return None
