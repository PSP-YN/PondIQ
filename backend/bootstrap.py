"""One-time first-farm administrator bootstrap for production installations."""

from __future__ import annotations

import argparse
import getpass
import os
import secrets
from pathlib import Path

from backend.database import DEFAULT_DB_PATH, append_audit, hash_password, init_db, utc_now_iso


def bootstrap_first_admin(
    db_path: Path | str,
    farm_name: str,
    location: str,
    district: str,
    hatchery_type: str,
    username: str,
    display_name: str,
    password: str,
) -> tuple[str, str]:
    """Create the first farm and administrator only when the database is empty."""
    farm_name, location, district, hatchery_type = (
        value.strip() for value in (farm_name, location, district, hatchery_type)
    )
    username = username.strip().lower()
    display_name = display_name.strip()
    if any(not value or len(value) > 160 for value in (farm_name, location, district, hatchery_type)):
        raise ValueError("Farm details must be non-empty and at most 160 characters")
    if len(username) < 3 or len(username) > 80 or not username.replace("_", "").replace("-", "").isalnum():
        raise ValueError("Username must be 3–80 characters using letters, numbers, hyphens, or underscores")
    if len(display_name) < 2 or len(display_name) > 120:
        raise ValueError("Display name must be 2–120 characters")
    if len(password) < 12 or len(password) > 200:
        raise ValueError("Password must be 12–200 characters")

    conn = init_db(db_path, seed=False)
    try:
        if getattr(conn, "is_postgres", False):
            conn.execute("SELECT pg_advisory_xact_lock(?)", (7319042103,)).fetchone()
        else:
            conn.execute("BEGIN IMMEDIATE")
        farm_id = "farm-" + secrets.token_hex(12)
        user_id = "usr-" + secrets.token_hex(12)
        now = utc_now_iso()
        with conn:
            if conn.execute("SELECT 1 FROM farms LIMIT 1").fetchone():
                raise RuntimeError("Bootstrap refused: this database already contains a farm")
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise RuntimeError("Bootstrap refused: this database already contains a user")
            conn.execute(
                """
                INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (farm_id, farm_name, location, district, hatchery_type, now),
            )
            conn.execute(
                """
                INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
                VALUES (?, ?, ?, 'admin', ?, 1, ?)
                """,
                (user_id, username, display_name, hash_password(password), now),
            )
            conn.execute(
                "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, 'admin', ?)",
                (user_id, farm_id, now),
            )
            append_audit(
                conn,
                "INITIAL_ADMIN_CREATED",
                actor_name=display_name,
                actor_role="admin",
                summary="Initial farm administrator provisioned",
                details={"user_id": user_id, "farm_id": farm_id},
                farm_id=farm_id,
            )
        return farm_id, user_id
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the first PondIQ farm administrator")
    parser.add_argument(
        "--db",
        default=os.environ.get("DATABASE_URL") or os.environ.get("PONDIQ_DB_PATH", str(DEFAULT_DB_PATH)),
        help="PostgreSQL DATABASE_URL or local SQLite database path",
    )
    parser.add_argument("--farm-name", required=True)
    parser.add_argument("--location", required=True)
    parser.add_argument("--district", required=True)
    parser.add_argument("--hatchery-type", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--display-name", required=True)
    args = parser.parse_args()

    password = getpass.getpass("Initial administrator password (12+ characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        parser.error("Passwords do not match")
    farm_id, user_id = bootstrap_first_admin(
        args.db, args.farm_name, args.location, args.district,
        args.hatchery_type, args.username, args.display_name, password,
    )
    print(f"Initial administrator created: user={user_id}, farm={farm_id}")
    print("Store the credentials in your approved password manager. This bootstrap command cannot be used again on this database.")


if __name__ == "__main__":
    main()
