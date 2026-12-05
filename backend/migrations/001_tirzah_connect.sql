-- TIRZAH Connect v2 schema migration (PostgreSQL & SQLite compatible DDL)

CREATE TABLE IF NOT EXISTS volunteers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alias VARCHAR(120) NOT NULL,
    role VARCHAR(32) NOT NULL,
    languages JSON NOT NULL DEFAULT '[]',
    specialties JSON NOT NULL DEFAULT '[]',
    channels JSON NOT NULL DEFAULT '[]',
    bio VARCHAR(400) NOT NULL DEFAULT '',
    organization_ref VARCHAR(160) NOT NULL DEFAULT '',
    availability_hours VARCHAR(120) NOT NULL DEFAULT '',
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    last_verified_at TIMESTAMP NULL,
    verification_expires_at TIMESTAMP NULL,
    availability VARCHAR(16) NOT NULL DEFAULT 'available',
    instant_share BOOLEAN NOT NULL DEFAULT FALSE,
    safeguarding_trained BOOLEAN NOT NULL DEFAULT FALSE,
    conduct_agreed BOOLEAN NOT NULL DEFAULT FALSE,
    confidentiality_agreed BOOLEAN NOT NULL DEFAULT FALSE,
    token_hash VARCHAR(128) NOT NULL DEFAULT '',
    fictional BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS volunteer_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers(id) ON DELETE CASCADE,
    channel VARCHAR(16) NOT NULL,
    value_encrypted TEXT NOT NULL DEFAULT '',
    shareable BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS contact_requests (
    id VARCHAR(40) PRIMARY KEY,
    seeker_session_id VARCHAR(40) NOT NULL,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers(id) ON DELETE CASCADE,
    need VARCHAR(48) NOT NULL DEFAULT '',
    preferred_language VARCHAR(16) NOT NULL DEFAULT 'en',
    preferred_channel VARCHAR(24) NOT NULL DEFAULT 'in_app_chat',
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    shared_fields JSON NOT NULL DEFAULT '[]',
    note VARCHAR(280) NOT NULL DEFAULT '',
    for_minor BOOLEAN NOT NULL DEFAULT FALSE,
    consent_id VARCHAR(40) NULL REFERENCES consent_records(id),
    revealed_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS connect_conversations (
    id VARCHAR(40) PRIMARY KEY,
    seeker_session_id VARCHAR(40) NOT NULL,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers(id) ON DELETE CASCADE,
    seeker_alias VARCHAR(60) NOT NULL DEFAULT 'Seeker',
    for_minor BOOLEAN NOT NULL DEFAULT FALSE,
    crisis_flagged BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(16) NOT NULL DEFAULT 'active',
    fictional BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL,
    ended_at TIMESTAMP NULL,
    delete_after TIMESTAMP NULL
);

CREATE TABLE IF NOT EXISTS connect_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id VARCHAR(40) NOT NULL REFERENCES connect_conversations(id) ON DELETE CASCADE,
    sender_role VARCHAR(16) NOT NULL,
    body_encrypted TEXT NOT NULL,
    sent_at TIMESTAMP NOT NULL,
    read_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS ix_volunteers_status ON volunteers (status);
CREATE INDEX IF NOT EXISTS ix_volunteers_expires ON volunteers (verification_expires_at);
CREATE INDEX IF NOT EXISTS ix_contact_requests_seeker ON contact_requests (seeker_session_id);
CREATE INDEX IF NOT EXISTS ix_connect_conversations_delete ON connect_conversations (delete_after);
CREATE INDEX IF NOT EXISTS ix_connect_messages_conv ON connect_messages (conversation_id, sent_at);
