"""Ranking, stale rows, opening hours, pharmacies, and partner labels."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.models import ServiceProvider
from app.schemas import weekday_hours
from services.directory import ADDIS, PARTNER_LABEL, STALE_LABEL, UNVERIFIED_LABEL, is_stale, open_now

OFFICE = {
    "is_24h": False,
    "mon": {"open": "08:30", "close": "17:00"},
    "tue": {"open": "08:30", "close": "17:00"},
    "wed": {"open": "08:30", "close": "17:00"},
    "thu": {"open": "08:30", "close": "17:00"},
    "fri": {"open": "08:30", "close": "17:00"},
    "sat": {"open": "08:30", "close": "17:00"},
    "sun": {"open": None, "close": None},
}
ALL_DAY = {"is_24h": True, **{day: {"open": "00:00", "close": "23:59"} for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}


def _db():
    import app.database as database

    return database.SessionLocal()


def _add(db, **kwargs):
    moment = datetime.now(timezone.utc)
    row = ServiceProvider(
        name=kwargs["name"],
        category=kwargs["category"],
        sub_city=kwargs.get("sub_city", "Testvale"),
        latitude=kwargs.get("latitude", 9.0),
        longitude=kwargs.get("longitude", 38.7),
        contact=kwargs.get("contact", "DEMO-NOT-A-REAL-LINE"),
        services=kwargs.get("services", ["information"]),
        hours=kwargs.get("hours", weekday_hours(is_24h=False)),
        female_provider_available=False,
        last_verified_at=kwargs.get("last_verified_at", moment),
        verification_status=kwargs["verification_status"],
        verification_method=kwargs.get("verification_method", "test"),
        source="directory_test",
        is_fictional=True,
    )
    db.add(row)
    return row


def test_ranking_puts_verified_and_priority_categories_first(client):
    db = _db()
    try:
        _add(db, name="Amber Hospital Far", category="hospital", verification_status="verified", latitude=8.9, longitude=38.9)
        _add(db, name="Zinc One Stop", category="one_stop_center", verification_status="verified", latitude=9.01, longitude=38.77)
        _add(db, name="Amber Counseling", category="counseling", verification_status="verified", latitude=9.01, longitude=38.77)
        mango = _add(
            db,
            name="Mango Hospital",
            category="hospital",
            verification_status="unverified",
            latitude=9.01,
            longitude=38.77,
            services=["post_exposure_medication"],
            hours=ALL_DAY,
        )
        _add(db, name="Zinc Room", category="counseling", verification_status="unverified", latitude=9.2, longitude=38.9)
        db.commit()
        mango_id = mango.id
    finally:
        db.close()

    named = client.get("/api/services", params={"sub_city": "Testvale"}).json()["services"]
    assert [row["name"] for row in named] == [
        "Amber Hospital Far",
        "Zinc One Stop",
        "Amber Counseling",
    ]
    assert all(row["unverified_label"] is None for row in named)

    near = client.get("/api/services", params={"sub_city": "Testvale", "lat": 9.01, "lng": 38.77}).json()["services"]
    assert [row["name"] for row in near] == [
        "Zinc One Stop",
        "Amber Hospital Far",
        "Amber Counseling",
    ]
    assert near[1]["name"] == "Amber Hospital Far"
    hidden = client.get(f"/api/services/{mango_id}").json()
    assert hidden["open_now"] is None
    assert hidden["services"] == []
    assert hidden["hours"] == {}
    assert hidden["unverified_label"] == UNVERIFIED_LABEL


def test_stale_rows_are_excluded_unless_requested(client):
    moment = datetime.now(timezone.utc)
    db = _db()
    try:
        _add(
            db,
            name="Fresh Desk",
            category="health_center",
            verification_status="verified",
            last_verified_at=moment - timedelta(days=10),
        )
        _add(
            db,
            name="Old Desk",
            category="health_center",
            verification_status="verified",
            last_verified_at=moment - timedelta(days=31),
        )
        db.commit()
    finally:
        db.close()

    current = client.get("/api/services", params={"sub_city": "Testvale", "category": "health_center"}).json()["services"]
    assert {row["name"] for row in current} == {"Fresh Desk"}
    assert all(row["stale"] is False and row["stale_label"] is None for row in current)

    included = client.get(
        "/api/services",
        params={"sub_city": "Testvale", "category": "health_center", "include_stale": "true"},
    ).json()["services"]
    old = next(row for row in included if row["name"] == "Old Desk")
    assert old["stale"] is True
    assert old["stale_label"] == STALE_LABEL
    for row in included:
        assert row["verification_status"]
        assert "verification_method" in row
        assert "last_verified_at" in row
        assert row["source"] == "directory_test"


def test_open_now_at_midnight_and_on_weekends():
    saturday_midnight = datetime(2026, 12, 5, 0, 0, tzinfo=ADDIS)
    saturday_noon = datetime(2026, 12, 5, 12, 0, tzinfo=ADDIS)
    sunday_afternoon = datetime(2026, 12, 6, 15, 0, tzinfo=ADDIS)
    assert saturday_midnight.weekday() == 5
    assert sunday_afternoon.weekday() == 6

    assert open_now("verified", OFFICE, saturday_midnight) is False
    assert open_now("verified", OFFICE, saturday_noon) is True
    assert open_now("verified", OFFICE, sunday_afternoon) is False
    assert open_now("verified", ALL_DAY, saturday_midnight) is True
    assert open_now("verified", ALL_DAY, sunday_afternoon) is True
    assert open_now("unverified", ALL_DAY, saturday_midnight) == "unknown"
    assert open_now("potential_partner", OFFICE, saturday_noon) == "unknown"
    assert open_now("verified", None, saturday_noon) == "unknown"

    fixed = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    assert is_stale(fixed - timedelta(days=30), fixed) is False
    assert is_stale(fixed - timedelta(days=30, seconds=1), fixed) is True
    assert is_stale(None, fixed) is False


def test_pharmacies_appear_only_for_a_verified_emergency_contraception_request(client):
    db = _db()
    try:
        _add(db, name="Verified Pharmacy", category="pharmacy", verification_status="verified")
        _add(db, name="Unverified Pharmacy", category="pharmacy", verification_status="unverified")
        _add(db, name="Kept Hospital", category="hospital", verification_status="verified")
        db.commit()
    finally:
        db.close()

    plain = client.get("/api/services", params={"sub_city": "Testvale"}).json()["services"]
    assert "Verified Pharmacy" not in {row["name"] for row in plain}
    assert "Unverified Pharmacy" not in {row["name"] for row in plain}
    assert "Kept Hospital" in {row["name"] for row in plain}

    asked = client.get(
        "/api/services",
        params={"sub_city": "Testvale", "need": "emergency_contraception"},
    ).json()["services"]
    names = [row["name"] for row in asked]
    assert "Verified Pharmacy" in names
    assert "Unverified Pharmacy" not in names


def test_potential_partner_label_and_detail(client):
    db = _db()
    try:
        partner = _add(db, name="Partner Desk", category="legal_aid", verification_status="potential_partner", last_verified_at=None)
        verified = _add(db, name="Checked Desk", category="shelter", verification_status="verified", hours=ALL_DAY)
        db.commit()
        partner_id, verified_id = partner.id, verified.id
    finally:
        db.close()

    body = client.get(f"/api/services/{partner_id}").json()
    assert body["partner_label"] == PARTNER_LABEL
    assert body["verification_status"] == "potential_partner"
    assert body["open_now"] is None
    assert body["services"] == []
    checked = client.get(f"/api/services/{verified_id}").json()
    assert checked["partner_label"] is None
    assert checked["open_now"] is True
    assert "verification_method" in checked
    assert checked["source"] == "directory_test"


def test_unverified_fallback_is_labeled_and_hides_open_now(client):
    db = _db()
    try:
        _add(
            db,
            name="Quiet Clinic",
            category="one_stop_center",
            sub_city="Quietvale",
            verification_status="unverified",
            services=["post_exposure_medication", "emergency_contraception"],
            hours=ALL_DAY,
            contact="0115550000",
        )
        db.commit()
    finally:
        db.close()

    rows = client.get("/api/services", params={"sub_city": "Quietvale"}).json()["services"]
    assert [row["name"] for row in rows] == ["Quiet Clinic"]
    row = rows[0]
    assert row["unverified_label"] == UNVERIFIED_LABEL
    assert row["open_now"] is None
    assert row["services"] == []
    assert row["hours"] == {}
    assert row["female_provider_available"] is None
    assert row["category"] == "health_center"
    assert row["contact"] == "0115550000"
    assert "one_stop_center" not in row["category"]


def test_location_parameters_are_not_stored(client):
    import app.database as database
    from sqlalchemy import text

    before = client.get("/api/services", params={"sub_city": "Bole"}).json()["services"]
    response = client.get("/api/services", params={"lat": 2.5, "lng": 31.25, "sub_city": "Bole"})
    assert response.status_code == 200
    rejected = client.get("/api/services", params={"lat": 999, "lng": 31.25})
    assert rejected.status_code == 422
    assert "999" not in rejected.text
    assert "31.25" not in rejected.text
    with database.get_engine().connect() as connection:
        tables = connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
        blob = []
        for (name,) in tables:
            blob.append(str(connection.execute(text(f"SELECT * FROM {name}")).fetchall()))
    assert "31.25" not in "\n".join(blob)
    assert len(before) == len(client.get("/api/services", params={"sub_city": "Bole"}).json()["services"])


def test_support_category_filtering_multi_category_manual_search_and_coord_validation(client):
    db = _db()
    try:
        one_stop = _add(
            db,
            name="Real Verified One-Stop",
            category="one_stop_center",
            sub_city="Bole",
            latitude=8.998,
            longitude=38.804,
            verification_status="verified",
            services=["listening", "digital_safety", "child_family_support"],
            hours=ALL_DAY,
        )
        one_stop.is_fictional = False
        one_stop.address_text = "Bole Medhanialem"

        fictional_legal = _add(
            db,
            name="FICTIONAL Kirkos Legal Desk",
            category="legal_aid",
            sub_city="Kirkos",
            latitude=9.008,
            longitude=38.768,
            verification_status="verified",
            services=["information"],
        )
        fictional_legal.is_fictional = True

        bad_coords = _add(
            db,
            name="Bad Coords Counseling",
            category="counseling",
            sub_city="Yeka",
            latitude=0.0,
            longitude=0.0,
            verification_status="verified",
        )
        bad_coords.is_fictional = False
        db.commit()
    finally:
        db.close()

    # Listing returns available_support_categories and omits empty categories (none has only bad? No, digital_safety & child_family_support & legal_assistance & counseling_psychosocial & healthcare & emergency_protection & womens_support are present).
    res_all = client.get("/api/services").json()
    assert len(res_all["services"]) == 3
    by_name = {row["name"]: row for row in res_all["services"]}
    assert by_name["Real Verified One-Stop"]["verified_real"] is True
    assert by_name["Real Verified One-Stop"]["fictional_label"] is None
    assert "digital_safety" in by_name["Real Verified One-Stop"]["support_categories"]
    assert "healthcare" in by_name["Real Verified One-Stop"]["support_categories"]
    assert by_name["FICTIONAL Kirkos Legal Desk"]["verified_real"] is False
    assert by_name["FICTIONAL Kirkos Legal Desk"]["fictional_label"]
    assert by_name["Bad Coords Counseling"]["coordinates_valid"] is False
    assert by_name["Bad Coords Counseling"]["latitude"] is None

    # Filter by support_category=digital_safety
    res_digital = client.get("/api/services", params={"support_category": "digital_safety"}).json()
    assert [row["name"] for row in res_digital["services"]] == ["Real Verified One-Stop"]

    # Manual text search by neighborhood/area without GPS coordinates
    res_manual = client.post(
        "/api/services/search",
        json={"query": "Bole Medhanialem", "support_category": "healthcare"},
    )
    assert res_manual.status_code == 200
    assert [row["name"] for row in res_manual.json()["services"]] == ["Real Verified One-Stop"]

    # Manual text search by sub-city name resolves area and returns Kirkos legal aid
    res_kirkos = client.post(
        "/api/services/search",
        json={"query": "Kirkos", "support_category": "legal_assistance"},
    )
    assert res_kirkos.status_code == 200
    assert [row["name"] for row in res_kirkos.json()["services"]] == ["FICTIONAL Kirkos Legal Desk"]
