"""TIRZAH Connect keeps profiles fictional and contact details optional."""

from app.config import reload_settings
from app.models import AuditLog, ConnectRequestRow, SessionRow


def _session(client) -> str:
    opened = client.post("/api/sessions", json={"channel": "web", "lang": "en"})
    assert opened.status_code == 200
    return opened.json()["session_id"]


def _profiles(client):
    listed = client.get("/api/connect")
    assert listed.status_code == 200
    return listed.json()


def _maya(client) -> dict:
    return next(item for item in _profiles(client)["profiles"] if item["category"] == "mental_health")


def _volunteer(client) -> dict:
    return next(item for item in _profiles(client)["profiles"] if item["category"] == "volunteer")


def test_public_directory_is_fictional_and_has_no_contact_details(client):
    body = _profiles(client)
    assert len(body["profiles"]) == 4
    assert body["organizations"]
    for profile in body["profiles"]:
        assert profile["fictional"] is True
        assert "fictional" in profile["display_name"]
        assert "contact_value" not in profile
        assert profile["contact_methods"] == ["request_only"]
    for org in body["organizations"]:
        assert org["fictional"] is True
        assert "fictional" in org["display_name"]


def test_a_request_is_stored_only_after_confirm_and_withdraw_clears_contact(client):
    session_id = _session(client)
    maya = _maya(client)
    preview = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": maya["id"],
            "support_type": "listening",
            "note": "Please call 0911222333",
            "contact_kind": "phone",
            "contact_value": "0911222333",
            "confirmed": False,
            "for_minor": False,
        },
    )
    assert preview.status_code == 200
    assert preview.json()["status"] == "preview"
    assert "0911222333" not in preview.text

    saved = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": maya["id"],
            "support_type": "listening",
            "note": "A short request",
            "contact_kind": "phone",
            "contact_value": "0911222333",
            "confirmed": True,
            "for_minor": False,
        },
    )
    assert saved.status_code == 200
    request_id = saved.json()["id"]

    from app.database import SessionLocal

    db = SessionLocal()
    try:
        row = db.get(ConnectRequestRow, request_id)
        assert row.contact_value == "0911222333"
        assert row.note == "A short request"
        assert "0911222333" not in [column.name for column in SessionRow.__table__.columns]
    finally:
        db.close()

    other = _session(client)
    stolen = client.post(f"/api/connect/requests/{request_id}/withdraw", json={"session_id": other})
    assert stolen.status_code == 422

    withdrawn = client.post(f"/api/connect/requests/{request_id}/withdraw", json={"session_id": session_id})
    assert withdrawn.status_code == 200
    db = SessionLocal()
    try:
        row = db.get(ConnectRequestRow, request_id)
        assert row.status == "withdrawn"
        assert row.contact_value == ""
        assert row.note == ""
    finally:
        db.close()


def test_supporter_sees_contact_only_after_accept_and_not_another_desk(client):
    session_id = _session(client)
    maya = _maya(client)
    saved = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": maya["id"],
            "support_type": "listening",
            "note": "Hello",
            "contact_kind": "email",
            "contact_value": "person@example.com",
            "confirmed": True,
            "for_minor": False,
        },
    )
    request_id = saved.json()["id"]
    login = client.post(
        "/api/connect/desk/login",
        json={"display_name": maya["display_name"], "password": "demo-not-real"},
    )
    assert login.status_code == 200
    token = login.json()["token"]
    home = client.get("/api/connect/desk", headers={"X-Connect-Token": token})
    pending = next(item for item in home.json()["requests"] if item["id"] == request_id)
    assert pending["contact_value"] == ""
    assert pending["note"] == "Hello"

    volunteer = _volunteer(client)
    other = client.post(
        "/api/connect/desk/login",
        json={"display_name": volunteer["display_name"], "password": "demo-not-real"},
    )
    other_home = client.get("/api/connect/desk", headers={"X-Connect-Token": other.json()["token"]})
    assert all(item["id"] != request_id for item in other_home.json()["requests"])
    refused = client.post(
        f"/api/connect/desk/requests/{request_id}/accept",
        headers={"X-Connect-Token": other.json()["token"]},
    )
    assert refused.status_code == 422

    accepted = client.post(f"/api/connect/desk/requests/{request_id}/accept", headers={"X-Connect-Token": token})
    assert accepted.status_code == 200
    assert accepted.json()["contact_value"] == "person@example.com"


def test_a_minor_flag_stores_nothing_and_a_volunteer_cannot_take_legal_info(client):
    session_id = _session(client)
    maya = _maya(client)
    blocked = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": maya["id"],
            "support_type": "listening",
            "confirmed": True,
            "for_minor": True,
        },
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"] == "minor"

    volunteer = _volunteer(client)
    legal = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": volunteer["id"],
            "support_type": "information",
            "confirmed": True,
            "for_minor": False,
        },
    )
    assert legal.status_code == 422


def test_documents_and_identity_numbers_are_refused(client):
    upload = client.post(
        "/api/connect/applications",
        files={"document": ("id.png", b"not-a-real-file", "image/png")},
    )
    assert upload.status_code == 415
    assert "not-a-real-file" not in upload.text

    numbered = client.post(
        "/api/connect/applications",
        json={
            "display_name": "New Person (fictional)",
            "category": "mental_health",
            "role_title": "Counsellor",
            "verification_type": "credentials",
            "summary": "Licence number 123456789 for a fictional form",
            "languages": ["en"],
            "support_areas": ["listening"],
            "availability": "limited",
        },
    )
    assert numbered.status_code == 422
    assert "123456789" not in numbered.text


def test_only_an_admin_can_approve_and_a_volunteer_stays_limited(client, monkeypatch):
    monkeypatch.setenv("TIRZAH_CONNECT_ADMIN", "demo-not-real-desk")
    reload_settings()
    locked = client.get("/api/connect/admin")
    assert locked.status_code == 401

    submitted = client.post(
        "/api/connect/applications",
        json={
            "display_name": "Lulit Demo (fictional)",
            "category": "volunteer",
            "role_title": "Volunteer",
            "verification_type": "training",
            "summary": "Fictional safeguarding course, no licence number.",
            "languages": ["am"],
            "support_areas": ["listening"],
            "availability": "limited",
        },
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "pending"
    assert all(item["display_name"] != "Lulit Demo (fictional)" for item in _profiles(client)["profiles"])

    bad = client.post(
        "/api/connect/applications",
        json={
            "display_name": "Lulit Demo (fictional)",
            "category": "volunteer",
            "role_title": "Volunteer",
            "verification_type": "credentials",
            "summary": "Fictional course that must not grant a professional role.",
            "languages": ["am"],
            "support_areas": ["listening"],
            "availability": "limited",
        },
    )
    assert bad.status_code == 422

    login = client.post("/api/connect/admin/login", json={"password": "demo-not-real-desk"})
    assert login.status_code == 200
    token = login.json()["token"]
    headers = {"X-Connect-Token": token}
    queue = client.get("/api/connect/admin", headers=headers)
    application_id = next(item["id"] for item in queue.json()["applications"] if item["status"] == "pending")
    approved = client.post(
        f"/api/connect/admin/applications/{application_id}",
        headers=headers,
        json={"approve": True},
    )
    assert approved.status_code == 200
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        trail = db.query(AuditLog).all()
        assert any(row.action == "connect_review" and row.actor == "desk" for row in trail)
        blob = " ".join(row.record_reference for row in trail)
        assert "Fictional" not in blob
        assert "safeguarding" not in blob
    finally:
        db.close()
    created = next(item for item in _profiles(client)["profiles"] if item["display_name"] == "Lulit Demo (fictional)")
    assert created["volunteer_limit"] is True
    session_id = _session(client)
    refused = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": created["id"],
            "support_type": "referral_intro",
            "confirmed": True,
            "for_minor": False,
        },
    )
    assert refused.status_code == 422

    maya = _maya(client)
    suspended = client.post(f"/api/connect/admin/supporters/{maya['id']}", headers=headers, json={"suspended": True})
    assert suspended.status_code == 200
    assert all(item["id"] != maya["id"] for item in _profiles(client)["profiles"])


def test_decline_clears_contact_and_reports_are_reason_codes(client):
    session_id = _session(client)
    maya = _maya(client)
    saved = client.post(
        "/api/connect/requests",
        json={
            "session_id": session_id,
            "supporter_id": maya["id"],
            "support_type": "listening",
            "contact_kind": "phone",
            "contact_value": "0911000111",
            "confirmed": True,
            "for_minor": False,
        },
    )
    request_id = saved.json()["id"]
    login = client.post(
        "/api/connect/desk/login",
        json={"display_name": maya["display_name"], "password": "demo-not-real"},
    )
    token = login.json()["token"]
    declined = client.post(f"/api/connect/desk/requests/{request_id}/decline", headers={"X-Connect-Token": token})
    assert declined.json()["contact_value"] == ""
    assert "0911000111" not in declined.text

    report = client.post(
        "/api/connect/reports",
        json={"session_id": session_id, "supporter_id": maya["id"], "reason": "safety"},
    )
    assert report.status_code == 200
    assert "story" not in report.json()
