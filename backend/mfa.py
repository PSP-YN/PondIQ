"""Cryptographic primitives for PondIQ's staged TOTP MFA implementation.

This module deliberately contains no persistence or login/session issuance. Callers
must encrypt TOTP seeds at rest, enforce attempt limits, and atomically persist the
last accepted time-step before treating a code as authenticated.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

TOTP_PERIOD_SECONDS = 30
TOTP_DIGITS = 6
TOTP_ALGORITHM = "SHA1"
DEFAULT_SECRET_BYTES = 20  # 160 bits, as recommended by RFC 4226/6238.


def generate_totp_secret(length: int = DEFAULT_SECRET_BYTES) -> str:
    """Return a cryptographically random Base32 seed without padding."""
    if not 16 <= length <= 64:
        raise ValueError("TOTP secret length must be between 16 and 64 bytes")
    return base64.b32encode(secrets.token_bytes(length)).decode("ascii").rstrip("=")


def _decode_secret(secret: str) -> bytes:
    if not isinstance(secret, str) or not secret or len(secret) > 256:
        raise ValueError("Invalid TOTP secret")
    normalized = secret.strip().upper().replace(" ", "")
    if any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567=" for char in normalized):
        raise ValueError("Invalid Base32 TOTP secret")
    normalized = normalized.rstrip("=")
    padded = normalized + ("=" * ((8 - len(normalized) % 8) % 8))
    try:
        decoded = base64.b32decode(padded, casefold=False)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("Invalid Base32 TOTP secret") from exc
    if len(decoded) < 16:
        raise ValueError("TOTP secret must contain at least 128 bits")
    return decoded


def totp_at(secret: str, timestamp: int | float, *, digits: int = TOTP_DIGITS,
            period: int = TOTP_PERIOD_SECONDS, algorithm: str = TOTP_ALGORITHM) -> str:
    """Generate an RFC 6238 code for a timestamp (useful for tests and enrollment)."""
    if digits not in (6, 8) or period < 1 or algorithm not in {"SHA1", "SHA256", "SHA512"}:
        raise ValueError("Unsupported TOTP parameters")
    counter = int(timestamp) // period
    if counter < 0:
        raise ValueError("Timestamp must not be negative")
    digest = hmac.new(_decode_secret(secret), struct.pack(">Q", counter),
                      getattr(hashlib, algorithm.lower())).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, code: str, *, now: int | float | None = None,
                window: int = 1, after_step: int | None = None) -> int | None:
    """Return the matching time-step, or None; replay rejection is caller-owned.

    ``after_step`` rejects previously accepted counters. The caller must still
    persist the returned step atomically with successful challenge/session state.
    All candidate codes in the configured window are compared with compare_digest.
    """
    if not isinstance(code, str) or len(code) != TOTP_DIGITS or not code.isascii() or not code.isdigit():
        return None
    if not isinstance(window, int) or not 0 <= window <= 2:
        raise ValueError("TOTP verification window must be between 0 and 2 steps")
    timestamp = time.time() if now is None else now
    current_step = int(timestamp) // TOTP_PERIOD_SECONDS
    matched: int | None = None
    for step in range(current_step - window, current_step + window + 1):
        if step < 0 or (after_step is not None and step <= after_step):
            continue
        candidate = totp_at(secret, step * TOTP_PERIOD_SECONDS)
        if hmac.compare_digest(candidate, code):
            matched = step if matched is None else max(matched, step)
    return matched


def provisioning_uri(secret: str, username: str, issuer: str = "PondIQ") -> str:
    """Build an otpauth URI; callers must display it only during enrollment."""
    _decode_secret(secret)  # Validate before embedding the seed.
    if not username or len(username) > 200 or not issuer or len(issuer) > 64:
        raise ValueError("Invalid TOTP account label")
    label = quote(f"{issuer}:{username}", safe="")
    query = urlencode({
        "secret": secret,
        "issuer": issuer,
        "algorithm": TOTP_ALGORITHM,
        "digits": TOTP_DIGITS,
        "period": TOTP_PERIOD_SECONDS,
    })
    return f"otpauth://totp/{label}?{query}"


def generate_recovery_codes(count: int = 10) -> list[str]:
    """Generate one-time 128-bit recovery codes; show plaintext only once."""
    if not 5 <= count <= 20:
        raise ValueError("Recovery code count must be between 5 and 20")
    codes = []
    for _ in range(count):
        raw = secrets.token_hex(16).upper()
        codes.append(f"{raw[:8]}-{raw[8:16]}-{raw[16:24]}-{raw[24:]}")
    return codes


def hash_recovery_code(code: str) -> str:
    """Hash a high-entropy recovery code for one-time storage."""
    normalized = "".join(char for char in str(code).upper() if char.isalnum())
    if len(normalized) != 32 or any(char not in "0123456789ABCDEF" for char in normalized):
        raise ValueError("Invalid recovery code")
    salt = secrets.token_bytes(16)
    digest = hashlib.sha256(salt + normalized.encode("ascii")).hexdigest()
    return f"sha256${salt.hex()}${digest}"


def verify_recovery_code(code: str, encoded_hash: str) -> bool:
    """Constant-time check for a stored recovery-code hash."""
    try:
        algorithm, salt_hex, digest_hex = encoded_hash.split("$", 2)
        if algorithm != "sha256":
            return False
        normalized = "".join(char for char in str(code).upper() if char.isalnum())
        if len(normalized) != 32 or any(char not in "0123456789ABCDEF" for char in normalized):
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        if len(salt) != 16 or len(expected) != 32:
            return False
        actual = hashlib.sha256(salt + normalized.encode("ascii")).digest()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


class MFAKeyring:
    """Versioned AES-256-GCM keyring for TOTP seeds at rest.

    Keys are supplied only through environment configuration and are never
    persisted by this module. Ciphertexts are bound to the user and purpose
    with authenticated additional data, preventing cross-account substitution.
    """

    KEYS_ENV = "PONDIQ_MFA_ENCRYPTION_KEYS"
    ACTIVE_VERSION_ENV = "PONDIQ_MFA_ACTIVE_KEY_VERSION"
    PURPOSE = b"PondIQ:MFA:TOTP:v1"

    def __init__(self, keys: dict[str, bytes], active_version: str):
        if not keys or active_version not in keys:
            raise ValueError("MFA active encryption key version is unavailable")
        if any(not isinstance(version, str) or not version or len(version) > 64
               for version in keys):
            raise ValueError("Invalid MFA encryption key version")
        if any(not isinstance(key, bytes) or len(key) != 32 for key in keys.values()):
            raise ValueError("Every MFA encryption key must be exactly 32 bytes")
        self._keys = dict(keys)
        self.active_version = active_version

    @classmethod
    def from_environment(cls, environ: dict[str, str] | None = None) -> "MFAKeyring":
        """Load a JSON map of version -> base64-encoded 32-byte key.

        Example shape: {"v1": "<base64-encoded-32-byte-key>"}.
        Missing or malformed configuration fails closed; there is no fallback key.
        """
        env = os.environ if environ is None else environ
        raw = env.get(cls.KEYS_ENV, "")
        active = env.get(cls.ACTIVE_VERSION_ENV, "")
        if not raw or not active:
            raise ValueError("MFA encryption keyring is not configured")
        try:
            encoded_keys = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("MFA encryption keyring must be valid JSON") from exc
        if not isinstance(encoded_keys, dict) or not encoded_keys:
            raise ValueError("MFA encryption keyring must be a non-empty object")
        keys: dict[str, bytes] = {}
        for version, encoded in encoded_keys.items():
            if not isinstance(version, str) or not isinstance(encoded, str) or not encoded:
                raise ValueError("Invalid MFA encryption key entry")
            try:
                key = base64.b64decode(encoded, altchars=b"-_", validate=True)
            except (ValueError, base64.binascii.Error) as exc:
                raise ValueError(f"Invalid base64 MFA encryption key for version {version}") from exc
            keys[version] = key
        return cls(keys, active)

    @staticmethod
    def _aad(user_id: str, key_version: str) -> bytes:
        if not isinstance(user_id, str) or not user_id or len(user_id) > 256:
            raise ValueError("A valid user ID is required for MFA encryption")
        return b"|".join((MFAKeyring.PURPOSE, key_version.encode("utf-8"), user_id.encode("utf-8")))

    def encrypt_totp_secret(self, secret: str, user_id: str) -> tuple[str, str]:
        """Return (URL-safe base64 nonce+ciphertext, key version)."""
        _decode_secret(secret)
        version = self.active_version
        nonce = secrets.token_bytes(12)
        encrypted = AESGCM(self._keys[version]).encrypt(
            nonce, secret.encode("ascii"), self._aad(user_id, version)
        )
        payload = base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")
        return payload, version

    def decrypt_totp_secret(self, ciphertext: str, user_id: str,
                            key_version: str) -> str:
        """Decrypt only with the recorded version; tampering fails closed."""
        key = self._keys.get(key_version)
        if key is None:
            raise ValueError("MFA encryption key version is unavailable")
        try:
            payload = base64.b64decode(ciphertext, altchars=b"-_", validate=True)
            if len(payload) < 12 + 16:
                raise ValueError("Invalid MFA ciphertext")
            plaintext = AESGCM(key).decrypt(
                payload[:12], payload[12:], self._aad(user_id, key_version)
            )
            secret = plaintext.decode("ascii")
            _decode_secret(secret)
            return secret
        except (InvalidTag, UnicodeDecodeError, ValueError, base64.binascii.Error) as exc:
            raise ValueError("MFA secret could not be authenticated or decrypted") from exc
