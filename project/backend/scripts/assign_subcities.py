"""Assign each service to the sub-city polygon that contains it.

A point inside a polygon replaces the sheet value. A row with no coordinates
keeps the sheet value. Rows outside every polygon are printed as id and name.
Coordinates are not printed.
"""

import app.database as database
from app.models import ServiceProvider
from services.areas import load_areas, locate


def assign_subcities(db, areas=None) -> list[tuple[int, str]]:
    areas = load_areas() if areas is None else areas
    outsiders = []
    for row in db.query(ServiceProvider).all():
        if row.latitude is None or row.longitude is None:
            continue
        name = locate(row.longitude, row.latitude, areas)
        if name:
            row.sub_city = name
        else:
            outsiders.append((row.id, row.name or ""))
    return outsiders


def main() -> int:
    database.get_engine()
    db = database.SessionLocal()
    try:
        outsiders = assign_subcities(db)
        db.commit()
    finally:
        db.close()
    for service_id, name in outsiders:
        print(f"outside {service_id} {name}")
    print(f"outside_count={len(outsiders)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
