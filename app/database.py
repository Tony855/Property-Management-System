"""PostgreSQL 18+ only database configuration."""
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://pms:pms_change_me@localhost:5432/pms")

def validate_database_url(url: str) -> str:
    try:
        parsed = make_url(url)
    except Exception as exc:
        raise RuntimeError("DATABASE_URL is not a valid SQLAlchemy URL") from exc
    if parsed.get_backend_name() != "postgresql":
        raise RuntimeError("PostgreSQL 18 or newer is the only supported database backend")
    return url

validate_database_url(DATABASE_URL)
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=1800, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
Base = declarative_base()

@event.listens_for(engine, "engine_connect")
def require_postgresql_18(connection):
    version = connection.dialect.server_version_info
    if not version or version[0] < 18:
        detected = ".".join(map(str, version)) if version else "unknown"
        raise RuntimeError(f"PostgreSQL 18 or newer is required; connected server reports {detected}")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
