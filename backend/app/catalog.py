"""Catalogue of codes the state machine will accept.

Labels live in the language files. Wording for safeguarding, health, and legal
topics lives in shared/content. This module is only the allow-list.
"""

REGIONS = (
    "addis_ababa",
    "afar",
    "amhara",
    "benishangul_gumuz",
    "central_ethiopia",
    "dire_dawa",
    "gambela",
    "harari",
    "oromia",
    "sidama",
    "somali",
    "south_ethiopia",
    "southwest_ethiopia",
    "tigray",
)

SERVICE_CATEGORIES = (
    "shelter_info",
    "health_info",
    "legal_aid",
    "psychosocial",
    "one_stop",
    "any",
)

# Needs a survivor can put on a slip. These are categories, not a story.
SLIP_NEEDS = (
    "health_info",
    "legal_info",
    "shelter_info",
    "psychosocial_info",
    "shield_info",
)

TIMING = ("today", "this_week", "planning")
ARRIVAL = ("alone", "with_helper")

SHIELD_TOPICS = (
    "image_based_abuse",
    "sextortion",
    "deepfake",
    "impersonation",
    "doxxing",
    "harassment",
    "stalking",
)

# Split so the screen can use one heading. Every ticked code is still listed.
# Neither set is a finding about a person.
SUSPICIOUS = {
    "threat_to_share",
    "shared_without_consent",
    "demand_for_money",
    "demand_for_more",
    "fake_image_claim",
    "fake_profile",
    "info_published",
    "repeated_contact",
    "watching_places",
}
COERCION = {
    "pressure_for_images",
    "deadline_pressure",
    "isolation_pressure",
    "monitoring",
    "threat_if_tell",
    "pretend_closeness",
}

SHIELD_INDICATORS = {
    "image_based_abuse": (
        "pressure_for_images",
        "threat_to_share",
        "shared_without_consent",
        "demand_for_money",
    ),
    "sextortion": (
        "threat_to_share",
        "demand_for_money",
        "demand_for_more",
        "deadline_pressure",
    ),
    "deepfake": (
        "fake_image_claim",
        "threat_to_share",
        "demand_for_money",
        "fake_profile",
    ),
    "impersonation": (
        "fake_profile",
        "pretend_closeness",
        "info_published",
        "demand_for_money",
    ),
    "doxxing": (
        "info_published",
        "threat_if_tell",
        "repeated_contact",
        "watching_places",
    ),
    "harassment": (
        "repeated_contact",
        "threat_if_tell",
        "isolation_pressure",
        "monitoring",
    ),
    "stalking": (
        "watching_places",
        "repeated_contact",
        "monitoring",
        "threat_if_tell",
    ),
}

EVIDENCE_ITEMS = (
    "own_notes",
    "device_messages",
    "health_visit",
    "witness_contacts_kept_offline",
    "clothing_kept",
    "screen_record_kept_offline",
)

LEGAL_TOPICS = (
    "what_information",
    "reporting_paths",
    "protection_orders",
    "helper",
)

DIGNITY_TOPICS = (
    "grounding",
    "shame",
    "body",
    "rest",
    "health_service",
)

CIRCLE_ROLES = ("with_survivor", "preparing")

GUARDIAN_TOPICS = (
    "privacy",
    "block_report",
    "link_check",
    "limits",
    "first_hour",
)

# Protection, justice, recovery — the order used by every channel's menu.
PILLARS = (
    {
        "id": "protection",
        "flows": ("help_now", "shield", "guardian", "circle"),
    },
    {
        "id": "justice",
        "flows": ("evidence", "legal", "referral"),
    },
    {
        "id": "recovery",
        "flows": ("dignity", "services"),
    },
)

FLOW_PILLAR = {
    flow: pillar["id"] for pillar in PILLARS for flow in pillar["flows"]
}

FLOWS = tuple(FLOW_PILLAR)

FIRST_STEP = {
    "home": "start",
    "help_now": "pace",
    "shield": "topic",
    "evidence": "checklist",
    "legal": "topic",
    "services": "region",
    "referral": "region",
    "circle": "role",
    "dignity": "topic",
    "guardian": "topic",
}

# Keys written by each flow, in order. Moving backward drops the later keys.
FLOW_KEYS = {
    "help_now": ("pace", "route"),
    "shield": ("topic", "indicators"),
    "evidence": ("items",),
    "legal": ("topic",),
    "services": ("region", "category"),
    "referral": ("region", "needs", "timing", "arrival"),
    "circle": ("role",),
    "dignity": ("topic",),
    "guardian": ("topic",),
    "home": (),
}

SMS_KEYWORDS = {
    "MENU": "home",
    "HELP": "help_now",
    "SHIELD": "shield",
    "MAP": "services",
    "EVIDENCE": "evidence",
    "LEGAL": "legal",
    "SLIP": "referral",
    "CIRCLE": "circle",
    "DIGNITY": "dignity",
    "GUARDIAN": "guardian",
}


def all_indicator_codes() -> set[str]:
    codes: set[str] = set()
    for group in SHIELD_INDICATORS.values():
        codes.update(group)
    return codes


def all_label_keys() -> set[str]:
    """Every key the state machine asks a language file to translate."""
    keys = {
        "action.back",
        "action.continue",
        "action.home",
        "action.issue",
        "action.quick_exit",
        "action.wipe",
        "pace.stay",
        "pace.leave",
        "category.any",
        "ussd.ended",
        "ussd.prompt",
        "ussd.footer",
        "sms.unknown",
        "sms.hint",
        "short.prev",
        "short.next",
        "short.wipe",
        "link_reason.short_link",
        "link_reason.ip_host",
        "link_reason.punycode",
        "link_reason.many_subdomains",
        "link_reason.embedded_login",
        "link_reason.unusual_scheme",
    }
    for flow in ("home", *FLOWS):
        keys.add(f"flow.{flow}")
        keys.add(f"short.{flow}")
    for flow, step in _steps():
        keys.add(f"step.{flow}.{step}")
    for topic in SHIELD_TOPICS:
        keys.add(f"shield_topic.{topic}")
    for code in all_indicator_codes():
        keys.add(f"indicator.{code}")
    for code in EVIDENCE_ITEMS:
        keys.add(f"evidence_item.{code}")
    for code in LEGAL_TOPICS:
        keys.add(f"legal_topic.{code}")
    for code in REGIONS:
        keys.add(f"region.{code}")
    for code in SERVICE_CATEGORIES:
        keys.add(f"category.{code}")
    for code in SLIP_NEEDS:
        keys.add(f"need.{code}")
    for code in TIMING:
        keys.add(f"timing.{code}")
    for code in ARRIVAL:
        keys.add(f"arrival.{code}")
    for code in CIRCLE_ROLES:
        keys.add(f"circle_role.{code}")
    for code in DIGNITY_TOPICS:
        keys.add(f"dignity_topic.{code}")
    for code in GUARDIAN_TOPICS:
        keys.add(f"guardian_topic.{code}")
    return keys


def _steps():
    return (
        ("home", "start"),
        ("help_now", "pace"),
        ("help_now", "leave"),
        ("help_now", "route"),
        ("shield", "topic"),
        ("shield", "indicators"),
        ("shield", "result"),
        ("evidence", "checklist"),
        ("evidence", "summary"),
        ("legal", "topic"),
        ("legal", "read"),
        ("services", "region"),
        ("services", "category"),
        ("services", "list"),
        ("referral", "region"),
        ("referral", "needs"),
        ("referral", "timing"),
        ("referral", "arrival"),
        ("referral", "review"),
        ("referral", "issued"),
        ("circle", "role"),
        ("circle", "read"),
        ("dignity", "topic"),
        ("dignity", "read"),
        ("guardian", "topic"),
        ("guardian", "read"),
        ("guardian", "link_check"),
    )
