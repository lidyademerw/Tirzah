"""SQLite engine for the prototype.

A later PostgreSQL URL can replace DATABASE_URL. The models do not change.
There is no survivor profile table: sessions hold step codes, and the other
tables hold facilities, drafts, or random ids.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

_engine = None
SessionLocal = None


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    kwargs = {}
    if url.startswith("sqlite"):
        # FastAPI runs sync endpoints in a thread pool. SQLite must allow that.
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in {"sqlite://", "sqlite:///:memory:"}:
            # One shared memory database so tests can see what a request wrote.
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


def get_engine():
    global _engine, SessionLocal
    if _engine is None:
        # Read the live settings object. Tests replace its URL before this runs.
        from app.config import settings as live

        _engine = make_engine(live.database_url)
        SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def reset_engine() -> None:
    """Drop the cached engine. Tests call this after pointing DATABASE_URL at memory."""
    global _engine, SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    SessionLocal = None


def get_db():
    get_engine()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
