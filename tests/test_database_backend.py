import pytest
from app.database import validate_database_url


def test_sqlite_backend_is_rejected():
    with pytest.raises(RuntimeError, match="PostgreSQL is the only supported"):
        validate_database_url("sqlite:///./pms.db")


def test_postgresql_backend_is_accepted():
    url = "postgresql+psycopg2://user:password@localhost:5432/pms_test"
    assert validate_database_url(url) == url
