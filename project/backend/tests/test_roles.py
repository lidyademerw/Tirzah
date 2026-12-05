"""Three roles: the database decides access, and the client cannot grant it."""

from app.config import reload_settings
from services.roles import seed_demo_accounts

USER_PASS = "user-demo-pass"
VOLUNTEER_PASS = "volunteer-demo-pass"
PENDING_PASS = "pending-demo-pass"
ADMIN_PASS = "admin-demo-pass"


def _arm(monkeypatch):
    monkeypatch.setenv("TIRZAH_DEMO_AUTH", "1")
    monkeypatch.setenv("TIRZAH_DEMO_USER_PASSWORD", USER_PASS)
    monkeypatch.setenv("TIRZAH_DEMO_VOLUNTEER_PASSWORD", VOLUNTEER_PASS)
    monkeypatch.setenv("TIRZAH_DEMO_PENDING_PASSWORD", PENDING_PASS)
    monkeypatch.setenv("TIRZAH_DEMO_ADMIN_PASSWORD", ADMIN_PASS)
    reload_settings()
    import app.database as database

    db = database.SessionLocal()
    try:
        seed_demo_accounts(db)
    finally:
        db.close()


def _auth(token):
    return {"X-Role-Token": token}


def _login(client, handle, password):
    response = client.post("/api/roles/login", json={"handle": handle, "password": password})
    assert response.status_code == 200
    return response.json()["token"]


def test_demo_entry_hides_the_admin_password_and_blocks_self_promotion(client, monkeypatch):
    _arm(monkeypatch)
    info = client.get("/api/roles/demo")
    assert info.status_code == 200
    assert info.json()["demo"] is True
    assert ADMIN_PASS not in info.text
    assert "admin" not in info.json()

    opened = client.post("/api/roles/demo", json={"kind": "admin"})
    assert opened.status_code == 200
    assert opened.json()["role"] == "admin"
    assert ADMIN_PASS not in opened.text

    promoted = client.post(
        "/api/roles/volunteers",
        json={
            "handle": "new.volunteer",
            "password": "choose-a-pass",
            "display_name": "New Volunteer (fictional)",
            "summary": "Fictional safeguarding course with no identity number.",
            "languages": ["en"],
            "availability": "limited",
            "role": "admin",
        },
    )
    assert promoted.status_code == 422


def test_referral_lookup_requires_an_active_admin_role(client, monkeypatch):
    _arm(monkeypatch)
    session_id = client.post(
        "/api/sessions", json={"channel": "web", "lang": "en"}
    ).json()["session_id"]

    def choose(key, values):
        response = client.post(
            f"/api/sessions/{session_id}/actions",
            json={"type": "choose", "key": key, "values": values},
        )
        assert response.status_code == 200
        return response.json()

    client.post(f"/api/sessions/{session_id}/actions", json={"type": "open", "flow": "referral"})
    choose("region", ["addis_ababa"])
    choose("needs", ["shield_info"])
    choose("timing", ["planning"])
    choose("arrival", ["alone"])
    issued = client.post(f"/api/sessions/{session_id}/actions", json={"type": "issue"})
    assert issued.status_code == 200
    code = issued.json()["slip"]["code"]

    assert client.get(f"/api/referrals/{code}").status_code == 401

    user = client.post("/api/roles/demo", json={"kind": "user"}).json()["token"]
    assert client.get(f"/api/referrals/{code}", headers=_auth(user)).status_code == 403

    admin = client.post("/api/roles/demo", json={"kind": "admin"}).json()["token"]
    fetched = client.get(f"/api/referrals/{code}", headers=_auth(admin))
    assert fetched.status_code == 200
    assert "session_id" not in fetched.json()

    assert client.delete(f"/api/sessions/{session_id}").status_code == 200
    assert client.get(f"/api/referrals/{code}", headers=_auth(admin)).status_code == 404


def test_user_explores_and_sends_a_request_the_volunteer_can_accept(client, monkeypatch):
    _arm(monkeypatch)
    entered = client.post("/api/roles/demo", json={"kind": "user"})
    assert entered.status_code == 200
    assert entered.json()["role"] == "user"
    user = entered.json()["token"]
    me = client.get("/api/roles/me", headers=_auth(user))
    assert me.json()["role"] == "user"
    directory = client.get("/api/connect")
    hana = next(item for item in directory.json()["profiles"] if item["category"] == "volunteer")
    session_id = client.post("/api/sessions", json={"channel": "web", "lang": "en"}).json()["session_id"]
    saved = client.post(
        "/api/roles/me/requests",
        headers=_auth(user),
        json={
            "session_id": session_id,
            "supporter_id": hana["id"],
            "support_type": "listening",
            "note": "A short hello",
            "contact_kind": "none",
            "contact_value": "",
            "for_minor": False,
        },
    )
    assert saved.status_code == 200
    request_id = saved.json()["id"]
    listed = client.get("/api/roles/me/requests", headers=_auth(user))
    assert any(item["id"] == request_id for item in listed.json()["requests"])

    volunteer = client.post("/api/roles/demo", json={"kind": "volunteer"}).json()["token"]
    desk = client.get("/api/roles/volunteer", headers=_auth(volunteer))
    assert desk.status_code == 200
    assert desk.json()["verification"]["identity"] == "verified"
    assert desk.json()["verification"]["safeguarding"] == "verified"
    accepted = client.post(f"/api/roles/volunteer/requests/{request_id}/accept", headers=_auth(volunteer))
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"


def test_admin_approves_a_pending_volunteer_and_blocks_other_roles(client, monkeypatch):
    _arm(monkeypatch)
    application_payload = {
        "handle": "sara.helper",
        "password": "helper-pass-1",
        "display_name": "Sara Helper With An Extended Display Name Example",
        "summary": "Fictional listening training. No document is attached.",
        "languages": ["am"],
        "category": "general_support",
        "availability": "evenings",
        "contact_kind": "email",
        "contact_value": "sara@example.org",
        "conduct_agreed": True,
    }
    applied = client.post("/api/roles/volunteers", json=application_payload)
    assert applied.status_code == 200
    assert applied.json()["status"] == "pending"
    assert applied.json()["role"] == "volunteer"
    assert applied.json()["token"]
    retried = client.post("/api/roles/volunteers", json=application_payload)
    assert retried.status_code == 200
    assert retried.json()["id"] == applied.json()["id"]
    assert retried.json()["status"] == "pending"

    named_login = client.post(
        "/api/roles/login",
        json={
            "handle": "sArA hElPeR wItH aN eXtEnDeD dIsPlAy nAmE eXaMpLe",
            "password": application_payload["password"],
        },
    )
    assert named_login.status_code == 200
    assert named_login.json()["role"] == "volunteer"
    assert named_login.json()["status"] == "pending"
    applicant = named_login.json()["token"]
    denied = client.get("/api/roles/volunteer", headers=_auth(applicant))
    assert denied.status_code == 403
    waiting = client.get("/api/roles/volunteer/status", headers=_auth(applicant))
    assert waiting.status_code == 200
    assert waiting.json()["dashboard"] is False
    assert waiting.json()["application_status"] == "pending"
    assert waiting.json()["verification"]["identity"] == "submitted"
    assert waiting.json()["account"]["display_name"] == application_payload["display_name"]
    assert waiting.json()["account"]["fictional"] is False

    pending_demo = _login(client, "demo.pending", PENDING_PASS)
    assert client.get("/api/roles/volunteer", headers=_auth(pending_demo)).status_code == 403

    user = client.post("/api/roles/demo", json={"kind": "user"}).json()["token"]
    volunteer = client.post("/api/roles/demo", json={"kind": "volunteer"}).json()["token"]
    assert client.get("/api/roles/admin", headers=_auth(user)).status_code == 403
    assert client.get("/api/roles/admin", headers=_auth(volunteer)).status_code == 403
    assert client.get("/api/roles/admin").status_code == 401
    assert client.post("/api/roles/admin/applications/1", json={"approve": True}).status_code == 401

    admin_login = client.post(
        "/api/roles/login",
        json={"handle": "Desk Admin (fictional)", "password": ADMIN_PASS},
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["role"] == "admin"
    admin = admin_login.json()["token"]
    queue = client.get("/api/roles/admin", headers=_auth(admin))
    assert queue.status_code == 200
    assert ADMIN_PASS not in queue.text
    pending = next(item for item in queue.json()["applications"] if item["display_name"].startswith("Sara Helper"))
    assert pending["status"] == "pending"
    assert pending["submitted_at"]
    assert pending["verification"]["safeguarding"] == "submitted"
    assert any(item["application_id"] == pending["id"] for item in queue.json()["notifications"])
    approved = client.post(
        f"/api/roles/admin/applications/{pending['id']}",
        headers=_auth(admin),
        json={"approve": True},
    )
    assert approved.status_code == 200
    assert approved.json()["reviewer"] == "demo.admin"
    assert approved.json()["decided_at"]
    reviewed = client.get("/api/roles/admin", headers=_auth(admin)).json()["applications"]
    reviewed_application = next(item for item in reviewed if item["id"] == pending["id"])
    assert reviewed_application["status"] == "approved"
    assert reviewed_application["reviewer"] == "demo.admin"
    assert reviewed_application["verification"]["identity"] == "submitted"
    assert reviewed_application["verification"]["safeguarding"] == "submitted"
    assert all(item["application_id"] != pending["id"] for item in client.get(
        "/api/roles/admin", headers=_auth(admin)
    ).json()["notifications"])
    opened = client.get("/api/roles/volunteer", headers=_auth(applicant))
    assert opened.status_code == 200
    assert opened.json()["dashboard"] is True
    assert opened.json()["notifications"][-1]["kind"] == "application_approved"
    listed_profile = next(
        item for item in client.get("/api/connect").json()["profiles"]
        if item["category"] == "volunteer" and "Sara Helper" in item["display_name"]
    )
    assert listed_profile["role_title"] == "Volunteer"


    assert listed_profile["verification_level"] == "none"
    assert listed_profile["qualifications"] == ""
    assert listed_profile["fictional"] is False

    declined_setup = client.post("/api/roles/demo", json={"kind": "user"}).json()["token"]
    session_id = client.post("/api/sessions", json={"channel": "web", "lang": "en"}).json()["session_id"]
    saved = client.post(
        "/api/roles/me/requests",
        headers=_auth(declined_setup),
        json={
            "session_id": session_id,
            "supporter_id": _supporter_id(client, "Sara Helper"),
            "support_type": "listening",
            "contact_kind": "email",
            "contact_value": "person@example.com",
            "for_minor": False,
        },
    )
    assert saved.status_code == 200
    declined = client.post(
        f"/api/roles/volunteer/requests/{saved.json()['id']}/decline",
        headers=_auth(applicant),
    )
    assert declined.status_code == 200
    assert declined.json()["contact_value"] == ""
    assert "person@example.com" not in declined.text


def test_display_name_login_disambiguates_accounts_with_distinct_passwords(client, monkeypatch):
    _arm(monkeypatch)
    for handle, password in (("aster.one", "first-pass"), ("aster.two", "second-pass")):
        applied = client.post(
            "/api/roles/volunteers",
            json={
                "handle": handle,
                "password": password,
                "display_name": "Aster Example",
                "summary": "Community support experience.",
                "languages": ["en"],
                "category": "general_support",
                "availability": "limited",
                "contact_kind": "email",
                "contact_value": "aster@example.org",
                "conduct_agreed": True,
            },
        )
        assert applied.status_code == 200

    first = client.post(
        "/api/roles/login",
        json={"handle": "aster example", "password": "first-pass"},
    )
    second = client.post(
        "/api/roles/login",
        json={"handle": "aster example", "password": "second-pass"},
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["token"] != second.json()["token"]


def test_admin_rejection_is_persisted_as_an_applicant_notification(client, monkeypatch):
    _arm(monkeypatch)
    applied = client.post(
        "/api/roles/volunteers",
        json={
            "handle": "lensa.helper",
            "password": "helper-pass-3",
            "display_name": "Lensa Example",
            "summary": "Community support and active listening experience.",
            "languages": ["om"],
            "category": "general_support",
            "availability": "limited",
            "contact_kind": "email",
            "contact_value": "lensa@example.org",
            "conduct_agreed": True,
        },
    )
    assert applied.status_code == 200
    applicant = applied.json()["token"]
    admin = client.post("/api/roles/demo", json={"kind": "admin"}).json()["token"]
    queue = client.get("/api/roles/admin", headers=_auth(admin)).json()
    application = next(
        item for item in queue["applications"] if item["display_name"] == "Lensa Example"
    )
    rejected = client.post(
        f"/api/roles/admin/applications/{application['id']}",
        headers=_auth(admin),
        json={"approve": False},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    status = client.get("/api/roles/volunteer/status", headers=_auth(applicant))
    assert status.status_code == 200
    assert status.json()["application_status"] == "rejected"
    assert status.json()["notifications"][-1]["kind"] == "application_rejected"


def _supporter_id(client, name):
    profiles = client.get("/api/connect").json()["profiles"]
    return next(item["id"] for item in profiles if name in item["display_name"])


def test_application_contact_reference_category_and_consent_are_scoped(client, monkeypatch):
    _arm(monkeypatch)
    application = {
        "handle": "nuru.helper",
        "password": "helper-pass-2",
        "display_name": "Nuru Helper",
        "summary": "Community outreach and supportive listening experience.",
        "languages": ["om", "en"],
        "category": "community_outreach",
        "availability": "weekdays",
        "contact_kind": "email",
        "contact_value": "nuru@example.org",
        "reference_name": "Aster Example",
        "reference_contact_kind": "phone",
        "reference_contact_value": "+251 911 234 567",
        "reference_permission": True,
        "conduct_agreed": True,
    }

    missing_consent = {**application, "handle": "nuru.noconsent", "conduct_agreed": False}
    assert client.post("/api/roles/volunteers", json=missing_consent).status_code == 422
    no_reference_permission = {
        **application,
        "handle": "nuru.nopermission",
        "reference_permission": False,
    }
    assert client.post("/api/roles/volunteers", json=no_reference_permission).status_code == 422

    created = client.post("/api/roles/volunteers", json=application)
    assert created.status_code == 200
    applicant = _login(client, "nuru.helper", "helper-pass-2")
    applicant_status = client.get("/api/roles/volunteer/status", headers=_auth(applicant))
    assert applicant_status.status_code == 200
    assert "nuru@example.org" not in applicant_status.text
    assert "+251 911 234 567" not in applicant_status.text
    assert applicant_status.json()["application_profile"] == {
        "category": "community_outreach",
        "languages": ["om", "en"],
        "experience": application["summary"],
        "support_areas": [],
    }

    admin = client.post("/api/roles/demo", json={"kind": "admin"}).json()["token"]
    queue = client.get("/api/roles/admin", headers=_auth(admin)).json()["applications"]
    saved = next(row for row in queue if row["display_name"].startswith("Nuru Helper"))
    assert saved["contact_kind"] == "email"
    assert saved["contact_value"] == "nuru@example.org"
    assert saved["reference_name"] == "Aster Example"
    assert saved["reference_contact_value"] == "+251 911 234 567"
    assert saved["reference_permission"] is True
    assert saved["category"] == "community_outreach"
    assert saved["conduct_agreed"] is True
    assert saved["conduct_version"] == "tirzah-volunteer-code-v1"
    assert saved["conduct_agreed_at"]

    reviewed = client.post(
        f"/api/roles/admin/applications/{saved['id']}",
        headers=_auth(admin),
        json={"approve": True},
    )
    assert reviewed.status_code == 200
    queue = client.get("/api/roles/admin", headers=_auth(admin)).json()["applications"]
    reviewed_application = next(row for row in queue if row["id"] == saved["id"])
    assert reviewed_application["contact_value"] == "nuru@example.org"
    assert reviewed_application["reference_name"] == ""
    assert reviewed_application["reference_contact_value"] == ""
    assert reviewed_application["reference_permission"] is False


def test_unavailable_volunteer_is_hidden_and_cannot_receive_new_requests(client, monkeypatch):
    _arm(monkeypatch)
    volunteer = client.post("/api/roles/demo", json={"kind": "volunteer"}).json()["token"]
    user = client.post("/api/roles/demo", json={"kind": "user"}).json()["token"]
    supporter_id = _supporter_id(client, "Hana Worku")

    paused = client.post(
        "/api/roles/volunteer/availability",
        headers=_auth(volunteer),
        json={"availability": "unavailable"},
    )
    assert paused.status_code == 200
    assert paused.json()["availability"] == "unavailable"
    assert supporter_id not in {row["id"] for row in client.get("/api/connect").json()["profiles"]}

    session_id = client.post("/api/sessions", json={"channel": "web", "lang": "en"}).json()["session_id"]
    blocked = client.post(
        "/api/roles/me/requests",
        headers=_auth(user),
        json={
            "session_id": session_id,
            "supporter_id": supporter_id,
            "support_type": "listening",
            "note": "",
            "contact_kind": "none",
            "contact_value": "",
            "for_minor": False,
        },
    )
    assert blocked.status_code == 422

    resumed = client.post(
        "/api/roles/volunteer/availability",
        headers=_auth(volunteer),
        json={"availability": "evenings"},
    )
    assert resumed.status_code == 200
    assert supporter_id in {row["id"] for row in client.get("/api/connect").json()["profiles"]}


def test_existing_volunteer_application_table_gets_new_columns():
    from app.database import make_engine
    from services.migrate import ensure_role_columns

    engine = make_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE volunteer_applications (id INTEGER PRIMARY KEY)")

    ensure_role_columns(engine)
    with engine.connect() as connection:
        columns = {
            row[1]
            for row in connection.exec_driver_sql("PRAGMA table_info(volunteer_applications)")
        }
    engine.dispose()

    assert {
        "category",
        "contact_kind",
        "contact_value",
        "reference_name",
        "reference_contact_kind",
        "reference_contact_value",
        "reference_permission",
        "conduct_agreed",
        "conduct_version",
        "conduct_agreed_at",
    }.issubset(columns)
