"""Fill the address of one verified facility.

Run from the backend folder:

    python -m scripts.lookup_address 12

One request at a time. A second id on the command line is refused.
"""

import sys

import app.database as database
from app.database import Base
from services.migrate import ensure_provider_columns
from services.nominatim_lookup import lookup_verified_address


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("usage: python -m scripts.lookup_address FACILITY_ID")
        return 1
    engine = database.get_engine()
    Base.metadata.create_all(engine)
    ensure_provider_columns(engine)
    db = database.SessionLocal()
    try:
        found = lookup_verified_address(db, int(sys.argv[1]))
    finally:
        db.close()
    print("filled" if found else "skipped")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
