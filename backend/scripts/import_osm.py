"""Load Addis Ababa facilities from OpenStreetMap.

Run from the backend folder:

    python -m scripts.import_osm

A fresh cache is reused. Pass --refresh to ask Overpass again.
The command prints counts only.
"""

import json
import sys
from datetime import datetime, timezone

import app.database as database
from app.config import settings
from app.database import Base
from services.migrate import ensure_provider_columns
from services.osm_import import CACHE_PATH, http_fetch, import_into
from services.seed import clear_fictional_facilities
from scripts.assign_subcities import assign_subcities


def main() -> int:
    engine = database.get_engine()
    Base.metadata.create_all(engine)
    ensure_provider_columns(engine)
    db = database.SessionLocal()
    try:
        if not settings.demo_facilities:
            clear_fictional_facilities(db)
            db.commit()
        stats = import_into(
            db,
            cache_path=CACHE_PATH,
            refresh="--refresh" in sys.argv,
            fetch=http_fetch,
            now=datetime.now(timezone.utc),
        )
        outsiders = assign_subcities(db)
        db.commit()
        for service_id, name in outsiders:
            print(f"outside {service_id} {name}")
    except (OSError, json.JSONDecodeError, UnicodeError):
        print("overpass_unavailable")
        return 1
    finally:
        db.close()
    print(f"created={stats['created']} updated={stats['updated']} kept_verified={stats['kept_verified']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
