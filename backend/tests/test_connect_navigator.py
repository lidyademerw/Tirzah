"""Tests for the Tirzah Connect Support Locator (anti-fusing, nearest-Addis fallback, template, channels)."""

from datetime import datetime, timezone

import pytest

import app.db as app_db
from app.models import ServiceProvider
from app.schemas import weekday_hours
from services import connect_navigator, grok_chat
from services.real_centers import seed_verified_centers
from services.seed import clear_fictional_facilities, seed_facilities


@pytest.fixture(autouse=True)
def _clean_navigator_state(monkeypatch):
    grok_chat.clear_all_conversations()
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    yield
    grok_chat.clear_all_conversations()


def _provider(
    *,
    id_num: int,
    name: str,
    category: str,
    sub_city: str,
    contact: str,
    address: str,
    lat: float = 9.00,
    lng: float = 38.79,
    services: list[str] | None = None,
    fictional: bool = False,
) -> ServiceProvider:
    return ServiceProvider(
        id=id_num,
        name=name,
        category=category,
        sub_city=sub_city,
        latitude=lat,
        longitude=lng,
        address_text=address,
        contact=contact,
        services=services or ["information"],
        hours=weekday_hours(is_24h=True),
        female_provider_available=True,
        last_verified_at=datetime.now(timezone.utc),
        verification_status="verified",
        verification_method="phone",
        source="verified_desk",
        is_fictional=fictional,
    )


def test_gbv_and_medical_show_only_one_stop_centers_max_two_and_strict_template():
    rows = [
        _provider(
            id_num=1,
            name="Bole One-Stop Medical Center",
            category="one_stop_center",
            sub_city="Bole",
            contact="+251116670001",
            address="Bole Medhanialem",
            services=["post_exposure_medication", "listening"],
        ),
        _provider(
            id_num=2,
            name="Bole Regional One-Stop Clinic",
            category="one_stop_center",
            sub_city="Bole",
            contact="+251116670099",
            address="Bole Airport Road",
            services=["listening"],
        ),
        _provider(
            id_num=3,
            name="Bole Third One-Stop Wing",
            category="one_stop_center",
            sub_city="Bole",
            contact="+251116670088",
            address="Gerji",
        ),
        _provider(
            id_num=4,
            name="Bole Child Welfare & Abuse Desk",
            category="counseling",
            sub_city="Bole",
            contact="+251116670002",
            address="Bole Road",
        ),
        _provider(
            id_num=5,
            name="Bole Legal Aid Clinic",
            category="legal_aid",
            sub_city="Bole",
            contact="+251116670003",
            address="Bole Atlas",
        ),
    ]

    result = connect_navigator.run_connect_navigator(
        "I need GBV medical help in Bole",
        channel="web",
        db_rows=rows,
    )
    reply = result["reply"]

    # No conversational intro/outro; starts strictly with template header
    assert reply.startswith("🏥 **Support Centers (Bole)**")
    assert "sorry" not in reply.lower()
    assert "✅ Verified Center" in reply
    assert "Verified Demo" not in reply

    # Anti-fusing: GBV/Medical shows ONLY One-Stop Centers, never Legal or Child Protection
    assert "Bole One-Stop Medical Center" in reply
    assert "Bole Regional One-Stop Clinic" in reply
    assert "Child Welfare" not in reply
    assert "Legal Aid Clinic" not in reply

    # Limit to 2 most relevant centers separated by ---
    assert reply.count("• **Category:**") == 2
    assert reply.count("• **Address:**") == 2
    assert reply.count("• **Phone:**") == 2
    assert reply.count("• **Hours:**") == 2
    assert reply.count("• **Services:**") == 2
    assert "---" in reply


def test_nearest_in_addis_fallback_when_subcity_has_no_osc():
    rows = [
        _provider(
            id_num=10,
            name="Bole Near One-Stop Center",
            category="one_stop_center",
            sub_city="Bole",
            contact="+251116670010",
            address="Bole Road",
            lat=9.00,
            lng=38.79,
        ),
        _provider(
            id_num=11,
            name="Akaki Far One-Stop Center",
            category="one_stop_center",
            sub_city="Akaki Kaliti",
            contact="+251114440011",
            address="Akaki Industrial Zone",
            lat=8.88,
            lng=38.76,
        ),
    ]

    # Kirkos has no OSC in `rows` -> falls back to nearest OSC in Addis Ababa (Bole before Akaki)
    res = connect_navigator.run_connect_navigator(
        "Need GBV medical help center in Kirkos",
        channel="web",
        db_rows=rows,
    )
    reply = res["reply"]
    assert reply.startswith("🏥 **Support Centers (Kirkos)**")
    assert "Bole Near One-Stop Center" in reply
    assert reply.index("Bole Near One-Stop Center") < reply.index("Akaki Far One-Stop Center")


def test_step2_asks_location_then_resolves_non_addis_hotline_via_chat_api(client):
    res1 = client.post(
        "/api/chat",
        json={"message": "Where can I find a GBV help center?", "lang": "en"},
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["reply"] == connect_navigator.NAVIGATOR_ASK_LOCATION
    cid = body1["conversation_id"]

    res2 = client.post(
        "/api/chat",
        json={"message": "Hawassa", "conversation_id": cid, "lang": "en"},
    )
    assert res2.status_code == 200
    body2 = res2.json()
    assert "🏥 **Support Centers (Hawassa)**" in body2["reply"]
    assert "991" in body2["reply"]
    assert "Bole" not in body2["reply"]


def test_sms_and_telegram_formatting_channels():
    rows = [
        _provider(
            id_num=20,
            name="Kirkos Support Hub",
            category="one_stop_center",
            sub_city="Kirkos",
            contact="+251115551122 | tg://user?id=987654321",
            address="Kazanchis",
        ),
        _provider(
            id_num=21,
            name="Kirkos Second OSC",
            category="one_stop_center",
            sub_city="Kirkos",
            contact="@kirkos_osc",
            address="Meskel Square",
        ),
    ]

    sms = connect_navigator.run_connect_navigator(
        "GBV center in Kirkos",
        channel="sms",
        db_rows=rows,
    )["reply"]
    assert sms == "Kirkos Second OSC: @kirkos_osc\nKirkos Support Hub: +251115551122" or (
        "Kirkos Support Hub: +251115551122" in sms and "Kirkos Second OSC: @kirkos_osc" in sms
    )
    assert "• **Category:**" not in sms

    tg = connect_navigator.run_connect_navigator(
        "GBV center in Kirkos",
        channel="telegram",
        db_rows=rows,
    )["reply"]
    assert tg.startswith("🏥 Support Centers (Kirkos)")
    assert "[Kirkos Support Hub](tg://user?id=987654321)" in tg
    assert "Kirkos Second OSC (@kirkos_osc)" in tg


def test_child_protection_does_not_leak_into_gbv_and_vice_versa():
    rows = [
        _provider(
            id_num=30,
            name="Gullele Women's Shelter",
            category="shelter",
            sub_city="Gullele",
            contact="+251112223344",
            address="6 Kilo",
        ),
        _provider(
            id_num=31,
            name="Lideta Child Protection Police Unit",
            category="police_unit",
            sub_city="Lideta",
            contact="+251115159911",
            address="Mexico Square",
        ),
    ]

    res = connect_navigator.run_connect_navigator(
        "I need a child abuse protection center in Lideta",
        channel="web",
        db_rows=rows,
    )["reply"]
    assert "Lideta Child Protection Police Unit" in res
    assert "Gullele Women's Shelter" not in res
    assert "✅ Verified Center" in res


def test_navigator_never_returns_fictional_rows_and_uses_real_verified_centers():
    app_db.reset_engine()
    engine = app_db.get_engine()
    app_db.Base.metadata.create_all(engine)
    db = app_db.SessionLocal()
    try:
        clear_fictional_facilities(db)
        seed_facilities(db)
        seed_verified_centers(db)
        res = connect_navigator.run_connect_navigator(
            "Looking for GBV medical centers in Bole",
            channel="web",
            db_rows=db.query(ServiceProvider).all(),
        )
        assert "FICTIONAL" not in res["reply"]
        assert "fictional" not in res["reply"].lower()
        assert "Verified Demo" not in res["reply"]
        assert "✅ Verified Center" in res["reply"]
        assert "Gandhi Memorial Hospital" in res["reply"] or "Zewditu Memorial Hospital" in res["reply"]
    finally:
        db.close()
        app_db.reset_engine()
