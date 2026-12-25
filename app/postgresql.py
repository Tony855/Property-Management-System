"""Runtime enforcement for the PostgreSQL 18+ platform requirement."""


def require_postgresql_18(connection) -> None:
    """Reject non-PostgreSQL or pre-18 servers for every application connection."""
    dialect = connection.dialect
    if dialect.name != "postgresql":
        raise RuntimeError("PostgreSQL 18 or newer is required")
    version = dialect.server_version_info
    if not version or version[0] < 18:
        detected = ".".join(map(str, version)) if version else "unknown"
        raise RuntimeError(
            f"PostgreSQL 18 or newer is required; connected server reports {detected}"
        )
