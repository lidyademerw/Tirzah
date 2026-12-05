"""Older import path. New code should import app.database.

Names are looked up on each import so SessionLocal is the live session
factory after get_engine() runs, not a copy of the empty startup value.
"""

_EXPORTS = ("Base", "SessionLocal", "get_db", "get_engine", "make_engine", "reset_engine")


def __getattr__(name: str):
    if name in _EXPORTS:
        import app.database as database

        return getattr(database, name)
    raise AttributeError(name)


__all__ = list(_EXPORTS)
