#!/usr/bin/env python3
"""Safely copy the retained SQLite prototype data into an empty PostgreSQL schema.

Run alembic upgrade head first, then set LEGACY_SQLITE_URL and DATABASE_URL.
The operation is dry-run by default. Pass --apply to import all rows atomically.
"""
import argparse
import os
import sys

from sqlalchemy import MetaData, create_engine, func, select

from app import models  # noqa: F401
from app.database import Base, DATABASE_URL, validate_database_url


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="perform the import (default is dry-run)")
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()

    legacy_url = os.getenv("LEGACY_SQLITE_URL", "")
    if not legacy_url.startswith("sqlite:"):
        parser.error("LEGACY_SQLITE_URL must point to the backed-up SQLite source database")
    validate_database_url(DATABASE_URL)
    if args.batch_size < 1:
        parser.error("--batch-size must be greater than zero")

    source_engine = create_engine(legacy_url)
    target_engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    source_metadata = MetaData()
    source_metadata.reflect(bind=source_engine)
    target_tables = list(Base.metadata.sorted_tables)
    required_names = {table.name for table in target_tables}
    missing = required_names - set(source_metadata.tables)
    if missing:
        print("Source SQLite database is missing expected tables: " + ", ".join(sorted(missing)), file=sys.stderr)
        return 2

    try:
        with source_engine.connect() as source, target_engine.connect() as target:
            counts = {}
            for table in target_tables:
                source_table = source_metadata.tables[table.name]
                source_columns = set(source_table.c.keys())
                target_columns = set(table.c.keys())
                if source_columns != target_columns:
                    print(
                        f"Schema mismatch for {table.name}; source-only={sorted(source_columns - target_columns)}, "
                        f"target-only={sorted(target_columns - source_columns)}",
                        file=sys.stderr,
                    )
                    return 2
                counts[table.name] = source.scalar(select(func.count()).select_from(source_table))
            non_empty = []
            for table in target_tables:
                count = target.scalar(select(func.count()).select_from(table))
                if count:
                    non_empty.append(f"{table.name}={count}")
            if non_empty:
                print("Refusing to import into non-empty target tables: " + ", ".join(non_empty), file=sys.stderr)
                return 2

            print("SQLite source row counts:")
            for name, count in counts.items():
                print(f"  {name}: {count}")
            print("PostgreSQL target tables are empty.")
            if not args.apply:
                print("Dry-run only. Review the counts, back up both databases, then rerun with --apply.")
                return 0

            # Count queries above autobegin a read transaction on SQLAlchemy 2.x.
            target.rollback()
            with target.begin():
                for table in target_tables:
                    source_table = source_metadata.tables[table.name]
                    result = source.execution_options(stream_results=True).execute(select(source_table))
                    while True:
                        batch = [dict(row._mapping) for row in result.fetchmany(args.batch_size)]
                        if not batch:
                            break
                        if table.name == "access_logs":
                            # Older prototype rows used fake FK values for unknown cards.
                            for row in batch:
                                if row.get("credential_id") == "unknown":
                                    row["credential_id"] = None
                                if row.get("person_id") == "unknown":
                                    row["person_id"] = None
                        target.execute(table.insert(), batch)

            mismatches = []
            for table in target_tables:
                actual = target.scalar(select(func.count()).select_from(table))
                if actual != counts[table.name]:
                    mismatches.append(f"{table.name}: source={counts[table.name]}, target={actual}")
            if mismatches:
                print("Post-import count verification failed: " + "; ".join(mismatches), file=sys.stderr)
                return 3

            print("Import completed and row counts verified. Original SQLite data was not modified.")
            return 0
    finally:
        source_engine.dispose()
        target_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
