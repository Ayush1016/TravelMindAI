from contextlib import asynccontextmanager
import hmac
import logging
from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, engine, get_db
from app.routers import auth, bookings, documents, favorites, tools, trips


if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

logger = logging.getLogger(__name__)


settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Alembic is the single source of truth for schema management.
    # Automatic create_all is disabled in production and off by default in development.
    if not settings.is_production and settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="TravelMind AI API",
    version="0.1.0",
    description="Intelligent Travel Management Agent powered by FastAPI, LangGraph, OpenRouter & MCP",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Origin-Verify"],
)


@app.middleware("http")
async def security_and_origin_middleware(request: Request, call_next):
    expected_origin_secret = get_settings().origin_verify_secret.strip()
    if expected_origin_secret and request.url.path.startswith("/api/"):
        provided = request.headers.get("X-Origin-Verify", "")
        if not hmac.compare_digest(provided, expected_origin_secret):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Direct origin access is forbidden."},
            )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )

app.include_router(auth.router)
app.include_router(trips.router)
app.include_router(bookings.router)
app.include_router(documents.router)
app.include_router(favorites.router)
app.include_router(tools.router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "ai_mode": "demo" if settings.is_ai_demo_mode else "openrouter_live",
        "flights_mode": "demo_estimated" if settings.is_duffel_demo_mode else "duffel_sandbox",
        "weather_mode": "open_meteo_live",
    }


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    """Verify live database connectivity before marking the backend ready."""
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except (SQLAlchemyError, Exception) as exc:
        logger.warning("Database readiness check failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable", "database": "unavailable"},
        )
