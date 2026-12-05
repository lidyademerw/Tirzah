"""Runtime paths and timings. No secrets live in source."""

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
SHARED = ROOT / "shared"
if not SHARED.exists() and (BACKEND / "shared").exists():
    SHARED = BACKEND / "shared"
FRONTEND_SRC = ROOT / "frontend" / "src"


def _load_dotenv() -> None:
    """Read backend/.env without overriding variables already set in the shell."""
    path = BACKEND / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        clean_key = key.strip().removeprefix("$env:").strip()
        os.environ.setdefault(clean_key, value.strip().strip('"').strip("'"))


_load_dotenv()


class Settings:
    def __init__(self) -> None:
        if os.environ.get("VERCEL"):
            default_db = "/tmp/tirzah.db"
        else:
            default_db = (BACKEND / "tirzah.db").as_posix()
        # SQLite for the prototype. A later PostgreSQL URL can replace this;
        # the models do not change.
        self.database_url = os.environ.get("DATABASE_URL", f"sqlite:///{default_db}")
        self.default_lang = os.environ.get("DEFAULT_LANG", "am")
        self.session_ttl_hours = int(os.environ.get("SESSION_TTL_HOURS", "12"))
        self.slip_ttl_hours = int(os.environ.get("SLIP_TTL_HOURS", "24"))
        # JSON bodies stay small so a base64 image cannot ride along in a field.
        self.max_body_bytes = int(os.environ.get("MAX_BODY_BYTES", "4000"))
        # How often the process repeats the retention purge, in seconds.
        self.retention_interval_seconds = int(os.environ.get("RETENTION_INTERVAL_SECONDS", "3600"))
        # Fictional desks are strictly opt-in for demo tests; default directory uses real verified data.
        self.demo_facilities = os.environ.get("TIRZAH_DEMO_FACILITIES", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        # Empty means the review desk stays closed. A demo key is not a production secret.
        self.connect_admin = os.environ.get("TIRZAH_CONNECT_ADMIN", "").strip()
        # Role demo accounts are on for the local SQLite file and off for the test database.
        flag = os.environ.get("TIRZAH_DEMO_AUTH", "").strip().lower()
        if flag in {"1", "true", "yes", "on"}:
            self.demo_auth = True
        elif flag in {"0", "false", "no", "off"}:
            self.demo_auth = False
        else:
            self.demo_auth = self.database_url.startswith("sqlite:///")
        try:
            self.connect_retention_days = max(1, int(os.environ.get("TIRZAH_CONNECT_RETENTION_DAYS", "7")))
        except ValueError:
            self.connect_retention_days = 7
        try:
            self.seeker_session_hours = max(1, int(os.environ.get("TIRZAH_SEEKER_SESSION_HOURS", "24")))
        except ValueError:
            self.seeker_session_hours = 24
        self.safeguarding_review_hook = os.environ.get("TIRZAH_SAFEGUARDING_HOOK_URL", "").strip()


settings = Settings()


def reload_settings() -> Settings:
    """Tests set DATABASE_URL before building the app.

    The same object is updated so modules that already imported `settings`
    see the new values.
    """
    fresh = Settings()
    settings.database_url = fresh.database_url
    settings.default_lang = fresh.default_lang
    settings.session_ttl_hours = fresh.session_ttl_hours
    settings.slip_ttl_hours = fresh.slip_ttl_hours
    settings.max_body_bytes = fresh.max_body_bytes
    settings.retention_interval_seconds = fresh.retention_interval_seconds
    settings.demo_facilities = fresh.demo_facilities
    settings.connect_admin = fresh.connect_admin
    settings.demo_auth = fresh.demo_auth
    settings.connect_retention_days = fresh.connect_retention_days
    settings.seeker_session_hours = fresh.seeker_session_hours
    settings.safeguarding_review_hook = fresh.safeguarding_review_hook
    return settings
