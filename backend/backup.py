"""Consistent SQLite online backups for PondIQ single-node deployments."""

from __future__ import annotations

import argparse
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from backend.database import DEFAULT_DB_PATH


def backup_database(source_path: Path | str, destination_path: Path | str) -> Path:
    """Create and integrity-check an online SQLite backup, then atomically publish it."""
    source = Path(source_path).expanduser().resolve()
    destination = Path(destination_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Database does not exist: {source}")
    if source == destination:
        raise ValueError("Backup destination must differ from the source database")

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite an existing backup: {destination}")

    temporary = destination.with_name(f".{destination.name}.{secrets.token_hex(8)}.tmp")
    source_conn = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=10)
    target_conn = sqlite3.connect(temporary, timeout=10)
    try:
        source_conn.backup(target_conn)
        integrity = target_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise sqlite3.DatabaseError(f"Backup integrity check failed: {integrity}")
        foreign_key_errors = target_conn.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_key_errors:
            raise sqlite3.DatabaseError(
                f"Backup contains {len(foreign_key_errors)} foreign-key violation(s)"
            )
        target_conn.commit()
    except Exception:
        target_conn.close()
        source_conn.close()
        temporary.unlink(missing_ok=True)
        raise
    else:
        target_conn.close()
        source_conn.close()

    os.chmod(temporary, 0o600)
    os.replace(temporary, destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a verified PondIQ SQLite backup")
    parser.add_argument("--source", default=str(DEFAULT_DB_PATH), help="SQLite database file")
    parser.add_argument("--destination-dir", required=True, help="Directory for the new backup")
    args = parser.parse_args()

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = Path(args.destination_dir) / f"pondiq-{timestamp}.sqlite3"
    result = backup_database(args.source, destination)
    print(f"Verified backup created: {result}")


if __name__ == "__main__":
    main()
