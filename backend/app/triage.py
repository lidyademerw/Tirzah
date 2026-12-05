"""Triage aid for TIRZAH Shield.

The result is computed from boxes the person ticked. It is not stored as a
finding, and it never names anyone as an offender. The sentences themselves
are loaded from the content files.
"""

from app.catalog import COERCION, SUSPICIOUS


def triage(topic: str | None, indicators: list[str]) -> dict:
    selected = list(indicators)
    suspicious = [code for code in selected if code in SUSPICIOUS]
    coercion = [code for code in selected if code in COERCION]
    # One heading keeps the screen readable. Every ticked code is still a reason.
    # A heading is a display aid, not a finding of fact.
    if suspicious:
        summary = "shield.potentially_suspicious"
    elif coercion:
        summary = "shield.possible_coercion"
    else:
        summary = "shield.no_indicator"
    return {
        "aid": "triage_aid",
        "uncertainty": True,
        "topic": topic,
        "summary_content_id": summary,
        "uncertainty_content_id": "common.uncertainty",
        "reason_codes": selected,
        "review_status": "TODO_REVIEW",
    }
