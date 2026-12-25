from types import SimpleNamespace

import pytest

from app.postgresql import require_postgresql_18


@pytest.mark.parametrize("version", [(18, 0), (18, 1), (19, 0)])
def test_postgresql_18_or_newer_is_accepted(version):
    connection = SimpleNamespace(dialect=SimpleNamespace(name="postgresql", server_version_info=version))
    assert require_postgresql_18(connection) is None


@pytest.mark.parametrize("version", [(17, 9), (16, 4), None])
def test_postgresql_older_or_unknown_version_is_rejected(version):
    connection = SimpleNamespace(dialect=SimpleNamespace(name="postgresql", server_version_info=version))
    with pytest.raises(RuntimeError, match="PostgreSQL 18 or newer is required"):
        require_postgresql_18(connection)


def test_non_postgresql_dialect_is_rejected():
    connection = SimpleNamespace(dialect=SimpleNamespace(name="sqlite", server_version_info=None))
    with pytest.raises(RuntimeError, match="PostgreSQL 18 or newer is required"):
        require_postgresql_18(connection)
