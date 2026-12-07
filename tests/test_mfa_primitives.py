import unittest
from urllib.parse import parse_qs, urlparse

from backend.mfa import (
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_code,
    MFAKeyring,
    provisioning_uri,
    totp_at,
    verify_recovery_code,
    verify_totp,
)


class TestTOTPPrimitives(unittest.TestCase):
    # RFC 6238 Appendix B SHA-1 test vectors (8-digit mode).
    def test_rfc6238_sha1_vectors(self):
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        expected = {
            59: "94287082",
            1111111109: "07081804",
            1111111111: "14050471",
            1234567890: "89005924",
            2000000000: "69279037",
            20000000000: "65353130",
        }
        for timestamp, code in expected.items():
            self.assertEqual(totp_at(secret, timestamp, digits=8), code)

    def test_generated_secret_and_six_digit_verification(self):
        secret = generate_totp_secret()
        self.assertGreaterEqual(len(secret), 32)
        code = totp_at(secret, 1_800_000_000)
        self.assertEqual(len(code), 6)
        self.assertEqual(verify_totp(secret, code, now=1_800_000_000), 60_000_000)

    def test_window_and_replay_counter(self):
        secret = generate_totp_secret()
        now = 1_800_000_000
        code = totp_at(secret, now - 30)
        self.assertIsNotNone(verify_totp(secret, code, now=now, window=1))
        self.assertIsNone(verify_totp(secret, code, now=now, window=1, after_step=(now // 30) - 1))
        self.assertIsNone(verify_totp(secret, "12x456", now=now))
        self.assertIsNone(verify_totp(secret, "12345", now=now))

    def test_invalid_secret_and_window_are_rejected(self):
        with self.assertRaises(ValueError):
            generate_totp_secret(8)
        with self.assertRaises(ValueError):
            totp_at("not-a-secret", 100)
        with self.assertRaises(ValueError):
            verify_totp(generate_totp_secret(), "123456", now=100, window=3)

    def test_provisioning_uri_is_validated_and_encoded(self):
        secret = generate_totp_secret()
        uri = provisioning_uri(secret, "operator+pond@example.test")
        parsed = urlparse(uri)
        self.assertEqual(parsed.scheme, "otpauth")
        self.assertEqual(parsed.netloc, "totp")
        params = parse_qs(parsed.query)
        self.assertEqual(params["secret"], [secret])
        self.assertEqual(params["issuer"], ["PondIQ"])
        self.assertEqual(params["digits"], ["6"])


class TestRecoveryCodePrimitives(unittest.TestCase):
    def test_codes_are_random_and_hashes_verify_only_matching_code(self):
        codes = generate_recovery_codes()
        self.assertEqual(len(codes), 10)
        self.assertEqual(len(set(codes)), 10)
        encoded = hash_recovery_code(codes[0])
        self.assertTrue(verify_recovery_code(codes[0], encoded))
        self.assertTrue(verify_recovery_code(codes[0].replace("-", ""), encoded))
        self.assertFalse(verify_recovery_code(codes[1], encoded))
        self.assertFalse(verify_recovery_code("invalid", encoded))

    def test_recovery_hashes_are_salted_and_malformed_hashes_fail_closed(self):
        code = generate_recovery_codes(5)[0]
        self.assertNotEqual(hash_recovery_code(code), hash_recovery_code(code))
        self.assertFalse(verify_recovery_code(code, "malformed"))
        with self.assertRaises(ValueError):
            hash_recovery_code("not-a-recovery-code")

    def test_recovery_count_bounds(self):
        with self.assertRaises(ValueError):
            generate_recovery_codes(4)
        with self.assertRaises(ValueError):
            generate_recovery_codes(21)


class MFAEncryptionTests(unittest.TestCase):
    def setUp(self):
        import base64
        self.MFAKeyring = MFAKeyring
        self.key = b"P" * 32
        self.encoded = base64.b64encode(self.key).decode("ascii")
        self.keyring = MFAKeyring({"v1": self.key}, "v1")
        self.secret = generate_totp_secret()

    def test_totp_secret_round_trips_with_versioned_aes_gcm(self):
        ciphertext, version = self.keyring.encrypt_totp_secret(self.secret, "user-123")
        self.assertEqual(version, "v1")
        self.assertNotIn(self.secret, ciphertext)
        self.assertEqual(self.keyring.decrypt_totp_secret(ciphertext, "user-123", version), self.secret)

    def test_ciphertext_tampering_and_user_substitution_fail_closed(self):
        ciphertext, version = self.keyring.encrypt_totp_secret(self.secret, "user-123")
        import base64
        raw = bytearray(base64.urlsafe_b64decode(ciphertext))
        raw[-1] ^= 1
        tampered = base64.urlsafe_b64encode(raw).decode("ascii")
        with self.assertRaises(ValueError):
            self.keyring.decrypt_totp_secret(tampered, "user-123", version)
        with self.assertRaises(ValueError):
            self.keyring.decrypt_totp_secret(ciphertext, "user-456", version)

    def test_missing_or_unknown_key_configuration_fails_closed(self):
        with self.assertRaises(ValueError):
            self.MFAKeyring.from_environment({})
        with self.assertRaises(ValueError):
            self.keyring.decrypt_totp_secret("invalid", "user-123", "missing-version")

    def test_environment_keyring_loads_valid_versioned_key(self):
        import json
        ring = self.MFAKeyring.from_environment({
            "PONDIQ_MFA_ENCRYPTION_KEYS": json.dumps({"v1": self.encoded}),
            "PONDIQ_MFA_ACTIVE_KEY_VERSION": "v1",
        })
        ciphertext, version = ring.encrypt_totp_secret(self.secret, "user-123")
        self.assertEqual(ring.decrypt_totp_secret(ciphertext, "user-123", version), self.secret)

    def test_invalid_key_length_and_missing_active_version_are_rejected(self):
        with self.assertRaises(ValueError):
            self.MFAKeyring({"v1": b"short"}, "v1")
        with self.assertRaises(ValueError):
            self.MFAKeyring({"v1": self.key}, "v2")


if __name__ == "__main__":
    unittest.main()
