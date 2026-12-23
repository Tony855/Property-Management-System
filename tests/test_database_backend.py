import pytest
from app.database import DATABASE_URL, engine, validate_database_url

def test_configured_database_is_postgresql():
    assert validate_database_url(DATABASE_URL) == DATABASE_URL
    assert engine.dialect.name == "postgresql"

def test_non_postgresql_backend_is_rejected():
    with pytest.raises(RuntimeError, match="PostgreSQL 18 or newer"):
        validate_database_url("mysql+pymysql://user:password@localhost:3306/pms")

def test_database_server_is_postgresql_18_or_newer():
    with engine.connect() as connection:
        version = connection.dialect.server_version_info
        assert version is not None
        assert version[0] >= 18
