"""Read a filled verification sheet and update the matching facilities.

Run from the backend folder:

    python -m scripts.import_verification_sheet sheet.csv

Rows without verified_by and verified_on are rejected. The summary is counts only.
"""

import sys
from pathlib import Path

import app.database as database
from app.database import Base
from services.migrate import ensure_provider_columns
from services.verification_sheet import import_sheet


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m scripts.import_verification_sheet sheet.csv")
        return 1
    engine = database.get_engine()
    Base.metadata.create_all(engine)
    ensure_provider_columns(engine)
    db = database.SessionLocal()
    try:
        result = import_sheet(db, Path(sys.argv[1]))
    finally:
        db.close()
    print(f"updated={result['updated']} rejected={len(result['rejected'])}")
    return 0 if result["updated"] or not result["rejected"] else 1


if __name__ == "__main__":
    sys.exit(main())
