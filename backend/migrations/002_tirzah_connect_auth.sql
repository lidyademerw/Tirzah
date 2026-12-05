-- TIRZAH Connect Auth & Session schema migration (PostgreSQL & SQLite compatible)

CREATE TABLE IF NOT EXISTS seeker_sessions (
    id VARCHAR(40) PRIMARY KEY,
    token_hash VARCHAR(128) NOT NULL UNIQUE,
    owner_key VARCHAR(40) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    last_seen_at TIMESTAMP NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    nickname_optional VARCHAR(60) NOT NULL DEFAULT '',
    telegram_scoped_id_optional VARCHAR(128) NULL,
    revoked_at TIMESTAMP NULL
);

CREATE TABLE IF NOT EXISTS resume_credentials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    seeker_session_id VARCHAR(40) NOT NULL REFERENCES seeker_sessions(id) ON DELETE CASCADE,
    code_hash VARCHAR(256) NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role VARCHAR(16) NOT NULL,
    email_or_phone VARCHAR(160) NOT NULL UNIQUE,
    password_hash VARCHAR(256) NOT NULL,
    mfa_secret_encrypted TEXT NOT NULL DEFAULT '',
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    last_verified_at TIMESTAMP NULL,
    volunteer_id INTEGER NULL REFERENCES volunteers(id) ON DELETE SET NULL,
    fictional BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS refresh_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(128) NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    revoked_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS ix_seeker_sessions_owner ON seeker_sessions (owner_key);
CREATE INDEX IF NOT EXISTS ix_seeker_sessions_tg ON seeker_sessions (telegram_scoped_id_optional);
CREATE INDEX IF NOT EXISTS ix_resume_credentials_seeker ON resume_credentials (seeker_session_id);
CREATE INDEX IF NOT EXISTS ix_refresh_tokens_user ON refresh_tokens (user_id);
