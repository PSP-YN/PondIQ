import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.database import init_db, utc_now_iso
from backend.server import PondIQApp


class TestSessionLifecycle(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "session-test.db"
        self.app = PondIQApp(self.db_path)

    def tearDown(self):
        self.app.close()
        self.temp_dir.cleanup()

    def test_login_creates_expiring_session(self):
        result = self.app.login("operator", "pondiq123")
        self.assertIsNotNone(result)
        token = result["token"]
        row = self.app.conn.execute(
            "SELECT created_at, expires_at FROM sessions WHERE token = ?", (hashlib.sha256(token.encode("utf-8")).hexdigest(),)
        ).fetchone()
        self.assertIsNotNone(row["expires_at"])
        self.assertGreater(row["expires_at"], row["created_at"])
        self.assertIsNotNone(self.app.authenticate_token(token))

    def test_bearer_token_is_hashed_at_rest(self):
        result = self.app.login("operator", "pondiq123")
        token = result["token"]
        stored = self.app.conn.execute("SELECT token FROM sessions").fetchone()["token"]
        self.assertNotEqual(stored, token)
        self.assertEqual(stored, hashlib.sha256(token.encode("utf-8")).hexdigest())
        self.assertIsNotNone(self.app.authenticate_token(token))

    def test_expired_session_is_rejected(self):
        result = self.app.login("operator", "pondiq123")
        token = result["token"]
        self.app.conn.execute(
            "UPDATE sessions SET expires_at = ? WHERE token = ?",
            ("2000-01-01T00:00:00+00:00", hashlib.sha256(token.encode("utf-8")).hexdigest()),
        )
        self.app.conn.commit()
        self.assertIsNone(self.app.authenticate_token(token))

    def test_login_and_logout_are_tenant_audited_without_secret_material(self):
        result = self.app.login("operator", "pondiq123")
        token = result["token"]
        events = self.app.conn.execute(
            "SELECT event_type, actor_user_id, summary, details_json FROM audit_logs "
            "WHERE actor_user_id = ? AND event_type = 'ACCOUNT_SESSION_CREATED'",
            (result["user"]["id"],),
        ).fetchall()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["summary"], "Authenticated session created")
        self.assertEqual(events[0]["actor_user_id"], result["user"]["id"])
        self.assertNotIn(token, events[0]["details_json"])
        self.assertNotIn("pondiq123", events[0]["details_json"])

        self.assertTrue(self.app.logout(token))
        self.assertIsNone(self.app.authenticate_token(token))
        revoked = self.app.conn.execute(
            "SELECT event_type, actor_user_id, details_json FROM audit_logs "
            "WHERE actor_user_id = ? AND event_type = 'ACCOUNT_SESSION_REVOKED'",
            (result["user"]["id"],),
        ).fetchall()
        self.assertEqual(len(revoked), 1)
        self.assertIn('"reason": "logout"', revoked[0]["details_json"])
        self.assertFalse(self.app.logout(token))

    def test_login_audit_failure_rolls_back_session_creation(self):
        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaisesRegex(RuntimeError, "audit unavailable"):
                self.app.login("operator", "pondiq123")
        session_count = self.app.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        event_count = self.app.conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE event_type = 'ACCOUNT_SESSION_CREATED'"
        ).fetchone()[0]
        self.assertEqual(session_count, 0)
        self.assertEqual(event_count, 0)

    def test_logout_audit_failure_rolls_back_session_revocation(self):
        result = self.app.login("operator", "pondiq123")
        token = result["token"]
        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaisesRegex(RuntimeError, "audit unavailable"):
                self.app.logout(token)
        self.assertIsNotNone(self.app.authenticate_token(token))
        event_count = self.app.conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE event_type = 'ACCOUNT_SESSION_REVOKED'"
        ).fetchone()[0]
        self.assertEqual(event_count, 0)

    def _multi_farm_operator(self):
        first = self.app.login("operator", "pondiq123")
        user_id = first["user"]["id"]
        second_farm_id = "farm-session-second"
        with self.app.lock, self.app.conn:
            self.app.conn.execute(
                """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (second_farm_id, "Second Session Farm", "Test", "Test District",
                 "Freshwater", utc_now_iso()),
            )
            self.app.conn.execute(
                "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, ?, ?)",
                (user_id, second_farm_id, "technician", utc_now_iso()),
            )
        second = self.app.login("operator", "pondiq123")
        active_membership = next(
            item for item in second["user"]["farm_roles"] if item["farm_id"] == "farm-mysuru-01"
        )
        user = dict(second["user"])
        user.update({"farm_id": "farm-mysuru-01", "role": active_membership["role"]})
        return user, first["token"], second["token"], user_id, second_farm_id

    def test_password_change_is_audited_in_every_farm_membership(self):
        user, current_token, other_token, user_id, second_farm_id = self._multi_farm_operator()
        new_password = "N3w-PondIQ-2026!"
        status, result = self.app.change_own_password(
            user, "pondiq123", new_password, current_token
        )
        self.assertEqual(status, 200, result)
        self.assertEqual(result["revoked_other_sessions"], 1)

        events = self.app.conn.execute(
            """SELECT farm_id, actor_role, details_json FROM audit_logs
               WHERE event_type = 'ACCOUNT_PASSWORD_CHANGED' AND actor_user_id = ?
               ORDER BY farm_id""",
            (user_id,),
        ).fetchall()
        self.assertEqual(
            [(event["farm_id"], event["actor_role"]) for event in events],
            [("farm-mysuru-01", "operator"), (second_farm_id, "technician")],
        )
        for event in events:
            details = json.loads(event["details_json"])
            self.assertEqual(details["revoked_other_sessions"], 1)
            self.assertNotIn(new_password, event["details_json"])
            self.assertNotIn(current_token, event["details_json"])
            self.assertNotIn(other_token, event["details_json"])

        sessions = {
            row["token"] for row in self.app.conn.execute(
                "SELECT token FROM sessions WHERE user_id = ?", (user_id,)
            ).fetchall()
        }
        self.assertIn(hashlib.sha256(current_token.encode()).hexdigest(), sessions)
        self.assertNotIn(hashlib.sha256(other_token.encode()).hexdigest(), sessions)
        self.assertIsNotNone(self.app.login("operator", new_password))
        self.assertIsNone(self.app.login("operator", "pondiq123"))

    def test_password_change_rolls_back_all_farm_audits_and_sessions_on_failure(self):
        user, current_token, other_token, user_id, _ = self._multi_farm_operator()
        new_password = "N3w-PondIQ-2026!"
        with patch(
            "backend.server.append_audit",
            side_effect=[None, RuntimeError("second tenant audit unavailable")],
        ):
            with self.assertRaisesRegex(RuntimeError, "second tenant audit unavailable"):
                self.app.change_own_password(user, "pondiq123", new_password, current_token)

        sessions = {
            row["token"] for row in self.app.conn.execute(
                "SELECT token FROM sessions WHERE user_id = ?", (user_id,)
            ).fetchall()
        }
        self.assertIn(hashlib.sha256(current_token.encode()).hexdigest(), sessions)
        self.assertIn(hashlib.sha256(other_token.encode()).hexdigest(), sessions)
        event_count = self.app.conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE event_type = 'ACCOUNT_PASSWORD_CHANGED' AND actor_user_id = ?",
            (user_id,),
        ).fetchone()[0]
        self.assertEqual(event_count, 0)
        self.assertIsNone(self.app.login("operator", new_password))
        self.assertIsNotNone(self.app.login("operator", "pondiq123"))

    def test_old_session_schema_is_migrated_and_old_sessions_expire(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        raw = sqlite3.connect(legacy_path)
        raw.execute(
            "CREATE TABLE sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        raw.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            ("legacy-token", "legacy-user", "2020-01-01T00:00:00+00:00"),
        )
        raw.commit()
        raw.close()

        conn = init_db(legacy_path, seed=False)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)")}
        self.assertIn("expires_at", columns)
        migrated = conn.execute(
            "SELECT expires_at FROM sessions WHERE token = ?", ("legacy-token",)
        ).fetchone()
        self.assertIsNotNone(migrated["expires_at"])
        self.assertGreater(migrated["expires_at"], "2020-01-01T00:00:00+00:00")
        self.assertLess(migrated["expires_at"], utc_now_iso())
        conn.close()


if __name__ == "__main__":
    unittest.main()
