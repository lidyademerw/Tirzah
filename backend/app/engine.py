"""One state machine for the website, Telegram, USSD, and SMS.

`reduce` copies the state and returns the next one. It stores catalogue codes
only. A phone number, a sentence, or a URL cannot be written into `choices`
because every value must already be in the catalogue for that step.
"""

from copy import deepcopy
from dataclasses import dataclass, field

from app.catalog import (
    ARRIVAL,
    CIRCLE_ROLES,
    DIGNITY_TOPICS,
    EVIDENCE_ITEMS,
    FIRST_STEP,
    FLOW_KEYS,
    FLOW_PILLAR,
    FLOWS,
    GUARDIAN_TOPICS,
    LEGAL_TOPICS,
    PILLARS,
    REGIONS,
    SERVICE_CATEGORIES,
    SHIELD_INDICATORS,
    SHIELD_TOPICS,
    SLIP_NEEDS,
    TIMING,
)


class FlowError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class State:
    lang: str = "am"
    flow: str = "home"
    step: str = "start"
    choices: dict = field(default_factory=dict)
    menu_page: int = 0

    def copy(self) -> "State":
        return State(
            lang=self.lang,
            flow=self.flow,
            step=self.step,
            choices=deepcopy(self.choices),
            menu_page=self.menu_page,
        )


def reduce(state: State, action: dict) -> State:
    nxt = state.copy()
    kind = action.get("type")
    if kind == "set_lang":
        lang = action.get("lang")
        if lang not in {"am", "en", "ti", "om"}:
            raise FlowError("lang")
        nxt.lang = lang
        return nxt
    if kind == "open":
        flow = action.get("flow")
        if flow not in FIRST_STEP:
            raise FlowError("flow")
        nxt.flow = flow
        nxt.step = FIRST_STEP[flow]
        nxt.choices = {}
        nxt.menu_page = 0
        return nxt
    if kind == "back":
        return _back(nxt)
    if kind == "toggle":
        return _toggle(nxt, action)
    if kind == "choose":
        return _choose(nxt, action)
    if kind == "issue":
        if (nxt.flow, nxt.step) != ("referral", "review"):
            raise FlowError("issue")
        _require_slip(nxt)
        nxt.step = "issued"
        nxt.menu_page = 0
        return nxt
    if kind == "page":
        page = action.get("page")
        if not isinstance(page, int) or page < 0 or page > 12:
            raise FlowError("page")
        nxt.menu_page = page
        return nxt
    raise FlowError("action")


def _back(state: State) -> State:
    prev = _previous(state.flow, state.step)
    if prev is None:
        raise FlowError("back")
    # The step we are leaving may have written a key. The step we return to keeps its own.
    leaving_key = _choice_key_for(state.flow, state.step)
    state.step = prev
    state.menu_page = 0
    if leaving_key:
        state.choices.pop(leaving_key, None)
    dest_key = _choice_key_for(state.flow, state.step)
    keys = FLOW_KEYS.get(state.flow, ())
    if dest_key in keys:
        cut = keys.index(dest_key)
        for key in keys[cut + 1 :]:
            state.choices.pop(key, None)
    return state


def _previous(flow: str, step: str):
    order = {
        "help_now": ["pace", "leave", "route"],
        "shield": ["topic", "indicators", "result"],
        "evidence": ["checklist", "summary"],
        "legal": ["topic", "read"],
        "services": ["region", "category", "list"],
        "referral": ["region", "needs", "timing", "arrival", "review", "issued"],
        "circle": ["role", "read"],
        "dignity": ["topic", "read"],
        "guardian": ["topic", "read", "link_check"],
    }.get(flow)
    if not order or step not in order:
        return None
    index = order.index(step)
    if index == 0:
        return None
    # Guardian branches: link_check and read are both children of topic.
    if flow == "guardian" and step in {"read", "link_check"}:
        return "topic"
    if flow == "help_now" and step == "route":
        return "pace"
    if flow == "help_now" and step == "leave":
        return "pace"
    return order[index - 1]


def _choice_key_for(flow: str, step: str):
    return {
        ("help_now", "pace"): "pace",
        ("shield", "topic"): "topic",
        ("shield", "indicators"): "indicators",
        ("evidence", "checklist"): "items",
        ("legal", "topic"): "topic",
        ("services", "region"): "region",
        ("services", "category"): "category",
        ("referral", "region"): "region",
        ("referral", "needs"): "needs",
        ("referral", "timing"): "timing",
        ("referral", "arrival"): "arrival",
        ("circle", "role"): "role",
        ("dignity", "topic"): "topic",
        ("guardian", "topic"): "topic",
    }.get((flow, step))


def _spec(state: State):
    """Return (key, allowed, multi, minimum, next_step) or None when this step is not a form."""
    flow, step = state.flow, state.step
    if (flow, step) == ("help_now", "pace"):
        return ("pace", {"stay", "leave"}, False, 1, None)
    if (flow, step) == ("shield", "topic"):
        return ("topic", set(SHIELD_TOPICS), False, 1, "indicators")
    if (flow, step) == ("shield", "indicators"):
        topic = _one(state, "topic")
        return ("indicators", set(SHIELD_INDICATORS[topic]), True, 0, "result")
    if (flow, step) == ("evidence", "checklist"):
        return ("items", set(EVIDENCE_ITEMS), True, 0, "summary")
    if (flow, step) == ("legal", "topic"):
        return ("topic", set(LEGAL_TOPICS), False, 1, "read")
    if (flow, step) == ("services", "region"):
        return ("region", set(REGIONS), False, 1, "category")
    if (flow, step) == ("services", "category"):
        return ("category", set(SERVICE_CATEGORIES), False, 1, "list")
    if (flow, step) == ("referral", "region"):
        return ("region", set(REGIONS), False, 1, "needs")
    if (flow, step) == ("referral", "needs"):
        return ("needs", set(SLIP_NEEDS), True, 1, "timing")
    if (flow, step) == ("referral", "timing"):
        return ("timing", set(TIMING), False, 1, "arrival")
    if (flow, step) == ("referral", "arrival"):
        return ("arrival", set(ARRIVAL), False, 1, "review")
    if (flow, step) == ("circle", "role"):
        return ("role", set(CIRCLE_ROLES), False, 1, "read")
    if (flow, step) == ("dignity", "topic"):
        return ("topic", set(DIGNITY_TOPICS), False, 1, "read")
    if (flow, step) == ("guardian", "topic"):
        return ("topic", set(GUARDIAN_TOPICS), False, 1, None)
    return None


def _one(state: State, key: str) -> str:
    values = state.choices.get(key) or []
    if len(values) != 1:
        raise FlowError("missing")
    return values[0]


def _drop_later(state: State, key: str) -> None:
    keys = FLOW_KEYS.get(state.flow, ())
    if key not in keys:
        return
    cut = keys.index(key)
    for later in keys[cut + 1 :]:
        state.choices.pop(later, None)


def _choose(state: State, action: dict) -> State:
    spec = _spec(state)
    if spec is None:
        raise FlowError("choose")
    key, allowed, multi, minimum, nxt = spec
    if action.get("key") != key:
        raise FlowError("key")
    values = action.get("values") or []
    if not isinstance(values, list):
        raise FlowError("values")
    if any(item not in allowed for item in values):
        # Unknown codes are rejected. This is also what blocks free text.
        raise FlowError("code")
    if len(set(values)) != len(values):
        raise FlowError("code")
    if not multi and len(values) != 1:
        raise FlowError("code")
    if len(values) < minimum:
        raise FlowError("minimum")
    _drop_later(state, key)
    state.choices[key] = list(values)
    state.menu_page = 0
    if (state.flow, state.step) == ("help_now", "pace"):
        state.step = "leave" if values == ["leave"] else "route"
        return state
    if (state.flow, state.step) == ("guardian", "topic"):
        # Link check is a tool step. It must not store the link inside choices.
        state.step = "link_check" if values == ["link_check"] else "read"
        return state
    state.step = nxt
    return state


def _toggle(state: State, action: dict) -> State:
    """USSD and Telegram tick one box at a time and stay on the step."""
    spec = _spec(state)
    if spec is None:
        raise FlowError("toggle")
    key, allowed, multi, _minimum, _nxt = spec
    if not multi or action.get("key") != key:
        raise FlowError("toggle")
    values = action.get("values") or []
    if len(values) != 1 or values[0] not in allowed:
        raise FlowError("code")
    current = list(state.choices.get(key, []))
    code = values[0]
    if code in current:
        current.remove(code)
    else:
        current.append(code)
    state.choices[key] = current
    return state


def _require_slip(state: State) -> None:
    needed = {
        "region": set(REGIONS),
        "needs": set(SLIP_NEEDS),
        "timing": set(TIMING),
        "arrival": set(ARRIVAL),
    }
    for key, allowed in needed.items():
        values = state.choices.get(key) or []
        if not values or any(item not in allowed for item in values):
            raise FlowError("slip")
        if key != "needs" and len(values) != 1:
            raise FlowError("slip")


def slip_selections(state: State) -> dict:
    """The only fields a slip may carry. No narrative key exists."""
    _require_slip(state)
    return {
        "region": list(state.choices["region"]),
        "needs": list(state.choices["needs"]),
        "timing": list(state.choices["timing"]),
        "arrival": list(state.choices["arrival"]),
        "lang": [state.lang],
    }


def _content_id(state: State):
    flow, step = state.flow, state.step
    fixed = {
        ("home", "start"): "home.intro",
        ("help_now", "pace"): "help.stay",
        ("help_now", "leave"): "help.leave",
        ("help_now", "route"): "help.choose",
        ("shield", "topic"): "shield.intro",
        ("evidence", "checklist"): "evidence.intro",
        ("evidence", "summary"): "evidence.summary",
        ("legal", "topic"): "legal.intro",
        ("services", "region"): "map.fictional_warning",
        ("services", "category"): "map.fictional_warning",
        ("services", "list"): "map.fictional_warning",
        ("referral", "region"): "referral.about",
        ("referral", "review"): "referral.about",
        ("referral", "issued"): "referral.about",
        ("circle", "role"): "circle.intro",
        ("dignity", "topic"): "dignity.intro",
        ("guardian", "topic"): "guardian.intro",
        ("guardian", "link_check"): "guardian.link_check",
    }
    if (flow, step) in fixed:
        return fixed[(flow, step)]
    if (flow, step) == ("shield", "indicators") and "topic" in state.choices:
        return f"shield.{state.choices['topic'][0]}"
    if (flow, step) == ("legal", "read"):
        return f"legal.{_one(state, 'topic')}"
    if (flow, step) == ("dignity", "read"):
        return f"dignity.{_one(state, 'topic')}"
    if (flow, step) == ("circle", "read"):
        return f"circle.{_one(state, 'role')}"
    if (flow, step) == ("guardian", "read"):
        return f"guardian.{_one(state, 'topic')}"
    return None


def _view(state: State) -> str:
    flow, step = state.flow, state.step
    if (flow, step) == ("shield", "result"):
        return "result"
    if (flow, step) == ("evidence", "summary"):
        return "checklist_summary"
    if (flow, step) == ("referral", "review"):
        return "slip_preview"
    if (flow, step) == ("referral", "issued"):
        return "slip"
    if (flow, step) == ("services", "list"):
        return "services"
    if (flow, step) == ("guardian", "link_check"):
        return "link_check"
    spec = _spec(state)
    if spec is not None and spec[2]:
        return "multi"
    if spec is not None:
        return "choose"
    if step in {"read", "leave"}:
        return "read"
    return "menu"


def _menu_options(state: State) -> list[dict]:
    flow, step = state.flow, state.step
    if (flow, step) == ("home", "start"):
        options = []
        for pillar in PILLARS:
            for name in pillar["flows"]:
                options.append(_open(name))
        return options
    if (flow, step) == ("help_now", "route"):
        return [_open(name) for name in FLOWS if name != "help_now"]
    if (flow, step) in {
        ("shield", "result"),
        ("evidence", "summary"),
        ("help_now", "leave"),
    }:
        return [_open("services"), _open("dignity"), _open("help_now")]
    if (flow, step) == ("referral", "issued"):
        return [_open("home")]
    if (flow, step) in {("legal", "read"), ("circle", "read"), ("dignity", "read"), ("guardian", "read")}:
        return [_open("services"), _open("referral"), _open("home")]
    if (flow, step) == ("services", "list"):
        return [_open("referral"), _open("services")]
    if (flow, step) == ("guardian", "link_check"):
        return [_open("help_now"), _open("home")]
    if (flow, step) == ("referral", "review"):
        return [
            {
                "code": "issue",
                "label_key": "action.issue",
                "short_key": "action.issue",
                "action": {"type": "issue"},
            }
        ]
    return []


def _open(flow: str) -> dict:
    return {
        "code": flow,
        "label_key": f"flow.{flow}",
        "short_key": f"short.{flow}",
        "action": {"type": "open", "flow": flow},
    }


def present(state: State) -> dict:
    spec = _spec(state)
    view = _view(state)
    options = []
    choice_key = None
    multi = False
    minimum = 0
    if view in {"choose", "multi"} and spec is not None:
        choice_key, allowed, multi, minimum, _nxt = spec
        # Stable catalogue order, not set order.
        ordered = _ordered(state, allowed)
        for code in ordered:
            label = _label(state.flow, state.step, code)
            options.append(
                {
                    "code": code,
                    "label_key": label,
                    "short_key": label,
                    "action": {"type": "choose", "key": choice_key, "values": [code]},
                }
            )
    else:
        options = _menu_options(state)
    can_back = _previous(state.flow, state.step) is not None
    body = {
        "flow": state.flow,
        "step": state.step,
        "lang": state.lang,
        "pillar": FLOW_PILLAR.get(state.flow),
        "title_key": f"step.{state.flow}.{state.step}",
        "view": view,
        "choices": state.choices,
        "options": options,
        "choice_key": choice_key,
        "multi": multi,
        "minimum": minimum,
        "can_back": can_back,
        "content_id": _content_id(state),
        "menu_page": state.menu_page,
    }
    body["extra_content_ids"] = []
    if view == "result":
        from app.triage import triage

        topic = state.choices.get("topic", [None])[0]
        indicators = state.choices.get("indicators", [])
        body["triage"] = triage(topic, indicators)
        # The heading sentence is content, not a string built in code.
        body["content_id"] = body["triage"]["summary_content_id"]
        body["extra_content_ids"] = [body["triage"]["uncertainty_content_id"]]
    elif view == "link_check":
        body["extra_content_ids"] = ["common.uncertainty"]
    from content.library import guide_ids

    body["extra_content_ids"] = list(dict.fromkeys([*body["extra_content_ids"], *guide_ids(state.flow, state.step, state.choices)]))
    return body


def _ordered(state: State, allowed: set[str]) -> list[str]:
    flow, step = state.flow, state.step
    source = {
        ("help_now", "pace"): ("stay", "leave"),
        ("shield", "topic"): SHIELD_TOPICS,
        ("evidence", "checklist"): EVIDENCE_ITEMS,
        ("legal", "topic"): LEGAL_TOPICS,
        ("services", "region"): REGIONS,
        ("services", "category"): SERVICE_CATEGORIES,
        ("referral", "region"): REGIONS,
        ("referral", "needs"): SLIP_NEEDS,
        ("referral", "timing"): TIMING,
        ("referral", "arrival"): ARRIVAL,
        ("circle", "role"): CIRCLE_ROLES,
        ("dignity", "topic"): DIGNITY_TOPICS,
        ("guardian", "topic"): GUARDIAN_TOPICS,
    }
    if (flow, step) == ("shield", "indicators"):
        topic = state.choices["topic"][0]
        source_list = SHIELD_INDICATORS[topic]
    else:
        source_list = source[(flow, step)]
    return [code for code in source_list if code in allowed]


def _label(flow: str, step: str, code: str) -> str:
    if (flow, step) == ("help_now", "pace"):
        return f"pace.{code}"
    if (flow, step) == ("shield", "topic"):
        return f"shield_topic.{code}"
    if (flow, step) == ("shield", "indicators"):
        return f"indicator.{code}"
    if (flow, step) == ("evidence", "checklist"):
        return f"evidence_item.{code}"
    if (flow, step) == ("legal", "topic"):
        return f"legal_topic.{code}"
    if step == "region":
        return f"region.{code}"
    if (flow, step) == ("services", "category"):
        return f"category.{code}"
    if (flow, step) == ("referral", "needs"):
        return f"need.{code}"
    if (flow, step) == ("referral", "timing"):
        return f"timing.{code}"
    if (flow, step) == ("referral", "arrival"):
        return f"arrival.{code}"
    if (flow, step) == ("circle", "role"):
        return f"circle_role.{code}"
    if (flow, step) == ("dignity", "topic"):
        return f"dignity_topic.{code}"
    if (flow, step) == ("guardian", "topic"):
        return f"guardian_topic.{code}"
    raise FlowError("label")


def action_from_callback(data: str) -> dict:
    """Turn a Telegram button id into an action. Anything else is refused."""
    parts = data.split(":")
    if parts == ["back"]:
        return {"type": "back"}
    if parts == ["issue"]:
        return {"type": "issue"}
    if len(parts) == 2 and parts[0] == "open" and parts[1] in FIRST_STEP:
        return {"type": "open", "flow": parts[1]}
    if len(parts) == 2 and parts[0] == "lang" and parts[1] in {"am", "en", "ti", "om"}:
        return {"type": "set_lang", "lang": parts[1]}
    if len(parts) == 3 and parts[0] in {"choose", "toggle"}:
        key, value = parts[1], parts[2]
        if not key.isidentifier() or not value.replace("_", "a").isalpha():
            raise FlowError("callback")
        return {"type": parts[0], "key": key, "values": [value]}
    raise FlowError("callback")
