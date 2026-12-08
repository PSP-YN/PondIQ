#!/usr/bin/env python3
"""Create and restore encrypted-in-transit PostgreSQL custom-format backups.

Connection URLs are read from environment variables and never passed as process
arguments. libpq receives credentials through a short-lived mode-0600 pgpass file.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qs, unquote, urlsplit


def parse_database_url(database_url: str) -> dict[str, str]:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("Database URL must use postgres:// or postgresql://")
    if not parsed.hostname or not parsed.username or not parsed.path.strip("/"):
        raise ValueError("Database URL must include host, username, and database name")
    if "-pooler." in parsed.hostname:
        raise ValueError("Use a direct PostgreSQL connection URL, not a pooled Neon URL")

    query = parse_qs(parsed.query, keep_blank_values=True)
    configured_ssl_modes = query.get("sslmode", [])
    if len(configured_ssl_modes) > 1:
        raise ValueError("Database URL must contain at most one sslmode")
    hostname = parsed.hostname.lower().rstrip(".")
    try:
        loopback = ipaddress.ip_address(hostname.split("%", 1)[0]).is_loopback
    except ValueError:
        loopback = hostname == "localhost" or hostname.endswith(".localhost")
    sslmode = configured_ssl_modes[0].lower() if configured_ssl_modes else (
        "prefer" if loopback else "require"
    )
    if sslmode not in {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}:
        raise ValueError("Database URL contains an unsupported PostgreSQL sslmode")
    if not loopback and sslmode not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("Remote PostgreSQL backup connections must use TLS (sslmode=require or stronger)")

    return {
        "host": parsed.hostname,
        "port": str(parsed.port or 5432),
        "user": unquote(parsed.username),
        "password": unquote(parsed.password or ""),
        "database": unquote(parsed.path.lstrip("/").split("/", 1)[0]),
        "sslmode": sslmode,
        "channel_binding": query.get("channel_binding", [""])[0],
    }


def _pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


@contextmanager
def postgres_client_environment(database_url: str) -> Iterator[tuple[dict[str, str], dict[str, str]]]:
    details = parse_database_url(database_url)
    with tempfile.TemporaryDirectory(prefix="pondiq-pgpass-") as temporary_directory:
        environment = os.environ.copy()
        environment.pop("PGPASSWORD", None)
        environment.update(
            {
                "PGHOST": details["host"],
                "PGPORT": details["port"],
                "PGUSER": details["user"],
                "PGDATABASE": details["database"],
                "PGSSLMODE": details["sslmode"],
            }
        )
        if details["channel_binding"]:
            environment["PGCHANNELBINDING"] = details["channel_binding"]

        if details["password"]:
            passfile = Path(temporary_directory) / "pgpass"
            passfile.write_text(
                ":".join(
                    _pgpass_escape(details[field])
                    for field in ("host", "port", "database", "user", "password")
                )
                + "\n",
                encoding="utf-8",
            )
            passfile.chmod(stat.S_IRUSR | stat.S_IWUSR)
            environment["PGPASSFILE"] = str(passfile)
        else:
            environment.pop("PGPASSFILE", None)

        yield environment, details


def _require_client(command: str) -> str:
    executable = shutil.which(command)
    if not executable:
        raise RuntimeError(
            f"{command} is required. Install the PostgreSQL client tools "
            "(Fedora: sudo dnf install postgresql; Ubuntu: sudo apt install postgresql-client)."
        )
    return executable


def backup_database(database_url: str, output_path: str | Path) -> Path:
    pg_dump = _require_client("pg_dump")
    pg_restore = _require_client("pg_restore")
    output = Path(output_path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(file_descriptor)

    try:
        with postgres_client_environment(database_url) as (environment, details):
            subprocess.run(
                [
                    pg_dump,
                    "--format=custom",
                    "--no-owner",
                    "--no-acl",
                    "--dbname",
                    details["database"],
                    "--file",
                    str(output),
                ],
                env=environment,
                check=True,
            )
            output.chmod(stat.S_IRUSR | stat.S_IWUSR)
            subprocess.run(
                [pg_restore, "--list", str(output)],
                env=environment,
                check=True,
                stdout=subprocess.DEVNULL,
            )
    except Exception:
        output.unlink(missing_ok=True)
        raise

    if output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError("pg_dump produced an empty backup archive")
    print(
        f"Backup verified: {output} ({output.stat().st_size} bytes) "
        f"from {details['host']}/{details['database']}"
    )
    return output


def restore_database(
    database_url: str,
    archive_path: str | Path,
    confirm_target: str,
) -> None:
    pg_restore = _require_client("pg_restore")
    archive = Path(archive_path).expanduser()
    if not archive.is_file():
        raise FileNotFoundError(f"Backup archive does not exist: {archive}")
    subprocess.run(
        [pg_restore, "--list", str(archive)],
        check=True,
        stdout=subprocess.DEVNULL,
    )

    with postgres_client_environment(database_url) as (environment, details):
        if confirm_target != details["database"]:
            raise ValueError(
                "Confirmation must exactly match the target database name "
                f"({details['database']})"
            )

        source_url = os.environ.get("PONDIQ_BACKUP_DATABASE_URL", "").strip()
        if not source_url:
            raise ValueError(
                "Set PONDIQ_BACKUP_DATABASE_URL to identify the source database before restoring"
            )
        source = parse_database_url(source_url)
        if source["host"] == details["host"] and source["database"] == details["database"]:
            raise ValueError("Restore target must be a separate database from the backup source")

        print(
            f"Restoring {archive} into {details['host']}/{details['database']}. "
            "Existing objects in the target database will be replaced."
        )
        subprocess.run(
            [
                pg_restore,
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-acl",
                "--exit-on-error",
                "--single-transaction",
                "--dbname",
                details["database"],
                str(archive),
            ],
            env=environment,
            check=True,
        )
    print("Restore completed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="PondIQ PostgreSQL backup and restore")
    commands = parser.add_subparsers(dest="command", required=True)

    backup_parser = commands.add_parser("backup", help="Create and verify a custom-format backup")
    backup_parser.add_argument("--output", help="Output archive path (default: timestamped backups/ file)")
    backup_parser.add_argument(
        "--url-env",
        default="PONDIQ_BACKUP_DATABASE_URL",
        help="Environment variable containing a direct PostgreSQL URL",
    )

    restore_parser = commands.add_parser("restore", help="Restore into a separate target database")
    restore_parser.add_argument("--archive", required=True, help="Backup archive to restore")
    restore_parser.add_argument(
        "--url-env",
        default="PONDIQ_RESTORE_DATABASE_URL",
        help="Environment variable containing the target direct PostgreSQL URL",
    )
    restore_parser.add_argument(
        "--confirm-target",
        required=True,
        help="Must exactly match the target database name; restore replaces existing objects",
    )

    args = parser.parse_args()
    database_url = os.environ.get(args.url_env, "").strip()
    if not database_url:
        parser.error(f"Set {args.url_env} in this terminal; do not put database URLs in command arguments")

    try:
        if args.command == "backup":
            output = args.output
            if not output:
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                output = f"backups/pondiq-{timestamp}.dump"
            backup_database(database_url, output)
        else:
            restore_database(database_url, args.archive, args.confirm_target)
    except (FileNotFoundError, FileExistsError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"PostgreSQL backup operation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
