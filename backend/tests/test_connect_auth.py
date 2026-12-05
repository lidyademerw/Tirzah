"""Security & auth tests for TIRZAH Connect: seeker cookies, ownership, resume lockout, 2FA, PoW, audit logs."""

import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.config import reload_settings
from app.models import AuditLog, ConnectConversation, ConnectMessage, ConnectUser, RefreshToken, SeekerSession
from services import connect_auth
from services.connect_crypto import decrypt_secret


def _solve_pow(client) -> tuple[str, str]:
    ch = client.get("/api/auth/challenge").json()["challenge"]
    for i in range(50000):
        sol = str(i)
        if hashlib.sha256(f"{ch}:{sol}".encode("utf-8")).hexdigest().startswith("00"):
            return ch, sol
    raise RuntimeError("pow")


def test_seeker_cookie_session_hash_only_and_security_headers(client):
    res = client.post("/api/auth/seeker/session", json={"nickname": "Dawn"})
    assert res.status_code == 200
    body = res.json()
    raw_token = body["seeker_token"]
    assert len(raw_token) >= 40  # >= 256 bits
    assert body["notice"] == "No account needed. We don't ask for your name, phone or email."

    # HttpOnly + SameSite=strict cookie set
    set_cookie = res.headers.get("set-cookie", "").lower()
    assert "tirzah_seeker=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    # Security baseline headers present on API responses
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("referrer-policy") == "no-referrer"
    assert res.headers.get("x-frame-options") == "DENY"
    assert "max-age=" in (res.headers.get("strict-transport-security") or "")
    assert "frame-ancestors 'none'" in (res.headers.get("content-security-policy") or "")

    # Raw token is never stored in DB (only SHA-256 hash)
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        sess = db.get(SeekerSession, body["session_id"])
        assert sess is not None
        assert sess.token_hash != raw_token
        assert sess.token_hash == connect_auth.hash_token(raw_token)
        assert sess.nickname_optional == "Dawn"
    finally:
        db.close()


def test_cross_session_ownership_isolation_and_guessed_conversation_id(client):
    connect_auth.clear_rate_limits()
    s1 = client.post("/api/auth/seeker/session", json={"nickname": "SeekerOne"}).json()
    s2 = client.post("/api/auth/seeker/session", json={"nickname": "SeekerTwo"}).json()

    vols = client.get("/api/connect/volunteers").json()["volunteers"]
    rahel = next(v for v in vols if "Rahel" in v["alias"])
    pow_ch, pow_sol = _solve_pow(client)

    conv_res = client.post(
        "/api/connect/conversations",
        json={
            "volunteer_id": rahel["id"],
            "pow_challenge": pow_ch,
            "pow_solution": pow_sol,
        },
        headers={"X-Seeker-Token": s1["seeker_token"]},
    )
    assert conv_res.status_code == 200
    conv_id = conv_res.json()["id"]

    # Seeker 1 writes an encrypted message
    sent = client.post(
        f"/api/connect/conversations/{conv_id}/messages",
        json={"body": "Private message from Seeker One"},
        headers={"X-Seeker-Token": s1["seeker_token"]},
    )
    assert sent.status_code == 200

    # Seeker 2 tries to read, write, end, or delete Seeker 1's conversation by guessing conv_id -> ALL 403
    assert (
        client.get(
            f"/api/connect/conversations/{conv_id}/messages",
            headers={"X-Seeker-Token": s2["seeker_token"]},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/connect/conversations/{conv_id}/messages",
            json={"body": "Intruder message"},
            headers={"X-Seeker-Token": s2["seeker_token"]},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/connect/conversations/{conv_id}",
            headers={"X-Seeker-Token": s2["seeker_token"]},
        ).status_code
        == 403
    )

    # Forged / unauthenticated session rejected with 401
    assert (
        client.get(
            f"/api/connect/conversations/{conv_id}/messages",
            headers={"X-Seeker-Token": "forged-token-value"},
        ).status_code
        == 401
    )

    # WebSocket rejects Seeker 2 (closes cleanly before accepting)
    failed_ws = False
    try:
        with client.websocket_connect(f"/ws/connect/{conv_id}?seeker_token={s2['seeker_token']}"):
            pass
    except Exception:
        failed_ws = True
    assert failed_ws is True


def test_resume_code_multi_device_and_five_failure_lockout_and_end_delete(client):
    connect_auth.clear_rate_limits()
    s1 = client.post("/api/auth/seeker/session", json={"nickname": "DeviceA"}).json()
    vols = client.get("/api/connect/volunteers").json()["volunteers"]
    rahel = next(v for v in vols if "Rahel" in v["alias"])

    conv_id = client.post(
        "/api/connect/conversations",
        json={"volunteer_id": rahel["id"]},
        headers={"X-Seeker-Token": s1["seeker_token"]},
    ).json()["id"]
    client.post(
        f"/api/connect/conversations/{conv_id}/messages",
        json={"body": "Saved before switching phone"},
        headers={"X-Seeker-Token": s1["seeker_token"]},
    )

    code_res = client.post(
        "/api/auth/seeker/resume-code",
        headers={"X-Seeker-Token": s1["seeker_token"]},
    )
    assert code_res.status_code == 200
    passphrase = code_res.json()["resume_code"]
    assert "cannot recover your chat" in code_res.json()["note"].lower()
    assert len(passphrase.split("-")) == 4

    # 5 wrong attempts -> lockout (429)
    for idx in range(4):
        bad = client.post("/api/auth/seeker/resume", json={"resume_code": f"wrong-word-guess-{idx}"})
        assert bad.status_code == 401
    fifth = client.post("/api/auth/seeker/resume", json={"resume_code": "wrong-word-final-attempt"})
    assert fifth.status_code == 429

    # Valid code is locked out during lockout window
    locked = client.post("/api/auth/seeker/resume", json={"resume_code": passphrase})
    assert locked.status_code == 429

    # Clear lock timestamp in DB to verify real resume works across devices when unlocked
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        db.execute(text("UPDATE resume_credentials SET failed_attempts=0, locked_until=NULL"))
        db.commit()
    finally:
        db.close()

    resumed = client.post("/api/auth/seeker/resume", json={"resume_code": passphrase})
    assert resumed.status_code == 200
    s2_token = resumed.json()["seeker_token"]
    assert s2_token != s1["seeker_token"]
    assert any(c["id"] == conv_id for c in resumed.json()["conversations"])

    # Device B reads Device A's messages using its new session token
    hist = client.get(
        f"/api/connect/conversations/{conv_id}/messages",
        headers={"X-Seeker-Token": s2_token},
    )
    assert hist.status_code == 200
    assert hist.json()["messages"][0]["body"] == "Saved before switching phone"

    # End and delete wipes messages, conversation, and revokes session
    wiped = client.post("/api/auth/seeker/end-delete", headers={"X-Seeker-Token": s2_token})
    assert wiped.status_code == 200
    assert (
        client.get("/api/auth/seeker/me", headers={"X-Seeker-Token": s2_token}).status_code
        == 401
    )
    db = SessionLocal()
    try:
        assert db.get(ConnectConversation, conv_id) is None
        assert db.query(ConnectMessage).filter(ConnectMessage.conversation_id == conv_id).count() == 0
    finally:
        db.close()


def test_volunteer_and_admin_2fa_suspension_expiry_refresh_and_reported_inspection(client, monkeypatch):
    connect_auth.clear_rate_limits()
    monkeypatch.setenv("TIRZAH_DEMO_AUTH", "1")
    reload_settings()

    # Suspended and >90-day expired volunteers CANNOT log in
    assert (
        client.post(
            "/api/auth/login",
            json={"email_or_phone": "tigest@demo.tirzah.local", "password": "TirzahDemo#2026"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email_or_phone": "meron@demo.tirzah.local", "password": "TirzahDemo#2026"},
        ).status_code
        == 401
    )

    # Unapproved newly-registered volunteer cannot log in until approved
    reg = client.post(
        "/api/volunteers/register",
        json={
            "alias": "New Responder",
            "role": "counsellor",
            "languages": ["en"],
            "specialties": ["emotional_support"],
            "bio": "Trained",
            "contacts": {"phone": "+251900001234"},
            "shareable_channels": ["phone"],
            "safeguarding_trained": True,
            "conduct_agreed": True,
            "confidentiality_agreed": True,
            "email_or_phone": "newvol@example.org",
            "password": "StrongPass#2026",
        },
    )
    assert reg.status_code == 200
    totp_secret = reg.json()["totp_secret"]
    assert totp_secret
    assert (
        client.post(
            "/api/auth/login",
            json={"email_or_phone": "newvol@example.org", "password": "StrongPass#2026"},
        ).status_code
        == 401
    )

    # Approved demo volunteer (Rahel) logs in using real encrypted TOTP secret -> 15m JWT + refresh rotation + logout-all
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        rahel_user = db.query(ConnectUser).filter(ConnectUser.email_or_phone == "rahel@demo.tirzah.local").first()
        rahel_secret = decrypt_secret(rahel_user.mfa_secret_encrypted)
        rahel_totp = connect_auth.current_totp_code(rahel_secret)
    finally:
        db.close()

    login_step = client.post(
        "/api/auth/login",
        json={"email_or_phone": "rahel@demo.tirzah.local", "password": "TirzahDemo#2026"},
    )
    assert login_step.status_code == 200
    ticket = login_step.json()["mfa_ticket"]

    mfa_step = client.post("/api/auth/mfa/verify", json={"mfa_ticket": ticket, "code": rahel_totp})
    assert mfa_step.status_code == 200
    vol_access = mfa_step.json()["access_token"]
    vol_refresh = mfa_step.json()["refresh_token"]

    # Volunteer dashboard accessible with Bearer token; seeker cannot access it
    assert client.get("/api/volunteers/me", headers={"Authorization": f"Bearer {vol_access}"}).status_code == 200
    assert client.get("/api/admin/volunteers", headers={"Authorization": f"Bearer {vol_access}"}).status_code == 403

    # Rotate refresh token; old refresh token rejected
    rot = client.post("/api/auth/refresh", json={"refresh_token": vol_refresh})
    assert rot.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": vol_refresh}).status_code == 401

    # Logout all devices revokes active refresh tokens
    assert (
        client.post("/api/auth/logout-all", headers={"Authorization": f"Bearer {rot.json()['access_token']}"}).status_code
        == 200
    )
    assert client.post("/api/auth/refresh", json={"refresh_token": rot.json()["refresh_token"]}).status_code == 401

    # Admin 2FA Login + RBAC: cannot read unreported chat, CAN read formally reported chat (audited)
    adm_l1 = client.post(
        "/api/auth/login",
        json={"email_or_phone": "admin@demo.tirzah.local", "password": "TirzahAdmin#2026"},
    )
    assert adm_l1.status_code == 200
    adm_l2 = client.post(
        "/api/auth/mfa/verify",
        json={"mfa_ticket": adm_l1.json()["mfa_ticket"], "code": "123456"},
    )
    adm_access = adm_l2.json()["access_token"]

    seeker = client.post("/api/auth/seeker/session", json={}).json()
    rahel_id = mfa_step.json()["volunteer_id"]
    conv_id = client.post(
        "/api/connect/conversations",
        json={"volunteer_id": rahel_id},
        headers={"X-Seeker-Token": seeker["seeker_token"]},
    ).json()["id"]
    secret_chat_msg = "Sensitive text never in audit logs"
    client.post(
        f"/api/connect/conversations/{conv_id}/messages",
        json={"body": secret_chat_msg},
        headers={"X-Seeker-Token": seeker["seeker_token"]},
    )

    # Unreported chat inspection -> 403!
    assert (
        client.get(
            f"/api/admin/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {adm_access}"},
        ).status_code
        == 403
    )

    # File formal safety report -> Admin can inspect AND audit log captures event with zero message text
    client.post(
        "/api/connect/reports",
        json={"conversation_id": conv_id, "volunteer_id": rahel_id, "reason": "harassment"},
        headers={"X-Seeker-Token": seeker["seeker_token"]},
    )
    inspected = client.get(
        f"/api/admin/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {adm_access}"},
    )
    assert inspected.status_code == 200
    assert inspected.json()["messages"][0]["body"] == secret_chat_msg

    db = SessionLocal()
    try:
        audit_blob = " ".join(
            f"{a.actor} {a.action} {a.record_reference}" for a in db.query(AuditLog).all()
        )
        assert "inspect_reported_chat" in audit_blob
        assert secret_chat_msg not in audit_blob
        assert seeker["seeker_token"] not in audit_blob
        assert vol_access not in audit_blob
    finally:
        db.close()


def test_invalid_pow_rejected_and_telegram_delete_wipes_seeker_data(client):
    connect_auth.clear_rate_limits()
    from app.database import SessionLocal
    from app.telegram_bot import connect_callback_reply, connect_menu_reply
    from services.connect_auth import wipe_telegram_seeker_data

    seeker = client.post("/api/auth/seeker/session", json={}).json()
    vols = client.get("/api/connect/volunteers").json()["volunteers"]
    rahel = next(v for v in vols if "Rahel" in v["alias"])

    bad_pow = client.post(
        "/api/connect/conversations",
        json={"volunteer_id": rahel["id"], "pow_challenge": "bad", "pow_solution": "bad"},
        headers={"X-Seeker-Token": seeker["seeker_token"]},
    )
    assert bad_pow.status_code == 403

    # Telegram /connect links scoped salted ID & /delete wipes conversations + session
    db = SessionLocal()
    try:
        _txt, markup = connect_menu_reply(db, "en")
        btn = next(b for row in markup.inline_keyboard for b in row if "Betelhem" in b.text)
        _pmsg, pmark = connect_callback_reply(
            db, session_id="tg-unused", data=btn.callback_data, telegram_user_id=777123456
        )
        consent_cb = pmark.inline_keyboard[0][0].callback_data
        done_msg, _ = connect_callback_reply(
            db, session_id="tg-unused", data=consent_cb, telegram_user_id=777123456
        )
        assert "/connect/chat/" in done_msg
        tg_sess = db.query(SeekerSession).filter(SeekerSession.telegram_scoped_id_optional.is_not(None)).first()
        assert tg_sess is not None
        assert "777123456" not in tg_sess.telegram_scoped_id_optional

        removed = wipe_telegram_seeker_data(db, 777123456)
        assert removed >= 1
        assert db.query(SeekerSession).filter(SeekerSession.telegram_scoped_id_optional.is_not(None)).count() == 0
    finally:
        db.close()
