"""Separate SQLAlchemy metadata and engine for the EPMS control plane."""
import os

from sqlalchemy import create_engine, event

from app.postgresql import require_postgresql_18
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

PlatformBase = declarative_base()


def platform_database_url() -> str:
    value = os.getenv("PLATFORM_DATABASE_URL")
    if not value:
        raise RuntimeError("PLATFORM_DATABASE_URL is required for the EPMS control plane")
    try:
        parsed = make_url(value)
    except Exception as exc:
        raise RuntimeError("PLATFORM_DATABASE_URL is not a valid SQLAlchemy URL") from exc
    if parsed.get_backend_name() != "postgresql":
        raise RuntimeError("The EPMS platform control plane requires PostgreSQL")
    return value


def create_platform_engine(url: str | None = None):
    engine = create_engine(url or platform_database_url(), pool_pre_ping=True, pool_recycle=1800,
                           pool_size=2, max_overflow=1, pool_timeout=30)
    event.listen(engine, "engine_connect", require_postgresql_18)
    return engine


def create_platform_session_factory(url: str | None = None):
    return sessionmaker(
        bind=create_platform_engine(url),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
