"""Cryptographic primitives for PondIQ's staged TOTP MFA implementation.

This module deliberately contains no persistence or login/session issuance. Callers
must encrypt TOTP seeds at rest, enforce attempt limits, and atomically persist the
last accepted time-step before treating a code as authenticated.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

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
