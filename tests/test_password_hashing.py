import hashlib
import unittest

from backend.database import hash_password, verify_password


class TestPasswordHashing(unittest.TestCase):
    def test_hash_uses_unique_random_salt(self):
        first = hash_password("example-password")
        second = hash_password("example-password")
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("pbkdf2_sha256$"))

    def test_pbkdf2_hash_verifies_only_correct_password(self):
        encoded = hash_password("correct-horse-battery-staple")
        self.assertTrue(verify_password("correct-horse-battery-staple", encoded))
        self.assertFalse(verify_password("incorrect-password", encoded))

    def test_legacy_demo_hash_can_be_verified_for_migration(self):
        legacy = hashlib.sha256(b"pondiq-hatchery-salt:pondiq123").hexdigest()
        self.assertTrue(verify_password("pondiq123", legacy))
        self.assertFalse(verify_password("wrong", legacy))

    def test_malformed_pbkdf2_hash_is_rejected(self):
        self.assertFalse(verify_password("anything", "pbkdf2_sha256$invalid"))


if __name__ == "__main__":
    unittest.main()
