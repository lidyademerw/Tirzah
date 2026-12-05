"""Safety rules that apply to every channel."""

import json
import logging
import re
import uuid
from pathlib import Path

from sqlalchemy import text

from app.catalog import all_label_keys
from app.config import FRONTEND_SRC, ROOT
from app.content_loader import load_items, load_locales
from app.db import get_engine
from app.engine import State
from app.links import assess_link
from app.models import ReferralSlipRow, SessionRow
from app.privacy import PrivacyFilter, scrub
from app.telegram_bot import _CHATS, handle_incoming_text, remember

BANNED = re.compile(
    r"confirmed abuser|\bproof\b|\bcriminal\b|guarantee|zero traces|anonym|"
    r"you are safe|you will be safe|\barrest|prosecution|takedown",
    re.IGNORECASE,
)


def _dump(engine) -> str:
    chunks = []
    with engine.connect() as connection:
        tables = connection.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        ).fetchall()
        for (name,) in tables:
            rows = connection.execute(text(f"SELECT * FROM {name}")).fetchall()
            chunks.append(str(rows))
    return "\n".join(chunks)


def test_language_files_match_and_cover_the_machine():
    locales = load_locales(force=True)
    assert set(locales["am"]) == set(locales["en"])
    assert all_label_keys() <= set(locales["am"])
    for table in locales.values():
        for value in table.values():
            assert BANNED.search(value) is None


def test_content_is_marked_draft_and_has_no_banned_claims():
    items = load_items(force=True)
    assert items
    for item in items.values():
        assert item["review_status"] == "TODO_REVIEW"
        for key in ("am", "en", "am_short", "en_short"):
            assert BANNED.search(item[key]) is None
    en = items["shield.potentially_suspicious"]["en"]
    assert "potentially suspicious" in en
    assert "possible coercion indicators" in items["shield.possible_coercion"]["en"]
    assert "uncertain" in items["common.uncertainty"]["en"].lower()


def test_quick_exit_copy_does_not_pretend_to_erase_history():
    locales = load_locales()
    for lang, markers in {
        "en": ("does not erase", "browser", "Telegram"),
        "am": ("አያጠፋም", "ቴሌግራም"),
        "ti": ("ኣይድምስስን", "ቴሌግራም"),
        "om": ("hin haqu", "Telegram"),
    }.items():
        note = locales[lang]["quick_exit.note"]
        for marker in markers:
            assert marker in note
        assert "browser history" not in note.lower() or "does not erase" in note.lower()


def test_columns_cannot_hold_a_profile():
    assert {column.name for column in SessionRow.__table__.columns} == {
        "id",
        "channel",
        "lang",
        "flow",
        "step",
        "choices_json",
        "menu_page",
        "created_at",
        "updated_at",
        "expires_at",
    }
    assert {column.name for column in ReferralSlipRow.__table__.columns} == {
        "code",
        "session_id",
        "selections_json",
        "created_at",
        "expires_at",
    }


def test_uploads_and_personal_fields_are_rejected(client):
    created = client.post("/api/sessions", json={"channel": "web", "lang": "am"})
    assert created.status_code == 200
    assert created.json()["lang"] == "am"
    session_id = created.json()["session_id"]

    phone = client.post("/api/sessions", json={"channel": "web", "phone": "0911000000"})
    assert phone.status_code == 422
    assert "0911000000" not in phone.text

    story = client.post(
        f"/api/sessions/{session_id}/actions",
        json={"type": "choose", "key": "pace", "values": ["stay"], "narrative": "what happened to me"},
    )
    assert story.status_code == 422
    assert "what happened" not in story.text

    image = client.post("/api/health", content=b"\xff\xd8\xff\xd8", headers={"Content-Type": "image/jpeg"})
    assert image.status_code == 415
    packed = client.post(
        "/api/sessions",
        files={"file": ("photo.jpg", b"not-an-image", "image/jpeg")},
    )
    assert packed.status_code == 415
    hidden = client.post(
        "/api/guardian/link-check",
        json={"url": "data:image/png;base64,aaaa"},
    )
    assert hidden.status_code == 415
    assert "base64" not in hidden.text


def test_session_language_can_be_changed_and_persisted(client):
    created = client.post("/api/sessions", json={"channel": "web", "lang": "am"})
    session_id = created.json()["session_id"]

    changed = client.post(
        f"/api/sessions/{session_id}/actions",
        json={"type": "set_lang", "lang": "ti"},
    )

    assert changed.status_code == 200
    assert changed.json()["lang"] == "ti"
    assert client.get(f"/api/sessions/{session_id}").json()["lang"] == "ti"


def test_referral_slip_is_only_selected_codes_and_wipe_removes_it(client):
    opened = client.post("/api/sessions", json={"channel": "web"}).json()
    session_id = opened["session_id"]

    def choose(key, values):
        response = client.post(
            f"/api/sessions/{session_id}/actions",
            json={"type": "choose", "key": key, "values": values},
        )
        assert response.status_code == 200, response.text
        return response.json()

    client.post(f"/api/sessions/{session_id}/actions", json={"type": "open", "flow": "referral"})
    choose("region", ["addis_ababa"])
    choose("needs", ["shield_info"])
    choose("timing", ["planning"])
    preview = choose("arrival", ["alone"])
    assert preview["view"] == "slip_preview"
    issued = client.post(f"/api/sessions/{session_id}/actions", json={"type": "issue"})
    assert issued.status_code == 200
    slip = issued.json()["slip"]
    assert set(slip) == {"code", "expires_at", "fictional", "selections"}
    assert set(slip["selections"]) == {"region", "needs", "timing", "arrival", "lang"}
    assert slip["fictional"] is True
    assert "narrative" not in issued.text

    fetched = client.get(f"/api/referrals/{slip['code']}")
    assert fetched.status_code == 401

    wiped = client.delete(f"/api/sessions/{session_id}")
    assert wiped.json()["deleted"] is True
    assert client.get(f"/api/sessions/{session_id}").status_code == 404
    assert client.get(f"/api/referrals/{slip['code']}").status_code == 401


def test_link_is_not_logged_or_stored(client, caplog):
    caplog.set_level(logging.DEBUG)
    url = "https://bit.ly/fakepath123"
    response = client.post("/api/guardian/link-check", json={"url": url})
    assert response.status_code == 200
    body = response.json()
    assert body["uncertainty"] is True
    assert body["summary_content_id"] == "guardian.link_suspicious"
    assert url not in response.text
    assert url not in caplog.text
    assert url not in _dump(get_engine())
    pure = assess_link(url)
    assert url not in json.dumps(pure)


def test_sms_does_not_keep_an_unknown_word_and_ussd_rejects_text(client):
    ref = str(uuid.uuid4())
    sms = client.post("/api/sms", json={"session_ref": ref, "keyword": "SARA"})
    assert sms.status_code == 200
    assert "SARA" not in sms.text
    assert "SARA" not in _dump(get_engine())

    ussd = client.post("/api/ussd", json={"session_ref": str(uuid.uuid4()), "latest": "hello"})
    assert ussd.status_code == 422
    assert "hello" not in ussd.text

    phone_ref = client.post("/api/ussd", json={"session_ref": "0911000000", "latest": "1"})
    assert phone_ref.status_code == 422
    assert "0911000000" not in phone_ref.text


def test_services_are_fictional_and_unconfirmed(client):
    opened = client.post("/api/sessions", json={"channel": "web"}).json()
    session_id = opened["session_id"]
    client.post(f"/api/sessions/{session_id}/actions", json={"type": "open", "flow": "services"})
    client.post(
        f"/api/sessions/{session_id}/actions",
        json={"type": "choose", "key": "region", "values": ["addis_ababa"]},
    )
    listed = client.post(
        f"/api/sessions/{session_id}/actions",
        json={"type": "choose", "key": "category", "values": ["any"]},
    )
    assert listed.status_code == 200
    services = listed.json()["services"]
    assert services
    for item in services:
        assert item["fictional"] is True
        assert item["partner_status"] == "potential_partner"
        assert item["confirmation"] == "information_to_verify"
        assert "phone" not in item
        assert "(fictional)" in item["name"]["en"] or "ልብ ወለድ" in item["name"]["am"]


def test_frontend_has_no_upload_no_tracking_and_no_history_claim():
    banned_patterns = [
        r"type=[\"']file[\"']",
        r"geolocation",
        r"getUserMedia",
        r"console\.log",
        r"google\.com/maps",
        r"openstreetmap\.org/directions",
    ]
    compiled = [re.compile(pattern, re.IGNORECASE) for pattern in banned_patterns]
    sources = []
    storage_files = []
    textarea_files = []
    ask_place = (FRONTEND_SRC / "location" / "askPlace.js").read_text(encoding="utf-8")
    for path in list(FRONTEND_SRC.rglob("*.jsx")) + list(FRONTEND_SRC.rglob("*.js")):
        text = path.read_text(encoding="utf-8")
        sources.append(text)
        if re.search(r"localStorage", text):
            storage_files.append(path.name)
        if re.search(r"<textarea", text, re.IGNORECASE):
            textarea_files.append(path.name)
        for pattern in compiled:
            if pattern.pattern == "geolocation" and path.name == "askPlace.js":
                continue
            assert pattern.search(text) is None, f"{pattern.pattern} in {path.name}"
    blob = "\n".join(sources)
    # Location is asked only after a tap, inside one function, and then forgotten.
    assert ask_place.count("geolocation") >= 1
    assert ask_place.count("getCurrentPosition") == 1
    assert "timeout: 10000" in ask_place
    assert "function askOnce" in ask_place
    assert "localStorage" not in ask_place
    assert "sessionStorage" not in ask_place
    directory = (FRONTEND_SRC / "Directory.jsx").read_text(encoding="utf-8")
    assert "geolocation" not in directory
    map_link = (FRONTEND_SRC / "location" / "mapLink.js").read_text(encoding="utf-8")
    assert map_link.count("mlat=") == 1
    assert map_link.count("mlon=") == 1
    assert "geo:" in map_link
    assert "sessionStorage" not in map_link
    assert storage_files == ["themeStore.js"]
    assert textarea_files == ["GuideComposer.jsx"]
    store = (FRONTEND_SRC / "theme" / "themeStore.js").read_text(encoding="utf-8")
    assert store.count("tirzah_theme") == 1
    assert "tirzah_session" not in store
    guide = (FRONTEND_SRC / "components" / "GuideComposer.jsx").read_text(encoding="utf-8")
    assert "fetch(" not in guide
    assert "localStorage" not in guide
    assert "sessionStorage" not in guide
    assert "sessionStorage" in blob
    assert "does not erase" in load_locales()["en"]["quick_exit.note"]
    assert "bbc.com/weather" in blob
    for value in re.findall(r"[\"'`]([^\"'`]{8,})[\"'`]", blob):
        assert BANNED.search(value) is None


def test_chat_id_and_message_text_stay_out_of_the_database(client):
    from app.db import SessionLocal

    _CHATS.clear()
    db = SessionLocal()
    try:
        chat_id = 5151515151
        row = remember(db, chat_id, "am")
        assert str(chat_id) not in _dump(get_engine())
        assert _CHATS[chat_id] == row.id
    finally:
        db.close()

    state = State(flow="guardian", step="link_check", lang="en")
    reply, same = handle_incoming_text("https://tinyurl.com/secret-note", state)
    assert "secret-note" not in reply
    assert same.choices == {}
    assert "potentially suspicious" in reply

    idle = State()
    menu_reply, idle_after = handle_incoming_text("My name is Sara and this happened", idle)
    assert idle_after.choices == {}
    assert "Sara" not in menu_reply


def test_privacy_filter_scrubs_a_link_and_a_number():
    record = logging.LogRecord("tirzah", logging.INFO, __file__, 1, "see https://bit.ly/abc and 0911223344", (), None)
    assert PrivacyFilter().filter(record)
    assert "bit.ly" not in record.msg
    assert "0911223344" not in record.msg
    assert "[link]" in scrub("https://example.com/path")


def test_app_code_does_not_call_the_logger_directly():
    roots = [
        ROOT / "backend" / "app",
        ROOT / "backend" / "routers",
        ROOT / "backend" / "services",
        ROOT / "backend" / "scripts",
    ]
    offenders = []
    for app_dir in roots:
        for path in app_dir.rglob("*.py"):
            if path.name == "privacy.py":
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if re.search(r"\.(info|debug|warning|error|exception|critical)\(", line):
                    offenders.append(f"{path.name}:{number}")
    assert offenders == []
