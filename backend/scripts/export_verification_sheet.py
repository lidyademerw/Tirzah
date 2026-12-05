"""Write the unverified facility sheet.

Run from the backend folder:

    python -m scripts.export_verification_sheet sheet.csv
"""

import sys
from pathlib import Path

import app.database as database
from app.database import Base
from services.migrate import ensure_provider_columns
from services.verification_sheet import export_sheet


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m scripts.export_verification_sheet sheet.csv")
        return 1
    engine = database.get_engine()
    Base.metadata.create_all(engine)
    ensure_provider_columns(engine)
    db = database.SessionLocal()
    try:
        count = export_sheet(db, Path(sys.argv[1]))
    finally:
        db.close()
    print(f"exported={count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
