import tempfile
import unittest
from pathlib import Path

from backend.bootstrap import bootstrap_first_admin
from backend.server import PondIQApp


class TestProductionBootstrap(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "production.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_bootstrap_creates_only_first_farm_admin_without_demo_seed(self):
        farm_id, user_id = bootstrap_first_admin(
            self.db_path,
            "Production Hatchery",
            "Mysuru",
            "Mysuru",
            "Freshwater hatchery",
            "primary_admin",
            "Primary Administrator",
            "correct-horse-battery-staple",
        )
        app = PondIQApp(self.db_path, seed=False)
        try:
            self.assertEqual(app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0], 1)
            self.assertEqual(app.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)
            membership = app.conn.execute(
                "SELECT role FROM farm_memberships WHERE user_id = ? AND farm_id = ?",
                (user_id, farm_id),
            ).fetchone()
            self.assertEqual(membership["role"], "admin")
            login = app.login("primary_admin", "correct-horse-battery-staple")
            self.assertIsNotNone(login)
            self.assertEqual(login["user"]["farm_ids"], [farm_id])
            self.assertIsNotNone(
                app.conn.execute(
                    "SELECT id FROM audit_logs WHERE event_type = 'INITIAL_ADMIN_CREATED' AND farm_id = ?",
                    (farm_id,),
                ).fetchone()
            )
        finally:
            app.close()

    def test_bootstrap_refuses_nonempty_database_without_mutating_it(self):
        first = bootstrap_first_admin(
            self.db_path, "Farm", "Mysuru", "Mysuru", "Freshwater",
            "first_admin", "First Admin", "correct-horse-battery-staple",
        )
        with self.assertRaises(RuntimeError):
            bootstrap_first_admin(
                self.db_path, "Second Farm", "Mysuru", "Mysuru", "Freshwater",
                "second_admin", "Second Admin", "another-long-password",
            )
        app = PondIQApp(self.db_path, seed=False)
        try:
            self.assertEqual(app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0], 1)
            self.assertEqual(app.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)
        finally:
            app.close()

    def test_bootstrap_rejects_weak_password_before_creating_database(self):
        with self.assertRaises(ValueError):
            bootstrap_first_admin(
                self.db_path, "Farm", "Mysuru", "Mysuru", "Freshwater",
                "admin_user", "Admin User", "short",
            )
        self.assertFalse(self.db_path.exists())


if __name__ == "__main__":
    unittest.main()
