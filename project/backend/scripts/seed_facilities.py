"""Load the twelve fictional Addis Ababa desks.

Run from the backend folder:

    python -m scripts.seed_facilities
"""

import app.database as database
from services.seed import seed_facilities


def main() -> None:
    database.Base.metadata.create_all(database.get_engine())
    db = database.SessionLocal()
    try:
        count = seed_facilities(db)
    finally:
        db.close()
    print(f"seeded {count} fictional facilities")


if __name__ == "__main__":
    main()
