"""Scaffold checks: tables, the referral allow-list, and retention."""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

import app.database as database
from app.config import reload_settings
from app.database import Base, reset_engine
from app.models import (
    AuditLog,
    BotPreference,
    ConsentRecord,
    DetectionEvent,
    DignityPool,
    DignityRequest,
    Referral,
    ReferralAccessLog,
    ReferralSlipRow,
    ReviewedContent,
    ServiceProvider,
    SessionRow,
    StaffUser,
)
from app.schemas import DetectionEventIn, ReferralIn
from services.retention import purge_expired
from services.seed import seed_facilities

SUB_CITIES = {
    "Bole",
    "Kirkos",
    "Yeka",
    "Arada",
    "Lideta",
    "Nifas Silk-Lafto",
    "Kolfe Keranio",
    "Gullele",
    "Addis Ketema",
    "Akaki Kaliti",
}


def _db():
    reload_settings()
    reset_engine()
    engine = database.get_engine()
    Base.metadata.create_all(engine)
    return database.SessionLocal()


def _stamp(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def test_models_round_trip():
    moment = datetime.now(timezone.utc)
    db = _db()
    try:
        desk = ServiceProvider(
            name="FICTIONAL Test Desk",
            category="counseling",
            sub_city="Bole",
            latitude=9.0,
            longitude=38.8,
            contact="DEMO-NOT-A-REAL-LINE",
            services=["listening"],
            hours={
                "is_24h": False,
                "mon": {"open": "08:30", "close": "17:00"},
                "tue": {"open": "08:30", "close": "17:00"},
                "wed": {"open": "08:30", "close": "17:00"},
                "thu": {"open": "08:30", "close": "17:00"},
                "fri": {"open": "08:30", "close": "17:00"},
                "sat": {"open": "09:00", "close": "13:00"},
                "sun": {"open": None, "close": None},
            },
            female_provider_available=True,
            last_verified_at=moment,
            verification_status="unverified",
            verification_method="demo_record_check",
            source="test",
            is_fictional=True,
        )
        db.add(desk)
        db.flush()
        db.add(
            ReviewedContent(
                topic="help_now",
                language="am",
                content="draft line",
                reviewer_role="reviewer",
                reviewed_at=None,
                version=1,
                status="draft",
            )
        )
        consent = ConsentRecord(
            channel="web",
            scope="session",
            purpose="remember_language",
            granted_at=moment,
        )
        db.add(consent)
        referral = Referral(
            random_code="TZTEST01",
            selected_fields={"region": ["addis_ababa"], "needs": ["listening"]},
            service_id=desk.id,
            created_at=moment,
            expires_at=moment + timedelta(hours=24),
            status="active",
        )
        db.add(referral)
        db.flush()
        db.add(
            ReferralAccessLog(
                referral_id=referral.id,
                authorized_actor="desk",
                accessed_at=moment,
                action="opened",
            )
        )
        db.add(
            BotPreference(
                scoped_user_id=str(uuid.uuid4()),
                selected_mode="quiet",
                enabled=True,
                permissions_scope="none",
            )
        )
        db.add(
            DetectionEvent(
                category="sextortion",
                confidence_band="possible",
                indicators=["demand_for_money"],
                created_at=moment,
                retention_deadline=moment + timedelta(days=7),
            )
        )
        db.add(
            StaffUser(
                service_id=desk.id,
                phone_hash=hashlib.sha256(b"demo-staff").hexdigest(),
                pin_hash=hashlib.sha256(b"demo-pin").hexdigest(),
                role="desk",
                approved_by="seed_role",
                approved_at=moment,
            )
        )
        pool = DignityPool(
            campus="FICTIONAL Campus",
            pickup_point="front desk",
            status="open",
            item_count=4,
            amount_etb=0,
        )
        db.add(pool)
        db.flush()
        db.add(
            DignityRequest(
                pool_id=pool.id,
                campus="FICTIONAL Campus",
                pickup_point="front desk",
                pickup_code="PK1234",
                status="requested",
                requested_count=1,
            )
        )
        db.add(
            AuditLog(
                actor="system",
                action="seed",
                record_reference="facility",
                timestamp=moment,
            )
        )
        db.commit()

        assert db.query(ServiceProvider).one().is_fictional is True
        assert db.query(ConsentRecord).one().id != ""
        assert db.query(Referral).one().selected_fields["needs"] == ["listening"]
        assert db.query(DetectionEvent).one().indicators == ["demand_for_money"]
        staff_columns = set(StaffUser.__table__.columns.keys())
        assert "phone_hash" in staff_columns
        assert "phone" not in staff_columns
        assert "pin" not in staff_columns
    finally:
        db.close()
        reset_engine()


def test_referral_schema_rejects_fields_outside_the_allowed_set():
    with pytest.raises(ValidationError):
        ReferralIn(selected_fields={"narrative": ["what_happened"]})
    with pytest.raises(ValidationError):
        ReferralIn(selected_fields={"name": ["someone"]})
    with pytest.raises(ValidationError):
        ReferralIn(selected_fields={"phone": ["0911000000"]})
    with pytest.raises(ValidationError):
        ReferralIn(selected_fields={"region": ["addis_ababa"]}, story="a long account")
    with pytest.raises(ValidationError):
        ReferralIn(selected_fields={"region": ["this is a sentence"]})

    allowed = ReferralIn(
        selected_fields={"region": ["addis_ababa"], "needs": ["listening"], "lang": ["am"]}
    )
    assert set(allowed.selected_fields) <= {
        "region",
        "sub_city",
        "needs",
        "timing",
        "arrival",
        "lang",
        "category",
    }

    db = _db()
    try:
        moment = datetime.now(timezone.utc)
        row = Referral(
            random_code="TZNOPE01",
            selected_fields={"region": ["addis_ababa"]},
            created_at=moment,
            expires_at=moment + timedelta(hours=1),
            status="active",
        )
        with pytest.raises(ValueError):
            row.selected_fields = {"message": ["hello"]}
    finally:
        db.close()
        reset_engine()


def test_detection_event_has_no_content_field():
    columns = set(DetectionEvent.__table__.columns.keys())
    assert columns == {
        "id",
        "category",
        "confidence_band",
        "indicators",
        "created_at",
        "retention_deadline",
    }
    for banned in ("content", "message", "text", "body", "url", "narrative"):
        assert banned not in columns
    with pytest.raises(ValidationError):
        DetectionEventIn(
            category="sextortion",
            confidence_band="possible",
            indicators=["demand_for_money"],
            content="the words that were typed",
        )


def test_retention_deletes_expired_rows_only():
    moment = datetime.now(timezone.utc)
    past = moment - timedelta(days=1)
    future = moment + timedelta(days=2)
    db = _db()
    try:
        db.add(
            DetectionEvent(
                category="harassment",
                confidence_band="low",
                indicators=["repeated_contact"],
                created_at=past,
                retention_deadline=past,
            )
        )
        db.add(
            DetectionEvent(
                category="harassment",
                confidence_band="possible",
                indicators=["threat"],
                created_at=moment,
                retention_deadline=future,
            )
        )
        expired = Referral(
            random_code="TZOLD001",
            selected_fields={"needs": ["information"]},
            created_at=past,
            expires_at=past,
            status="active",
        )
        living = Referral(
            random_code="TZNEW001",
            selected_fields={"needs": ["listening"]},
            created_at=moment,
            expires_at=future,
            status="active",
        )
        db.add_all([expired, living])
        db.flush()
        db.add(
            ReferralAccessLog(
                referral_id=expired.id,
                authorized_actor="desk",
                accessed_at=past,
                action="opened",
            )
        )
        db.add(
            ReferralAccessLog(
                referral_id=living.id,
                authorized_actor="desk",
                accessed_at=moment,
                action="opened",
            )
        )
        db.add(
            SessionRow(
                id=str(uuid.uuid4()),
                channel="web",
                lang="am",
                flow="home",
                step="start",
                choices_json="{}",
                menu_page=0,
                created_at=past,
                updated_at=past,
                expires_at=past,
            )
        )
        db.add(
            SessionRow(
                id=str(uuid.uuid4()),
                channel="web",
                lang="am",
                flow="home",
                step="start",
                choices_json="{}",
                menu_page=0,
                created_at=moment,
                updated_at=moment,
                expires_at=future,
            )
        )
        db.add(
            ReferralSlipRow(
                code="TZ-OLD12",
                session_id=str(uuid.uuid4()),
                selections_json='{"needs":["information"]}',
                created_at=past,
                expires_at=past,
            )
        )
        db.commit()

        counts = purge_expired(db, now=moment)
        assert counts["detection_events"] == 1
        assert counts["referrals"] == 1
        assert counts["sessions"] == 1
        assert counts["referral_access_logs"] == 1

        kept_event = db.query(DetectionEvent).one()
        assert _stamp(kept_event.retention_deadline) > moment
        assert kept_event.indicators == ["threat"]
        assert db.query(Referral).one().random_code == "TZNEW001"
        assert db.query(ReferralAccessLog).count() == 1
        assert db.query(SessionRow).count() == 1
        assert db.query(ReferralSlipRow).count() == 0
    finally:
        db.close()
        reset_engine()


def test_seed_is_fictional_addis_facilities():
    moment = datetime.now(timezone.utc)
    db = _db()
    try:
        count = seed_facilities(db, now=moment)
        rows = db.query(ServiceProvider).all()
        assert count == 12
        assert len(rows) == 12
        assert SUB_CITIES <= {row.sub_city for row in rows}
        assert all("FICTIONAL" in row.name for row in rows)
        assert all(row.is_fictional for row in rows)
        assert all(row.contact == "DEMO-NOT-A-REAL-LINE" for row in rows)
        assert any(row.hours["is_24h"] for row in rows)
        assert any(not row.hours["is_24h"] for row in rows)
        for row in rows:
            assert 8.8 <= row.latitude <= 9.15
            assert 38.65 <= row.longitude <= 38.95
        legal = [row for row in rows if row.category == "legal_aid"]
        assert len(legal) == 2
        assert {row.verification_status for row in legal} == {"potential_partner"}
        stale = [row for row in rows if row.verification_status == "stale"]
        assert len(stale) >= 2
        fresh = [
            row
            for row in rows
            if row.last_verified_at is not None and (moment - _stamp(row.last_verified_at)).days < 30
        ]
        assert len(fresh) >= 3
    finally:
        db.close()
        reset_engine()


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": "tirzah"}
    assert client.get("/api/health").json()["ok"] is True
