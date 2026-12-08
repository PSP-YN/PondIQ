"""Small DB-API compatibility adapter for the existing SQLite-oriented SQL layer.

The application keeps SQLite for local development and tests. Hosted deployments can
use PostgreSQL through this adapter while preserving the existing parameter and row
access conventions until the query layer is fully normalized.
"""
from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterator, Mapping
from typing import Any
from urllib.parse import parse_qs, urlsplit


class HybridRow(Mapping[str, Any]):
    """A mapping row that also supports SQLite-style positional indexing."""

    def __init__(self, columns: tuple[str, ...], values: tuple[Any, ...]) -> None:
        self._columns = columns
        self._values = values
        self._by_name: dict[str, Any] = {}
        for name, value in zip(columns, values):
            # sqlite3.Row resolves duplicate column labels to the first match.
            self._by_name.setdefault(name, value)

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return self._by_name[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._columns)

    def __len__(self) -> int:
        return len(self._columns)

    def keys(self):
        return self._columns


class PostgresCursor:
    def __init__(self, cursor: Any, lastrowid: int | None = None) -> None:
        self._cursor = cursor
        self.lastrowid = lastrowid

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    def _wrap(self, row: Any) -> HybridRow | None:
        if row is None:
            return None
        columns = tuple(column.name for column in self._cursor.description)
        return HybridRow(columns, tuple(row))

    def fetchone(self) -> HybridRow | None:
        return self._wrap(self._cursor.fetchone())

    def fetchall(self) -> list[HybridRow]:
        return [self._wrap(row) for row in self._cursor.fetchall()]


class PostgresConnection:
    """Expose the subset of sqlite3.Connection used by PondIQ."""

    is_postgres = True
    _SERIAL_ID_TABLES = {"alerts", "calibrations", "shift_handovers"}

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    @staticmethod
    def _translate(sql: str) -> tuple[str, bool]:
        statement = sql.strip().rstrip(";")
        ignore_conflicts = bool(
            re.match(r"^INSERT\s+OR\s+IGNORE\s+INTO\s+", statement, re.IGNORECASE)
        )
        if ignore_conflicts:
            statement = re.sub(
                r"^INSERT\s+OR\s+IGNORE\s+INTO\s+",
                "INSERT INTO ",
                statement,
                count=1,
                flags=re.IGNORECASE,
            )
            statement += " ON CONFLICT DO NOTHING"
        statement = re.sub(r"\?", "%s", statement)
        return statement, ignore_conflicts

    def execute(self, sql: str, parameters: Any = ()) -> PostgresCursor:
        statement, ignored = self._translate(sql)
        match = re.match(r"^INSERT\s+INTO\s+([a-z_][a-z0-9_]*)\b", statement, re.IGNORECASE)
        returns_id = bool(
            not ignored
            and match
            and match.group(1).lower() in self._SERIAL_ID_TABLES
            and " RETURNING " not in statement.upper()
        )
        if returns_id:
            statement += " RETURNING id"

        cursor = self._connection.cursor()
        cursor.execute(statement, parameters)
        lastrowid = None
        if returns_id:
            row = cursor.fetchone()
            if row is not None:
                lastrowid = int(row[0])
        return PostgresCursor(cursor, lastrowid)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "PostgresConnection":
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> bool:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False


def postgres_sslmode(database_url: str) -> str:
    """Require encrypted transport for remote PostgreSQL endpoints.

    Loopback connections retain libpq's local-development flexibility. Remote
    endpoints must explicitly use TLS; ``prefer`` is rejected because it can
    silently fall back to plaintext.
    """
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise ValueError("DATABASE_URL must identify a PostgreSQL host")
    configured = parse_qs(parsed.query, keep_blank_values=True).get("sslmode", [])
    if len(configured) > 1:
        raise ValueError("DATABASE_URL must contain at most one sslmode")
    hostname = parsed.hostname.lower().rstrip(".")
    try:
        loopback = ipaddress.ip_address(hostname.split("%", 1)[0]).is_loopback
    except ValueError:
        loopback = hostname == "localhost" or hostname.endswith(".localhost")
    mode = (configured[0].lower() if configured else ("prefer" if loopback else "require"))
    supported = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
    if mode not in supported:
        raise ValueError("DATABASE_URL contains an unsupported PostgreSQL sslmode")
    if not loopback and mode not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("Remote PostgreSQL connections must use TLS (sslmode=require or stronger)")
    return mode


def connect(database_url: str) -> PostgresConnection:
    """Open a PostgreSQL connection with mandatory TLS for remote hosts."""
    if not database_url.startswith(("postgres://", "postgresql://")):
        raise ValueError("DATABASE_URL must use postgres:// or postgresql://")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("PostgreSQL support requires the pinned psycopg dependency") from exc

    connection = psycopg.connect(
        database_url,
        sslmode=postgres_sslmode(database_url),
        connect_timeout=8,
        application_name="PondIQ",
    )
    return PostgresConnection(connection)
