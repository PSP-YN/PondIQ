"""Read-only migration status and dry-run planning for PondIQ databases."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from backend.database import DEFAULT_DB_PATH, MIGRATIONS, SCHEMA_VERSION


def inspect_migrations(database_path: Path | str) -> dict[str, Any]:
    """Inspect migration state without creating tables, changing PRAGMAs, or applying DDL."""
    path = Path(database_path).expanduser().resolve()
    if not path.exists():
        return {
            "database": str(path),
            "database_exists": False,
            "current_version": 0,
            "latest_version": SCHEMA_VERSION,
            "consistent": True,
            "supported": True,
            "status": "new_database",
            "applied": [],
            "pending": [
                {"version": version, "description": description}
                for version, description, _apply in MIGRATIONS
            ],
        }

    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        current_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        table_exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        ).fetchone() is not None
        recorded_rows = (
            connection.execute(
                "SELECT version, description, applied_at FROM schema_migrations ORDER BY version"
            ).fetchall()
            if table_exists
            else []
        )
    finally:
        connection.close()

    recorded_versions = [int(row["version"]) for row in recorded_rows]
    expected_versions = list(range(1, current_version + 1))
    consistent = recorded_versions == expected_versions
    supported = current_version <= SCHEMA_VERSION
    applied = [
        {
            "version": int(row["version"]),
            "description": row["description"],
            "applied_at": row["applied_at"],
        }
        for row in recorded_rows
    ]
    pending = [
        {"version": version, "description": description}
        for version, description, _apply in MIGRATIONS
        if version > current_version
    ]

    if not supported:
        status = "unsupported_schema"
    elif not consistent:
        status = "inconsistent_history"
    elif pending:
        status = "migrations_pending"
    else:
        status = "up_to_date"

    return {
        "database": str(path),
        "database_exists": True,
        "current_version": current_version,
        "latest_version": SCHEMA_VERSION,
        "consistent": consistent,
        "supported": supported,
        "status": status,
        "applied": applied,
        "pending": pending,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect PondIQ database migrations without applying them")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("status", "Show the current database migration state"),
        ("dry-run", "List pending migrations without changing the database"),
    ):
        command_parser = subparsers.add_parser(command, help=help_text)
        command_parser.add_argument(
            "--database",
            default=os.environ.get("PONDIQ_DB_PATH", str(DEFAULT_DB_PATH)),
            help="SQLite database path (default: PONDIQ_DB_PATH or the application default)",
        )
    args = parser.parse_args(argv)
    report = inspect_migrations(args.database)
    report["mode"] = "read-only-dry-run" if args.command == "dry-run" else "read-only-status"
    print(json.dumps(report, indent=2))
    return 0 if report["consistent"] and report["supported"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
