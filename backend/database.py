"""PondIQ Layer 4: SQLite persistence, schema initialization, and hatchery seed data."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from backend.control_logic import (
    AERATOR_OFF_THRESHOLD,
    AERATOR_ON_THRESHOLD,
    evaluate_pond_control,
)

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "pondiq.db"

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": {
        "view_ponds",
        "view_alerts",
        "view_audit",
        "view_reports",
        "export_reports",
    },
    "farm_admin": {
        "view_ponds", "view_alerts", "ack_alert", "verify_recovery", "command_aerator",
        "record_readings", "configure_pond", "create_handover", "view_audit", "view_reports",
        "export_reports", "manage_users", "manage_devices", "view_devices", "manage_ponds",
    },
    "manager": {
        "view_ponds",
        "view_alerts",
        "ack_alert",
        "verify_recovery",
        "command_aerator",
        "record_readings",
        "configure_pond",
        "create_handover",
        "view_audit",
        "view_reports",
        "export_reports",
    },
    "operator": {
        "view_ponds",
        "view_alerts",
        "ack_alert",
        "verify_recovery",
        "command_aerator",
        "record_readings",
        "create_handover",
        "view_audit",
    },
    "technician": {
        "view_ponds",
        "view_alerts",
        "ack_alert",
        "calibrate_sensor",
        "manage_faults",
        "record_readings",
        "view_devices",
        "view_audit",
    },
    "admin": {
        "view_ponds",
        "view_alerts",
        "configure_pond",
        "manage_users",
        "manage_devices",
        "view_devices",
        "manage_ponds",
        "view_audit",
        "view_reports",
        "export_reports",
    },
    "integrator": {
        "view_ponds",
        "view_devices",
        "ingest_telemetry",
        "manage_devices",
        "view_audit",
    },
}


def utc_now_iso(offset_minutes: int = 0) -> str:
    dt = datetime.now(timezone.utc) + timedelta(minutes=offset_minutes)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a unique random salt."""
    iterations = 310_000
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256$" + str(iterations) + "$" + salt.hex() + "$" + digest.hex()


def hash_device_api_key(api_key: str) -> str:
    """Hash high-entropy device credentials before storing them."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def _table_columns(conn: Any, table: str) -> set[str]:
    """Return table columns for either SQLite or PostgreSQL."""
    if getattr(conn, "is_postgres", False):
        rows = conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = ?",
            (table,),
        ).fetchall()
        return {row["column_name"] for row in rows}
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def migrate_device_api_keys(conn: sqlite3.Connection) -> None:
    """Move legacy plaintext device keys into one-way hash storage."""
    columns = _table_columns(conn, "devices")
    if "api_key_hash" not in columns:
        conn.execute("ALTER TABLE devices ADD COLUMN api_key_hash TEXT")
    legacy_rows = conn.execute(
        "SELECT id, api_key FROM devices WHERE api_key IS NOT NULL AND api_key != ''"
    ).fetchall()
    for row in legacy_rows:
        conn.execute(
            "UPDATE devices SET api_key_hash = ?, api_key = '' WHERE id = ?",
            (hash_device_api_key(row["api_key"]), row["id"]),
        )


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify current PBKDF2 hashes and legacy demo hashes during migration."""
    if encoded_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iterations_text, salt_hex, digest_hex = encoded_hash.split("$", 3)
            iterations = int(iterations_text)
            if iterations < 100_000 or iterations > 2_000_000:
                return False
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(digest_hex)
            actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False

    # Legacy format used a fixed demo salt. Accept only to migrate existing local databases.
    legacy = hashlib.sha256(f"pondiq-hatchery-salt:{password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, encoded_hash)


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    database_path = str(db_path)
    if database_path.startswith(("postgres://", "postgresql://")):
        from backend.postgres import connect

        return connect(database_path)
    if database_path != ":memory:":
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA synchronous = FULL;")
    if database_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS farms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    district TEXT NOT NULL,
    hatchery_type TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

-- A user may belong to multiple farms. Membership is the tenant boundary;
-- global user roles are retained temporarily for backwards-compatible demo login.
CREATE TABLE IF NOT EXISTS farm_memberships (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    farm_id TEXT NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'operator',
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, farm_id)
);
CREATE INDEX IF NOT EXISTS idx_farm_memberships_farm ON farm_memberships(farm_id, user_id);

CREATE TABLE IF NOT EXISTS ponds (
    id TEXT PRIMARY KEY,
    farm_id TEXT NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    species TEXT NOT NULL,
    seed_batch_code TEXT NOT NULL,
    stocking_count INTEGER NOT NULL,
    biomass_kg REAL NOT NULL,
    volume_m3 REAL NOT NULL,
    on_threshold REAL NOT NULL DEFAULT 4.0,
    off_threshold REAL NOT NULL DEFAULT 5.2,
    mode TEXT NOT NULL DEFAULT 'AUTO',
    aerator_commanded INTEGER NOT NULL DEFAULT 0,
    aerator_feedback TEXT NOT NULL DEFAULT 'UNVERIFIED',
    aerator_kw REAL NOT NULL DEFAULT 1.5,
    runtime_hours REAL NOT NULL DEFAULT 0.0,
    energy_kwh REAL NOT NULL DEFAULT 0.0,
    current_do REAL,
    current_temp REAL,
    current_ph REAL,
    current_tds REAL,
    current_risk TEXT NOT NULL DEFAULT 'Normal',
    fault_active INTEGER NOT NULL DEFAULT 0,
    fault_reason TEXT,
    last_reading_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    hardware_id TEXT UNIQUE NOT NULL,
    device_type TEXT NOT NULL,
    protocol TEXT NOT NULL,
    firmware_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ONLINE',
    last_heartbeat TEXT,
    api_key TEXT NOT NULL DEFAULT '',
    api_key_hash TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calibrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    parameter TEXT NOT NULL,
    offset_value REAL NOT NULL,
    reference_value REAL NOT NULL,
    measured_value REAL NOT NULL,
    performed_by TEXT NOT NULL,
    notes TEXT,
    calibrated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    device_id TEXT,
    do_mg_l REAL,
    temp_c REAL,
    ph REAL,
    tds_ppm REAL,
    ec_us_cm REAL,
    valid INTEGER NOT NULL,
    validation_reason TEXT,
    risk_status TEXT NOT NULL,
    aerator_commanded INTEGER NOT NULL,
    aerator_feedback TEXT NOT NULL,
    source TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_readings_pond_time ON readings(pond_id, recorded_at DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN',
    do_at_trigger REAL,
    triggered_at TEXT NOT NULL,
    acknowledged_by TEXT,
    acknowledged_at TEXT,
    ack_note TEXT,
    resolved_by TEXT,
    resolved_at TEXT,
    recovery_do REAL,
    recovery_note TEXT
);

CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status, triggered_at DESC);

CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    requested_by TEXT NOT NULL,
    mode TEXT NOT NULL,
    target_state INTEGER NOT NULL,
    feedback_state TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    confirmed_at TEXT
);

CREATE TABLE IF NOT EXISTS shift_handovers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id TEXT NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    shift_name TEXT NOT NULL,
    outgoing_user TEXT NOT NULL,
    incoming_user TEXT NOT NULL,
    priority_ponds TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id TEXT REFERENCES farms(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    pond_id TEXT,
    actor_name TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    summary TEXT NOT NULL,
    details_json TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(created_at DESC);
"""


def _execute_sql_script(conn: sqlite3.Connection, script: str) -> None:
    """Execute a SQL script statement-by-statement without implicit commits."""
    if getattr(conn, "is_postgres", False):
        postgres_script = script.replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"
        )
        postgres_script = re.sub(r"\bREAL\b", "DOUBLE PRECISION", postgres_script)
        for statement in postgres_script.split(";"):
            if statement.strip():
                conn.execute(statement)
        return
    pending = ""
    for line in script.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            statement = pending.strip()
            if statement:
                conn.execute(statement)
            pending = ""
    if pending.strip():
        raise sqlite3.ProgrammingError("Incomplete SQL statement in schema definition")


def _migration_1_baseline(conn: sqlite3.Connection) -> None:
    """Create the baseline schema and upgrade databases from the pre-versioned layout."""
    _execute_sql_script(conn, SCHEMA_SQL)

    session_columns = _table_columns(conn, "sessions")
    if "expires_at" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN expires_at TEXT")
        conn.execute(
            "UPDATE sessions SET expires_at = ? WHERE expires_at IS NULL",
            (utc_now_iso(-720),),
        )

    audit_columns = _table_columns(conn, "audit_logs")
    if "farm_id" not in audit_columns:
        conn.execute("ALTER TABLE audit_logs ADD COLUMN farm_id TEXT REFERENCES farms(id)")
    conn.execute(
        """
        UPDATE audit_logs
        SET farm_id = (SELECT farm_id FROM ponds WHERE ponds.id = audit_logs.pond_id)
        WHERE farm_id IS NULL AND pond_id IS NOT NULL
        """
    )

    membership_columns = _table_columns(conn, "farm_memberships")
    if "role" not in membership_columns:
        conn.execute("ALTER TABLE farm_memberships ADD COLUMN role TEXT NOT NULL DEFAULT 'operator'")

    # Backfill only the original demo farm; preserve each user's existing demo role.
    if conn.execute("SELECT 1 FROM farms WHERE id = 'farm-mysuru-01'").fetchone():
        conn.execute(
            """
            INSERT OR IGNORE INTO farm_memberships (user_id, farm_id, role, created_at)
            SELECT id, 'farm-mysuru-01', role, ? FROM users
            """,
            (utc_now_iso(),),
        )
        conn.execute(
            """
            UPDATE farm_memberships SET role = (
                SELECT users.role FROM users WHERE users.id = farm_memberships.user_id
            )
            WHERE farm_id = 'farm-mysuru-01'
              AND role = 'operator'
              AND user_id IN (SELECT id FROM users WHERE role != 'operator')
            """
        )

    migrate_device_api_keys(conn)

    # A software command is not independent proof of physical actuation.
    for table, column in (
        ("ponds", "aerator_feedback"),
        ("readings", "aerator_feedback"),
        ("commands", "feedback_state"),
    ):
        conn.execute(
            f"UPDATE {table} SET {column} = 'UNVERIFIED' "
            f"WHERE {column} IN ('CONFIRMED_ON', 'CONFIRMED_OFF')"
        )
    conn.execute("UPDATE commands SET confirmed_at = NULL WHERE feedback_state = 'UNVERIFIED'")


def _migration_2_unverified_actuator_feedback(conn: sqlite3.Connection) -> None:
    """Remove legacy claims of physical confirmation without independent feedback."""
    for table, column in (
        ("ponds", "aerator_feedback"),
        ("readings", "aerator_feedback"),
        ("commands", "feedback_state"),
    ):
        conn.execute(
            f"UPDATE {table} SET {column} = 'UNVERIFIED' "
            f"WHERE {column} IN ('CONFIRMED_ON', 'CONFIRMED_OFF')"
        )
    conn.execute("UPDATE commands SET confirmed_at = NULL WHERE feedback_state = 'UNVERIFIED'")


def _migration_3_reading_provenance(conn: sqlite3.Connection) -> None:
    """Add measurement provenance and idempotency fields without rewriting history."""
    columns = _table_columns(conn, "readings")
    additions = {
        "observed_at": "TEXT",
        "received_at": "TEXT",
        "observed_at_source": "TEXT",
        "measurement_unit": "TEXT",
        "quality_status": "TEXT",
        "quality_flags": "TEXT",
        "calibration_status": "TEXT",
        "sequence_id": "TEXT",
        "payload_sha256": "TEXT",
    }
    for name, definition in additions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE readings ADD COLUMN {name} {definition}")
    conn.execute("""
        UPDATE readings SET
            observed_at = COALESCE(observed_at, recorded_at),
            received_at = COALESCE(received_at, recorded_at),
            observed_at_source = COALESCE(observed_at_source, 'LEGACY_RECEIVED_TIME'),
            measurement_unit = COALESCE(measurement_unit, 'mg/L'),
            quality_status = COALESCE(quality_status, CASE WHEN valid = 1 THEN 'LIVE_UNVERIFIED' ELSE 'INVALID' END),
            quality_flags = COALESCE(quality_flags, CASE WHEN validation_reason IS NULL THEN '[]' ELSE '[]' END),
            calibration_status = COALESCE(calibration_status, 'UNKNOWN')
    """)
    # NULL sequence IDs remain repeatable; a supplied device sequence is unique.
    conn.execute(
        "UPDATE readings SET quality_status = 'SYNTHETIC', calibration_status = 'SYNTHETIC', "
        "quality_flags = ? WHERE device_id LIKE ? AND source = ?",
        ('["SYNTHETIC_SEED_DATA"]', "dev-esp32-0%", "EDGE_ESP32"),
    )
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_readings_device_sequence ON readings(device_id, sequence_id)")


def _migration_4_sensor_identity_and_calibration_evidence(conn: sqlite3.Connection) -> None:
    """Persist vendor-neutral sensor identity and evidence-backed calibration metadata."""
    device_columns = _table_columns(conn, "devices")
    device_additions = {
        "sensor_vendor": "TEXT",
        "sensor_model": "TEXT",
        "sensor_serial": "TEXT",
        "sensor_interface": "TEXT",
    }
    for name, definition in device_additions.items():
        if name not in device_columns:
            conn.execute(f"ALTER TABLE devices ADD COLUMN {name} {definition}")

    calibration_columns = _table_columns(conn, "calibrations")
    calibration_additions = {
        "method": "TEXT",
        "reference_instrument_id": "TEXT",
        "uncertainty_mg_l": "REAL",
        "temperature_c": "REAL",
        "expires_at": "TEXT",
        "evidence_ref": "TEXT",
        "verification_status": "TEXT NOT NULL DEFAULT 'RECORDED_UNVERIFIED'",
    }
    for name, definition in calibration_additions.items():
        if name not in calibration_columns:
            conn.execute(f"ALTER TABLE calibrations ADD COLUMN {name} {definition}")
    # Demo fixtures are not field evidence and must never appear as verified calibration.
    conn.execute(
        "UPDATE calibrations SET verification_status = 'SYNTHETIC' WHERE device_id LIKE ?",
        ("dev-esp32-0%",),
    )


def _migration_5_reading_salinity(conn: sqlite3.Connection) -> None:
    """Persist site salinity context for oxygen readings without rewriting history."""
    columns = _table_columns(conn, "readings")
    if "salinity_ppt" not in columns:
        conn.execute("ALTER TABLE readings ADD COLUMN salinity_ppt REAL")


def _migration_6_audit_actor_identity(conn: sqlite3.Connection) -> None:
    """Add explicit human/device actor identifiers without guessing historical identity."""
    columns = _table_columns(conn, "audit_logs")
    if "actor_user_id" not in columns:
        conn.execute("ALTER TABLE audit_logs ADD COLUMN actor_user_id TEXT")
    if "actor_device_id" not in columns:
        conn.execute("ALTER TABLE audit_logs ADD COLUMN actor_device_id TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_actor_user ON audit_logs(actor_user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_actor_device ON audit_logs(actor_device_id)")


def _migration_7_mfa_persistence(conn: sqlite3.Connection) -> None:
    """Add isolated MFA factors, pre-auth challenges, and one-time recovery hashes."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_mfa (
            user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            secret_ciphertext TEXT,
            secret_key_version TEXT,
            pending_secret_ciphertext TEXT,
            pending_secret_key_version TEXT,
            pending_expires_at TEXT,
            enabled_at TEXT,
            last_totp_step BIGINT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            CHECK (
                (secret_ciphertext IS NULL AND secret_key_version IS NULL)
                OR (secret_ciphertext IS NOT NULL AND secret_key_version IS NOT NULL)
            ),
            CHECK (
                (pending_secret_ciphertext IS NULL AND pending_secret_key_version IS NULL)
                OR (pending_secret_ciphertext IS NOT NULL AND pending_secret_key_version IS NOT NULL)
            )
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_challenges (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            consumed_at TEXT,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            CHECK (failed_attempts >= 0)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_auth_challenges_user_expiry "
        "ON auth_challenges(user_id, expires_at)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mfa_recovery_codes (
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            code_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            used_at TEXT,
            PRIMARY KEY (user_id, code_hash)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_mfa_recovery_codes_user_unused "
        "ON mfa_recovery_codes(user_id, used_at)"
    )


def _migration_8_operator_workflows_and_pilot_enquiries(conn: sqlite3.Connection) -> None:
    """Add provenance for operator-entered observations and consent-based pilot enquiries."""
    columns = _table_columns(conn, "readings")
    additions = {
        "measurement_method": "TEXT NOT NULL DEFAULT 'UNSPECIFIED'",
        "recorded_by_user_id": "TEXT REFERENCES users(id)",
        "measurement_note": "TEXT",
    }
    for name, definition in additions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE readings ADD COLUMN {name} {definition}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_readings_recorded_by_user "
        "ON readings(recorded_by_user_id, recorded_at DESC)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pilot_enquiries (
            id TEXT PRIMARY KEY,
            contact_name TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            preferred_contact TEXT NOT NULL,
            district TEXT NOT NULL,
            farm_type TEXT NOT NULL,
            pond_count INTEGER NOT NULL,
            biggest_challenge TEXT NOT NULL,
            notes TEXT,
            consent_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'NEW',
            deletion_token_hash TEXT NOT NULL UNIQUE,
            CHECK (length(contact_name) BETWEEN 2 AND 120),
            CHECK ((phone IS NOT NULL AND phone != '') OR (email IS NOT NULL AND email != '')),
            CHECK (pond_count BETWEEN 1 AND 250),
            CHECK (status IN ('NEW', 'CONTACTED', 'QUALIFIED', 'DECLINED'))
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_pilot_enquiries_status_created "
        "ON pilot_enquiries(status, created_at DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_pilot_enquiries_district "
        "ON pilot_enquiries(district, created_at DESC)"
    )


# Ordered, append-only migration registry. Never edit an already released migration;
# add the next integer version with its own tested upgrade function instead.
MIGRATIONS: tuple[tuple[int, str, Any], ...] = (
    (1, "Baseline schema and legacy data upgrades", _migration_1_baseline),
    (2, "Downgrade unverified actuator feedback claims", _migration_2_unverified_actuator_feedback),
    (3, "Add immutable-reading provenance and device sequence idempotency", _migration_3_reading_provenance),
    (4, "Add sensor identity and calibration evidence provenance", _migration_4_sensor_identity_and_calibration_evidence),
    (5, "Persist salinity context on sensor readings", _migration_5_reading_salinity),
    (6, "Add explicit human and device audit actor identifiers", _migration_6_audit_actor_identity),
    (7, "Add MFA factor, pre-auth challenge, and recovery-code persistence", _migration_7_mfa_persistence),
    (8, "Add manual-reading provenance and consent-based pilot enquiries", _migration_8_operator_workflows_and_pilot_enquiries),
)
SCHEMA_VERSION = MIGRATIONS[-1][0]


def _init_postgres_db(database_url: str, seed: bool = True) -> Any:
    """Apply ordered migrations and seed data under PostgreSQL advisory locks."""
    conn = get_connection(database_url)
    try:
        conn.execute("SELECT pg_advisory_xact_lock(?)", (7319042101,))
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        recorded_versions = [
            int(row["version"])
            for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        ]
        current_version = recorded_versions[-1] if recorded_versions else 0
        if recorded_versions != list(range(1, current_version + 1)):
            raise RuntimeError("PostgreSQL migration history is inconsistent")
        if current_version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {current_version} is newer than this application "
                f"(maximum {SCHEMA_VERSION}); refusing to start"
            )
        for version, description, apply in MIGRATIONS:
            if version <= current_version:
                continue
            apply(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
                (version, description, utc_now_iso()),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise

    if seed:
        try:
            conn.execute("SELECT pg_advisory_xact_lock(?)", (7319042102,))
            existing_farm = conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
            if existing_farm == 0:
                seed_demo_data(conn)
            conn.commit()
        except Exception:
            conn.rollback()
            conn.close()
            raise
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed: bool = True) -> sqlite3.Connection:
    """Apply every pending ordered migration atomically, then optionally seed an empty DB."""
    if str(db_path).startswith(("postgres://", "postgresql://")):
        return _init_postgres_db(str(db_path), seed=seed)
    conn = get_connection(db_path)
    try:
        # Acquire the SQLite write reservation before reading user_version.
        # Otherwise concurrent processes can both observe the old version
        # before one migrates, causing the second to replay completed DDL.
        conn.execute("BEGIN IMMEDIATE")
        current_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if current_version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {current_version} is newer than this application "
                f"supports (maximum {SCHEMA_VERSION}); refusing to start"
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        recorded = {
            int(row["version"])
            for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        for version, description, apply in MIGRATIONS:
            if version <= current_version:
                if version not in recorded:
                    raise RuntimeError(
                        f"Database migration history is inconsistent: version {version} "
                        "is set in PRAGMA user_version but missing from schema_migrations"
                    )
                continue
            apply(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
                (version, description, utc_now_iso()),
            )
            conn.execute(f"PRAGMA user_version = {version}")
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise

    if seed:
        try:
            # Serialize the empty-database check and seed insert as one unit so
            # concurrent development workers cannot both seed the demo records.
            conn.execute("BEGIN IMMEDIATE")
            existing_farm = conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
            if existing_farm == 0:
                seed_demo_data(conn)
            conn.commit()
        except Exception:
            conn.rollback()
            conn.close()
            raise

    return conn


def append_audit(
    conn: sqlite3.Connection,
    event_type: str,
    actor_name: str,
    actor_role: str,
    summary: str,
    pond_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
    created_at: Optional[str] = None,
    farm_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    actor_device_id: Optional[str] = None,
) -> None:
    if actor_user_id is not None and actor_device_id is not None:
        raise ValueError("An audit event cannot have both a user and device actor")
    if pond_id is None and farm_id is None:
        raise ValueError("Audit events must be associated with a farm or a farm-owned pond")

    if pond_id is not None:
        pond = conn.execute("SELECT farm_id FROM ponds WHERE id = ?", (pond_id,)).fetchone()
        if pond is None:
            raise ValueError(f"Cannot audit event for unknown pond: {pond_id}")
        pond_farm_id = pond["farm_id"]
        if farm_id is not None and farm_id != pond_farm_id:
            raise ValueError("Audit event farm_id does not match the pond's farm")
        farm_id = pond_farm_id

    farm = conn.execute("SELECT 1 FROM farms WHERE id = ?", (farm_id,)).fetchone()
    if farm is None:
        raise ValueError(f"Cannot audit event for unknown farm: {farm_id}")

    if actor_user_id is not None:
        actor_membership = conn.execute(
            "SELECT 1 FROM farm_memberships WHERE user_id = ? AND farm_id = ?",
            (actor_user_id, farm_id),
        ).fetchone()
        if actor_membership is None:
            raise ValueError("Audit user actor must be a member of the event farm")
    if actor_device_id is not None:
        actor_device = conn.execute(
            """SELECT 1 FROM devices d JOIN ponds p ON p.id = d.pond_id
               WHERE d.id = ? AND p.farm_id = ?""",
            (actor_device_id, farm_id),
        ).fetchone()
        if actor_device is None:
            raise ValueError("Audit device actor must belong to the event farm")

    conn.execute(
        """
        INSERT INTO audit_logs (
            farm_id, event_type, pond_id, actor_name, actor_role, summary,
            details_json, created_at, actor_user_id, actor_device_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            farm_id,
            event_type,
            pond_id,
            actor_name,
            actor_role,
            summary,
            json.dumps(details or {}),
            created_at or utc_now_iso(),
            actor_user_id,
            actor_device_id,
        ),
    )


def seed_demo_data(conn: sqlite3.Connection) -> None:
    """Populate realistic Mysuru freshwater hatchery seed data across all layers."""
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "farm-mysuru-01",
            "Kabini Freshwater Seed & Hatchery Unit",
            "Nanjangud Road, Mysuru",
            "Mysuru, Karnataka",
            "Freshwater Carp & Tilapia Hatchery",
            utc_now_iso(-1440),
        ),
    )

    users = [
        ("usr-owner", "owner", "Raghavendra Rao", "owner", "pondiq123"),
        ("usr-farm-admin", "farm_admin", "Prakash Gowda", "farm_admin", "pondiq123"),
        ("usr-manager", "manager", "Meenakshi Devi", "manager", "pondiq123"),
        ("usr-operator", "operator", "Karthik Gowda", "operator", "pondiq123"),
        ("usr-tech", "technician", "Suresh Babu", "technician", "pondiq123"),
        ("usr-admin", "admin", "Ananya Kulkarni", "admin", "pondiq123"),
        ("usr-integrator", "integrator", "Vikram Shetty", "integrator", "pondiq123"),
    ]
    for uid, uname, dname, role, pwd in users:
        conn.execute(
            """
            INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (uid, uname, dname, role, hash_password(pwd), utc_now_iso(-1440)),
        )
        conn.execute(
            "INSERT OR IGNORE INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, 'farm-mysuru-01', ?, ?)",
            (uid, role, utc_now_iso()),
        )

    # 5 representative ponds showing Normal, Warning, Critical, Sensor Fault, and Normal states
    ponds_seed = [
        {
            "id": "pond-01",
            "code": "P-01",
            "name": "Broodstock Alpha",
            "species": "Catla (Catla catla)",
            "seed_batch_code": "MY-CAT-2611-A",
            "stocking_count": 4200,
            "biomass_kg": 480.0,
            "volume_m3": 320.0,
            "do": 5.85,
            "temp": 27.4,
            "ph": 7.5,
            "tds": 340.0,
            "prev_on": False,
            "mode": "AUTO",
            "fault": False,
            "kw": 1.5,
            "runtime": 4.2,
        },
        {
            "id": "pond-02",
            "code": "P-02",
            "name": "Nursery Tank 02",
            "species": "Rohu (Labeo rohita)",
            "seed_batch_code": "MY-ROH-2611-B",
            "stocking_count": 28000,
            "biomass_kg": 195.0,
            "volume_m3": 180.0,
            "do": 3.72,
            "temp": 28.6,
            "ph": 7.2,
            "tds": 410.0,
            "prev_on": True,
            "mode": "AUTO",
            "fault": False,
            "kw": 1.1,
            "runtime": 7.8,
        },
        {
            "id": "pond-03",
            "code": "P-03",
            "name": "Rearing Pond 03",
            "species": "GIFT Tilapia",
            "seed_batch_code": "MY-TIL-2611-C",
            "stocking_count": 18500,
            "biomass_kg": 610.0,
            "volume_m3": 290.0,
            "do": 2.68,
            "temp": 29.8,
            "ph": 6.9,
            "tds": 485.0,
            "prev_on": True,
            "mode": "AUTO",
            "fault": False,
            "kw": 2.2,
            "runtime": 11.4,
        },
        {
            "id": "pond-04",
            "code": "P-04",
            "name": "Fry Conditioning 04",
            "species": "Mrigal (Cirrhinus mrigala)",
            "seed_batch_code": "MY-MRI-2611-D",
            "stocking_count": 45000,
            "biomass_kg": 110.0,
            "volume_m3": 140.0,
            "do": None,
            "temp": 27.9,
            "ph": 7.4,
            "tds": 365.0,
            "prev_on": True,
            "mode": "AUTO",
            "fault": True,
            "kw": 1.1,
            "runtime": 6.5,
        },
        {
            "id": "pond-05",
            "code": "P-05",
            "name": "Fingerling Grow-out 05",
            "species": "Common Carp",
            "seed_batch_code": "MY-CRP-2611-E",
            "stocking_count": 12000,
            "biomass_kg": 340.0,
            "volume_m3": 260.0,
            "do": 6.24,
            "temp": 26.8,
            "ph": 7.6,
            "tds": 310.0,
            "prev_on": False,
            "mode": "AUTO",
            "fault": False,
            "kw": 1.5,
            "runtime": 3.6,
        },
    ]

    for idx, p in enumerate(ponds_seed, start=1):
        decision = evaluate_pond_control(
            do_mg_l=p["do"],
            previous_aerator_on=p["prev_on"],
            mode=p["mode"],
            temp_c=p["temp"],
            ph=p["ph"],
            tds_ppm=p["tds"],
            fault_injected=p["fault"],
        )
        feedback = "UNVERIFIED"  # Seed data has no independent actuator feedback.
        energy = round(p["runtime"] * p["kw"], 2)
        conn.execute(
            """
            INSERT INTO ponds (
                id, farm_id, code, name, species, seed_batch_code, stocking_count,
                biomass_kg, volume_m3, on_threshold, off_threshold, mode,
                aerator_commanded, aerator_feedback, aerator_kw, runtime_hours,
                energy_kwh, current_do, current_temp, current_ph, current_tds,
                current_risk, fault_active, fault_reason, last_reading_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["id"],
                "farm-mysuru-01",
                p["code"],
                p["name"],
                p["species"],
                p["seed_batch_code"],
                p["stocking_count"],
                p["biomass_kg"],
                p["volume_m3"],
                AERATOR_ON_THRESHOLD,
                AERATOR_OFF_THRESHOLD,
                p["mode"],
                1 if decision.aerator_command else 0,
                feedback,
                p["kw"],
                p["runtime"],
                energy,
                p["do"],
                p["temp"],
                p["ph"],
                p["tds"],
                decision.risk_status,
                1 if p["fault"] else 0,
                decision.validation.reason,
                now,
                now,
            ),
        )

        device_id = f"dev-esp32-0{idx}"
        conn.execute(
            """
            INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol, firmware_version, status, last_heartbeat, api_key, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                device_id,
                p["id"],
                f"PONDIQ-ESP32-0{idx}",
                "ESP32-S3 Edge Controller + Optical DO Bridge",
                "HTTP-JSON / RS485-Modbus",
                "v1.4.2-poc",
                "FAULT" if p["fault"] else "ONLINE",
                utc_now_iso(-12 if p["fault"] else 0),
                f"pk_live_pond0{idx}_{secrets.token_hex(4)}",
                utc_now_iso(-1440),
            ),
        )

        # Seed 10 historical readings per pond for clean sparklines & trends
        base_do = p["do"] if p["do"] is not None else 4.8
        for step in range(10):
            t_offset = -(9 - step) * 15
            if p["fault"] and step == 9:
                step_do = None
                valid_flag = 0
                val_reason = "DO_MISSING, FAULT_INJECTED"
                risk_step = "Fault"
            else:
                drift = (9 - step) * (0.14 if base_do < 4.5 else -0.04)
                step_do = round(max(1.8, min(8.5, base_do + drift)), 2)
                valid_flag = 1
                val_reason = None
                risk_step = (
                    "Critical"
                    if step_do < 3.0
                    else ("Warning" if step_do < 4.5 else "Normal")
                )
            conn.execute(
                """
                INSERT INTO readings (
                    pond_id, device_id, do_mg_l, temp_c, ph, tds_ppm, ec_us_cm,
                    valid, validation_reason, risk_status, aerator_commanded,
                    aerator_feedback, source, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    p["id"],
                    device_id,
                    step_do,
                    round(p["temp"] - (9 - step) * 0.05, 2),
                    p["ph"],
                    p["tds"],
                    round(p["tds"] * 1.54, 1),
                    valid_flag,
                    val_reason,
                    risk_step,
                    1 if decision.aerator_command else 0,
                    feedback,
                    "EDGE_ESP32",
                    utc_now_iso(t_offset),
                ),
            )

        conn.execute(
            """
            INSERT INTO calibrations (
                device_id, pond_id, parameter, offset_value, reference_value, measured_value,
                performed_by, notes, calibrated_at, verification_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNTHETIC')
            """,
            (
                device_id,
                p["id"],
                "DO (mg/L)",
                0.08,
                8.20,
                8.12,
                "Suresh Babu",
                "Zero-oxygen sodium sulfite + 100% air-saturated water two-point check",
                utc_now_iso(-720),
            ),
        )

    # Seed realistic open/acknowledged alerts for Pond 02, Pond 03, Pond 04
    conn.execute(
        """
        INSERT INTO alerts (pond_id, severity, title, message, status, do_at_trigger, triggered_at)
        VALUES (?, ?, ?, ?, 'OPEN', ?, ?)
        """,
        (
            "pond-03",
            "Critical",
            "Critically low DO in Rearing Pond 03",
            "Dissolved oxygen dropped to 2.68 mg/L (< 3.0 mg/L). Auto-controller requested Aerator ON; verify paddlewheel flow.",
            2.68,
            utc_now_iso(-8),
        ),
    )
    conn.execute(
        """
        INSERT INTO alerts (pond_id, severity, title, message, status, do_at_trigger, triggered_at, acknowledged_by, acknowledged_at, ack_note)
        VALUES (?, ?, ?, ?, 'ACKNOWLEDGED', ?, ?, ?, ?, ?)
        """,
        (
            "pond-02",
            "Warning",
            "DO declining in Nursery Tank 02",
            "Dissolved oxygen at 3.72 mg/L (< 4.0 mg/L ON threshold). Aerator active; monitoring recovery.",
            3.72,
            utc_now_iso(-24),
            "Karthik Gowda",
            utc_now_iso(-18),
            "Checked blower air stone pressure; aerator command was ON (physical state not verified).",
        ),
    )
    conn.execute(
        """
        INSERT INTO alerts (pond_id, severity, title, message, status, do_at_trigger, triggered_at)
        VALUES (?, ?, ?, ?, 'OPEN', NULL, ?)
        """,
        (
            "pond-04",
            "Fault",
            "Sensor fault interlock active in Fry Conditioning 04",
            "DO reading missing/fault injected. Safety interlock inhibited auto-OFF and held aerator ON.",
            utc_now_iso(-12),
        ),
    )

    conn.execute(
        """
        INSERT INTO commands (pond_id, requested_by, mode, target_state, feedback_state, reason, created_at, confirmed_at)
        VALUES (?, ?, 'AUTO', 1, 'UNVERIFIED', ?, ?, NULL)
        """,
        (
            "pond-03",
            "Edge Hysteresis Controller",
            "DO 2.68 mg/L < 4.0 mg/L ON threshold -> Request Aerator ON",
            utc_now_iso(-8),
        ),
    )

    conn.execute(
        """
        INSERT INTO shift_handovers (farm_id, shift_name, outgoing_user, incoming_user, priority_ponds, summary, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "farm-mysuru-01",
            "Night -> Early Morning (05:00 IST)",
            "Karthik Gowda",
            "Meenakshi Devi",
            "Pond 03 (Critical DO), Pond 04 (Sensor Fault)",
            "Pond 03 aerator ON command recorded at 04:50; DO trend is synthetic. Pond 04 DO probe flagged for technician inspection — safety interlock holding the prior command.",
            utc_now_iso(-15),
        ),
    )

    append_audit(
        conn,
        "SYSTEM_SEED",
        "Ananya Kulkarni",
        "admin",
        "Initialized Kabini Freshwater Seed & Hatchery Unit with 5 ponds and edge controllers",
        details={"ponds": 5, "farm_id": "farm-mysuru-01"},
        created_at=utc_now_iso(-30),
        farm_id="farm-mysuru-01",
    )
    append_audit(
        conn,
        "ALERT_TRIGGERED",
        "Edge Hysteresis Controller",
        "integrator",
        "Critical DO alert raised for Rearing Pond 03 (synthetic 2.68 mg/L); aerator ON command recorded, physical state unverified",
        pond_id="pond-03",
        details={"do_mg_l": 2.68, "aerator_command": "ON", "physical_feedback": "UNVERIFIED"},
        created_at=utc_now_iso(-8),
    )
    append_audit(
        conn,
        "FAULT_INTERLOCK_HOLD",
        "Edge Safety Interlock",
        "integrator",
        "Sensor fault on Fry Conditioning 04: auto-OFF inhibited, aerator held ON",
        pond_id="pond-04",
        details={"reason": "DO_MISSING, FAULT_INJECTED", "held_state": "ON"},
        created_at=utc_now_iso(-12),
    )

    # Demo seed readings are synthetic by construction; never label them as live telemetry.
    conn.execute(
        "UPDATE readings SET quality_status = 'SYNTHETIC', calibration_status = 'SYNTHETIC', "
        "quality_flags = ? WHERE device_id LIKE ? AND source = ?",
        ('["SYNTHETIC_SEED_DATA"]', "dev-esp32-0%", "EDGE_ESP32"),
    )

    conn.commit()
