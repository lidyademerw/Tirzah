"""Search fallbacks, channel text, and the rule that a location is not stored."""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.content_loader import load_locales
from app.db import get_engine
from app.models import SessionRow
from app.privacy import scrub
from services.areas import CANONICAL
from services.find_channel import begin_ussd, clear_find, remember_chat, round_point
from services.find_text import telegram_results, ussd_areas, ussd_results
from services.search import search_services

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)


def _square(name, south, west, north, east, neighbours):
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {
        "name": name,
        "center_lat": (south + north) / 2,
        "center_lng": (west + east) / 2,
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "neighbours": list(neighbours),
    }


NORTH = _square("North", 9.00, 38.70, 9.02, 38.72, ["South"])
SOUTH = _square("South", 8.98, 38.70, 9.00, 38.72, ["North"])
BARE = _square("Bare", 9.02, 38.70, 9.04, 38.72, ["North"])
AREAS = [NORTH, SOUTH, BARE]


def _place(**kwargs):
    values = {
        "id": 1,
        "name": "Desk",
        "name_en": "",
        "name_am": "",
        "category": "hospital",
        "sub_city": "",
        "latitude": 9.01,
        "longitude": 38.71,
        "address_text": "",
        "contact": "0911000000",
        "contact_role": "",
        "services": ["information"],
        "hours": {},
        "female_provider_available": None,
        "last_verified_at": NOW - timedelta(days=2),
        "verification_status": "verified",
        "verification_method": "phone",
        "source": "Phone verification by TIRZAH team",
        "is_fictional": False,
    }
    values.update(kwargs)
    return SimpleNamespace(**values)


def _dump() -> str:
    engine = get_engine()
    parts = []
    with engine.connect() as conn:
        tables = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for (name,) in tables:
            rows = conn.exec_driver_sql(f"SELECT * FROM {name}").fetchall()
            parts.append(str(rows))
    return "\n".join(parts)


def test_round_point_keeps_two_decimals():
    assert round_point(9.031, 38.769) == (9.03, 38.77)


def test_empty_area_falls_back_to_a_neighbour_then_the_city():
    neighbour = _place(id=1, name="North Desk", latitude=9.01, longitude=38.71)
    result = search_services([neighbour], AREAS, sub_city="South", now=NOW)
    assert result["fallback_level"] == "neighbouring"
    assert result["services"][0]["name"] == "North Desk"
    assert result["services"][0]["sub_city"] == "North"
    assert "search.summary.neighbours" in result["summary_key"]

    city = _place(id=2, name="Bare Desk", latitude=9.03, longitude=38.71)
    wider = search_services([city], [SOUTH, BARE, NORTH], sub_city="South", now=NOW)
    # South's only neighbour is North, which has no row. Bare is the city fallback.
    assert wider["fallback_level"] == "citywide"
    assert wider["services"][0]["name"] == "Bare Desk"


def test_only_unverified_entries_stay_labelled_and_carry_no_facts():
    row = _place(
        name="Unconfirmed",
        verification_status="unverified",
        verification_method="none",
        last_verified_at=None,
        services=["post_exposure_medication"],
        hours={"is_24h": True},
    )
    result = search_services([row], AREAS, sub_city="North", now=NOW)
    assert result["fallback_level"] == "unverified"
    item = result["services"][0]
    assert item["open_now"] is None
    assert item["services"] == []
    assert item["hours"] == {}
    assert item["reason_key"] is None
    assert "Call before you go" in item["unverified_label"]


def test_stale_rows_leave_the_emergency_line():
    stale = _place(last_verified_at=NOW - timedelta(days=400))
    result = search_services([stale], AREAS, sub_city="North", now=NOW)
    assert result["fallback_level"] == "none"
    assert result["services"] == []
    assert result["emergency"][0]["phone"] == "991"


def test_two_services_at_the_same_point_both_stay():
    shared = {"latitude": 9.01, "longitude": 38.71}
    rows = [
        _place(id=2, name="Beta", **shared),
        _place(id=1, name="Alpha", **shared),
    ]
    result = search_services(rows, AREAS, lat=9.01, lng=38.71, now=NOW)
    assert [item["name"] for item in result["services"]] == ["Alpha", "Beta"]
    assert [item["distance_km"] for item in result["services"]] == [0, 0]


def test_a_point_outside_the_city_names_the_nearest_places():
    row = _place(name="City Desk", latitude=9.01, longitude=38.71)
    result = search_services([row], AREAS, lat=7.00, lng=38.00, now=NOW)
    assert result["fallback_level"] == "outside"
    assert result["outside"] is True
    assert result["services"][0]["name"] == "City Desk"
    assert result["services"][0]["distance_km"] >= 1
    assert "travel" not in result["summary_key"]


def test_medical_need_ranks_a_verified_24_hour_facility_first():
    near = _place(id=1, name="Near Clinic", latitude=9.005, longitude=38.705, hours={}, services=["information"])
    far = _place(
        id=2,
        name="Far Hospital",
        latitude=9.015,
        longitude=38.715,
        hours={"is_24h": True},
        services=["post_exposure_medication"],
    )
    result = search_services([near, far], AREAS, lat=9.00, lng=38.70, need="medical", now=NOW)
    assert result["services"][0]["name"] == "Far Hospital"
    assert result["services"][0]["reason_key"] == "search.open_24h"
    assert result["services"][1]["reason_key"] is None


def test_legal_need_only_returns_legal_aid_services():
    legal = _place(id=1, name="Legal Aid Desk", category="legal_aid")
    hospital = _place(id=2, name="Hospital", category="hospital")
    counseling = _place(id=3, name="Counseling Center", category="counseling")

    result = search_services([legal, hospital, counseling], AREAS, sub_city="North", need="legal", now=NOW)

    assert [item["name"] for item in result["services"]] == ["Legal Aid Desk"]


def test_web_telegram_and_ussd_name_the_same_place(client):
    from app.db import SessionLocal
    from app.models import ServiceProvider

    db = SessionLocal()
    try:
        db.add(
            ServiceProvider(
                name="Shared Desk",
                category="hospital",
                sub_city="North",
                latitude=9.01,
                longitude=38.71,
                contact="0911000000",
                services=["information"],
                hours={},
                verification_status="verified",
                verification_method="phone",
                last_verified_at=NOW,
                source="Phone verification by TIRZAH team",
                is_fictional=False,
            )
        )
        db.commit()
        rows = db.query(ServiceProvider).all()
        result = search_services(rows, AREAS, sub_city="North", now=NOW)
        strings = load_locales()["en"]
        ussd = ussd_results(result, "en", strings)
        telegram = telegram_results(result, strings)
        assert "Shared Desk" in ussd
        assert "Shared Desk" in telegram
        assert str(result["services"][0]["distance_km"]) in ussd
        assert len(ussd) <= 160
        remember_chat(4242, sub_city="North")
        clear_find(chat_id=4242)
    finally:
        db.close()


def test_ussd_area_choice_is_not_stored_and_screens_stay_short(client):
    session_id = str(uuid.uuid4())
    opened = client.post("/api/ussd", json={"session_ref": session_id, "latest": "", "lang": "am"})
    assert opened.status_code == 200
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        row = db.get(SessionRow, session_id)
        row.flow = "services"
        row.step = "region"
        db.commit()
    finally:
        db.close()
    screen = client.post("/api/ussd", json={"session_ref": session_id, "latest": "", "lang": "am"})
    assert screen.status_code == 200
    assert len(screen.json()["text"]) <= 160
    chosen = client.post("/api/ussd", json={"session_ref": session_id, "latest": "1", "lang": "am"})
    assert chosen.status_code == 200
    assert len(chosen.json()["text"]) <= 160
    db = SessionLocal()
    try:
        row = db.get(SessionRow, session_id)
        assert "Addis Ketema" not in (row.choices_json or "")
        assert "9.0" not in (row.choices_json or "")
    finally:
        db.close()
    clear_find(session_id)
    strings = load_locales()["am"]
    for page in range(3):
        assert len(ussd_areas("am", strings, page)) <= 160


def test_search_post_keeps_coordinates_out_of_the_url_the_log_and_the_database(client, caplog):
    caplog.set_level(logging.DEBUG)
    listed = client.post("/api/services/search?lat=8.11&lng=38.11", json={"lat": 7.13, "lng": 38.13})
    assert listed.status_code == 200
    assert "8.11" not in listed.text
    assert "7.13" not in listed.text
    precise = client.post("/api/services/search", json={"lat": 9.031, "lng": 38.76})
    assert precise.status_code == 422
    assert "9.031" not in precise.text
    app_logs = "\n".join(record.getMessage() for record in caplog.records if not record.name.startswith("httpx"))
    assert "7.13" not in app_logs
    assert "8.11" not in app_logs
    assert "9.031" not in app_logs
    stored = _dump()
    assert "7.13" not in stored
    assert "8.11" not in stored
    assert "9.031" not in stored
    assert "7.13" not in scrub('{"lat": 7.13, "lng": 38.13}')
    assert "38.13" not in scrub("7.13, 38.13")


def test_every_sub_city_has_an_amharic_name():
    locales = load_locales(force=True)
    for name in CANONICAL:
        key = "sub_city." + name.casefold().replace(" ", "_").replace("-", "_")
        amharic = locales["am"][key]
        english = locales["en"][key]
        assert any("\u1200" <= char <= "\u137f" for char in amharic)
        assert english
    assert locales["en"]["sub_city.gullele"] == "Gullele"
    assert locales["en"]["sub_city.lemi_kura"] == "Lemi Kura"
    assert "OpenStreetMap" in locales["en"]["privacy.tiles"]


def test_begin_ussd_does_not_require_a_stored_area():
    begin_ussd("memory-only")
    clear_find("memory-only")
