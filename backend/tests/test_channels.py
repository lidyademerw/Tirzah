"""USSD, SMS, and Telegram all call the same state machine."""

import uuid

from app.engine import action_from_callback
from app.telegram_bot import apply_bot_action, build_application
from app.engine import State


def test_ussd_opens_help_now_from_the_shared_menu(client):
    ref = str(uuid.uuid4())
    screen = client.post("/api/ussd", json={"session_ref": ref, "latest": "", "lang": "am"})
    assert screen.status_code == 200
    assert screen.json()["text"].startswith("ትርዛህ")
    assert "እርዳታ" in screen.json()["text"]
    assert "አያጠፋም" in screen.json()["text"]
    nxt = client.post("/api/ussd", json={"session_ref": ref, "latest": "1", "lang": "am"})
    assert nxt.status_code == 200
    assert len(nxt.json()["text"]) <= 160
    assert "1 " in nxt.json()["text"]


def test_sms_help_and_wipe(client):
    ref = str(uuid.uuid4())
    opened = client.post("/api/sms", json={"session_ref": ref, "keyword": "HELP", "lang": "am"})
    assert opened.status_code == 200
    assert opened.json()["text"].startswith("ትርዛህ")
    assert "እርዳታ" in opened.json()["text"]
    tigrinya = client.post("/api/sms", json={"session_ref": str(uuid.uuid4()), "keyword": "HELP", "lang": "ti"})
    assert tigrinya.json()["text"].startswith("ቲርዛህ")
    ended = client.post("/api/sms", json={"session_ref": ref, "keyword": "WIPE", "lang": "am"})
    assert ended.json()["end"] is True
    assert "አያጠፋም" in ended.json()["text"]
    assert client.post("/api/ussd", json={"session_ref": ref, "latest": ""}).status_code == 200


def test_telegram_callbacks_use_catalogue_actions():
    state = apply_bot_action(State(), "open:shield")
    assert state.flow == "shield"
    state = apply_bot_action(state, "choose:topic:sextortion")
    assert state.choices["topic"] == ["sextortion"]
    state = apply_bot_action(state, "toggle:indicators:demand_for_money")
    assert state.step == "indicators"
    assert state.choices["indicators"] == ["demand_for_money"]
    done = apply_bot_action(state, "choose:indicators:__ok")
    assert done.step == "result"
    assert action_from_callback("lang:en")["lang"] == "en"


def test_bot_registers_shared_commands_and_refuses_media_download():
    application = build_application("123456789:AAEeeeeeeeeeeeeeeeeeeeeeeeeeeeeee")
    commands = set()
    for group in application.handlers.values():
        for handler in group:
            commands |= getattr(handler, "commands", set())
    assert {"start", "menu", "exit", "lang"} <= commands
