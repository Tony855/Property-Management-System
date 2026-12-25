from logging.config import fileConfig
import os

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.postgresql import require_postgresql_18

from app.platform_database import PlatformBase, platform_database_url
from app import platform_models  # noqa: F401

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
url = platform_database_url()
config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
target_metadata = PlatformBase.metadata


def run_migrations_offline():
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        require_postgresql_18(connection)
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
