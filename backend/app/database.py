from urllib.parse import parse_qs, urlparse
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import Settings, get_settings


def normalize_database_url(database_url: str) -> str:
    """Normalize postgres:// and postgresql:// URLs to use psycopg v3."""
    url = (database_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def build_engine_kwargs(database_url: str, settings: Settings) -> dict:
    """Build dialect-safe SQLAlchemy create_engine options for SQLite or PostgreSQL."""
    normalized = normalize_database_url(database_url)
    is_sqlite = normalized.startswith("sqlite")
    kwargs: dict = {"pool_pre_ping": settings.db_pool_pre_ping}

    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
        return kwargs

    kwargs["pool_size"] = settings.db_pool_size
    kwargs["max_overflow"] = settings.db_max_overflow
    kwargs["pool_recycle"] = settings.db_pool_recycle
    kwargs["pool_timeout"] = settings.db_pool_timeout

    connect_args: dict = {"connect_timeout": settings.db_connect_timeout}
    ssl_mode = settings.db_ssl_mode.strip()
    if ssl_mode:
        query_params = parse_qs(urlparse(normalized).query)
        if "sslmode" not in query_params:
            connect_args["sslmode"] = ssl_mode
    kwargs["connect_args"] = connect_args
    return kwargs


settings = get_settings()
DATABASE_URL = normalize_database_url(settings.database_url)
engine = create_engine(DATABASE_URL, **build_engine_kwargs(DATABASE_URL, settings))

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
