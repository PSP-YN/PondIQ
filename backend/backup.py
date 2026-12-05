"""Consistent SQLite online backups for PondIQ single-node deployments."""

from __future__ import annotations

import argparse
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from backend.database import DEFAULT_DB_PATH


def _create_private_temp_file(path: Path) -> None:
    """Create a new temporary database with restrictive permissions from byte one."""
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(descriptor)


def _publish_verified_file(temporary: Path, destination: Path, *, replace: bool = False) -> None:
    """Publish in the same directory; link() gives an atomic no-overwrite operation."""
    if replace:
        os.replace(temporary, destination)
        return
    try:
        os.link(temporary, destination)
    except FileExistsError:
        raise FileExistsError(f"Refusing to overwrite existing database or backup: {destination}")
    else:
        temporary.unlink()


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
    source_conn = None
    target_conn = None
    try:
        source_conn = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=10)
        _create_private_temp_file(temporary)
        target_conn = sqlite3.connect(temporary, timeout=10)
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
        if target_conn is not None:
            target_conn.close()
        if source_conn is not None:
            source_conn.close()
        temporary.unlink(missing_ok=True)
        raise
    else:
        target_conn.close()
        source_conn.close()

    os.chmod(temporary, 0o600)
    try:
        _publish_verified_file(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination



def restore_database(
    backup_path: Path | str,
    destination_path: Path | str,
    *,
    replace: bool = False,
) -> Path:
    """Restore a verified backup to a new database file using atomic publication.

    The destination must not be an open/active database. Existing files are
    preserved unless the caller explicitly opts in with replace=True.
    """
    source = Path(backup_path).expanduser().resolve()
    destination = Path(destination_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Backup does not exist: {source}")
    if source == destination:
        raise ValueError("Restore destination must differ from the backup")
    if destination.exists() and not replace:
        raise FileExistsError(f"Refusing to overwrite existing database: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{secrets.token_hex(8)}.restore")
    source_conn = None
    target_conn = None
    try:
        source_conn = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=10)
        _create_private_temp_file(temporary)
        target_conn = sqlite3.connect(temporary, timeout=10)
        source_integrity = source_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if source_integrity != "ok":
            raise sqlite3.DatabaseError(f"Source backup integrity check failed: {source_integrity}")
        source_fk_errors = source_conn.execute("PRAGMA foreign_key_check").fetchall()
        if source_fk_errors:
            raise sqlite3.DatabaseError(
                f"Source backup contains {len(source_fk_errors)} foreign-key violation(s)"
            )
        source_conn.backup(target_conn)
        target_integrity = target_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if target_integrity != "ok":
            raise sqlite3.DatabaseError(f"Restored database integrity check failed: {target_integrity}")
        target_fk_errors = target_conn.execute("PRAGMA foreign_key_check").fetchall()
        if target_fk_errors:
            raise sqlite3.DatabaseError(
                f"Restored database contains {len(target_fk_errors)} foreign-key violation(s)"
            )
        target_conn.commit()
    except Exception:
        if target_conn is not None:
            target_conn.close()
        if source_conn is not None:
            source_conn.close()
        temporary.unlink(missing_ok=True)
        raise
    else:
        target_conn.close()
        source_conn.close()

    os.chmod(temporary, 0o600)
    try:
        _publish_verified_file(temporary, destination, replace=replace)
    finally:
        temporary.unlink(missing_ok=True)
    return destination

def main() -> None:
    parser = argparse.ArgumentParser(description="Create a verified PondIQ SQLite backup")
    parser.add_argument("--source", default=str(DEFAULT_DB_PATH), help="SQLite database file")
    subparsers = parser.add_subparsers(dest="operation", required=True)
    backup_parser = subparsers.add_parser("create", help="Create an integrity-checked backup")
    backup_parser.add_argument("--source", default=str(DEFAULT_DB_PATH), help="SQLite database file")
    backup_parser.add_argument("--destination-dir", required=True, help="Directory for the new backup")
    restore_parser = subparsers.add_parser("restore", help="Restore a backup to a separate database file")
    restore_parser.add_argument("--backup", required=True, help="Verified backup file")
    restore_parser.add_argument("--destination", required=True, help="New or inactive destination database file")
    restore_parser.add_argument("--replace", action="store_true", help="Explicitly replace an existing destination")
    args = parser.parse_args()

    if args.operation == "create":
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        destination = Path(args.destination_dir) / f"pondiq-{timestamp}.sqlite3"
        result = backup_database(args.source, destination)
        print(f"Verified backup created: {result}")
    else:
        result = restore_database(args.backup, args.destination, replace=args.replace)
        print(f"Verified restore created: {result}")


if __name__ == "__main__":
    main()
