import pytest

from app.database import validate_database_url


def test_postgresql_url_is_accepted():
    url = "postgresql+psycopg2://epms_test:secret@localhost:5432/epms_test"
    assert validate_database_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "sqlite:///./epms.db",
        "sqlite+pysqlite:///./epms.db",
        "mysql+pymysql://user:password@localhost/epms",
    ],
)
def test_non_postgresql_backends_are_rejected(url):
    with pytest.raises(RuntimeError, match="PostgreSQL 18\+ is the only supported"):
        validate_database_url(url)


def test_malformed_database_url_is_rejected():
    with pytest.raises(RuntimeError, match="not a valid SQLAlchemy URL"):
        validate_database_url("not a database url")
