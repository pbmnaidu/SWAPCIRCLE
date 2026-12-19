"""SwapCircle unified FastAPI application (Members 2, 3, and 4)."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import SwapCircleError, register_exception_handlers
from app.core.permissions import require_admin
from app.core.rate_limit import RateLimitMiddleware
from app.database.base import Base
from app.database.connection import engine, get_db
from app.models.user import User
from app.routers import (
    admin,
    auth,
    chat,
    disputes,
    exchanges,
    items,
    locations,
    matching,
    notifications,
    reservations,
    reviews,
    users,
)
from app.services.storage_service import storage_service

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure SQLite local dev databases initialize cleanly on startup without manual steps.
    if settings.app_env == "development" and settings.is_sqlite:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
    description=(
        "SwapCircle unified FastAPI backend: Member 2 (auth, RBAC, items, geotag, "
        "reservations, ownership, admin), Member 3 (graph-based matching & location "
        "discovery), and Member 4 (exchanges, WebSocket chat, notifications, reviews, disputes)."
    ),
)

register_exception_handlers(app)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.api_v1_prefix
# Member 2 Core Routers (/api/v1/...)
app.include_router(auth.router, prefix=prefix)
app.include_router(users.router, prefix=prefix)
app.include_router(items.router, prefix=prefix)
app.include_router(reservations.router, prefix=prefix)
app.include_router(admin.router, prefix=prefix)

# Member 3 Matching & Location Services (/api/v1/locations/* & /api/v1/matching/*)
app.include_router(locations.router, prefix=prefix)
app.include_router(matching.router, prefix=prefix)

# Member 4 Exchange Lifecycle, Chat, Notifications, Reviews, Disputes (/api/* & /ws/*)
app.include_router(exchanges.router)
app.include_router(chat.router)
app.include_router(notifications.router)
app.include_router(reviews.router)
app.include_router(disputes.router)


@app.get(f"{prefix}/health", tags=["System"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise SwapCircleError(
            code="DATABASE_UNAVAILABLE",
            message="Database connectivity check failed.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc
    return {"status": "ok", "service": settings.app_name}


@app.get(f"{prefix}/media/public/{{bucket}}/{{object_key:path}}", tags=["Media"])
def serve_local_public_image(bucket: str, object_key: str) -> FileResponse:
    """Serves sanitized public images in local dev mode only (blocks private buckets)."""
    if settings.storage_backend != "local":
        raise SwapCircleError(
            code="NOT_FOUND",
            message="Public local media serving is disabled in production.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    path = storage_service.read_local_public_file(bucket, object_key)
    return FileResponse(path)


@app.get(f"{prefix}/media/private-dev/{{bucket}}/{{object_key:path}}", tags=["Media"])
def serve_local_private_evidence(
    bucket: str,
    object_key: str,
    _admin: User = Depends(require_admin),
) -> FileResponse:
    """Admin-only local dev endpoint for private geotag & dispute evidence."""
    if settings.storage_backend != "local":
        raise SwapCircleError(
            code="NOT_FOUND",
            message="Local private media serving is disabled in production; use Supabase signed URLs.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    path = storage_service.read_local_private_file(bucket, object_key)
    return FileResponse(path)
