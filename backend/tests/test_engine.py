"""The shared state machine, without HTTP."""

import pytest

from app.catalog import COERCION, SUSPICIOUS, all_indicator_codes
from app.engine import FlowError, State, action_from_callback, present, reduce
from app.triage import triage


def test_indicator_buckets_cover_every_code():
    assert all_indicator_codes() == SUSPICIOUS | COERCION
    assert not (SUSPICIOUS & COERCION)


def test_default_language_is_amharic():
    shown = present(State())
    assert shown["lang"] == "am"
    assert shown["flow"] == "home"


def test_shield_suspicious_and_coercion_are_different_headings():
    state = State(flow="shield", step="topic")
    state = reduce(state, {"type": "choose", "key": "topic", "values": ["sextortion"]})
    state = reduce(state, {"type": "choose", "key": "indicators", "values": ["demand_for_money"]})
    suspicious = present(state)["triage"]
    assert suspicious["summary_content_id"] == "shield.potentially_suspicious"
    assert suspicious["uncertainty"] is True
    assert suspicious["reason_codes"] == ["demand_for_money"]

    state = State(flow="shield", step="topic")
    state = reduce(state, {"type": "choose", "key": "topic", "values": ["sextortion"]})
    state = reduce(state, {"type": "choose", "key": "indicators", "values": ["deadline_pressure"]})
    coercion = present(state)["triage"]
    assert coercion["summary_content_id"] == "shield.possible_coercion"
    assert coercion["uncertainty"] is True


def test_no_box_is_still_uncertain():
    state = State(flow="shield", step="indicators", choices={"topic": ["harassment"]})
    state = reduce(state, {"type": "choose", "key": "indicators", "values": []})
    shown = present(state)
    assert shown["triage"]["summary_content_id"] == "shield.no_indicator"
    assert shown["triage"]["uncertainty"] is True


def test_free_text_and_other_topics_codes_are_rejected():
    state = reduce(State(), {"type": "open", "flow": "shield"})
    state = reduce(state, {"type": "choose", "key": "topic", "values": ["sextortion"]})
    with pytest.raises(FlowError):
        reduce(state, {"type": "choose", "key": "indicators", "values": ["0911223344"]})
    with pytest.raises(FlowError):
        reduce(state, {"type": "choose", "key": "indicators", "values": ["watching_places"]})


def test_back_drops_later_answers():
    state = reduce(State(), {"type": "open", "flow": "shield"})
    state = reduce(state, {"type": "choose", "key": "topic", "values": ["stalking"]})
    state = reduce(state, {"type": "choose", "key": "indicators", "values": ["monitoring"]})
    state = reduce(state, {"type": "back"})
    assert state.step == "indicators"
    assert state.choices["indicators"] == ["monitoring"]
    state = reduce(state, {"type": "back"})
    assert state.step == "topic"
    assert "indicators" not in state.choices


def test_referral_issue_needs_a_complete_selection():
    state = reduce(State(), {"type": "open", "flow": "referral"})
    with pytest.raises(FlowError):
        reduce(state, {"type": "issue"})
    state = reduce(state, {"type": "choose", "key": "region", "values": ["oromia"]})
    state = reduce(state, {"type": "choose", "key": "needs", "values": ["legal_info", "health_info"]})
    state = reduce(state, {"type": "choose", "key": "timing", "values": ["today"]})
    state = reduce(state, {"type": "choose", "key": "arrival", "values": ["with_helper"]})
    state = reduce(state, {"type": "issue"})
    assert state.step == "issued"
    from app.engine import slip_selections

    assert set(slip_selections(state)) == {"region", "needs", "timing", "arrival", "lang"}


def test_help_now_leave_does_not_ask_for_a_story():
    state = reduce(State(), {"type": "open", "flow": "help_now"})
    state = reduce(state, {"type": "choose", "key": "pace", "values": ["leave"]})
    shown = present(state)
    assert shown["step"] == "leave"
    assert shown["content_id"] == "help.leave"


def test_callback_data_cannot_smuggle_a_phone_number():
    assert action_from_callback("open:shield")["flow"] == "shield"
    with pytest.raises(FlowError):
        action_from_callback("choose:topic:0911223344")
    with pytest.raises(FlowError):
        action_from_callback("https://example.com/secret")


def test_triage_never_drops_uncertainty():
    result = triage("sextortion", ["threat_to_share", "deadline_pressure"])
    assert result["uncertainty"] is True
    assert result["aid"] == "triage_aid"
    assert result["reason_codes"] == ["threat_to_share", "deadline_pressure"]
    assert "criminal" not in str(result)
    assert "proof" not in str(result)
