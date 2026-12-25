"""PostgreSQL-only database configuration."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, event

from app.postgresql import require_postgresql_18
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is required. Configure a PostgreSQL connection; "
        "there is no insecure built-in database credential."
    )


def validate_database_url(url: str) -> str:
    try:
        parsed = make_url(url)
    except Exception as exc:
        raise RuntimeError("DATABASE_URL is not a valid SQLAlchemy URL") from exc
    if parsed.get_backend_name() != "postgresql":
        raise RuntimeError(
            "PostgreSQL is the only supported database backend; PostgreSQL 18+ is required. "
            "SQLite and other database backends are not supported."
        )
    return url


validate_database_url(DATABASE_URL)
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=2,
    max_overflow=1,
    pool_timeout=30,
    future=True,
)
event.listen(engine, "engine_connect", require_postgresql_18)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False,
)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
