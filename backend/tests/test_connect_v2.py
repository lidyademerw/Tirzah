"""Tests for TIRZAH Connect v2: directory, matching, consent reveal, encrypted WS chat, onboarding, admin."""

from datetime import datetime, timedelta, timezone

from app.config import reload_settings
from app.models import AuditLog, ConnectConversation, ConnectMessage, ConsentRecord, Volunteer
from services.connect_crypto import decrypt_secret
from services.retention import purge_expired


def _session(client) -> str:
    res = client.post("/api/sessions", json={"channel": "web", "lang": "en"})
    assert res.status_code == 200
    return res.json()["session_id"]


def test_seed_hides_suspended_and_expired_volunteers_and_never_exposes_contacts(client):
    res = client.get("/api/connect/volunteers")
    assert res.status_code == 200
    body = res.json()
    vols = body["volunteers"]
    aliases = {v["alias"] for v in vols}

    # 8 seeded: 1 suspended (Tigest) + 1 expired >90d (Meron) must NOT appear -> 6 active
    assert len(vols) == 6
    assert not any("Tigest" in a for a in aliases)
    assert not any("Meron" in a for a in aliases)
    for v in vols:
        assert v["verified"] is True
        assert v["demo_label"] == "Demo data: fictional"
        assert "+251" not in str(v)
        assert "@tirzah_demo" not in str(v)


def test_minor_safeguarding_filters_and_disables_instant_share(client):
    sid = _session(client)
    listed = client.get("/api/connect/volunteers?for_minor=true")
    assert listed.status_code == 200
    body = listed.json()
    assert body["for_minor"] is True
    assert body["safeguarding_notice"]
    assert all(v["safeguarding_trained"] for v in body["volunteers"])

    # Non-safeguarding volunteer rejected for minor request
    all_vols = client.get("/api/connect/volunteers").json()["volunteers"]
    dawit = next(v for v in all_vols if "Dawit" in v["alias"])
    blocked = client.post(
        "/api/connect/requests",
        json={
            "session_id": sid,
            "volunteer_id": dawit["id"],
            "need": "legal_information",
            "for_minor": True,
            "confirmed": True,
        },
    )
    assert blocked.status_code == 409

    # Safeguarding volunteer accepted, but note is suppressed and status stays pending (no instant share)
    rahel = next(v for v in body["volunteers"] if "Rahel" in v["alias"])
    ok = client.post(
        "/api/connect/requests",
        json={
            "session_id": sid,
            "volunteer_id": rahel["id"],
            "need": "emotional_support",
            "note": "Personal note should drop for minors",
            "for_minor": True,
            "confirmed": True,
        },
    )
    assert ok.status_code == 200
    req_data = ok.json()
    assert req_data["status"] == "pending"
    assert req_data["instant_share_available"] is False


def test_consent_and_contact_reveal_flow_and_audit_log(client):
    sid = _session(client)
    other_sid = _session(client)
    vols = client.get("/api/connect/volunteers").json()["volunteers"]
    dawit = next(v for v in vols if "Dawit" in v["alias"])
    rahel = next(v for v in vols if "Rahel" in v["alias"])

    # Unconfirmed consent rejected
    bad = client.post(
        "/api/connect/requests",
        json={"session_id": sid, "volunteer_id": dawit["id"], "confirmed": False},
    )
    assert bad.status_code == 422

    # Instant-share enabled on Dawit -> reveals immediately after consent
    instant = client.post(
        "/api/connect/requests",
        json={
            "session_id": sid,
            "volunteer_id": dawit["id"],
            "need": "legal_information",
            "confirmed": True,
        },
    )
    assert instant.status_code == 200
    req_id = instant.json()["id"]
    assert instant.json()["status"] == "revealed"

    # Other session cannot read
    assert client.get(f"/api/connect/requests/{req_id}/contact?session_id={other_sid}").status_code == 403

    reveal = client.get(f"/api/connect/requests/{req_id}/contact?session_id={sid}")
    assert reveal.status_code == 200
    rdata = reveal.json()
    assert rdata["safety_note"] == "Use a safe device and number. Quick exit is available."
    assert any(c["channel"] == "phone" and "0102" in c["value"] for c in rdata["contacts"])

    # Non-instant-share volunteer (Rahel): stays pending until volunteer accepts
    pend = client.post(
        "/api/connect/requests",
        json={"session_id": sid, "volunteer_id": rahel["id"], "confirmed": True},
    )
    pend_id = pend.json()["id"]
    assert pend.json()["status"] == "pending"
    assert client.get(f"/api/connect/requests/{pend_id}/contact?session_id={sid}").status_code == 403

    acc = client.post(
        f"/api/connect/requests/{pend_id}/respond",
        json={"accept": True},
        headers={"X-Volunteer-Token": "demo-vol-rahel"},
    )
    assert acc.status_code == 200
    assert acc.json()["status"] == "accepted"

    revealed = client.get(f"/api/connect/requests/{pend_id}/contact?session_id={sid}")
    assert revealed.status_code == 200
    assert any(c["channel"] == "telegram" and "@tirzah_demo_rahel" in c["value"] for c in revealed.json()["contacts"])


def test_realtime_websocket_encryption_crisis_and_delete_conversation(client):
    sid = _session(client)
    vols = client.get("/api/connect/volunteers").json()["volunteers"]
    rahel = next(v for v in vols if "Rahel" in v["alias"])

    conv = client.post(
        "/api/connect/conversations",
        json={"session_id": sid, "volunteer_id": rahel["id"], "seeker_alias": "Hope"},
    )
    assert conv.status_code == 200
    conv_id = conv.json()["id"]

    # Reject image/file data URLs (text only)
    img = client.post(
        f"/api/connect/conversations/{conv_id}/messages",
        json={"session_id": sid, "body": "data:image/png;base64,AAAABBBB"},
    )
    assert img.status_code == 415

    # Bidirectional real-time WebSocket between two participants (seeker & volunteer)
    with client.websocket_connect(f"/ws/connect/{conv_id}?session_id={sid}") as ws_seeker:
        with client.websocket_connect(f"/ws/connect/{conv_id}?volunteer_token=demo-vol-rahel") as ws_vol:
            ws_seeker.send_json({"type": "typing", "active": True})
            ev_typing = ws_vol.receive_json()
            assert ev_typing["type"] == "typing"
            assert ev_typing["sender_role"] == "seeker"

            # Crisis message from seeker
            ws_seeker.send_json({"type": "message", "body": "I feel hopeless and might hurt myself"})
            ev_msg_vol = ws_vol.receive_json()
            ev_msg_seeker = ws_seeker.receive_json()
            assert ev_msg_vol["type"] == "message"
            assert ev_msg_vol["message"]["body"] == "I feel hopeless and might hurt myself"
            assert ev_msg_vol["crisis_alert"] == "self_harm"
            assert "991" in ev_msg_vol["crisis_guidance"]
            assert ev_msg_vol["volunteer_prompt"]
            assert ev_msg_seeker["crisis_alert"] == "self_harm"

            # Volunteer replies live
            ws_vol.send_json({"type": "message", "body": "Thank you for reaching out. 991 can connect you to immediate help."})
            reply_to_seeker = ws_seeker.receive_json()
            reply_echo_vol = ws_vol.receive_json()
            assert reply_to_seeker["message"]["sender_role"] == "volunteer"
            assert reply_echo_vol["message"]["sender_role"] == "volunteer"

            # Read receipt broadcast
            ws_seeker.send_json({"type": "read"})
            ev_read = ws_vol.receive_json()
            assert ev_read["type"] == "read"

    # Verify encryption at rest inside SQLite
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        stored = db.query(ConnectMessage).filter(ConnectMessage.conversation_id == conv_id).all()
        assert len(stored) == 2
        for m in stored:
            assert "hurt myself" not in m.body_encrypted
            assert "991 can connect" not in m.body_encrypted
            assert decrypt_secret(m.body_encrypted)
        # Audit log contains zero message content
        audits = db.query(AuditLog).all()
        assert all("hurt myself" not in (a.action + a.record_reference) for a in audits)
    finally:
        db.close()

    # End sets 7-day delete_after; Delete removes messages & conversation immediately
    ended = client.post(
        f"/api/connect/conversations/{conv_id}/end",
        json={"session_id": sid, "block_volunteer": False},
    )
    assert ended.status_code == 200
    assert ended.json()["status"] == "ended"
    assert ended.json()["delete_after"]

    deleted = client.delete(f"/api/connect/conversations/{conv_id}?session_id={sid}")
    assert deleted.status_code == 200
    db = SessionLocal()
    try:
        assert db.get(ConnectConversation, conv_id) is None
        assert db.query(ConnectMessage).filter(ConnectMessage.conversation_id == conv_id).count() == 0
    finally:
        db.close()


def test_onboarding_volunteer_dashboard_and_admin_freeze_and_reverify(client, monkeypatch):
    monkeypatch.setenv("TIRZAH_CONNECT_ADMIN", "adm-secret-2026")
    reload_settings()

    # Register new volunteer -> starts pending (NOT visible in public directory)
    reg = client.post(
        "/api/volunteers/register",
        json={
            "alias": "Kidan M. (Demo)",
            "role": "counsellor",
            "languages": ["am", "en"],
            "specialties": ["emotional_support", "online_abuse"],
            "bio": "Trained responder",
            "organization_ref": "Local Women's Desk",
            "availability_hours": "Mon-Fri",
            "contacts": {"phone": "+251900009999", "telegram": "@kidan_demo"},
            "shareable_channels": ["phone"],
            "safeguarding_trained": True,
            "conduct_agreed": True,
            "confidentiality_agreed": True,
        },
    )
    assert reg.status_code == 200
    vol_id = reg.json()["volunteer"]["id"]
    vol_token = reg.json()["volunteer_token"]
    assert reg.json()["status"] == "pending"
    assert all(v["id"] != vol_id for v in client.get("/api/connect/volunteers").json()["volunteers"])

    # Unauthenticated admin call rejected
    assert client.get("/api/admin/volunteers").status_code == 403

    # Admin approves volunteer -> immediately appears in public directory
    app_res = client.patch(
        f"/api/admin/volunteers/{vol_id}",
        json={"action": "approve", "safeguarding_trained": True},
        headers={"X-Connect-Token": "adm-secret-2026"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"
    assert any(v["id"] == vol_id for v in client.get("/api/connect/volunteers").json()["volunteers"])

    # Volunteer dashboard toggles instant share & availability
    dash = client.patch(
        "/api/volunteers/me",
        json={"availability": "limited", "instant_share": True},
        headers={"X-Volunteer-Token": vol_token},
    )
    assert dash.status_code == 200
    assert dash.json()["profile"]["availability"] == "limited"
    assert dash.json()["profile"]["instant_share"] is True

    # Start chat, report volunteer, and admin freezes chat
    sid = _session(client)
    conv_id = client.post(
        "/api/connect/conversations",
        json={"session_id": sid, "volunteer_id": vol_id},
    ).json()["id"]

    rep = client.post(
        "/api/connect/reports",
        json={"session_id": sid, "conversation_id": conv_id, "volunteer_id": vol_id, "reason": "harassment"},
    )
    assert rep.status_code == 200

    freeze = client.post(
        f"/api/admin/conversations/{conv_id}/freeze",
        headers={"X-Connect-Token": "adm-secret-2026"},
    )
    assert freeze.status_code == 200
    assert freeze.json()["status"] == "frozen"

    blocked_msg = client.post(
        f"/api/connect/conversations/{conv_id}/messages",
        json={"session_id": sid, "body": "Trying after freeze"},
    )
    assert blocked_msg.status_code == 403

    # Retention purge test on expired ended conversations
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        conv_row = db.get(ConnectConversation, conv_id)
        conv_row.delete_after = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
        counts = purge_expired(db)
        assert counts["connect_v2_conversations"] >= 1
        assert db.get(ConnectConversation, conv_id) is None
    finally:
        db.close()


def test_telegram_connect_command_and_callback_flow(client):
    from app.database import SessionLocal
    from app.telegram_bot import connect_callback_reply, connect_menu_reply

    sid = _session(client)
    db = SessionLocal()
    try:
        menu_text, markup = connect_menu_reply(db, "en")
        assert "TIRZAH Connect" in menu_text
        assert "+251" not in menu_text
        assert "@tirzah_demo" not in menu_text
        buttons = [btn for row in markup.inline_keyboard for btn in row]
        assert len(buttons) == 5

        betelhem_btn = next(b for b in buttons if "Betelhem" in b.text)
        pick_msg, pick_markup = connect_callback_reply(db, session_id=sid, data=betelhem_btn.callback_data)
        assert "Betelhem" in pick_msg
        assert "@tirzah_demo" not in pick_msg

        confirm_data = pick_markup.inline_keyboard[0][0].callback_data
        done_msg, _ = connect_callback_reply(db, session_id=sid, data=confirm_data, web_base_url="https://tirzah.local")
        assert "https://tirzah.local/connect/chat/" in done_msg
        assert "@tirzah_demo_betelhem" in done_msg
        assert "+251" not in "https://tirzah.local/connect/chat/"
    finally:
        db.close()
