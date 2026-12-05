"""Delete rows that have passed the time we said we would keep them.

Deletes detection rows past their deadline, referrals past their expiry,
and sessions past their expiry. It does not read or copy their contents.
"""

import asyncio
from datetime import datetime, timezone

from sqlalchemy.orm import Session

import app.database as database
from app.models import DetectionEvent, Referral, ReferralAccessLog, ReferralSlipRow, SessionRow
from app.privacy import audit
from services.connect import purge_connect
from services.connect_v2 import purge_connect_conversations


def _now(moment: datetime | None) -> datetime:
    if moment is not None:
        return moment
    return datetime.now(timezone.utc)


def purge_expired(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Remove expired detection events, referrals, and sessions.

    Access-log rows for an expired referral go with it. They only ever held
    an actor code and an action code.
    """
    moment = _now(now)
    expired_ids = [row[0] for row in db.query(Referral.id).filter(Referral.expires_at <= moment).all()]
    logs = 0
    if expired_ids:
        logs = (
            db.query(ReferralAccessLog)
            .filter(ReferralAccessLog.referral_id.in_(expired_ids))
            .delete(synchronize_session=False)
        )
    referrals = db.query(Referral).filter(Referral.expires_at <= moment).delete(synchronize_session=False)
    slips = db.query(ReferralSlipRow).filter(ReferralSlipRow.expires_at <= moment).delete(synchronize_session=False)
    events = (
        db.query(DetectionEvent)
        .filter(DetectionEvent.retention_deadline <= moment)
        .delete(synchronize_session=False)
    )
    sessions = db.query(SessionRow).filter(SessionRow.expires_at <= moment).delete(synchronize_session=False)
    connect = purge_connect(db, moment)
    expired_v2_chats = purge_connect_conversations(db, moment)
    db.commit()
    return {
        "detection_events": events,
        "referrals": referrals,
        "referral_slips": slips,
        "referral_access_logs": logs,
        "sessions": sessions,
        "connect_v2_conversations": expired_v2_chats,
        **connect,
    }


def purge_with_new_session(now: datetime | None = None) -> dict[str, int]:
    database.get_engine()
    db = database.SessionLocal()
    try:
        counts = purge_expired(db, now=now)
    finally:
        db.close()
    audit("retention", status="ok")
    return counts


async def retention_loop(stop: asyncio.Event) -> None:
    """Run the purge on an interval until the process shuts down."""
    from app.config import settings

    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.retention_interval_seconds)
            return
        except TimeoutError:
            pass
        try:
            purge_with_new_session()
        except Exception:
            # A failed purge must not take the API down. The next pass retries.
            audit("retention", status="error")


def schedule_retention(stop: asyncio.Event) -> asyncio.Task:
    return asyncio.create_task(retention_loop(stop))
