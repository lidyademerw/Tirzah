"""OpenStreetMap import, the verification sheet, and one-place address lookup."""

import csv
import json
from datetime import datetime, timedelta, timezone

from app.models import AuditLog, ServiceProvider
from services.nominatim_lookup import lookup_verified_address, reset_rate_limit
from services.opening_hours import parse_opening_hours
from services.osm_import import load_response, prepare_elements, upsert
from services.osm_import import TEAM_SOURCE
from services.verification_sheet import COLUMNS, export_sheet, import_sheet


def _db():
    import app.database as database

    return database.SessionLocal()


def _element(kind, osm_id, tags, lat=9.03, lon=38.76, center=False):
    element = {"type": kind, "id": osm_id, "tags": tags}
    if center:
        element["center"] = {"lat": lat, "lon": lon}
    else:
        element["lat"] = lat
        element["lon"] = lon
    return element


def test_opening_hours_keep_only_a_clean_schedule():
    all_day = parse_opening_hours("24/7")
    assert all_day["is_24h"] is True
    weekday = parse_opening_hours("Mo-Fr 08:30-17:00")
    assert weekday["mon"] == {"open": "08:30", "close": "17:00"}
    assert weekday["sun"] == {"open": None, "close": None}
    assert parse_opening_hours("Mo-Fr 08:00-12:00,13:00-17:00") == {}
    assert parse_opening_hours("Mo-Fr 08:00-17:00; PH off") == {}
    assert parse_opening_hours("") == {}


def test_node_and_way_for_the_same_place_collapse():
    elements = [
        _element("node", 11, {"amenity": "hospital", "name": "Black Lion", "name:am": "ጥቁር አንበሳ"}),
        _element(
            "way",
            22,
            {"amenity": "hospital", "name": "Black Lion", "name:en": "Black Lion Hospital", "phone": "+251111000000"},
            lat=9.0304,
            lon=38.76,
            center=True,
        ),
        _element("node", 33, {"amenity": "clinic"}, lat=9.04, lon=38.77),
        _element("node", 44, {"amenity": "pharmacy", "name": "No Point"}),
    ]
    elements[3].pop("lat")
    elements[3].pop("lon")
    prepared = prepare_elements(elements)
    assert len(prepared) == 1
    place = prepared[0]
    assert place["name"] == "Black Lion Hospital"
    assert place["name_am"] == "ጥቁር አንበሳ"
    assert place["contact"] == "+251111000000"
    assert set(place["osm_keys"]) == {"node:11", "way:22"}
    assert place["category"] == "hospital"


def test_cache_is_reused_until_it_is_stale(tmp_path):
    path = tmp_path / "osm.json"
    calls = []

    def fetch(query):
        calls.append(query)
        return {"elements": [{"type": "node", "id": 1}]}

    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    first = load_response(path, refresh=False, now=now, fetch=fetch)
    second = load_response(path, refresh=False, now=now + timedelta(days=1), fetch=fetch)
    assert first == second
    assert len(calls) == 1
    assert "8.85" in calls[0] and "38.65" in calls[0] and "38.90" in calls[0]
    assert "out center tags" in calls[0]
    assert '["healthcare"]' in calls[0]
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["response"]["elements"][0]["id"] == 1
    load_response(path, refresh=False, now=now + timedelta(days=8), fetch=fetch)
    assert len(calls) == 2


def test_reimport_does_not_duplicate_or_overwrite_verified_fields(client):
    elements = [
        _element(
            "node",
            501,
            {
                "amenity": "hospital",
                "name": "Lideta Hospital",
                "name:en": "Lideta Hospital",
                "phone": "0110000001",
                "opening_hours": "Mo-Fr 08:00-17:00",
            },
        )
    ]
    db = _db()
    try:
        first = upsert(db, prepare_elements(elements))
        db.commit()
        assert first == {"created": 1, "updated": 0, "kept_verified": 0}
        row = db.query(ServiceProvider).one()
        assert row.verification_status == "unverified"
        assert row.verification_method == "none"
        assert row.last_verified_at is None
        assert row.is_fictional is False
        assert row.source == "OpenStreetMap contributors"
        assert row.sub_city == ""
        row.name = "Team Name"
        row.contact = "0110000099"
        row.sub_city = "Lideta"
        row.category = "one_stop_center"
        row.verification_status = "verified"
        row.verification_method = "phone"
        row.source = TEAM_SOURCE
        row.services = ["emergency_contraception"]
        db.commit()
        elements[0]["tags"]["name"] = "Changed By Map"
        elements[0]["tags"]["phone"] = "0110000002"
        second = upsert(db, prepare_elements(elements))
        db.commit()
        rows = db.query(ServiceProvider).all()
        assert second["created"] == 0
        assert second["kept_verified"] == 1
        assert len(rows) == 1
        assert rows[0].name == "Team Name"
        assert rows[0].contact == "0110000099"
        assert rows[0].sub_city == "Lideta"
        assert rows[0].category == "one_stop_center"
        assert rows[0].services == ["emergency_contraception"]
        assert rows[0].verification_status == "verified"
        assert rows[0].source == TEAM_SOURCE
    finally:
        db.close()


def test_verification_sheet_round_trip_rejects_a_blank_reviewer(client, tmp_path):
    db = _db()
    try:
        ready = ServiceProvider(
            name="Yeka Health Centre",
            category="health_center",
            sub_city="",
            latitude=9.04,
            longitude=38.8,
            contact="0115551111",
            services=[],
            hours={},
            verification_status="unverified",
            verification_method="none",
            source="OpenStreetMap contributors",
            is_fictional=False,
            osm_type="node",
            osm_id=900,
        )
        blank = ServiceProvider(
            name="Bole Clinic",
            category="health_center",
            sub_city="",
            latitude=9.0,
            longitude=38.8,
            contact="0115552222",
            services=[],
            hours={},
            verification_status="unverified",
            verification_method="none",
            source="OpenStreetMap contributors",
            is_fictional=False,
            osm_type="node",
            osm_id=901,
        )
        db.add(ready)
        db.add(blank)
        db.commit()
        ready_id, blank_id = ready.id, blank.id
        path = tmp_path / "sheet.csv"
        assert export_sheet(db, path) == 2
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert list(rows[0]) == list(COLUMNS)
        by_id = {int(row["id"]): row for row in rows}
        filled = by_id[ready_id]
        filled["confirmed_phone"] = "0911223344"
        filled["sub_city"] = "Yeka"
        filled["services_offered"] = "counseling"
        filled["post_exposure_medication"] = "yes"
        filled["emergency_contraception"] = "no"
        filled["female_provider"] = "yes"
        filled["open_24h"] = "no"
        filled["hours"] = "Mo-Su 08:00-20:00"
        filled["one_stop_center"] = "yes"
        filled["contact_person_role"] = "nurse"
        filled["verified_by"] = "Hana"
        filled["verified_on"] = "2026-12-01"
        filled["notes"] = "not-for-the-log"
        filled["latitude"] = "1.5"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerow(filled)
            writer.writerow(by_id[blank_id])
        result = import_sheet(db, path)
        assert result["updated"] == 1
        assert result["rejected"] == ["verified_by"]
        checked = db.get(ServiceProvider, ready_id)
        skipped = db.get(ServiceProvider, blank_id)
        assert checked.verification_status == "verified"
        assert checked.verification_method == "phone"
        assert checked.source == TEAM_SOURCE
        assert checked.last_verified_at is not None
        assert "2026-12-01" in checked.last_verified_at.isoformat()
        assert checked.contact == "0911223344"
        assert checked.sub_city == "Yeka"
        assert checked.category == "one_stop_center"
        assert checked.female_provider_available is True
        assert "post_exposure_medication" in checked.services
        assert "counseling" in checked.services
        assert checked.latitude == 9.04
        assert skipped.verification_status == "unverified"
        assert skipped.contact == "0115552222"
        log = db.query(AuditLog).one()
        assert log.action == "facility_verified"
        assert log.record_reference == str(ready_id)
        assert log.actor == "Hana"
        blob = f"{log.actor} {log.action} {log.record_reference}"
        assert "0911223344" not in blob
        assert "not-for-the-log" not in blob
        stored = " ".join(
            str(value)
            for value in db.query(ServiceProvider).filter(ServiceProvider.id == ready_id).one().__dict__.values()
        )
        assert "not-for-the-log" not in stored
    finally:
        db.close()


def test_address_lookup_is_one_cached_request(client, tmp_path):
    reset_rate_limit()
    db = _db()
    calls = []

    def fetch(latitude, longitude):
        calls.append((latitude, longitude))
        return "Bole Road, Addis Ababa"

    slept = []
    cache = tmp_path / "nominatim.json"
    try:
        unverified = ServiceProvider(
            name="Unverified Desk",
            category="hospital",
            sub_city="",
            latitude=8.91,
            longitude=38.77,
            hours={},
            verification_status="unverified",
            source="OpenStreetMap contributors",
            is_fictional=False,
        )
        first = ServiceProvider(
            name="Checked One",
            category="hospital",
            sub_city="Bole",
            latitude=8.91,
            longitude=38.77,
            address_text="",
            hours={},
            verification_status="verified",
            verification_method="phone",
            source=TEAM_SOURCE,
            is_fictional=False,
        )
        second = ServiceProvider(
            name="Checked Two",
            category="hospital",
            sub_city="Bole",
            latitude=8.92,
            longitude=38.78,
            address_text="",
            hours={},
            verification_status="verified",
            verification_method="phone",
            source=TEAM_SOURCE,
            is_fictional=False,
        )
        db.add(unverified)
        db.add(first)
        db.add(second)
        db.commit()
        assert (
            lookup_verified_address(
                db, unverified.id, cache_path=cache, fetch=fetch, sleep=slept.append, now=lambda: 0.0
            )
            is None
        )
        assert calls == []
        found = lookup_verified_address(
            db, first.id, cache_path=cache, fetch=fetch, sleep=slept.append, now=lambda: 10.0
        )
        assert found == "Bole Road, Addis Ababa"
        assert len(calls) == 1
        saved = db.get(ServiceProvider, first.id)
        saved.address_text = ""
        db.commit()
        again = lookup_verified_address(
            db, first.id, cache_path=cache, fetch=fetch, sleep=slept.append, now=lambda: 10.1
        )
        assert again == found
        assert len(calls) == 1
        cached = cache.read_text(encoding="utf-8")
        assert "8.91" not in cached
        assert "38.77" not in cached
        other = lookup_verified_address(
            db, second.id, cache_path=cache, fetch=fetch, sleep=slept.append, now=lambda: 10.2
        )
        assert other == found
        assert abs(slept[0] - 0.8) < 0.01
        assert len(calls) == 2
    finally:
        db.close()
        reset_rate_limit()
