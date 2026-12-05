"""Persistence for sessions and referral slips.

Rows are created and deleted here. The state machine decides what the row
may contain; this module only reads and writes that result.
"""

import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.engine import State, slip_selections
from app.models import ReferralSlipRow, SessionRow

_CODE = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CHOICE_CODE = __import__("re").compile(r"^[a-z][a-z0-9_]{0,48}$")


def now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime) -> datetime:
    # SQLite returns naive datetimes. Treat stored values as UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def encode_choices(choices: dict) -> str:
    for key, values in choices.items():
        if not _CHOICE_CODE.fullmatch(key):
            raise ValueError("choice key")
        if not isinstance(values, list) or any(not _CHOICE_CODE.fullmatch(item) for item in values):
            # A sentence, number, or link fails this and is never written.
            raise ValueError("choice value")
    return json.dumps(choices, ensure_ascii=True, separators=(",", ":"))


def decode_choices(raw: str) -> dict:
    data = json.loads(raw or "{}")
    if not isinstance(data, dict):
        raise ValueError("choices")
    encode_choices(data)
    return data


def create_session(db: Session, channel: str, lang: str = "am", session_id: str | None = None) -> SessionRow:
    moment = now()
    row = SessionRow(
        id=session_id or str(uuid.uuid4()),
        channel=channel,
        lang=lang if lang in {"am", "en", "ti", "om"} else "am",
        flow="home",
        step="start",
        choices_json="{}",
        menu_page=0,
        created_at=moment,
        updated_at=moment,
        expires_at=moment + timedelta(hours=settings.session_ttl_hours),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_active(db: Session, session_id: str) -> SessionRow | None:
    row = db.get(SessionRow, session_id)
    if row is None:
        return None
    if _stamp(row.expires_at) <= now():
        wipe(db, session_id)
        return None
    return row


def to_state(row: SessionRow) -> State:
    return State(
        lang=row.lang,
        flow=row.flow,
        step=row.step,
        choices=decode_choices(row.choices_json),
        menu_page=row.menu_page,
    )


def save_state(db: Session, row: SessionRow, state: State) -> SessionRow:
    row.lang = state.lang
    row.flow = state.flow
    row.step = state.step
    row.choices_json = encode_choices(state.choices)
    row.menu_page = state.menu_page
    row.updated_at = now()
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def wipe(db: Session, session_id: str) -> None:
    # Guide turns live in process memory, not in a table. Drop them with the session.
    from app.guide import clear_guide

    clear_guide(session_id)
    row = db.get(SessionRow, session_id)
    if row is not None:
        db.delete(row)
    slips = db.query(ReferralSlipRow).filter(ReferralSlipRow.session_id == session_id).all()
    for slip in slips:
        db.delete(slip)
    db.commit()


def issue_slip(db: Session, row: SessionRow, state: State) -> ReferralSlipRow:
    moment = now()
    selections = slip_selections(state)
    # Language is a choice the person already made on the session.
    payload = encode_choices(selections)
    slip = ReferralSlipRow(
        code=_slip_code(db),
        session_id=row.id,
        selections_json=payload,
        created_at=moment,
        expires_at=moment + timedelta(hours=settings.slip_ttl_hours),
    )
    db.add(slip)
    db.commit()
    db.refresh(slip)
    return slip


def _slip_code(db: Session) -> str:
    for _ in range(8):
        code = "TZ-" + "".join(secrets.choice(_CODE) for _ in range(6))
        if db.get(ReferralSlipRow, code) is None:
            return code
    raise RuntimeError("slip code")


def get_slip(db: Session, code: str) -> ReferralSlipRow | None:
    row = db.get(ReferralSlipRow, code)
    if row is None:
        return None
    if _stamp(row.expires_at) <= now():
        db.delete(row)
        db.commit()
        return None
    return row


def public_slip(row: ReferralSlipRow) -> dict:
    # session_id stays in the table so wipe can find the slip. It is not shown.
    return {
        "code": row.code,
        "expires_at": _stamp(row.expires_at).isoformat(),
        "fictional": True,
        "selections": decode_choices(row.selections_json),
    }
