"""Facility directory.

Coordinates on the query are used for one sort and then dropped. They are
not written to a table and they are not passed to the audit log.
"""

import re
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SERVICE_CATEGORIES, AuditLog, ServiceProvider
from services.areas import CANONICAL, area_by_name, canonical_name, load_areas
from services.directory import (
    ADDIS,
    SUPPORT_CATEGORIES,
    available_support_categories,
    is_stale,
    public_service,
    select_services,
)
from services.search import NEEDS, search_services

router = APIRouter(prefix="/api", tags=["directory"])

_SUB_CITY = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,40}$")
_NEED = "emergency_contraception"


def _invalid():
    return JSONResponse({"error": "invalid"}, status_code=422)


def _read_filters(sub_city, category, lat, lng, need):
    if sub_city is not None and not _SUB_CITY.fullmatch(sub_city):
        return None
    if category is not None and category not in SERVICE_CATEGORIES:
        return None
    if need is not None and need != _NEED:
        return None
    if (lat is None) ^ (lng is None):
        return None
    if lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return sub_city, category, lat, lng, need


@router.get("/services")
def list_services(
    sub_city: str | None = None,
    category: str | None = None,
    support_category: str | None = None,
    query: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    include_stale: bool = False,
    need: str | None = None,
    db: Session = Depends(get_db),
):
    filters = _read_filters(sub_city, category, lat, lng, need)
    if filters is None:
        return _invalid()
    if support_category is not None and support_category != "all" and support_category not in SUPPORT_CATEGORIES:
        return _invalid()
    if query is not None and len(query) > 80:
        return _invalid()
    sub_city, category, lat, lng, need = filters
    moment = datetime.now(ADDIS)
    rows = db.query(ServiceProvider).all()
    chosen = select_services(
        rows,
        sub_city=sub_city,
        category=category,
        support_category=support_category,
        query=query,
        lat=lat,
        lng=lng,
        include_stale=include_stale,
        need=need,
        now=moment,
    )
    return {
        "services": [public_service(row, stale=stale, now=moment) for row, stale, _distance in chosen],
        "available_support_categories": available_support_categories(
            rows, include_stale=include_stale, need=need, now=moment
        ),
    }


@router.get("/services/{service_id}")
def read_service(service_id: int, db: Session = Depends(get_db)):
    row = db.get(ServiceProvider, service_id)
    if row is None:
        return JSONResponse({"error": "missing"}, status_code=404)
    moment = datetime.now(ADDIS)
    return public_service(row, stale=is_stale(row.last_verified_at, moment), now=moment)


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sub_city: str | None = None
    query: str | None = None
    lat: float | None = None
    lng: float | None = None
    category: str | None = None
    support_category: str | None = None
    need: str | None = None
    widen: str | None = None
    lang: str | None = None
    include_stale: bool = False


def _two_decimals(value: float) -> bool:
    scaled = value * 100
    return abs(scaled - round(scaled)) < 1e-4


@router.post("/services/search")
def search_places(payload: SearchIn, db: Session = Depends(get_db)):
    # The body is a sort key for this response. It is not logged and not saved.
    has_area = bool(payload.sub_city)
    has_point = payload.lat is not None or payload.lng is not None
    clean_query = (payload.query or "").strip() or None
    if has_area and has_point:
        return _invalid()
    if not has_area and not has_point and not clean_query and not payload.support_category:
        return _invalid()
    if clean_query and len(clean_query) > 80:
        return _invalid()
    if payload.lat is not None and (
        payload.lng is None or not _two_decimals(payload.lat) or not _two_decimals(payload.lng)
    ):
        return _invalid()
    if payload.lat is not None and not (-90 <= payload.lat <= 90 and -180 <= payload.lng <= 180):
        return _invalid()
    if payload.category is not None and payload.category not in SERVICE_CATEGORIES:
        return _invalid()
    if (
        payload.support_category is not None
        and payload.support_category != "all"
        and payload.support_category not in SUPPORT_CATEGORIES
    ):
        return _invalid()
    if payload.need is not None and payload.need not in NEEDS:
        return _invalid()
    if payload.widen is not None and payload.widen not in {"5", "10", "city"}:
        return _invalid()
    if payload.lang is not None and payload.lang not in {"am", "en", "ti", "om"}:
        return _invalid()
    areas = load_areas()
    if payload.sub_city is not None and canonical_name(payload.sub_city) == "":
        return _invalid()
    if payload.sub_city is not None and area_by_name(payload.sub_city, areas) is None and areas:
        return _invalid()
    rows = db.query(ServiceProvider).all()
    result = search_services(
        rows,
        areas,
        sub_city=payload.sub_city,
        query=clean_query,
        lat=payload.lat,
        lng=payload.lng,
        category=payload.category,
        support_category=payload.support_category,
        need=payload.need,
        widen=payload.widen,
        include_stale=payload.include_stale,
    )
    return result


@router.get("/emergency")
def emergency_contact(db: Session = Depends(get_db)):
    """A verified desk with a phone, or nothing. 991 is not labeled verified."""
    rows = (
        db.query(ServiceProvider)
        .filter(ServiceProvider.verification_status == "verified")
        .all()
    )
    rows.sort(key=lambda row: (0 if row.category == "police_unit" else 1, row.name or ""))
    for row in rows:
        digits = re.sub(r"\D", "", row.contact or "")
        if len(digits) >= 6:
            return {"label": row.name, "number": digits}
    return {}


@router.get("/areas")
def list_areas():
    return {
        "areas": [
            {"name": area["name"], "center_lat": area["center_lat"], "center_lng": area["center_lng"]}
            for area in load_areas()
        ]
        or [{"name": name} for name in CANONICAL]
    }


@router.get("/areas/outline")
def area_outline(name: str):
    area = area_by_name(name)
    if area is None:
        return _invalid()
    return {"type": "Feature", "properties": {"name": area["name"]}, "geometry": area["geometry"]}


@router.post("/services/{service_id}/report")
def report_listing(service_id: int, db: Session = Depends(get_db)):
    row = db.get(ServiceProvider, service_id)
    if row is None:
        return JSONResponse({"error": "missing"}, status_code=404)
    db.add(
        AuditLog(
            actor="web",
            action="listing_report",
            record_reference=str(row.id),
            timestamp=datetime.now(ADDIS),
        )
    )
    db.commit()
    return {"noted": True}
