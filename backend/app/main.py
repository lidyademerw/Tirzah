"""FastAPI entrypoint.

Uploads are refused before a route runs. Validation failures return an error
code and do not repeat the body, so a phone number or a link in a bad request
does not come back in the response and does not land in an error string.
"""

import asyncio
import os
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import app.database as database
import app.models  # noqa: F401  # registers every table on Base
from app.api import load_services, reject_uploads, router
from content.library import sync_reviewed_content
from routers.legal_guide import router as legal_guide_router
from app.content_loader import load_items, load_locales
from app.db import Base, get_engine
from app.config import settings
from app.privacy import audit, install_privacy_filter
from routers.chat import router as chat_router
from routers.connect import router as connect_router
from routers.connect_auth import router as connect_auth_router
from routers.connect_v2 import router as connect_v2_router
from routers.roles import router as roles_router
from routers.directory import router as directory_router
from routers.health import router as health_router
from services.connect import seed_connect
from services.connect_seed_v2 import seed_connect_v2
from services.real_centers import seed_verified_centers
from services.roles import seed_demo_accounts
from services.migrate import ensure_provider_columns, ensure_role_columns
from services.retention import purge_with_new_session, schedule_retention
from services.seed import clear_fictional_facilities, seed_facilities

install_privacy_filter()

_BOOT_LOCK = threading.Lock()
_BOOTSTRAPPED = False


def _bootstrap() -> None:
    global _BOOTSTRAPPED
    with _BOOT_LOCK:
        if _BOOTSTRAPPED and database.SessionLocal is not None:
            return
        # Refuse to boot if a language string, a review mark, or a fictional flag is missing.
        load_locales(force=True)
        load_items(force=True)
        load_services()
        engine = get_engine()
        Base.metadata.create_all(engine)
        ensure_provider_columns(engine)
        ensure_role_columns(engine)
        db = database.SessionLocal()
        try:
            sync_reviewed_content(db)
            seed_connect(db)
            seed_connect_v2(db)
            seed_demo_accounts(db)
            # Load real verified Ethiopian centers for local SQLite; fictional desks stay opt-in only.
            if settings.demo_facilities:
                seed_facilities(db)
            else:
                clear_fictional_facilities(db)
                if settings.database_url.startswith("sqlite:///"):
                    seed_verified_centers(db)
                else:
                    db.commit()
        finally:
            db.close()
        purge_with_new_session()
        _BOOTSTRAPPED = True


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _bootstrap()
    if os.environ.get("VERCEL"):
        audit("startup", status="ok")
        yield
        return
    stop = asyncio.Event()
    task = schedule_retention(stop)
    audit("startup", status="ok")
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(title="TIRZAH", version="0.1.0", docs_url="/api/docs", redoc_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Connect-Token",
        "X-Role-Token",
        "X-Volunteer-Token",
        "X-Seeker-Token",
        "X-Session-Id",
        "X-CSRF-Token",
    ],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if database.SessionLocal is None:
        _bootstrap()
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https://*.tile.openstreetmap.org; connect-src 'self' ws: wss:; "
        "frame-ancestors 'none'; object-src 'none'",
    )
    return response
app.include_router(router)
app.include_router(connect_router)
app.include_router(connect_auth_router)
app.include_router(connect_v2_router)
app.include_router(roles_router)
app.include_router(chat_router)
app.include_router(health_router)
app.include_router(directory_router)
app.include_router(legal_guide_router)


@app.get("/")
def root() -> dict[str, object]:
    return {"ok": True, "service": "tirzah"}


@app.middleware("http")
async def block_uploads(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH"}:
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > 4000:
            audit("upload_rejected", status="rejected")
            return JSONResponse({"error": "uploads_not_accepted"}, status_code=413)
        body = await request.body()
        rejected = reject_uploads(request, body)
        if rejected is not None:
            audit("upload_rejected", status="rejected")
            return rejected
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_body(_request: Request, _exc: RequestValidationError):
    # FastAPI's default 422 includes the submitted value. We do not send it back.
    return JSONResponse({"error": "invalid"}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(_request: Request, exc: Exception):
    # The exception text can contain the request body. Log a code only.
    if isinstance(exc, StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"error": "invalid"}
        return JSONResponse(detail, status_code=exc.status_code)
    audit("request_failed", status="error")
    return JSONResponse({"error": "invalid"}, status_code=500)


