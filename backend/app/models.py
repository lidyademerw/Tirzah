"""Tables the prototype is allowed to store.

A session holds a language, a step, and catalogue codes. A referral holds the
categories a person selected. A detection row holds indicator names. Those
tables have no column for a survivor's name, phone number, message, link,
image, or precise location. A connection request can hold a contact value
only after the person chooses to share it, and that value is cleared when
the request is withdrawn, declined, or expires. Facility coordinates are the
public place, not a person's location. Staff phones are stored only as hashes.
"""

import re
import uuid
from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.database import Base
from app.schemas import ALLOWED_REFERRAL_FIELDS

_CODE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

SERVICE_CATEGORIES = (
    "one_stop_center",
    "hospital",
    "health_center",
    "pharmacy",
    "police_unit",
    "legal_aid",
    "shelter",
    "counseling",
    "university_office",
)
VERIFICATION_STATUSES = ("verified", "unverified", "stale", "potential_partner")
REFERRAL_STATUSES = ("active", "revoked", "expired", "presented")
CONTENT_STATUSES = ("reviewed", "draft")


def new_scoped_id() -> str:
    """Random id for a consent or a bot preference. Not a Telegram user id."""
    return str(uuid.uuid4())


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    channel: Mapped[str] = mapped_column(String(16))
    lang: Mapped[str] = mapped_column(String(2), default="am")
    flow: Mapped[str] = mapped_column(String(24), default="home")
    step: Mapped[str] = mapped_column(String(24), default="start")
    choices_json: Mapped[str] = mapped_column(Text, default="{}")
    # USSD menus that do not fit on one screen. Not a location and not a message.
    menu_page: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ReferralSlipRow(Base):
    __tablename__ = "referral_slips"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    selections_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ServiceProvider(Base):
    __tablename__ = "service_providers"
    __table_args__ = (UniqueConstraint("osm_type", "osm_id", name="uq_service_osm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # Kept beside the display name when OpenStreetMap has more than one.
    name_en: Mapped[str] = mapped_column(String(200), default="")
    name_am: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(32))
    # Empty until the verification sheet names a sub-city.
    sub_city: Mapped[str] = mapped_column(String(40), default="")
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    address_text: Mapped[str] = mapped_column(String(240), default="")
    contact: Mapped[str] = mapped_column(String(80), default="")
    contact_role: Mapped[str] = mapped_column(String(40), default="")
    services: Mapped[list] = mapped_column(JSON, default=list)
    # {"is_24h": bool, "mon": {"open", "close"}, ...} or {} when hours did not parse.
    hours: Mapped[dict] = mapped_column(JSON, default=dict)
    female_provider_available: Mapped[bool] = mapped_column(Boolean, default=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), default="unverified")
    verification_method: Mapped[str] = mapped_column(String(40), default="")
    source: Mapped[str] = mapped_column(String(120), default="")
    is_fictional: Mapped[bool] = mapped_column(Boolean, default=False)
    # Stable identity for a later import. Null on rows that did not come from the map.
    osm_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    osm_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    osm_keys: Mapped[list] = mapped_column(JSON, default=list)

    @validates("category")
    def _category(self, _key, value: str) -> str:
        if value not in SERVICE_CATEGORIES:
            raise ValueError("category")
        return value

    @validates("verification_status")
    def _status(self, _key, value: str) -> str:
        if value not in VERIFICATION_STATUSES:
            raise ValueError("verification")
        return value

    @validates("hours")
    def _hours(self, _key, value):
        # An unparsed opening_hours value is stored empty. It is not a schedule.
        if value is None or value == {}:
            return {}
        if not isinstance(value, dict) or not isinstance(value.get("is_24h"), bool):
            raise ValueError("hours")
        if set(_WEEKDAYS) - set(value):
            raise ValueError("hours")
        return value


class ReviewedContent(Base):
    __tablename__ = "reviewed_content"
    __table_args__ = (UniqueConstraint("topic", "language", name="uq_reviewed_content_topic_language"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic: Mapped[str] = mapped_column(String(80))
    language: Mapped[str] = mapped_column(String(8))
    content: Mapped[str] = mapped_column(Text)
    reviewer_role: Mapped[str] = mapped_column(String(40), default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default="draft")

    @validates("status")
    def _status(self, _key, value: str) -> str:
        if value not in CONTENT_STATUSES:
            raise ValueError("status")
        return value


class ConsentRecord(Base):
    """A random id, a channel, and a purpose. No name and no phone."""

    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_scoped_id)
    channel: Mapped[str] = mapped_column(String(16))
    scope: Mapped[str] = mapped_column(String(40))
    purpose: Mapped[str] = mapped_column(String(80))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Referral(Base):
    __tablename__ = "referrals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    random_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    # Categories the person ticked. Never a narrative.
    selected_fields: Mapped[dict] = mapped_column(JSON)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("service_providers.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(16), default="active")

    @validates("selected_fields")
    def _fields(self, _key, value: dict) -> dict:
        if not isinstance(value, dict) or set(value) - ALLOWED_REFERRAL_FIELDS:
            raise ValueError("field")
        for items in value.values():
            if not isinstance(items, list) or any(not _CODE.fullmatch(str(item)) for item in items):
                raise ValueError("code")
        return value

    @validates("status")
    def _status(self, _key, value: str) -> str:
        if value not in REFERRAL_STATUSES:
            raise ValueError("status")
        return value


class ReferralAccessLog(Base):
    """Who on the desk opened a slip, and which action they took.

    The action is a short code. The slip's story is not copied here.
    """

    __tablename__ = "referral_access_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    referral_id: Mapped[int] = mapped_column(ForeignKey("referrals.id"), index=True)
    authorized_actor: Mapped[str] = mapped_column(String(40))
    accessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(String(24))

    @validates("authorized_actor", "action")
    def _codes(self, _key, value: str) -> str:
        # A sentence cannot be written into the access log.
        if not _CODE.fullmatch(value):
            raise ValueError("code")
        return value


class BotPreference(Base):
    """Safety-mode choice for the Telegram assistant.

    scoped_user_id is a random value minted by the bot. It is not the
    Telegram user id.
    """

    __tablename__ = "bot_preferences"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_scoped_id)
    scoped_user_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    selected_mode: Mapped[str] = mapped_column(String(24), default="standard")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    permissions_scope: Mapped[str] = mapped_column(String(40), default="none")


class DetectionEvent(Base):
    """A triage record: category, a coarse band, and indicator names.

    The words the person submitted are not a column on this table.
    """

    __tablename__ = "detection_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(48))
    confidence_band: Mapped[str] = mapped_column(String(16))
    indicators: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retention_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    @validates("category", "confidence_band")
    def _codes(self, _key, value: str) -> str:
        if not _CODE.fullmatch(value):
            raise ValueError("code")
        return value

    @validates("indicators")
    def _indicators(self, _key, value: list) -> list:
        if not isinstance(value, list) or any(not _CODE.fullmatch(str(item)) for item in value):
            raise ValueError("indicator")
        return value


class StaffUser(Base):
    """A desk account. The phone and the PIN are hashes, never the raw values.

    Survivors do not get a row here.
    """

    __tablename__ = "staff_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("service_providers.id"), nullable=True)
    phone_hash: Mapped[str] = mapped_column(String(64))
    pin_hash: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(24))
    approved_by: Mapped[str] = mapped_column(String(40), default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DignityPool(Base):
    """A campus stock count. No student name and no contact."""

    __tablename__ = "dignity_pools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campus: Mapped[str] = mapped_column(String(80))
    pickup_point: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16), default="open")
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    amount_etb: Mapped[int] = mapped_column(Integer, default=0)


class DignityRequest(Base):
    """A pickup code and a count. The person is not named."""

    __tablename__ = "dignity_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pool_id: Mapped[int | None] = mapped_column(ForeignKey("dignity_pools.id"), nullable=True)
    campus: Mapped[str] = mapped_column(String(80))
    pickup_point: Mapped[str] = mapped_column(String(80))
    pickup_code: Mapped[str] = mapped_column(String(16), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="requested")
    requested_count: Mapped[int] = mapped_column(Integer, default=1)


class ConnectOrganization(Base):
    """A fictional or reviewed organization. No private member list."""

    __tablename__ = "connect_organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(String(400), default="")
    area_code: Mapped[str] = mapped_column(String(40), default="")
    languages_json: Mapped[str] = mapped_column(Text, default="[]")
    support_areas_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(16), default="active")
    fictional: Mapped[bool] = mapped_column(Boolean, default=True)


class ConnectSupporter(Base):
    """A public profile. Contact details are not a column here.

    A volunteer row cannot carry legal or clinical permissions.
    """

    __tablename__ = "connect_supporters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("connect_organizations.id"), nullable=True)
    display_name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(24))
    role_title: Mapped[str] = mapped_column(String(120))
    verification_level: Mapped[str] = mapped_column(String(24), default="none")
    verification_status: Mapped[str] = mapped_column(String(16), default="pending")
    qualifications: Mapped[str] = mapped_column(String(400), default="")
    languages_json: Mapped[str] = mapped_column(Text, default="[]")
    support_areas_json: Mapped[str] = mapped_column(Text, default="[]")
    availability: Mapped[str] = mapped_column(String(24), default="limited")
    pass_hash: Mapped[str] = mapped_column(String(64), default="")
    account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    allow_listening: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_legal_info: Mapped[bool] = mapped_column(Boolean, default=False)
    fictional: Mapped[bool] = mapped_column(Boolean, default=True)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)


class ConnectApplication(Base):
    """A review queue. No document bytes and no identity number."""

    __tablename__ = "connect_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(24))
    role_title: Mapped[str] = mapped_column(String(120))
    organization_name: Mapped[str] = mapped_column(String(160), default="")
    verification_type: Mapped[str] = mapped_column(String(24))
    summary: Mapped[str] = mapped_column(String(400), default="")
    languages_json: Mapped[str] = mapped_column(Text, default="[]")
    support_areas_json: Mapped[str] = mapped_column(Text, default="[]")
    availability: Mapped[str] = mapped_column(String(24), default="limited")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    reviewer: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retain_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ConnectRequestRow(Base):
    """One moderated request. The optional note is short. Contact is optional.

    The session id ties the request to this browser session. It is not a name.
    """

    __tablename__ = "connect_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_scoped_id)
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    supporter_id: Mapped[int] = mapped_column(ForeignKey("connect_supporters.id"), index=True)
    support_type: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(String(280), default="")
    contact_kind: Mapped[str] = mapped_column(String(16), default="none")
    contact_value: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ConnectReport(Base):
    """A reason code. The report does not store a story."""

    __tablename__ = "connect_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(40), default="")
    supporter_id: Mapped[int | None] = mapped_column(ForeignKey("connect_supporters.id"), nullable=True)
    conversation_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    volunteer_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    reason: Mapped[str] = mapped_column(String(64))
    details: Mapped[str] = mapped_column(String(280), default="")
    status: Mapped[str] = mapped_column(String(16), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Volunteer(Base):
    """TIRZAH Connect v2 verified volunteer profile (contact details stored encrypted separately)."""

    __tablename__ = "volunteers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alias: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(32))
    languages: Mapped[list] = mapped_column(JSON, default=list)
    specialties: Mapped[list] = mapped_column(JSON, default=list)
    channels: Mapped[list] = mapped_column(JSON, default=list)
    bio: Mapped[str] = mapped_column(String(400), default="")
    organization_ref: Mapped[str] = mapped_column(String(160), default="")
    availability_hours: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    availability: Mapped[str] = mapped_column(String(16), default="available")
    instant_share: Mapped[bool] = mapped_column(Boolean, default=False)
    safeguarding_trained: Mapped[bool] = mapped_column(Boolean, default=False)
    conduct_agreed: Mapped[bool] = mapped_column(Boolean, default=False)
    confidentiality_agreed: Mapped[bool] = mapped_column(Boolean, default=False)
    token_hash: Mapped[str] = mapped_column(String(128), default="")
    fictional: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    @validates("status")
    def _v_status(self, _key, value: str) -> str:
        if value not in {"pending", "approved", "suspended"}:
            raise ValueError("status")
        return value

    @validates("availability")
    def _v_availability(self, _key, value: str) -> str:
        if value not in {"available", "limited", "offline"}:
            raise ValueError("availability")
        return value


class VolunteerContact(Base):
    """Encrypted channel contact belonging to a volunteer."""

    __tablename__ = "volunteer_contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("volunteers.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(16))
    value_encrypted: Mapped[str] = mapped_column(Text, default="")
    shareable: Mapped[bool] = mapped_column(Boolean, default=False)


class ContactRequest(Base):
    """Consent-gated seeker request to view a volunteer's shareable contact details."""

    __tablename__ = "contact_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_scoped_id)
    seeker_session_id: Mapped[str] = mapped_column(String(40), index=True)
    owner_key: Mapped[str] = mapped_column(String(40), default="", index=True)
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("volunteers.id", ondelete="CASCADE"), index=True)
    need: Mapped[str] = mapped_column(String(48), default="")
    preferred_language: Mapped[str] = mapped_column(String(16), default="en")
    preferred_channel: Mapped[str] = mapped_column(String(24), default="in_app_chat")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    shared_fields: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str] = mapped_column(String(280), default="")
    for_minor: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_id: Mapped[str | None] = mapped_column(ForeignKey("consent_records.id"), nullable=True)
    revealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConnectConversation(Base):
    """One-to-one text-only chat session with retention & freeze controls."""

    __tablename__ = "connect_conversations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_scoped_id)
    seeker_session_id: Mapped[str] = mapped_column(String(40), index=True)
    owner_key: Mapped[str] = mapped_column(String(40), default="", index=True)
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("volunteers.id", ondelete="CASCADE"), index=True)
    seeker_alias: Mapped[str] = mapped_column(String(60), default="Seeker")
    for_minor: Mapped[bool] = mapped_column(Boolean, default=False)
    crisis_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    fictional: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delete_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class ConnectMessage(Base):
    """Encrypted text-only chat message auto-deleted on retention expiry or seeker request."""

    __tablename__ = "connect_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("connect_conversations.id", ondelete="CASCADE"), index=True
    )
    sender_role: Mapped[str] = mapped_column(String(16))
    body_encrypted: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserAccount(Base):
    """An account. The role lives here. The client cannot choose it.

    A password is stored as a salted hash. This row is not a survivor case file.
    """

    __tablename__ = "tirzah_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handle: Mapped[str] = mapped_column(String(40), unique=True)
    display_name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="active")
    pass_salt: Mapped[str] = mapped_column(String(64))
    pass_hash: Mapped[str] = mapped_column(String(128))
    fictional: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VolunteerApplication(Base):
    """A volunteer review row; contact details are available to admins only."""

    __tablename__ = "volunteer_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("tirzah_users.id"), index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(String(400), default="")
    category: Mapped[str] = mapped_column(String(32), default="general_support")
    languages_json: Mapped[str] = mapped_column(Text, default="[]")
    availability: Mapped[str] = mapped_column(String(24), default="limited")
    contact_kind: Mapped[str] = mapped_column(String(16), default="")
    contact_value: Mapped[str] = mapped_column(String(120), default="")
    reference_name: Mapped[str] = mapped_column(String(160), default="")
    reference_contact_kind: Mapped[str] = mapped_column(String(16), default="")
    reference_contact_value: Mapped[str] = mapped_column(String(120), default="")
    reference_permission: Mapped[bool] = mapped_column(Boolean, default=False)
    conduct_agreed: Mapped[bool] = mapped_column(Boolean, default=False)
    conduct_version: Mapped[str] = mapped_column(String(40), default="")
    conduct_agreed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    reviewer: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RoleNotification(Base):
    """A role-scoped application event; no contact or application text is copied."""

    __tablename__ = "role_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_role: Mapped[str] = mapped_column(String(16), index=True)
    recipient_id: Mapped[int | None] = mapped_column(ForeignKey("tirzah_users.id"), nullable=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("volunteer_applications.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Verification(Base):
    """Identity or safeguarding status. No document bytes and no id number."""

    __tablename__ = "verifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("tirzah_users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default="submitted")


class SupporterProfile(Base):
    """The volunteer's own profile. Public listing uses the connect directory."""

    __tablename__ = "supporter_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("tirzah_users.id"), unique=True)
    connect_supporter_id: Mapped[int | None] = mapped_column(ForeignKey("connect_supporters.id"), nullable=True)
    display_name: Mapped[str] = mapped_column(String(160))
    availability: Mapped[str] = mapped_column(String(24), default="limited")
    public: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    """A short action code and a record id. Not a copy of the record."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(40))
    actor_role: Mapped[str] = mapped_column(String(24), default="")
    actor_id: Mapped[str] = mapped_column(String(40), default="")
    action: Mapped[str] = mapped_column(String(40))
    record_reference: Mapped[str] = mapped_column(String(40), default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SeekerSession(Base):
    """Anonymous seeker session identified only by a 256-bit token hash (no PII)."""

    __tablename__ = "seeker_sessions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_scoped_id)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    owner_key: Mapped[str] = mapped_column(String(40), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    nickname_optional: Mapped[str] = mapped_column(String(60), default="")
    telegram_scoped_id_optional: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ResumeCredential(Base):
    """Argon2id-hashed multi-device chat resume passphrase with 5-failure lockout."""

    __tablename__ = "resume_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seeker_session_id: Mapped[str] = mapped_column(
        ForeignKey("seeker_sessions.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(256))
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConnectUser(Base):
    """Authenticated volunteer or admin account (Argon2id password + encrypted TOTP MFA)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(String(16), index=True)
    email_or_phone: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    mfa_secret_encrypted: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    volunteer_id: Mapped[int | None] = mapped_column(ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True, index=True)
    fictional: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RefreshToken(Base):
    """Rotating refresh token hash for volunteer and admin sessions."""

    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
