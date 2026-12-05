"""Request shapes.

A referral may carry only the categories a person selected. A story, a name,
a phone number, or a message is rejected here, before it can be stored.
Detection input is indicator names only.
"""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Keys a survivor can put on a slip. Anything else, including a narrative, is refused.
ALLOWED_REFERRAL_FIELDS = frozenset(
    {"region", "sub_city", "needs", "timing", "arrival", "lang", "category"}
)
_CODE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class HealthOut(BaseModel):
    ok: bool
    service: str


class DayHours(BaseModel):
    model_config = ConfigDict(extra="forbid")
    open: str | None = None
    close: str | None = None


class WeeklyHours(BaseModel):
    """Weekday hours plus one flag for a desk that stays open all day."""

    model_config = ConfigDict(extra="forbid")
    is_24h: bool
    mon: DayHours
    tue: DayHours
    wed: DayHours
    thu: DayHours
    fri: DayHours
    sat: DayHours
    sun: DayHours


class ReferralIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_fields: dict[str, list[str]]
    service_id: int | None = None

    @field_validator("selected_fields")
    @classmethod
    def only_allowed_fields(cls, value: dict) -> dict:
        unknown = set(value) - ALLOWED_REFERRAL_FIELDS
        if unknown:
            raise ValueError("field")
        for items in value.values():
            if not isinstance(items, list) or any(not _CODE.fullmatch(item) for item in items):
                # A sentence cannot hide inside a selected category.
                raise ValueError("code")
        return value


class DetectionEventIn(BaseModel):
    """Indicator names only. There is no field for the text that was checked."""

    model_config = ConfigDict(extra="forbid")
    category: str = Field(pattern=r"^[a-z][a-z0-9_]{0,48}$")
    confidence_band: str = Field(pattern=r"^(low|possible|elevated)$")
    indicators: list[str]

    @field_validator("indicators")
    @classmethod
    def names_only(cls, value: list[str]) -> list[str]:
        if any(not _CODE.fullmatch(item) for item in value):
            raise ValueError("indicator")
        return value


def weekday_hours(*, is_24h: bool) -> dict:
    """Build the hours document the seed and the schema both accept."""
    if is_24h:
        day = {"open": "00:00", "close": "23:59"}
        days = {name: day for name in _WEEKDAYS}
    else:
        daytime = {"open": "08:30", "close": "17:00"}
        days = {name: dict(daytime) for name in _WEEKDAYS}
        days["sun"] = {"open": None, "close": None}
    payload = {"is_24h": is_24h, **days}
    return WeeklyHours.model_validate(payload).model_dump()
