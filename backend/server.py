"""PondIQ Layer 4 & 5: Thread-safe HTTP+JSON backend server and static docs host."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import ipaddress
import io
import json
import logging
import mimetypes
import math
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from backend.control_logic import ValidationResult, evaluate_pond_control
from backend.sensors import ObservationError, normalize_observation_payload
from backend.database import (
    DEFAULT_DB_PATH,
    ROLE_PERMISSIONS,
    append_audit,
    hash_password,
    hash_device_api_key,
    verify_password,
    init_db,
    seed_demo_data,
    utc_now_iso,
)

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
MAX_REQUEST_BODY_BYTES = 1024 * 1024


class RequestBodyTooLarge(ValueError):
    pass


def _configured_csp_connect_sources() -> list[str]:
    """Resolve only the configured API origin plus the local hardware bridge."""
    sources = ["'self'", "http://127.0.0.1:8766"]
    config_path = DOCS_DIR / "assets" / "config.js"
    configured = []
    if config_path.is_file():
        match = re.search(r"apiBaseUrl\s*:\s*['\"]([^'\"]+)['\"]", config_path.read_text(encoding="utf-8"))
        if match:
            configured.append(match.group(1).strip())
    configured.extend(
        origin.strip()
        for origin in os.environ.get("PONDIQ_CSP_CONNECT_ORIGINS", "").split(",")
        if origin.strip()
    )
    for raw in configured:
        parsed = urlparse(raw)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            continue
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            continue
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in sources:
            sources.append(origin)
    return sources


def build_content_security_policy(html_content: str) -> str:
    """Hash this document's inline scripts and allow only configured network origins."""
    script_hashes = []
    for attributes, body in re.findall(r"<script\b([^>]*)>([\s\S]*?)</script>", html_content, re.IGNORECASE):
        if re.search(r"\bsrc\s*=", attributes, re.IGNORECASE) or not body.strip():
            continue
        digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
        script_hashes.append("'sha256-" + digest + "'")
    script_sources = " ".join(["'self'", *script_hashes])
    connect_sources = " ".join(_configured_csp_connect_sources())
    return (
        "default-src 'self'; "
        + "script-src " + script_sources + "; "
        + "script-src-attr 'none'; "
        + "style-src 'self' 'unsafe-inline'; "
        + "img-src 'self' data: blob:; "
        + "font-src 'self' data:; "
        + "connect-src " + connect_sources + "; "
        + "media-src 'self'; "
        + "object-src 'none'; "
        + "base-uri 'self'; "
        + "frame-ancestors 'none'; "
        + "form-action 'self'; "
        + "frame-src 'none'; "
        + "manifest-src 'self'"
    )

def normalize_manual_reading(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Whitelist a human-entered reading; caller must supply the authenticated actor."""
    pond_id = str(payload.get("pond_id") or "").strip()
    method = str(payload.get("measurement_method") or "").strip().upper()
    allowed_methods = {"HANDHELD_DO_METER", "COLORIMETRIC_TEST_KIT", "LAB_RESULT", "OTHER"}
    if not pond_id or len(pond_id) > 128:
        return 400, {"error": "A valid pond_id is required"}
    if method not in allowed_methods:
        return 400, {"error": "Choose how the dissolved-oxygen value was measured"}
    raw_do = payload.get("do_mg_l")
    if isinstance(raw_do, bool) or raw_do in (None, ""):
        return 400, {"error": "DO reading is required in mg/L"}
    try:
        do_value = float(raw_do)
    except (TypeError, ValueError):
        return 400, {"error": "DO reading must be a number"}
    if not math.isfinite(do_value) or not 0 <= do_value <= 20:
        return 400, {"error": "DO reading must be within the supported 0–20 mg/L validation range"}

    normalized: dict[str, Any] = {
        "pond_id": pond_id,
        "do_mg_l": do_value,
        "unit": "mg/L",
        "measurement_method": method,
        "source": "MANUAL_FIELD_ENTRY",
    }
    for field, bounds in (("temp_c", (5, 45)), ("ph", (4, 10.5)), ("tds_ppm", (0, 5000))):
        raw = payload.get(field)
        if raw in (None, ""):
            continue
        if isinstance(raw, bool):
            return 400, {"error": f"{field} must be numeric"}
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return 400, {"error": f"{field} must be numeric"}
        if not math.isfinite(value) or not bounds[0] <= value <= bounds[1]:
            return 400, {"error": f"{field} is outside its supported validation range"}
        normalized[field] = value
    note = str(payload.get("measurement_note") or "").strip()
    if len(note) > 500:
        return 400, {"error": "measurement_note must be 500 characters or fewer"}
    if note:
        normalized["measurement_note"] = note
    observed_at = payload.get("observed_at")
    if observed_at:
        try:
            parsed = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
        except ValueError:
            return 400, {"error": "observed_at must be a valid ISO-8601 timestamp"}
        if parsed.tzinfo is None:
            return 400, {"error": "observed_at must include a timezone"}
        normalized["observed_at"] = parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    # No device_id, fault flag, mode or manual aerator target is forwarded.
    return 200, normalized


def submit_pilot_enquiry(app: "PondIQApp", payload: dict[str, Any], client_ip: str) -> tuple[int, dict[str, Any]]:
    """Rate-limit and save a consented intake without retaining the deletion token."""
    # Honeypot: return a generic acknowledgement without storing bot submissions.
    if str(payload.get("website") or "").strip():
        return 202, {"ok": True, "status": "RECEIVED"}
    contact_fingerprint = hashlib.sha256(
        (str(payload.get("phone") or "") + "|" + str(payload.get("email") or "").lower()).encode("utf-8")
    ).hexdigest()[:32]
    try:
        allowed, retry_after, _reservation = app.login_limiter.check(
            client_ip, "pilot-intake:" + contact_fingerprint
        )
    except RateLimitUnavailable:
        return 503, {"error": "Enquiry protection is temporarily unavailable. Please try again later."}
    if not allowed:
        return 429, {"error": "Too many enquiry attempts. Please try again later.", "retry_after_seconds": retry_after}
    deletion_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(deletion_token.encode("utf-8")).hexdigest()
    status, result = app.create_pilot_enquiry(payload, token_hash)
    if status == 201:
        result["deletion_token"] = deletion_token
        result["retention_days"] = 90
    return status, result


class RateLimitUnavailable(RuntimeError):
    """Raised when the configured shared login limiter cannot be reached."""


class LoginRateLimiter:
    """Atomic sliding-window login-attempt reservations backed by optional Redis."""

    _CHECK_SCRIPT = """
    local now = redis.call('TIME')
    local now_ms = tonumber(now[1]) * 1000 + math.floor(tonumber(now[2]) / 1000)
    local window_ms = tonumber(ARGV[1])
    local retry_after = 0
    for i = 1, 2 do
        redis.call('ZREMRANGEBYSCORE', KEYS[i], '-inf', now_ms - window_ms)
        if redis.call('ZCARD', KEYS[i]) >= tonumber(ARGV[i + 1]) then
            local oldest = redis.call('ZRANGE', KEYS[i], 0, 0, 'WITHSCORES')
            if oldest[2] then
                local remaining = math.ceil((tonumber(oldest[2]) + window_ms - now_ms) / 1000)
                if remaining > retry_after then retry_after = remaining end
            end
        end
    end
    if retry_after > 0 then return {0, retry_after, ''} end
    local reservation = ARGV[4]
    for i = 1, 2 do
        redis.call('ZADD', KEYS[i], now_ms, reservation)
        redis.call('PEXPIRE', KEYS[i], window_ms * 2)
    end
    return {1, 0, reservation}
    """

    _CLEAR_SCRIPT = """
    redis.call('ZREM', KEYS[1], ARGV[1])
    redis.call('DEL', KEYS[2])
    return 1
    """

    def __init__(
        self,
        window_seconds: int = 900,
        ip_limit: int = 30,
        identity_limit: int = 8,
        redis_client: Any = None,
    ) -> None:
        self.window_seconds = window_seconds
        self.ip_limit = ip_limit
        self.identity_limit = identity_limit
        self.redis = redis_client
        self.lock = threading.Lock()
        self.attempts: dict[str, list[tuple[float, str]]] = {}

    @staticmethod
    def _redis_keys(ip_address: str, username: str) -> tuple[str, str]:
        ip_hash = hashlib.sha256(ip_address.encode("utf-8")).hexdigest()
        identity = f"{ip_address}\\0{username.strip().lower()[:80]}"
        identity_hash = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        return f"pondiq:login:ip:{ip_hash}", f"pondiq:login:identity:{identity_hash}"

    def close(self) -> None:
        if self.redis is not None:
            self.redis.close()

    def ready(self) -> bool:
        if self.redis is None:
            return True
        return bool(self._redis_call(self.redis.ping))

    def _redis_call(self, operation):
        try:
            return operation()
        except Exception as exc:
            raise RateLimitUnavailable("Shared login rate-limit backend is unavailable") from exc

    def check(self, ip_address: str, username: str) -> tuple[bool, int, Optional[str]]:
        """Atomically reserve one attempt before password verification.

        Failed attempts remain in both windows. A successful login releases its
        reservation from the IP window and clears that username's identity window.
        """
        reservation = secrets.token_hex(16)
        if self.redis is not None:
            keys = self._redis_keys(ip_address, username)
            result = self._redis_call(lambda: self.redis.eval(
                self._CHECK_SCRIPT, 2, *keys, self.window_seconds * 1000,
                self.ip_limit, self.identity_limit, reservation,
            ))
            allowed = int(result[0]) == 1
            return allowed, int(result[1]), reservation if allowed else None

        now = time.monotonic()
        keys = (f"ip:{ip_address}", f"identity:{ip_address}:{username.strip().lower()[:80]}")
        with self.lock:
            for key in list(self.attempts):
                recent = [entry for entry in self.attempts[key] if now - entry[0] < self.window_seconds]
                if recent:
                    self.attempts[key] = recent
                else:
                    del self.attempts[key]
            retry_after = 0
            for key, limit in zip(keys, (self.ip_limit, self.identity_limit)):
                recent = self.attempts.get(key, [])
                if len(recent) >= limit:
                    retry_after = max(retry_after, int(self.window_seconds - (now - recent[0][0])) + 1)
            if retry_after:
                return False, retry_after, None
            for key in keys:
                self.attempts.setdefault(key, []).append((now, reservation))
            return True, 0, reservation

    def clear_identity(self, ip_address: str, username: str, reservation: Optional[str] = None) -> None:
        keys = self._redis_keys(ip_address, username)
        if self.redis is not None:
            if reservation:
                self._redis_call(lambda: self.redis.eval(self._CLEAR_SCRIPT, 2, *keys, reservation))
            else:
                self._redis_call(lambda: self.redis.delete(keys[1]))
            return

        identity_key = f"identity:{ip_address}:{username.strip().lower()[:80]}"
        ip_key = f"ip:{ip_address}"
        with self.lock:
            if reservation:
                remaining = [entry for entry in self.attempts.get(ip_key, []) if entry[1] != reservation]
                if remaining:
                    self.attempts[ip_key] = remaining
                else:
                    self.attempts.pop(ip_key, None)
            self.attempts.pop(identity_key, None)


class PondIQApp:
    """Application state & SQLite operations for PondIQ."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH, seed: bool = True) -> None:
        self.db_path = str(db_path)
        environment = os.environ.get("PONDIQ_ENV", "development").strip().lower()
        self.environment = environment
        self.demo_reset_enabled = environment != "production"
        # PondIQ's first commercial release is read-only. The legacy command
        # workflow remains available in development for simulator demonstrations,
        # but production actuation requires an explicit commissioning opt-in.
        configured_actuation = os.environ.get("PONDIQ_ENABLE_ACTUATION")
        self.actuation_enabled = (
            configured_actuation.strip().lower() == "true"
            if configured_actuation is not None
            else environment != "production"
        )
        self.lock = threading.RLock()
        redis_url = os.environ.get("PONDIQ_REDIS_URL", "").strip()
        if redis_url:
            from redis import Redis

            redis_client = Redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                health_check_interval=30,
            )
            try:
                redis_client.ping()
            except Exception as exc:
                raise RuntimeError("Configured Redis login limiter is unavailable") from exc
            self.login_limiter = LoginRateLimiter(redis_client=redis_client)
        elif os.environ.get("PONDIQ_ENV", "development").strip().lower() == "production":
            raise RuntimeError("PONDIQ_REDIS_URL is required in production")
        else:
            self.login_limiter = LoginRateLimiter()
        configured_proxies = os.environ.get("PONDIQ_TRUSTED_PROXY_CIDRS", "")
        self.trusted_proxy_networks = tuple(
            ipaddress.ip_network(value.strip(), strict=False)
            for value in configured_proxies.split(",")
            if value.strip()
        )
        self.conn = init_db(self.db_path, seed=seed)

    def close(self) -> None:
        with self.lock:
            self.login_limiter.close()
            self.conn.close()

    def farm_ids_for_user(self, user_id: str) -> list[str]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT farm_id FROM farm_memberships WHERE user_id = ? ORDER BY farm_id",
                (user_id,),
            ).fetchall()
            return [row["farm_id"] for row in rows]

    def user_can_access_pond(self, user: dict[str, Any], pond_id: str) -> bool:
        with self.lock:
            return self.conn.execute(
                """
                SELECT 1 FROM ponds p
                JOIN farm_memberships fm ON fm.farm_id = p.farm_id
                WHERE (p.id = ? OR p.code = ?) AND fm.user_id = ? AND fm.farm_id = ?
                """,
                (pond_id, pond_id, user["id"], user["farm_id"]),
            ).fetchone() is not None

    def user_can_access_alert(self, user: dict[str, Any], alert_id: int) -> bool:
        with self.lock:
            return self.conn.execute(
                """
                SELECT 1 FROM alerts a
                JOIN ponds p ON p.id = a.pond_id
                JOIN farm_memberships fm ON fm.farm_id = p.farm_id
                WHERE a.id = ? AND fm.user_id = ? AND fm.farm_id = ?
                """,
                (alert_id, user["id"], user["farm_id"]),
            ).fetchone() is not None

    def resolve_pond_for_user(self, user: dict[str, Any], pond_ref: str) -> Optional[str]:
        with self.lock:
            row = self.conn.execute(
                """
                SELECT p.id FROM ponds p
                JOIN farm_memberships fm ON fm.farm_id = p.farm_id
                WHERE (p.id = ? OR p.code = ?)
                  AND fm.user_id = ? AND fm.farm_id = ?
                """,
                (pond_ref, pond_ref, user["id"], user["farm_id"]),
            ).fetchone()
            return row["id"] if row else None

    def device_belongs_to_pond(self, device_id: str, pond_id: str) -> bool:
        with self.lock:
            return self.conn.execute(
                "SELECT 1 FROM devices WHERE id = ? AND pond_id = ?",
                (device_id, pond_id),
            ).fetchone() is not None

    def user_can_access_device(self, user: dict[str, Any], device_id: str) -> bool:
        with self.lock:
            return self.conn.execute(
                """
                SELECT 1 FROM devices d
                JOIN ponds p ON p.id = d.pond_id
                JOIN farm_memberships fm ON fm.farm_id = p.farm_id
                WHERE d.id = ? AND fm.user_id = ? AND fm.farm_id = ?
                """,
                (device_id, user["id"], user["farm_id"]),
            ).fetchone() is not None

    def _rows_to_dicts(self, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        return [dict(r) for r in rows]

    def authenticate_token(self, token: Optional[str]) -> Optional[dict[str, Any]]:
        if not token:
            return None
        with self.lock:
            row = self.conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.role, u.active
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ? AND s.expires_at > ? AND u.active = 1
                """,
                (hashlib.sha256(token.encode("utf-8")).hexdigest(), utc_now_iso()),
            ).fetchone()
            if not row:
                return None
            user = dict(row)
            user["permissions"] = sorted(ROLE_PERMISSIONS.get(user["role"], set()))
            memberships = self.conn.execute(
                """
                SELECT fm.farm_id, fm.role, f.name AS farm_name, f.district
                FROM farm_memberships fm JOIN farms f ON f.id = fm.farm_id
                WHERE fm.user_id = ? ORDER BY f.name
                """,
                (user["id"],),
            ).fetchall()
            user["farm_roles"] = [
                {"farm_id": m["farm_id"], "farm_name": m["farm_name"], "district": m["district"], "role": m["role"]}
                for m in memberships
            ]
            user["farm_ids"] = [m["farm_id"] for m in memberships]
            return user

    def authenticate_device(self, api_key: Optional[str]) -> Optional[dict[str, Any]]:
        if not api_key:
            return None
        with self.lock:
            key_hash = hash_device_api_key(api_key)
            row = self.conn.execute(
                "SELECT * FROM devices WHERE api_key_hash = ?", (key_hash,)
            ).fetchone()
            if row:
                return dict(row)
            # Compatibility migration for a device credential stored by an older version.
            legacy = self.conn.execute(
                "SELECT * FROM devices WHERE api_key = ?", (api_key,)
            ).fetchone()
            if not legacy:
                return None
            self.conn.execute(
                "UPDATE devices SET api_key_hash = ?, api_key = '' WHERE id = ?",
                (key_hash, legacy["id"]),
            )
            self.conn.commit()
            migrated = self.conn.execute(
                "SELECT * FROM devices WHERE id = ?", (legacy["id"],)
            ).fetchone()
            return dict(migrated) if migrated else None

    def login(self, username: str, password: str) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM users WHERE username = ? AND active = 1",
                (username.strip().lower(),),
            ).fetchone()
            if not row:
                return None
            if not verify_password(password, row["password_hash"]):
                return None
            # An account without any active farm membership must not obtain a session.
            if not self.farm_ids_for_user(row["id"]):
                return None
            if not row["password_hash"].startswith("pbkdf2_sha256$"):
                self.conn.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (hash_password(password), row["id"]),
                )
            token = secrets.token_urlsafe(24)
            self.conn.execute(
                "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (hashlib.sha256(token.encode("utf-8")).hexdigest(), row["id"], utc_now_iso(), utc_now_iso(720)),
            )
            self.conn.commit()
            memberships = self.conn.execute(
                """
                SELECT fm.farm_id, fm.role, f.name AS farm_name, f.district
                FROM farm_memberships fm JOIN farms f ON f.id = fm.farm_id
                WHERE fm.user_id = ? ORDER BY f.name
                """,
                (row["id"],),
            ).fetchall()
            farm_roles = [
                {"farm_id": m["farm_id"], "farm_name": m["farm_name"], "district": m["district"], "role": m["role"]}
                for m in memberships
            ]
            selected_role = farm_roles[0]["role"] if len(farm_roles) == 1 else None
            user = {
                "id": row["id"],
                "username": row["username"],
                "display_name": row["display_name"],
                "role": selected_role,
                "permissions": sorted(ROLE_PERMISSIONS.get(selected_role, set())),
                "farm_ids": [m["farm_id"] for m in farm_roles],
                "farm_roles": farm_roles,
            }
            return {"token": token, "user": user}

    def logout(self, token: Optional[str]) -> bool:
        if not token:
            return False
        with self.lock:
            cursor = self.conn.execute("DELETE FROM sessions WHERE token = ?", (hashlib.sha256(token.encode("utf-8")).hexdigest(),))
            self.conn.commit()
            return cursor.rowcount > 0

    def change_own_password(
        self, user: dict[str, Any], current_password: str, new_password: str, current_token: str
    ) -> tuple[int, dict[str, Any]]:
        """Change the authenticated user's password and revoke every other session."""
        if not current_password:
            return 400, {"error": "Current password is required"}
        if len(new_password) < 12 or len(new_password) > 200:
            return 400, {"error": "New password must be 12–200 characters"}
        if current_password == new_password:
            return 400, {"error": "New password must differ from the current password"}
        token_hash = hashlib.sha256(current_token.encode("utf-8")).hexdigest()
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT id, password_hash, active FROM users WHERE id = ?", (user["id"],)
            ).fetchone()
            if not row or not row["active"] or not verify_password(current_password, row["password_hash"]):
                return 403, {"error": "Current password is incorrect"}
            now = utc_now_iso()
            self.conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(new_password), user["id"]),
            )
            revoked = self.conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token != ?",
                (user["id"], token_hash),
            ).rowcount
            append_audit(
                self.conn,
                "ACCOUNT_PASSWORD_CHANGED",
                actor_name=user["display_name"],
                actor_role=user["role"],
                summary=f"Password changed for account {user['username']}; other active sessions revoked",
                details={"revoked_other_sessions": int(revoked)},
                farm_id=user["farm_id"],
                actor_user_id=user["id"],
            )
            return 200, {"ok": True, "revoked_other_sessions": int(revoked), "changed_at": now}

    def list_users(self, farm_id: str) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                """
                SELECT u.id, u.username, u.display_name, fm.role, u.active,
                       u.created_at, fm.created_at AS joined_at
                FROM users u
                JOIN farm_memberships fm ON fm.user_id = u.id
                WHERE fm.farm_id = ?
                ORDER BY u.created_at ASC
                """,
                (farm_id,),
            ).fetchall()
            users = self._rows_to_dicts(rows)
            for u in users:
                u["permissions"] = sorted(ROLE_PERMISSIONS.get(u["role"], set()))
            return users

    def create_farm_user(
        self, farm_id: str, username: str, display_name: str, password: str, role: str, actor: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        username = username.strip().lower()
        display_name = display_name.strip()
        if len(username) < 3 or len(username) > 80 or not username.replace("_", "").replace("-", "").isalnum():
            return 400, {"error": "Username must be 3–80 characters using letters, numbers, hyphens, or underscores"}
        if len(display_name) < 2 or len(display_name) > 120:
            return 400, {"error": "Display name must be 2–120 characters"}
        if len(password) < 12 or len(password) > 200:
            return 400, {"error": "Password must be at least 12 characters"}
        if role not in ROLE_PERMISSIONS:
            return 400, {"error": "Unsupported farm role"}
        if role == "admin" and actor.get("role") != "admin":
            return 403, {"error": "Only a system administrator can grant the System Admin role"}
        if role == "farm_admin" and actor.get("role") not in {"admin", "farm_admin"}:
            return 403, {"error": "Only a farm administrator can grant Farm Owner / Admin access"}
        with self.lock, self.conn:
            if not self.conn.execute("SELECT 1 FROM farms WHERE id = ?", (farm_id,)).fetchone():
                return 404, {"error": "Farm not found"}
            if self.conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                return 409, {"error": "Username already exists"}
            user_id = "usr-" + secrets.token_hex(12)
            now = utc_now_iso()
            self.conn.execute(
                """
                INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (user_id, username, display_name, role, hash_password(password), now),
            )
            self.conn.execute(
                "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, ?, ?)",
                (user_id, farm_id, role, now),
            )
            append_audit(
                self.conn,
                "MEMBERSHIP_CREATED",
                actor_name=actor["display_name"],
                actor_role=actor["role"],
                summary=f"Created {role} account {username} for farm {farm_id}",
                details={"user_id": user_id, "farm_id": farm_id, "role": role},
                farm_id=farm_id,
                actor_user_id=actor["id"],
            )
            self.conn.commit()
            return 201, {"user": {"id": user_id, "username": username, "display_name": display_name, "role": role, "active": 1}}

    def register_farm_account(
        self, username: str, display_name: str, password: str,
        farm_name: str, location: str, district: str, hatchery_type: str,
    ) -> tuple[int, dict[str, Any]]:
        """Create a new isolated farm and its first manager account."""
        username = username.strip().lower()
        display_name = display_name.strip()
        farm_name, location, district, hatchery_type = (
            value.strip() for value in (farm_name, location, district, hatchery_type)
        )
        if len(username) < 3 or len(username) > 80 or not username.replace("_", "").replace("-", "").isalnum():
            return 400, {"error": "Username must be 3–80 characters using letters, numbers, hyphens, or underscores"}
        if len(display_name) < 2 or len(display_name) > 120:
            return 400, {"error": "Full name must be 2–120 characters"}
        if len(password) < 12 or len(password) > 200:
            return 400, {"error": "Password must be at least 12 characters"}
        for label, value in (("Farm name", farm_name), ("Village or location", location),
                             ("District", district), ("Farm type", hatchery_type)):
            if not value or len(value) > 160:
                return 400, {"error": f"{label} must be non-empty and at most 160 characters"}

        with self.lock, self.conn:
            if self.conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                return 409, {"error": "This username is already registered. Choose another username or sign in."}
            farm_id = "farm-" + secrets.token_hex(12)
            user_id = "usr-" + secrets.token_hex(12)
            now = utc_now_iso()
            self.conn.execute(
                """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (farm_id, farm_name, location, district, hatchery_type, now),
            )
            self.conn.execute(
                """INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
                   VALUES (?, ?, ?, 'farm_admin', ?, 1, ?)""",
                (user_id, username, display_name, hash_password(password), now),
            )
            self.conn.execute(
                "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, 'farm_admin', ?)",
                (user_id, farm_id, now),
            )
            append_audit(
                self.conn, "FARM_SELF_REGISTRATION", actor_name=display_name, actor_role="farm_admin",
                summary=f"Created farm account for {farm_name}",
                details={"user_id": user_id, "farm_id": farm_id, "registration": "self_service"},
                farm_id=farm_id, actor_user_id=user_id,
            )
        return 201, {
            "ok": True,
            "farm": {"id": farm_id, "name": farm_name, "location": location, "district": district},
            "user": {"id": user_id, "username": username, "display_name": display_name, "role": "farm_admin"},
        }

    def update_farm_membership(
        self, farm_id: str, user_id: str, role: str, actor: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        if role not in ROLE_PERMISSIONS:
            return 400, {"error": "Unsupported farm role"}
        if role == "admin" and actor.get("role") != "admin":
            return 403, {"error": "Only a system administrator can grant the System Admin role"}
        if role == "farm_admin" and actor.get("role") not in {"admin", "farm_admin"}:
            return 403, {"error": "Only a farm administrator can grant Farm Owner / Admin access"}
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT role FROM farm_memberships WHERE farm_id = ? AND user_id = ?",
                (farm_id, user_id),
            ).fetchone()
            if not row:
                return 404, {"error": "Farm membership not found"}
            if row["role"] in {"admin", "farm_admin"} and role != row["role"]:
                admins = self.conn.execute(
                    "SELECT COUNT(*) FROM farm_memberships WHERE farm_id = ? AND role = ?",
                    (farm_id, row["role"]),
                ).fetchone()[0]
                if admins <= 1:
                    label = "system administrator" if row["role"] == "admin" else "farm administrator"
                    return 409, {"error": f"The last {label} cannot be demoted"}
            self.conn.execute(
                "UPDATE farm_memberships SET role = ? WHERE farm_id = ? AND user_id = ?",
                (role, farm_id, user_id),
            )
            append_audit(
                self.conn,
                "MEMBERSHIP_ROLE_CHANGED",
                actor_name=actor["display_name"],
                actor_role=actor["role"],
                summary=f"Changed farm membership role to {role}",
                details={"user_id": user_id, "farm_id": farm_id, "role": role},
                farm_id=farm_id,
                actor_user_id=actor["id"],
            )
            self.conn.commit()
            return 200, {"ok": True, "user_id": user_id, "role": role}

    def remove_farm_membership(
        self, farm_id: str, user_id: str, actor: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT role FROM farm_memberships WHERE farm_id = ? AND user_id = ?",
                (farm_id, user_id),
            ).fetchone()
            if not row:
                return 404, {"error": "Farm membership not found"}
            if row["role"] in {"admin", "farm_admin"}:
                admins = self.conn.execute(
                    "SELECT COUNT(*) FROM farm_memberships WHERE farm_id = ? AND role = ?",
                    (farm_id, row["role"]),
                ).fetchone()[0]
                if admins <= 1:
                    label = "system administrator" if row["role"] == "admin" else "farm administrator"
                    return 409, {"error": f"The last {label} cannot be removed"}
            self.conn.execute(
                "DELETE FROM farm_memberships WHERE farm_id = ? AND user_id = ?",
                (farm_id, user_id),
            )
            # Membership removal is a security boundary change. Revoke every active
            # session so an old token cannot keep another tenant context or revive
            # if this membership is later re-created.
            self.conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            append_audit(
                self.conn,
                "MEMBERSHIP_REMOVED",
                actor_name=actor["display_name"],
                actor_role=actor["role"],
                summary=f"Removed user {user_id} from farm {farm_id}",
                details={"user_id": user_id, "farm_id": farm_id},
                farm_id=farm_id,
                actor_user_id=actor["id"],
            )
            self.conn.commit()
            return 200, {"ok": True}

    def get_overview(
        self, farm_id: Optional[str] = None, permissions: Optional[list[str] | set[str]] = None
    ) -> dict[str, Any]:
        with self.lock:
            if farm_id is None:
                default_farm = self.conn.execute(
                    "SELECT id FROM farms ORDER BY created_at ASC LIMIT 1"
                ).fetchone()
                if not default_farm:
                    raise ValueError("No farm is available")
                farm_id = default_farm["id"]
            farm_row = self.conn.execute("SELECT * FROM farms WHERE id = ?", (farm_id,)).fetchone()
            if not farm_row:
                raise ValueError("Farm not found")
            farm = dict(farm_row)
            ponds = self._rows_to_dicts(
                self.conn.execute(
                    "SELECT * FROM ponds WHERE farm_id = ? ORDER BY code ASC", (farm_id,)
                ).fetchall()
            )
            for p in ponds:
                recent = self._rows_to_dicts(
                    self.conn.execute(
                        """
                        SELECT id, do_mg_l, temp_c, ph, tds_ppm, ec_us_cm, valid,
                               validation_reason, risk_status, aerator_commanded,
                               aerator_feedback, source, recorded_at, observed_at,
                               received_at, observed_at_source, measurement_unit,
                               quality_status, quality_flags, calibration_status,
                               sequence_id, payload_sha256, measurement_method,
                               recorded_by_user_id, measurement_note
                        FROM readings
                        WHERE pond_id = ?
                        ORDER BY id DESC
                        LIMIT 24
                        """,
                        (p["id"],),
                    ).fetchall()
                )
                p["recent_readings"] = list(reversed(recent))
                latest_accepted = self.conn.execute(
                    """SELECT id, do_mg_l, temp_c, ph, tds_ppm, ec_us_cm, valid,
                              validation_reason, risk_status, aerator_commanded,
                              aerator_feedback, source, recorded_at, observed_at,
                              received_at, observed_at_source, measurement_unit,
                              quality_status, quality_flags, calibration_status,
                              sequence_id, payload_sha256, measurement_method,
                              recorded_by_user_id, measurement_note
                       FROM readings
                       WHERE pond_id = ? AND quality_status != 'OUT_OF_ORDER'
                       ORDER BY observed_at DESC, id DESC
                       LIMIT 1""",
                    (p["id"],),
                ).fetchone()
                p["latest_accepted_reading"] = dict(latest_accepted) if latest_accepted else None

            alerts = self._rows_to_dicts(
                self.conn.execute(
                    """
                    SELECT a.*, p.code AS pond_code, p.name AS pond_name
                    FROM alerts a
                    JOIN ponds p ON p.id = a.pond_id
                    WHERE p.farm_id = ?
                    ORDER BY
                        CASE a.status WHEN 'OPEN' THEN 0 WHEN 'ACKNOWLEDGED' THEN 1 ELSE 2 END,
                        a.id DESC
                    LIMIT 40
                    """,
                    (farm_id,),
                ).fetchall()
            )
            devices = self._rows_to_dicts(
                self.conn.execute(
                    """
                    SELECT d.id, d.pond_id, d.hardware_id, d.device_type, d.protocol,
                           d.firmware_version, d.status, d.last_heartbeat, d.created_at,
                           d.sensor_vendor, d.sensor_model, d.sensor_serial, d.sensor_interface,
                           CASE WHEN COALESCE(d.api_key_hash, '') != '' THEN 'ACTIVE' ELSE 'REVOKED' END AS credential_status,
                           p.code AS pond_code, p.name AS pond_name
                    FROM devices d
                    JOIN ponds p ON p.id = d.pond_id
                    WHERE p.farm_id = ?
                    ORDER BY d.hardware_id ASC
                    """,
                    (farm_id,),
                ).fetchall()
            )
            calibrations = self._rows_to_dicts(
                self.conn.execute(
                    """
                    SELECT c.*, p.code AS pond_code, d.hardware_id
                    FROM calibrations c
                    JOIN ponds p ON p.id = c.pond_id
                    JOIN devices d ON d.id = c.device_id
                    WHERE p.farm_id = ?
                    ORDER BY c.id DESC
                    LIMIT 25
                    """,
                    (farm_id,),
                ).fetchall()
            )
            handovers = self._rows_to_dicts(
                self.conn.execute(
                    "SELECT * FROM shift_handovers WHERE farm_id = ? ORDER BY id DESC LIMIT 15",
                    (farm_id,),
                ).fetchall()
            )
            commands = self._rows_to_dicts(
                self.conn.execute(
                    """
                    SELECT c.*, p.code AS pond_code, p.name AS pond_name
                    FROM commands c
                    JOIN ponds p ON p.id = c.pond_id
                    WHERE p.farm_id = ?
                    ORDER BY c.id DESC
                    LIMIT 25
                    """,
                    (farm_id,),
                ).fetchall()
            )
            audit_logs = self._rows_to_dicts(
                self.conn.execute(
                    """
                    SELECT * FROM audit_logs
                    WHERE farm_id = ?
                       OR pond_id IN (SELECT id FROM ponds WHERE farm_id = ?)
                    ORDER BY id DESC LIMIT 60
                    """,
                    (farm_id, farm_id),
                ).fetchall()
            )

            counts = {"Normal": 0, "Warning": 0, "Critical": 0, "Fault": 0}
            active_aerators = 0
            total_energy_kwh = 0.0
            total_biomass_kg = 0.0
            for p in ponds:
                counts[p["current_risk"]] = counts.get(p["current_risk"], 0) + 1
                if p["aerator_commanded"]:
                    active_aerators += 1
                total_energy_kwh += float(p["energy_kwh"] or 0.0)
                total_biomass_kg += float(p["biomass_kg"] or 0.0)

            open_alerts = sum(1 for a in alerts if a["status"] == "OPEN")
            acked_alerts = sum(1 for a in alerts if a["status"] == "ACKNOWLEDGED")

            overview = {
                "farm": farm,
                "capabilities": {"actuation_enabled": self.actuation_enabled, "telemetry_mode": "CONTROL_ENABLED" if self.actuation_enabled else "READ_ONLY"},
                "summary": {
                    "total_ponds": len(ponds),
                    "risk_counts": counts,
                    "active_aerators": active_aerators,
                    "open_alerts": open_alerts,
                    "acknowledged_alerts": acked_alerts,
                    "total_energy_kwh": round(total_energy_kwh, 2),
                    "total_biomass_kg": round(total_biomass_kg, 1),
                    "server_time": utc_now_iso(),
                },
                "ponds": ponds,
                "alerts": alerts,
                "devices": devices,
                "calibrations": calibrations,
                "handovers": handovers,
                "commands": commands,
                "audit_logs": audit_logs,
            }
            if permissions is not None and "view_devices" not in permissions:
                # Device inventory and calibration evidence are a distinct
                # permission surface; hiding the tab is not an API boundary.
                overview["devices"] = []
                overview["calibrations"] = []
            return overview

    def ingest_telemetry(
        self,
        payload: dict[str, Any],
        actor_name: str,
        actor_role: str,
        actor_user_id: Optional[str] = None,
        actor_device_id: Optional[str] = None,
    ) -> tuple[int, dict[str, Any]]:
        canonical_observation = "schema_version" in payload
        if canonical_observation:
            try:
                payload = normalize_observation_payload(payload)
            except ObservationError as exc:
                return 400, {"error": str(exc)}
        pond_id = payload.get("pond_id")
        if not pond_id:
            return 400, {"error": "pond_id is required"}
        raw_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()

        with self.lock, self.conn:
            if not getattr(self.conn, "is_postgres", False):
                # Serialize SQLite writers before reading the pond's accepted timestamp.
                self.conn.execute("BEGIN IMMEDIATE")
            pond_query = "SELECT * FROM ponds WHERE id = ? OR code = ?"
            if getattr(self.conn, "is_postgres", False):
                # Serialize independent API workers updating the same pond in PostgreSQL.
                pond_query += " FOR UPDATE"
            pond_row = self.conn.execute(pond_query, (pond_id, pond_id)).fetchone()
            if not pond_row:
                return 404, {"error": f"Pond '{pond_id}' not found"}
            pond = dict(pond_row)

            do_mg_l = payload.get("do_mg_l")
            temp_c = payload.get("temp_c", pond["current_temp"])
            salinity_ppt = payload.get("salinity_ppt")
            ph = payload.get("ph", pond["current_ph"])
            tds_ppm = payload.get("tds_ppm", pond["current_tds"])
            sensor_quality = str(payload.get("sensor_quality") or "UNSPECIFIED").upper()
            fault_injected = bool(payload.get("fault_injected", False) or sensor_quality == "BAD")
            source = str(payload.get("source") or "API_INGEST")[:64]
            if source == "ESP32_EMULATOR_SIM" and self.environment == "production":
                return 403, {"error": "Synthetic emulator telemetry is disabled in production", "code": "SYNTHETIC_SOURCE_DISABLED"}
            mode = str(payload.get("mode") or pond["mode"]).upper()
            manual_target = payload.get("manual_aerator_on")
            unit = str(payload.get("unit") or "mg/L").strip()
            if unit.lower() not in ("mg/l", "mg·l-1", "mg l-1"):
                return 400, {"error": "DO unit must be mg/L; convert explicitly at the source adapter"}
            sequence_id = payload.get("sequence_id")
            if sequence_id is not None:
                sequence_id = str(sequence_id).strip()
                if not sequence_id or len(sequence_id) > 128:
                    return 400, {"error": "sequence_id must contain 1–128 characters"}
            received_at = utc_now_iso()
            observed_input = payload.get("observed_at")
            observed_at_source = "SOURCE_SUPPLIED" if observed_input else "SERVER_RECEIVED_FALLBACK"
            if observed_input:
                try:
                    observed_dt = datetime.fromisoformat(str(observed_input).replace("Z", "+00:00"))
                    if observed_dt.tzinfo is None:
                        return 400, {"error": "observed_at must include a timezone"}
                    observed_dt = observed_dt.astimezone(timezone.utc)
                    received_dt = datetime.fromisoformat(received_at.replace("Z", "+00:00"))
                    if (observed_dt - received_dt).total_seconds() > 30:
                        return 400, {"error": "observed_at cannot be more than 30 seconds in the future"}
                    observed_at = observed_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
                except (TypeError, ValueError):
                    return 400, {"error": "observed_at must be a valid ISO-8601 timestamp"}
            else:
                observed_at = received_at
            received_dt = datetime.fromisoformat(received_at.replace("Z", "+00:00"))
            observed_dt = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            age_seconds = max(0.0, (received_dt - observed_dt).total_seconds())
            requested_device_id = payload.get("device_id")
            if requested_device_id:
                device_row = self.conn.execute(
                    "SELECT id, pond_id, sensor_vendor, sensor_model, sensor_serial, sensor_interface FROM devices WHERE id = ?",
                    (requested_device_id,),
                ).fetchone()
                if not device_row or device_row["pond_id"] != pond["id"]:
                    return 404, {"error": "Device not found for this pond"}
            elif source in {"MANUAL_FIELD_ENTRY", "ESP32_EMULATOR_SIM"}:
                # Human-entered and emulator observations are not readings from a
                # registered physical probe; never borrow another device identity.
                device_row = None
            else:
                if canonical_observation:
                    return 400, {"error": "device_id is required for canonical sensor observations"}
                device_row = self.conn.execute(
                    "SELECT id, pond_id, sensor_vendor, sensor_model, sensor_serial, sensor_interface FROM devices WHERE pond_id = ? LIMIT 1",
                    (pond["id"],),
                ).fetchone()
            device_id = requested_device_id or (device_row["id"] if device_row else None)
            if canonical_observation and not device_row:
                return 404, {"error": "A registered device is required for canonical sensor observations"}
            if canonical_observation and device_row:
                identity = {
                    "sensor_vendor": payload.get("sensor_vendor"),
                    "sensor_model": payload.get("sensor_model"),
                    "sensor_serial": payload.get("sensor_serial"),
                    "sensor_interface": payload.get("sensor_interface"),
                }
                for field, incoming in identity.items():
                    stored = device_row[field]
                    if stored and incoming and stored != incoming:
                        return 409, {"error": f"{field} does not match the registered sensor identity"}
            if sequence_id and device_id:
                duplicate = self.conn.execute(
                    "SELECT * FROM readings WHERE device_id = ? AND sequence_id = ?",
                    (device_id, sequence_id),
                ).fetchone()
                if duplicate:
                    if duplicate["payload_sha256"] and duplicate["payload_sha256"] != raw_hash:
                        return 409, {
                            "error": "sequence_id was already used with a different telemetry payload",
                            "code": "SEQUENCE_REUSE_CONFLICT",
                        }
                    return 200, {"duplicate": True, "reading": dict(duplicate), "pond": pond}

            if canonical_observation and device_row:
                self.conn.execute(
                    """UPDATE devices SET
                        sensor_vendor = COALESCE(sensor_vendor, ?),
                        sensor_model = COALESCE(sensor_model, ?),
                        sensor_serial = COALESCE(sensor_serial, ?),
                        sensor_interface = COALESCE(sensor_interface, ?)
                    WHERE id = ?""",
                    (identity["sensor_vendor"], identity["sensor_model"], identity["sensor_serial"],
                     identity["sensor_interface"], device_id),
                )

            # Pond state is shared by its devices, so order observations at pond scope.
            # Retain delayed packets as evidence without moving operational state backwards.
            latest_observation = self.conn.execute(
                """SELECT observed_at FROM readings
                   WHERE pond_id = ? AND quality_status != 'OUT_OF_ORDER'
                   ORDER BY observed_at DESC, id DESC LIMIT 1""",
                (pond["id"],),
            ).fetchone()
            out_of_order = False
            if latest_observation and latest_observation["observed_at"]:
                latest_dt = datetime.fromisoformat(
                    str(latest_observation["observed_at"]).replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                out_of_order = observed_dt < latest_dt

            measurement_method = str(payload.get("measurement_method") or "UNSPECIFIED").strip().upper()[:48]
            measurement_note = str(payload.get("measurement_note") or "").strip()
            if len(measurement_note) > 500:
                return 400, {"error": "measurement_note must be 500 characters or fewer"}
            if source == "MANUAL_FIELD_ENTRY" and measurement_method not in {
                "HANDHELD_DO_METER", "COLORIMETRIC_TEST_KIT", "LAB_RESULT", "OTHER"
            }:
                return 400, {"error": "A valid manual measurement method is required"}
            if source == "ESP32_EMULATOR_SIM":
                measurement_method = "SYNTHETIC_EMULATOR"
            elif source in {"WEB_SIMULATOR", "BROWSER_SIMULATOR"}:
                measurement_method = "BROWSER_SIMULATOR"

            decision = evaluate_pond_control(
                do_mg_l=do_mg_l,
                previous_aerator_on=bool(pond["aerator_commanded"]),
                mode=mode,
                manual_aerator_on=manual_target,
                on_threshold=float(pond["on_threshold"]),
                off_threshold=float(pond["off_threshold"]),
                temp_c=temp_c,
                ph=ph,
                tds_ppm=tds_ppm,
                fault_injected=fault_injected,
                stale_seconds=age_seconds,
            )

            now = received_at
            prev_cmd = bool(pond["aerator_commanded"])
            read_only_observation = source in {"MANUAL_FIELD_ENTRY", "ESP32_EMULATOR_SIM"}
            if not self.actuation_enabled or read_only_observation:
                decision = replace(
                    decision,
                    aerator_command=prev_cmd,
                    decision_reason=(
                        "Operator observation: risk classified; no equipment command issued"
                        if source == "MANUAL_FIELD_ENTRY"
                        else "Monitoring-only release: risk classified; no aerator command issued"
                    ),
                    interlock_active=False,
                )
            if out_of_order:
                decision = replace(
                    decision,
                    risk_status=pond["current_risk"],
                    aerator_command=prev_cmd,
                    decision_reason="Out-of-order observation retained for history; excluded from operational state",
                    interlock_active=False,
                    validation=ValidationResult(False, "OUT_OF_ORDER", ("OUT_OF_ORDER",)),
                )
            new_cmd = decision.aerator_command
            feedback = "UNVERIFIED"  # Software command only; no independent actuator feedback is connected.
            ec_us_cm = round(float(tds_ppm) * 1.54, 1) if tds_ppm is not None else None

            # Accumulate small runtime increment when aerator is running
            add_hours = round(1.0 / 60.0, 4) if (new_cmd and self.actuation_enabled and not read_only_observation) else 0.0
            new_runtime = round(float(pond["runtime_hours"]) + add_hours, 3)
            new_energy = round(new_runtime * float(pond["aerator_kw"]), 2)

            if device_id and not out_of_order:
                self.conn.execute(
                    "UPDATE devices SET status = ?, last_heartbeat = ? WHERE id = ?",
                    ("FAULT" if not decision.validation.valid else "ONLINE", now, device_id),
                )

            synthetic_source = (
                "SIM" in source.upper() or "DEMO" in source.upper()
                or (str(device_id or "").startswith("dev-esp32-0") and source.upper() == "EDGE_ESP32")
            )
            quality_status = (
                "OUT_OF_ORDER" if out_of_order
                else ("STALE" if age_seconds > 180
                else ("INVALID" if not decision.validation.valid
                      else ("SYNTHETIC" if synthetic_source
                            else ("DELAYED" if age_seconds > 30 else "LIVE_UNVERIFIED"))))
            )
            quality_flags = list(decision.validation.flags)
            if out_of_order:
                quality_flags.append("OUT_OF_ORDER")
            if sensor_quality == "BAD":
                quality_flags.append("SENSOR_QUALITY_BAD")
            elif sensor_quality == "UNCERTAIN":
                quality_flags.append("SENSOR_QUALITY_UNCERTAIN")
            elif sensor_quality == "UNSPECIFIED":
                quality_flags.append("SENSOR_QUALITY_UNSPECIFIED")
            if synthetic_source:
                quality_flags.append("SYNTHETIC_SOURCE")
            if observed_at_source == "SERVER_RECEIVED_FALLBACK":
                quality_flags.append("OBSERVED_TIME_NOT_SUPPLIED")
            calibration = self.conn.execute(
                """SELECT verification_status, expires_at FROM calibrations
                   WHERE device_id = ? AND lower(parameter) LIKE ?
                   ORDER BY calibrated_at DESC, id DESC LIMIT 1""",
                (device_id, "%do%"),
            ).fetchone() if device_id else None
            calibration_status = "UNKNOWN"
            if synthetic_source:
                calibration_status = "SYNTHETIC"
            elif calibration:
                expiry = calibration["expires_at"]
                not_expired = True
                if expiry:
                    try:
                        expiry_dt = datetime.fromisoformat(str(expiry).replace("Z", "+00:00"))
                        not_expired = expiry_dt.tzinfo is not None and expiry_dt >= datetime.now(timezone.utc)
                    except ValueError:
                        not_expired = False
                if calibration["verification_status"] == "SYNTHETIC":
                    calibration_status = "SYNTHETIC"
                elif calibration["verification_status"] == "VERIFIED":
                    calibration_status = "VERIFIED" if not_expired else "EXPIRED"
                else:
                    calibration_status = "RECORDED_UNVERIFIED"
            insert_sql = """
                INSERT INTO readings (
                    pond_id, device_id, do_mg_l, temp_c, ph, tds_ppm, ec_us_cm,
                    valid, validation_reason, risk_status, aerator_commanded,
                    aerator_feedback, source, recorded_at, observed_at, received_at,
                    observed_at_source, measurement_unit, quality_status, quality_flags,
                    calibration_status, sequence_id, payload_sha256, salinity_ppt,
                    measurement_method, recorded_by_user_id, measurement_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_id, sequence_id) DO NOTHING
            """
            cursor = self.conn.execute(
                insert_sql,
                (
                    pond["id"], device_id, do_mg_l, temp_c, ph, tds_ppm, ec_us_cm,
                    1 if decision.validation.valid else 0, decision.validation.reason,
                    decision.risk_status, 1 if new_cmd else 0, feedback, source, now,
                    observed_at, received_at, observed_at_source, "mg/L", quality_status,
                    json.dumps(quality_flags), calibration_status, sequence_id, raw_hash, salinity_ppt,
                    measurement_method, actor_user_id, measurement_note or None,
                ),
            )
            if sequence_id and device_id and cursor.rowcount == 0:
                duplicate = self.conn.execute(
                    "SELECT * FROM readings WHERE device_id = ? AND sequence_id = ?",
                    (device_id, sequence_id),
                ).fetchone()
                if duplicate and duplicate["payload_sha256"] and duplicate["payload_sha256"] != raw_hash:
                    return 409, {
                        "error": "sequence_id was already used with a different telemetry payload",
                        "code": "SEQUENCE_REUSE_CONFLICT",
                    }
                if duplicate:
                    return 200, {"duplicate": True, "reading": dict(duplicate), "pond": pond}
                raise RuntimeError("Telemetry sequence conflict occurred but the original reading could not be loaded")

            if not out_of_order and read_only_observation:
                # These sources can update observation/risk context only. They must
                # never alter equipment state, runtime, energy, mode or physical-fault state.
                self.conn.execute(
                    """
                    UPDATE ponds
                    SET current_do = ?, current_temp = ?, current_ph = ?, current_tds = ?,
                        current_risk = ?, last_reading_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        float(do_mg_l) if (do_mg_l is not None and decision.validation.valid) else None,
                        temp_c,
                        ph,
                        tds_ppm,
                        decision.risk_status,
                        observed_at,
                        now,
                        pond["id"],
                    ),
                )
            elif not out_of_order:
                self.conn.execute(
                    """
                    UPDATE ponds
                    SET mode = ?,
                        aerator_commanded = ?,
                        aerator_feedback = ?,
                        runtime_hours = ?,
                        energy_kwh = ?,
                        current_do = ?,
                        current_temp = ?,
                        current_ph = ?,
                        current_tds = ?,
                        current_risk = ?,
                        fault_active = ?,
                        fault_reason = ?,
                        last_reading_at = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        decision.mode,
                        1 if new_cmd else 0,
                        feedback,
                        new_runtime,
                        new_energy,
                        float(do_mg_l) if (do_mg_l is not None and decision.validation.valid) else (None if fault_injected else do_mg_l),
                        temp_c,
                        ph,
                        tds_ppm,
                        decision.risk_status,
                        0 if decision.validation.valid else 1,
                        decision.validation.reason,
                        observed_at,
                        now,
                        pond["id"],
                    ),
                )

            if not out_of_order and new_cmd != prev_cmd:
                self.conn.execute(
                    """
                    INSERT INTO commands (pond_id, requested_by, mode, target_state, feedback_state, reason, created_at, confirmed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pond["id"],
                        actor_name,
                        decision.mode,
                        1 if new_cmd else 0,
                        feedback,
                        decision.decision_reason,
                        now,
                        None,
                    ),
                )
                append_audit(
                    self.conn,
                    "AERATOR_CMD",
                    actor_name,
                    actor_role,
                    f"{pond['code']} aerator -> {'ON' if new_cmd else 'OFF'} ({decision.mode})",
                    pond_id=pond["id"],
                    details={"reason": decision.decision_reason, "feedback": feedback},
                    created_at=now,
                    actor_user_id=actor_user_id,
                    actor_device_id=actor_device_id,
                )

            if not out_of_order and source in {"MANUAL_FIELD_ENTRY", "ESP32_EMULATOR_SIM"}:
                append_audit(
                    self.conn,
                    "MANUAL_READING_RECORDED" if source == "MANUAL_FIELD_ENTRY" else "SYNTHETIC_EMULATOR_READING",
                    actor_name,
                    actor_role,
                    f"{pond['code']} observation recorded ({quality_status}) via {measurement_method}",
                    pond_id=pond["id"],
                    details={
                        "measurement_method": measurement_method,
                        "quality_status": quality_status,
                        "observed_at": observed_at,
                        "measurement_note_present": bool(measurement_note),
                    },
                    created_at=now,
                    actor_user_id=actor_user_id,
                    actor_device_id=actor_device_id,
                )

            if not out_of_order and decision.interlock_active and not pond["fault_active"]:
                append_audit(
                    self.conn,
                    "FAULT_INTERLOCK_HOLD",
                    "Safety Interlock",
                    actor_role,
                    f"{pond['code']} sensor fault ({decision.validation.reason}): auto-OFF inhibited, held {'ON' if new_cmd else 'OFF'}",
                    pond_id=pond["id"],
                    details=decision.to_dict(),
                    created_at=now,
                    actor_user_id=actor_user_id,
                    actor_device_id=actor_device_id,
                )

            created_alert = None
            if not out_of_order and decision.risk_status in ("Critical", "Warning", "Fault"):
                existing = self.conn.execute(
                    """
                    SELECT id FROM alerts
                    WHERE pond_id = ? AND severity = ? AND status IN ('OPEN', 'ACKNOWLEDGED')
                    LIMIT 1
                    """,
                    (pond["id"], decision.risk_status),
                ).fetchone()
                if not existing:
                    title_map = {
                        "Critical": f"Critically low DO in {pond['name']}",
                        "Warning": f"DO declining in {pond['name']}",
                        "Fault": f"Sensor fault interlock active in {pond['name']}",
                    }
                    cur = self.conn.execute(
                        """
                        INSERT INTO alerts (pond_id, severity, title, message, status, do_at_trigger, triggered_at)
                        VALUES (?, ?, ?, ?, 'OPEN', ?, ?)
                        """,
                        (
                            pond["id"],
                            decision.risk_status,
                            title_map[decision.risk_status],
                            decision.decision_reason,
                            do_mg_l if decision.validation.valid else None,
                            now,
                        ),
                    )
                    created_alert = cur.lastrowid
                    append_audit(
                        self.conn,
                        "ALERT_TRIGGERED",
                        actor_name,
                        actor_role,
                        f"{decision.risk_status} alert raised on {pond['code']}: {decision.decision_reason}",
                        pond_id=pond["id"],
                        details={"alert_id": created_alert, "do_mg_l": do_mg_l},
                        created_at=now,
                        actor_user_id=actor_user_id,
                        actor_device_id=actor_device_id,
                    )

            self.conn.commit()
            updated_pond = dict(
                self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond["id"],)).fetchone()
            )
            return 200, {
                "pond": updated_pond,
                "decision": decision.to_dict(),
                "reading": {
                    "do_mg_l": do_mg_l,
                    "unit": "mg/L",
                    "observed_at": observed_at,
                    "received_at": received_at,
                    "observed_at_source": observed_at_source,
                    "quality_status": quality_status,
                    "quality_flags": quality_flags,
                    "calibration_status": calibration_status,
                    "measurement_method": measurement_method,
                    "recorded_by_user_id": actor_user_id,
                    "measurement_note": measurement_note or None,
                    "sequence_id": sequence_id,
                    "payload_sha256": raw_hash,
                },
                "duplicate": False,
                "out_of_order": out_of_order,
                "alert_created_id": created_alert,
            }

    def create_pond(
        self, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        """Create a pond inside the authenticated user's active farm."""
        code = str(payload.get("code") or "").strip().upper()
        name = str(payload.get("name") or "").strip()
        species = str(payload.get("species") or "").strip()
        seed_batch_code = str(payload.get("seed_batch_code") or "NOT-RECORDED").strip()
        if not re.fullmatch(r"[A-Z0-9_-]{1,24}", code):
            return 400, {"error": "Pond code must contain 1–24 letters, numbers, hyphens or underscores"}
        if not name or len(name) > 120:
            return 400, {"error": "Pond name is required and must be at most 120 characters"}
        if not species or len(species) > 120:
            return 400, {"error": "Fish species is required and must be at most 120 characters"}
        if not seed_batch_code or len(seed_batch_code) > 80:
            return 400, {"error": "Seed batch code must be at most 80 characters"}
        try:
            stocking_count = int(payload.get("stocking_count", 0))
            biomass_kg = float(payload.get("biomass_kg", 0))
            volume_m3 = float(payload.get("volume_m3", 0))
            on_threshold = float(payload.get("on_threshold", 4.0))
            off_threshold = float(payload.get("off_threshold", 5.2))
            aerator_kw = float(payload.get("aerator_kw", 1.5))
        except (TypeError, ValueError, OverflowError):
            return 400, {"error": "Stocking, biomass, volume and control settings must be valid numbers"}
        numeric_values = (biomass_kg, volume_m3, on_threshold, off_threshold, aerator_kw)
        if not all(math.isfinite(value) for value in numeric_values):
            return 400, {"error": "Numeric pond settings must be finite values"}
        if stocking_count < 0 or stocking_count > 100_000_000:
            return 400, {"error": "Stocking count must be between 0 and 100,000,000"}
        if biomass_kg < 0 or biomass_kg > 100_000_000:
            return 400, {"error": "Biomass must be between 0 and 100,000,000 kg"}
        if volume_m3 <= 0 or volume_m3 > 100_000_000:
            return 400, {"error": "Water volume must be greater than 0 and at most 100,000,000 m³"}
        if not (0 < on_threshold < off_threshold <= 20):
            return 400, {"error": "Dissolved oxygen thresholds must satisfy 0 < ON threshold < OFF threshold ≤ 20 mg/L"}
        if not (0 < aerator_kw <= 1000):
            return 400, {"error": "Aerator power must be greater than 0 and at most 1,000 kW"}

        farm_id = str(user.get("farm_id") or "")
        if not farm_id:
            return 403, {"error": "An active farm membership is required"}
        pond_id = "pond-" + secrets.token_hex(10)
        now = utc_now_iso()
        with self.lock, self.conn:
            if not self.conn.execute(
                "SELECT 1 FROM farm_memberships WHERE user_id = ? AND farm_id = ?",
                (user["id"], farm_id),
            ).fetchone():
                return 403, {"error": "You do not have access to the active farm"}
            if self.conn.execute(
                "SELECT 1 FROM ponds WHERE farm_id = ? AND UPPER(code) = ?",
                (farm_id, code),
            ).fetchone():
                return 409, {"error": "A pond with this code already exists in this farm"}
            self.conn.execute(
                """INSERT INTO ponds
                   (id, farm_id, code, name, species, seed_batch_code, stocking_count,
                    biomass_kg, volume_m3, on_threshold, off_threshold, aerator_kw, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (pond_id, farm_id, code, name, species, seed_batch_code, stocking_count,
                 biomass_kg, volume_m3, on_threshold, off_threshold, aerator_kw, now),
            )
            append_audit(
                self.conn, "POND_CREATED", actor_name=user["display_name"], actor_role=user["role"],
                summary=f"Created pond {code} · {name}",
                details={
                    "pond_id": pond_id, "code": code, "species": species,
                    "stocking_count": stocking_count, "volume_m3": volume_m3,
                },
                farm_id=farm_id, actor_user_id=user["id"],
            )
        return 201, {"ok": True, "pond": {
            "id": pond_id, "farm_id": farm_id, "code": code, "name": name,
            "species": species, "seed_batch_code": seed_batch_code,
            "stocking_count": stocking_count, "biomass_kg": biomass_kg,
            "volume_m3": volume_m3, "on_threshold": on_threshold,
            "off_threshold": off_threshold, "mode": "AUTO",
        }}

    def command_pond(
        self, pond_id: str, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        if not self.actuation_enabled:
            return 403, {
                "error": "PondIQ is in read-only monitoring mode; actuation is disabled",
                "code": "ACTUATION_DISABLED",
            }
        with self.lock, self.conn:
            row = self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond_id,)).fetchone()
            if not row:
                return 404, {"error": "Pond not found"}
            pond = dict(row)

            mode = str(payload.get("mode", pond["mode"])).upper()
            if mode not in ("AUTO", "MANUAL"):
                return 400, {"error": "mode must be AUTO or MANUAL"}

            target_state = payload.get("target_state")
            if mode == "MANUAL" and target_state is None:
                target_state = bool(pond["aerator_commanded"])

            decision = evaluate_pond_control(
                do_mg_l=pond["current_do"],
                previous_aerator_on=bool(pond["aerator_commanded"]),
                mode=mode,
                manual_aerator_on=bool(target_state) if target_state is not None else None,
                on_threshold=float(pond["on_threshold"]),
                off_threshold=float(pond["off_threshold"]),
                temp_c=pond["current_temp"],
                ph=pond["current_ph"],
                tds_ppm=pond["current_tds"],
                fault_injected=bool(pond["fault_active"]),
            )

            now = utc_now_iso()
            # Never infer physical state from a software command.
            feedback = "UNVERIFIED"
            self.conn.execute(
                """
                UPDATE ponds
                SET mode = ?, aerator_commanded = ?, aerator_feedback = ?, updated_at = ?
                WHERE id = ?
                """,
                (decision.mode, 1 if decision.aerator_command else 0, feedback, now, pond_id),
            )
            self.conn.execute(
                """
                INSERT INTO commands (pond_id, requested_by, mode, target_state, feedback_state, reason, created_at, confirmed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pond_id,
                    user["display_name"],
                    decision.mode,
                    1 if decision.aerator_command else 0,
                    feedback,
                    decision.decision_reason,
                    now,
                    None,
                ),
            )
            append_audit(
                self.conn,
                "AERATOR_CMD",
                user["display_name"],
                user["role"],
                f"{pond['code']} set to {decision.mode}, aerator {'ON' if decision.aerator_command else 'OFF'} ({feedback})",
                pond_id=pond_id,
                details=decision.to_dict(),
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            updated = dict(self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond_id,)).fetchone())
            return 200, {"pond": updated, "decision": decision.to_dict()}

    def configure_pond(
        self, pond_id: str, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        with self.lock, self.conn:
            row = self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond_id,)).fetchone()
            if not row:
                return 404, {"error": "Pond not found"}
            pond = dict(row)

            on_t = float(payload.get("on_threshold", pond["on_threshold"]))
            off_t = float(payload.get("off_threshold", pond["off_threshold"]))
            if on_t >= off_t:
                return 400, {"error": "on_threshold must be strictly lower than off_threshold for hysteresis"}

            species = str(payload.get("species", pond["species"]))
            seed_batch = str(payload.get("seed_batch_code", pond["seed_batch_code"]))
            stocking = int(payload.get("stocking_count", pond["stocking_count"]))
            biomass = float(payload.get("biomass_kg", pond["biomass_kg"]))
            aerator_kw = float(payload.get("aerator_kw", pond["aerator_kw"]))

            now = utc_now_iso()
            self.conn.execute(
                """
                UPDATE ponds
                SET species = ?, seed_batch_code = ?, stocking_count = ?, biomass_kg = ?,
                    on_threshold = ?, off_threshold = ?, aerator_kw = ?, updated_at = ?
                WHERE id = ?
                """,
                (species, seed_batch, stocking, biomass, on_t, off_t, aerator_kw, now, pond_id),
            )
            append_audit(
                self.conn,
                "POND_CONFIG",
                user["display_name"],
                user["role"],
                f"Updated {pond['code']} config (batch {seed_batch}, hysteresis {on_t:.1f}–{off_t:.1f} mg/L)",
                pond_id=pond_id,
                details=payload,
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            updated = dict(self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond_id,)).fetchone())
            return 200, {"pond": updated}

    def set_pond_fault(
        self, pond_id: str, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        fault_active = bool(payload.get("fault_active", True))
        with self.lock:
            row = self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond_id,)).fetchone()
            if not row:
                return 404, {"error": "Pond not found"}
            pond = dict(row)
            restored_do = payload.get("do_mg_l", 5.1 if not fault_active else None)
            return self.ingest_telemetry(
                {
                    "pond_id": pond_id,
                    "do_mg_l": None if fault_active else restored_do,
                    "temp_c": pond["current_temp"],
                    "ph": pond["current_ph"],
                    "tds_ppm": pond["current_tds"],
                    "fault_injected": fault_active,
                    "source": "TECHNICIAN_CONSOLE",
                },
                actor_name=user["display_name"],
                actor_role=user["role"],
                actor_user_id=user["id"],
            )

    def acknowledge_alert(
        self, alert_id: int, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        with self.lock, self.conn:
            row = self.conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
            if not row:
                return 404, {"error": "Alert not found"}
            alert = dict(row)
            if alert["status"] == "RESOLVED":
                return 400, {"error": "Alert is already resolved"}

            note = str(payload.get("note") or "Acknowledged by operator; inspecting pond.").strip()
            now = utc_now_iso()
            self.conn.execute(
                """
                UPDATE alerts
                SET status = 'ACKNOWLEDGED', acknowledged_by = ?, acknowledged_at = ?, ack_note = ?
                WHERE id = ?
                """,
                (user["display_name"], now, note, alert_id),
            )
            append_audit(
                self.conn,
                "ALERT_ACK",
                user["display_name"],
                user["role"],
                f"Acknowledged alert #{alert_id} ({alert['title']}): {note}",
                pond_id=alert["pond_id"],
                details={"alert_id": alert_id, "note": note},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            updated = dict(self.conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone())
            return 200, {"alert": updated}

    def record_corrective_action(
        self, alert_id: int, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        action = str(payload.get("action") or "").strip()
        if not action:
            return 400, {"error": "Corrective action description is required"}
        if len(action) > 2000:
            return 400, {"error": "Corrective action description must be 2000 characters or fewer"}
        with self.lock, self.conn:
            row = self.conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
            if not row:
                return 404, {"error": "Alert not found"}
            alert = dict(row)
            if alert["status"] == "OPEN":
                return 409, {"error": "Acknowledge the alert before recording a corrective action"}
            if alert["status"] == "RESOLVED":
                return 409, {"error": "Cannot add a corrective action after the alert is resolved"}
            now = utc_now_iso()
            append_audit(
                self.conn,
                "CORRECTIVE_ACTION_RECORDED",
                user["display_name"],
                user["role"],
                f"Corrective action for alert #{alert_id} ({alert['title']}): {action}",
                pond_id=alert["pond_id"],
                details={"alert_id": alert_id, "action": action, "provenance": "OPERATOR_RECORDED"},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            return 201, {"action": action, "alert_id": alert_id, "recorded_at": now, "provenance": "OPERATOR_RECORDED"}

    def verify_recovery(
        self, alert_id: int, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        with self.lock, self.conn:
            row = self.conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
            if not row:
                return 404, {"error": "Alert not found"}
            alert = dict(row)
            if alert["status"] == "OPEN":
                return 409, {"error": "Acknowledge the alert before verifying recovery"}
            if alert["status"] == "RESOLVED":
                return 409, {"error": "Alert recovery has already been verified"}
            if payload.get("force_verify"):
                return 400, {"error": "Force verification is not supported; recovery must be proven by accepted telemetry"}

            pond = dict(self.conn.execute("SELECT * FROM ponds WHERE id = ?", (alert["pond_id"],)).fetchone())
            latest = self.conn.execute(
                """SELECT do_mg_l, valid, quality_status, observed_at, received_at
                   FROM readings WHERE pond_id = ? AND quality_status != 'OUT_OF_ORDER'
                   ORDER BY observed_at DESC, id DESC LIMIT 1""",
                (alert["pond_id"],),
            ).fetchone()
            if pond["fault_active"] or not latest or not latest["valid"] or latest["do_mg_l"] is None:
                return 400, {"error": "Cannot verify recovery without a valid, fault-free accepted DO reading"}
            if latest["quality_status"] in ("STALE", "INVALID", "OUT_OF_ORDER"):
                return 400, {"error": "Latest DO telemetry is not eligible for recovery verification"}
            try:
                latest_observed = datetime.fromisoformat(str(latest["observed_at"]).replace("Z", "+00:00"))
                alert_triggered = datetime.fromisoformat(str(alert["triggered_at"]).replace("Z", "+00:00"))
                if latest_observed.tzinfo is None or alert_triggered.tzinfo is None:
                    raise ValueError("timezone required")
            except (TypeError, ValueError):
                return 400, {"error": "Accepted reading or alert timestamp is invalid"}
            if latest_observed < alert_triggered:
                return 400, {"error": "A subsequent accepted DO reading is required before recovery can be verified"}

            recovery_do = float(latest["do_mg_l"])
            supplied_recovery_do = payload.get("recovery_do")
            if supplied_recovery_do is not None:
                try:
                    supplied_recovery_do = float(supplied_recovery_do)
                except (TypeError, ValueError, OverflowError):
                    return 400, {"error": "recovery_do must match the latest accepted telemetry value"}
                if not math.isfinite(supplied_recovery_do) or not math.isclose(supplied_recovery_do, recovery_do, abs_tol=0.01):
                    return 409, {
                        "error": "recovery_do does not match the latest accepted telemetry value",
                        "code": "RECOVERY_READING_MISMATCH",
                        "accepted_do_mg_l": recovery_do,
                    }
            if recovery_do < 4.0:
                return 400, {
                    "error": f"Latest accepted DO ({recovery_do:.2f} mg/L) is below the prototype recovery check of 4.0 mg/L"
                }

            note = str(
                payload.get("note")
                or f"Subsequent accepted DO telemetry reached {recovery_do:.2f} mg/L; physical aerator feedback remains unverified."
            ).strip()
            now = utc_now_iso()
            self.conn.execute(
                """
                UPDATE alerts
                SET status = 'RESOLVED',
                    acknowledged_by = COALESCE(acknowledged_by, ?),
                    acknowledged_at = COALESCE(acknowledged_at, ?),
                    resolved_by = ?,
                    resolved_at = ?,
                    recovery_do = ?,
                    recovery_note = ?
                WHERE id = ?
                """,
                (user["display_name"], now, user["display_name"], now, float(recovery_do), note, alert_id),
            )
            append_audit(
                self.conn,
                "RECOVERY_VERIFIED",
                user["display_name"],
                user["role"],
                f"Verified recovery for alert #{alert_id} on {pond['code']} at {float(recovery_do):.2f} mg/L",
                pond_id=pond["id"],
                details={"alert_id": alert_id, "recovery_do": float(recovery_do), "note": note},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            updated = dict(self.conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone())
            return 200, {"alert": updated}

    def record_calibration(
        self, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        device_id = payload.get("device_id")
        parameter = str(payload.get("parameter") or "DO (mg/L)").strip()
        ref_val = payload.get("reference_value")
        meas_val = payload.get("measured_value")
        notes = str(payload.get("notes") or "")[:2000]
        method = str(payload.get("method") or "").strip()[:120] or None
        reference_instrument_id = str(payload.get("reference_instrument_id") or "").strip()[:120] or None
        evidence_ref = str(payload.get("evidence_ref") or "").strip()[:500] or None
        uncertainty = payload.get("uncertainty_mg_l")
        temperature_c = payload.get("temperature_c")
        expires_at = payload.get("expires_at")
        if not device_id or ref_val is None or meas_val is None:
            return 400, {"error": "device_id, reference_value, and measured_value are required"}
        try:
            ref_val = float(ref_val)
            meas_val = float(meas_val)
            if not math.isfinite(ref_val) or not math.isfinite(meas_val) or not 0 <= ref_val <= 30 or not 0 <= meas_val <= 30:
                raise ValueError
            if uncertainty is not None:
                uncertainty = float(uncertainty)
                if not math.isfinite(uncertainty) or uncertainty < 0 or uncertainty > 30:
                    raise ValueError
            if temperature_c is not None:
                temperature_c = float(temperature_c)
                if not math.isfinite(temperature_c) or not -5 <= temperature_c <= 60:
                    raise ValueError
            if expires_at:
                expiry_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
                if expiry_dt.tzinfo is None:
                    raise ValueError
                expires_at = expiry_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except (TypeError, ValueError, OverflowError):
            return 400, {"error": "Calibration values must be finite and in range; expiry must include a timezone"}
        with self.lock, self.conn:
            dev = self.conn.execute("SELECT * FROM devices WHERE id = ?", (device_id,)).fetchone()
            if not dev:
                return 404, {"error": "Device not found"}
            offset_val = round(float(ref_val) - float(meas_val), 3)
            now = utc_now_iso()
            cur = self.conn.execute(
                """
                INSERT INTO calibrations (
                    device_id, pond_id, parameter, offset_value, reference_value, measured_value,
                    performed_by, notes, calibrated_at, method, reference_instrument_id,
                    uncertainty_mg_l, temperature_c, expires_at, evidence_ref, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'RECORDED_UNVERIFIED')
                """,
                (
                    device_id,
                    dev["pond_id"],
                    parameter,
                    offset_val,
                    float(ref_val),
                    float(meas_val),
                    user["display_name"],
                    notes,
                    now,
                    method,
                    reference_instrument_id,
                    uncertainty,
                    temperature_c,
                    expires_at,
                    evidence_ref,
                ),
            )
            self.conn.execute(
                "UPDATE devices SET status = 'ONLINE', last_heartbeat = ? WHERE id = ?",
                (now, device_id),
            )
            append_audit(
                self.conn,
                "CALIBRATION",
                user["display_name"],
                user["role"],
                f"Calibrated {dev['hardware_id']} ({parameter}, offset {offset_val:+.3f})",
                pond_id=dev["pond_id"],
                details={"calibration_id": cur.lastrowid, "offset": offset_val, "notes": notes,
                         "verification_status": "RECORDED_UNVERIFIED", "reference_instrument_id": reference_instrument_id,
                         "method": method, "evidence_ref": evidence_ref},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            return 201, {"id": cur.lastrowid, "offset_value": offset_val,
                         "verification_status": "RECORDED_UNVERIFIED"}

    def register_device(
        self, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        pond_id = payload.get("pond_id")
        hardware_id = str(payload.get("hardware_id") or "").strip()
        device_type = str(payload.get("device_type") or "ESP32 Edge Gateway")
        protocol = str(payload.get("protocol") or "HTTP-JSON")
        firmware = str(payload.get("firmware_version") or "v1.4.2")
        if not pond_id or not hardware_id:
            return 400, {"error": "pond_id and hardware_id are required"}

        with self.lock, self.conn:
            pond = self.conn.execute("SELECT * FROM ponds WHERE id = ?", (pond_id,)).fetchone()
            if not pond:
                return 404, {"error": "Pond not found"}
            existing = self.conn.execute(
                "SELECT id FROM devices WHERE hardware_id = ?", (hardware_id,)
            ).fetchone()
            if existing:
                return 400, {"error": f"hardware_id '{hardware_id}' already registered"}
            dev_id = f"dev-{secrets.token_hex(4)}"
            api_key = f"pk_live_{secrets.token_hex(16)}"
            now = utc_now_iso()
            self.conn.execute(
                """
                INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol, firmware_version, status, last_heartbeat, api_key, api_key_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'ONLINE', ?, '', ?, ?)
                """,
                (dev_id, pond_id, hardware_id, device_type, protocol, firmware, now, hash_device_api_key(api_key), now),
            )
            append_audit(
                self.conn,
                "DEVICE_REGISTERED",
                user["display_name"],
                user["role"],
                f"Registered device {hardware_id} ({protocol}) on {pond['code']}",
                pond_id=pond_id,
                details={"device_id": dev_id, "hardware_id": hardware_id},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            created = dict(self.conn.execute("SELECT * FROM devices WHERE id = ?", (dev_id,)).fetchone())
            created.pop("api_key", None)
            created.pop("api_key_hash", None)
            return 201, {"device": created, "api_key_once": api_key}

    def rotate_device_key(
        self, device_id: str, user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        """Replace a device credential and return the new high-entropy key once."""
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT id, pond_id, hardware_id FROM devices WHERE id = ?", (device_id,)
            ).fetchone()
            if not row:
                return 404, {"error": "Device not found"}
            api_key = f"pk_live_{secrets.token_hex(16)}"
            now = utc_now_iso()
            self.conn.execute(
                "UPDATE devices SET api_key = '', api_key_hash = ? WHERE id = ?",
                (hash_device_api_key(api_key), device_id),
            )
            append_audit(
                self.conn,
                "DEVICE_KEY_ROTATED",
                user["display_name"],
                user["role"],
                f"Rotated device credential for {row['hardware_id']}",
                pond_id=row["pond_id"],
                details={"device_id": device_id, "hardware_id": row["hardware_id"]},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            return 200, {"device_id": device_id, "api_key_once": api_key}

    def revoke_device_key(
        self, device_id: str, user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        """Revoke the active device credential without deleting device history."""
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT id, pond_id, hardware_id FROM devices WHERE id = ?", (device_id,)
            ).fetchone()
            if not row:
                return 404, {"error": "Device not found"}
            now = utc_now_iso()
            self.conn.execute(
                "UPDATE devices SET api_key = '', api_key_hash = NULL WHERE id = ?",
                (device_id,),
            )
            append_audit(
                self.conn,
                "DEVICE_KEY_REVOKED",
                user["display_name"],
                user["role"],
                f"Revoked device credential for {row['hardware_id']}",
                pond_id=row["pond_id"],
                details={"device_id": device_id, "hardware_id": row["hardware_id"]},
                created_at=now,
                actor_user_id=user["id"],
            )
            self.conn.commit()
            return 200, {"device_id": device_id, "credential_status": "REVOKED"}

    def create_handover(
        self, payload: dict[str, Any], user: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        shift_name = str(payload.get("shift_name") or "Shift Handover").strip()
        incoming_user = str(payload.get("incoming_user") or "Next Shift Lead").strip()
        priority_ponds = str(payload.get("priority_ponds") or "All normal").strip()
        summary = str(payload.get("summary") or "").strip()
        if not summary:
            return 400, {"error": "summary is required"}

        with self.lock, self.conn:
            now = utc_now_iso()
            cur = self.conn.execute(
                """
                INSERT INTO shift_handovers (farm_id, shift_name, outgoing_user, incoming_user, priority_ponds, summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user["farm_id"], shift_name, user["display_name"], incoming_user, priority_ponds, summary, now),
            )
            append_audit(
                self.conn,
                "SHIFT_HANDOVER",
                user["display_name"],
                user["role"],
                f"Shift handover ({shift_name}) to {incoming_user}: {priority_ponds}",
                details={"handover_id": cur.lastrowid},
                created_at=now,
                farm_id=user["farm_id"],
                actor_user_id=user["id"],
            )
            self.conn.commit()
            row = dict(
                self.conn.execute("SELECT * FROM shift_handovers WHERE id = ?", (cur.lastrowid,)).fetchone()
            )
            return 201, {"handover": row}

    @staticmethod
    def _csv_safe_text(value: Any) -> Any:
        """Neutralize spreadsheet formulas in untrusted textual CSV cells."""
        if not isinstance(value, str):
            return value
        candidate = value.lstrip(" \t\r\n")
        if candidate.startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
            return "'" + value
        return value
    def export_report_csv(self, farm_id: Optional[str] = None) -> str:
        overview = self.get_overview(farm_id)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "Pond Code",
            "Pond Name",
            "Species",
            "Seed Batch",
            "Biomass (kg)",
            "Current DO (mg/L)",
            "Temp (C)",
            "pH",
            "TDS (ppm)",
            "Risk Status",
            "Mode",
            "Aerator Feedback",
            "Runtime (hrs)",
            "Energy (kWh)",
        ])
        for p in overview["ponds"]:
            writer.writerow([
                self._csv_safe_text(p["code"]),
                self._csv_safe_text(p["name"]),
                self._csv_safe_text(p["species"]),
                self._csv_safe_text(p["seed_batch_code"]),
                p["biomass_kg"],
                p["current_do"] if p["current_do"] is not None else "FAULT",
                p["current_temp"],
                p["current_ph"],
                p["current_tds"],
                self._csv_safe_text(p["current_risk"]),
                self._csv_safe_text(p["mode"]),
                self._csv_safe_text(p["aerator_feedback"]),
                p["runtime_hours"],
                p["energy_kwh"],
            ])
        return buf.getvalue()

    def create_pilot_enquiry(self, payload: dict[str, Any], deletion_token_hash: str) -> tuple[int, dict[str, Any]]:
        """Persist a minimal, consented prospect enquiry. Contact fields never enter logs."""
        name = str(payload.get("contact_name") or "").strip()
        phone = re.sub(r"\s+", " ", str(payload.get("phone") or "").strip()) or None
        email = str(payload.get("email") or "").strip().lower() or None
        preferred = str(payload.get("preferred_contact") or "").strip().upper()
        district = str(payload.get("district") or "").strip()
        farm_type = str(payload.get("farm_type") or "").strip().upper()
        challenge = str(payload.get("biggest_challenge") or "").strip().upper()
        notes = str(payload.get("notes") or "").strip() or None
        try:
            pond_count = int(payload.get("pond_count"))
        except (TypeError, ValueError):
            return 400, {"error": "pond_count must be a whole number from 1 to 250"}
        districts = {"Mysuru", "Mandya", "Hassan", "Chamarajanagar", "Kodagu", "Other Karnataka district"}
        farm_types = {"CARP_POND", "TILAPIA", "BIOFLOC", "HATCHERY", "FARM_POND", "OTHER"}
        challenges = {"DO_MONITORING", "NIGHTTIME_OXYGEN", "AERATOR_ENERGY", "WATER_QUALITY", "MULTI_POND_RECORDS", "SHIFT_HANDOVER", "OTHER"}
        if len(name) < 2 or len(name) > 120:
            return 400, {"error": "contact_name must contain 2–120 characters"}
        if not phone and not email:
            return 400, {"error": "Provide a phone number or email address"}
        if phone and (len(phone) > 32 or not re.fullmatch(r"[+0-9][0-9 ()-]{6,30}", phone)):
            return 400, {"error": "Enter a valid phone number"}
        if email and (len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
            return 400, {"error": "Enter a valid email address"}
        if preferred not in {"PHONE", "WHATSAPP", "EMAIL"} or (preferred in {"PHONE", "WHATSAPP"} and not phone) or (preferred == "EMAIL" and not email):
            return 400, {"error": "Preferred contact method must match the contact details provided"}
        if district not in districts or farm_type not in farm_types or challenge not in challenges:
            return 400, {"error": "Select a valid district, farm type, and operational challenge"}
        if not 1 <= pond_count <= 250:
            return 400, {"error": "pond_count must be between 1 and 250"}
        if notes and len(notes) > 800:
            return 400, {"error": "notes must be 800 characters or fewer"}
        if payload.get("consent") is not True:
            return 400, {"error": "Explicit contact consent is required"}
        if len(deletion_token_hash) != 64:
            return 400, {"error": "Invalid deletion token"}

        enquiry_id = "pi_" + secrets.token_hex(12)
        created_at = utc_now_iso()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM pilot_enquiries WHERE created_at < ?", (cutoff,))
            self.conn.execute(
                """INSERT INTO pilot_enquiries (
                    id, contact_name, phone, email, preferred_contact, district,
                    farm_type, pond_count, biggest_challenge, notes, consent_at,
                    created_at, status, deletion_token_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEW', ?)""",
                (enquiry_id, name, phone, email, preferred, district, farm_type,
                 pond_count, challenge, notes, created_at, created_at, deletion_token_hash),
            )
        return 201, {"ok": True, "id": enquiry_id, "status": "NEW", "created_at": created_at}

    def delete_pilot_enquiry(self, enquiry_id: str, deletion_token: str) -> tuple[int, dict[str, Any]]:
        if not isinstance(deletion_token, str) or len(deletion_token) < 24 or len(deletion_token) > 128:
            return 404, {"error": "Enquiry or deletion token not found"}
        token_hash = hashlib.sha256(deletion_token.encode("utf-8")).hexdigest()
        with self.lock, self.conn:
            cursor = self.conn.execute(
                "DELETE FROM pilot_enquiries WHERE id = ? AND deletion_token_hash = ?",
                (enquiry_id, token_hash),
            )
            if cursor.rowcount != 1:
                return 404, {"error": "Enquiry or deletion token not found"}
        return 200, {"ok": True, "deleted": True}

    def can_manage_pilot_enquiries(self, user: Optional[dict[str, Any]]) -> bool:
        """Only the designated platform inbox owner may view global prospect PII."""
        if not user or str(user.get("role") or "").lower() != "admin":
            return False
        if self.environment != "production":
            return True
        allowed_ids = {
            value.strip()
            for value in os.environ.get("PONDIQ_PILOT_ADMIN_USER_IDS", "").split(",")
            if value.strip()
        }
        return bool(user.get("id") and user["id"] in allowed_ids)

    def list_pilot_enquiries(self) -> list[dict[str, Any]]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM pilot_enquiries WHERE created_at < ?", (cutoff,))
            rows = self.conn.execute(
                """SELECT id, contact_name, phone, email, preferred_contact,
                          district, farm_type, pond_count, biggest_challenge, notes,
                          consent_at, created_at, status
                   FROM pilot_enquiries ORDER BY created_at DESC LIMIT 200"""
            ).fetchall()
            return [dict(row) for row in rows]

    def update_pilot_enquiry_status(self, enquiry_id: str, status: str, user: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        normalized = str(status or "").strip().upper()
        if normalized not in {"NEW", "CONTACTED", "QUALIFIED", "DECLINED"}:
            return 400, {"error": "status must be NEW, CONTACTED, QUALIFIED, or DECLINED"}
        with self.lock, self.conn:
            row = self.conn.execute("SELECT status FROM pilot_enquiries WHERE id = ?", (enquiry_id,)).fetchone()
            if not row:
                return 404, {"error": "Pilot enquiry not found"}
            previous = row["status"]
            self.conn.execute("UPDATE pilot_enquiries SET status = ? WHERE id = ?", (normalized, enquiry_id))
            append_audit(
                self.conn,
                "PILOT_ENQUIRY_STATUS_UPDATED",
                user["display_name"],
                user["role"],
                f"Pilot enquiry {enquiry_id} status changed from {previous} to {normalized}",
                farm_id=user["farm_id"],
                actor_user_id=user["id"],
                details={"enquiry_id": enquiry_id, "previous_status": previous, "status": normalized},
            )
        return 200, {"ok": True, "id": enquiry_id, "status": normalized}

    def reset_demo(self) -> dict[str, Any]:
        if not self.demo_reset_enabled:
            raise PermissionError("Demo reset is disabled in production")
        with self.lock:
            for table in [
                "audit_logs",
                "shift_handovers",
                "commands",
                "alerts",
                "readings",
                "calibrations",
                "devices",
                "ponds",
                "sessions",
                "users",
                "farms",
            ]:
                self.conn.execute(f"DELETE FROM {table};")
            self.conn.commit()
            seed_demo_data(self.conn)
            return {"status": "reset_complete"}


def make_handler(app: PondIQApp):
    class PondIQHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def handle_one_request(self) -> None:
            self.request_id = secrets.token_hex(16)
            self.response_csp = None
            super().handle_one_request()

        def log_message(self, format: str, *args: Any) -> None:
            # Avoid default request-line logging, which can include query parameters.
            return

        def log_request(self, code: Any = "-", size: Any = "-") -> None:
            logging.getLogger("pondiq.access").info(
                json.dumps({
                    "event": "http_request",
                    "request_id": getattr(self, "request_id", None),
                    "method": getattr(self, "command", None),
                    "path": urlparse(getattr(self, "path", "/")).path,
                    "status": str(code),
                    "response_bytes": str(size),
                    "client_ip": self._client_ip(),
                }, separators=(",", ":"))
            )

        def end_headers(self) -> None:
            self.send_header("X-Request-ID", getattr(self, "request_id", "unknown"))
            if getattr(self, "response_csp", None):
                self.send_header("Content-Security-Policy", self.response_csp)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Permissions-Policy", "camera=(), geolocation=(), microphone=()")
            super().end_headers()

        def _send_json(self, status: int, data: Any) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, status: int, text: str, content_type: str = "text/plain; charset=utf-8") -> None:
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            raw_length = self.headers.get("Content-Length", "0") or "0"
            try:
                length = int(raw_length)
            except (TypeError, ValueError) as exc:
                raise ValueError("Invalid Content-Length") from exc
            if length < 0:
                raise ValueError("Invalid Content-Length")
            if length > MAX_REQUEST_BODY_BYTES:
                raise RequestBodyTooLarge("Request body exceeds the 1 MiB limit")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON request body must be an object")
            return payload

        def _client_ip(self) -> str:
            remote = self.client_address[0] if self.client_address else "unknown"
            try:
                remote_ip = ipaddress.ip_address(remote)
            except ValueError:
                return "unknown"
            if not any(remote_ip in network for network in app.trusted_proxy_networks):
                return str(remote_ip)

            forwarded = self.headers.get("X-Forwarded-For", "")
            if not forwarded:
                return str(remote_ip)
            try:
                chain = [ipaddress.ip_address(item.strip()) for item in forwarded.split(",")]
            except ValueError:
                return str(remote_ip)
            for candidate in reversed(chain + [remote_ip]):
                if any(candidate in network for network in app.trusted_proxy_networks):
                    continue
                return str(candidate)
            return str(remote_ip)

        def _current_user(self) -> Optional[dict[str, Any]]:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return None
            user = app.authenticate_token(auth[7:].strip())
            if not user or not user.get("farm_ids"):
                return None
            requested_farm = self.headers.get("X-Farm-ID")
            if requested_farm:
                if requested_farm not in user["farm_ids"]:
                    return None
                user["farm_id"] = requested_farm
            elif len(user["farm_ids"]) == 1:
                user["farm_id"] = user["farm_ids"][0]
            else:
                return None
            with app.lock:
                membership = app.conn.execute(
                    "SELECT role FROM farm_memberships WHERE user_id = ? AND farm_id = ?",
                    (user["id"], user["farm_id"]),
                ).fetchone()
            if not membership:
                return None
            user["role"] = membership["role"]
            user["permissions"] = sorted(ROLE_PERMISSIONS.get(user["role"], set()))
            return user

        def _require_permission(self, permission: str) -> Optional[dict[str, Any]]:
            user = self._current_user()
            if not user:
                self._send_json(401, {"error": "Authentication required"})
                return None
            if permission not in user["permissions"]:
                self._send_json(
                    403,
                    {
                        "error": f"Role '{user['role']}' lacks permission '{permission}'",
                        "required_permission": permission,
                    },
                )
                return None
            return user

        def do_OPTIONS(self) -> None:
            # Same-origin UI/API only; configure explicit origins if deployment changes.
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._send_json(200, {"status": "ok", "service": "PondIQ", "time": utc_now_iso()})
                return
            if path == "/api/health/ready":
                try:
                    with app.lock:
                        app.conn.execute("SELECT 1").fetchone()
                    app.login_limiter.ready()
                    self._send_json(200, {"status": "ready", "service": "PondIQ", "time": utc_now_iso()})
                except (sqlite3.Error, RateLimitUnavailable):
                    self._send_json(503, {"status": "not_ready", "service": "PondIQ", "time": utc_now_iso()})
                return
            if path == "/api/overview":
                user = self._require_permission("view_ponds")
                if not user:
                    return
                self._send_json(200, app.get_overview(user["farm_id"], user["permissions"]))
                return
            if path == "/api/users":
                user = self._require_permission("manage_users")
                if not user:
                    return
                self._send_json(200, {"users": app.list_users(user["farm_id"]), "roles": sorted(ROLE_PERMISSIONS)})
                return
            if path == "/api/pilot-interest":
                user = self._require_permission("manage_users")
                if not user:
                    return
                if not app.can_manage_pilot_enquiries(user):
                    self._send_json(403, {"error": "Pilot enquiries require the designated platform inbox administrator"})
                    return
                self._send_json(200, {"enquiries": app.list_pilot_enquiries()})
                return
            if path == "/api/auth/me":
                user = self._current_user()
                if not user:
                    self._send_json(401, {"error": "Not authenticated"})
                    return
                self._send_json(200, {"user": user})
                return
            if path == "/api/reports/export":
                user = self._require_permission("export_reports")
                if not user:
                    return
                qs = parse_qs(parsed.query)
                fmt = qs.get("format", ["csv"])[0]
                if fmt == "json":
                    self._send_json(200, app.get_overview(user["farm_id"], user["permissions"]))
                else:
                    csv_data = app.export_report_csv(user["farm_id"])
                    body = csv_data.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/csv; charset=utf-8")
                    self.send_header("Content-Disposition", 'attachment; filename="pondiq-hatchery-report.csv"')
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                return

            if path.startswith("/api/"):
                self._send_json(404, {"error": f"Unknown endpoint {path}"})
                return

            self._serve_static(path)

        def do_DELETE(self) -> None:
            parts = [part for part in urlparse(self.path).path.split("/") if part]
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "pilot-interest":
                status, result = app.delete_pilot_enquiry(parts[2], self.headers.get("X-Deletion-Token", ""))
                self._send_json(status, result)
                return
            self._send_json(404, {"error": "Unknown endpoint"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                payload = self._read_json()
            except RequestBodyTooLarge:
                # The oversized body has not been consumed; close the connection
                # so unread bytes cannot be interpreted as a subsequent request.
                self.close_connection = True
                self._send_json(413, {"error": "Request body exceeds the 1 MiB limit"})
                return
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                self._send_json(400, {"error": f"Invalid JSON request: {exc}"})
                return

            if path == "/api/auth/login":
                username = str(payload.get("username") or "")
                password = str(payload.get("password") or "")
                client_ip = self._client_ip()
                try:
                    allowed, retry_after, reservation = app.login_limiter.check(client_ip, username)
                except RateLimitUnavailable:
                    self._send_json(503, {"error": "Login protection is temporarily unavailable"})
                    return
                if not allowed:
                    body = json.dumps({"error": "Too many login attempts. Try again later.", "retry_after_seconds": retry_after}).encode("utf-8")
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Retry-After", str(retry_after))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                res = app.login(username, password)
                if not res:
                    self._send_json(401, {"error": "Invalid username or password"})
                    return
                try:
                    app.login_limiter.clear_identity(client_ip, username, reservation)
                except RateLimitUnavailable:
                    app.logout(res["token"])
                    self._send_json(503, {"error": "Login protection is temporarily unavailable"})
                    return
                self._send_json(200, res)
                return

            if path == "/api/auth/register":
                if str(payload.get("website") or "").strip():
                    self._send_json(202, {"ok": True, "status": "RECEIVED"})
                    return
                username = str(payload.get("username") or "").strip().lower()
                client_ip = self._client_ip()
                try:
                    allowed, retry_after, _reservation = app.login_limiter.check(
                        client_ip, "signup:" + username
                    )
                except RateLimitUnavailable:
                    self._send_json(503, {"error": "Signup protection is temporarily unavailable. Please try again later."})
                    return
                if not allowed:
                    body = json.dumps({
                        "error": "Too many signup attempts. Try again later.",
                        "retry_after_seconds": retry_after,
                    }).encode("utf-8")
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Retry-After", str(retry_after))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                status, result = app.register_farm_account(
                    username=username,
                    display_name=str(payload.get("display_name") or ""),
                    password=str(payload.get("password") or ""),
                    farm_name=str(payload.get("farm_name") or ""),
                    location=str(payload.get("location") or ""),
                    district=str(payload.get("district") or ""),
                    hatchery_type=str(payload.get("hatchery_type") or "Freshwater"),
                )
                self._send_json(status, result)
                return

            if path == "/api/ponds":
                user = self._require_permission("manage_ponds")
                if not user:
                    return
                status, data = app.create_pond(payload, user)
                self._send_json(status, data)
                return

            if path == "/api/users":
                user = self._require_permission("manage_users")
                if not user:
                    return
                status, data = app.create_farm_user(
                    user["farm_id"],
                    str(payload.get("username") or ""),
                    str(payload.get("display_name") or ""),
                    str(payload.get("password") or ""),
                    str(payload.get("role") or "operator"),
                    user,
                )
                self._send_json(status, data)
                return

            if path == "/api/memberships":
                user = self._require_permission("manage_users")
                if not user:
                    return
                target_user_id = str(payload.get("user_id") or "")
                role = str(payload.get("role") or "")
                status, data = app.update_farm_membership(user["farm_id"], target_user_id, role, user)
                self._send_json(status, data)
                return

            if path == "/api/auth/logout":
                auth = self.headers.get("Authorization", "")
                token = auth[7:].strip() if auth.startswith("Bearer ") else None
                if not app.logout(token):
                    self._send_json(401, {"error": "Session is already invalid or expired"})
                    return
                self._send_json(200, {"ok": True})
                return

            if path == "/api/readings/manual":
                user = self._require_permission("record_readings")
                if not user:
                    return
                status, observation = normalize_manual_reading(payload)
                if status != 200:
                    self._send_json(status, observation)
                    return
                if not app.user_can_access_pond(user, observation["pond_id"]):
                    self._send_json(404, {"error": "Pond not found"})
                    return
                status, result = app.ingest_telemetry(
                    observation,
                    user["display_name"],
                    user["role"],
                    actor_user_id=user["id"],
                )
                self._send_json(status, result)
                return

            if path == "/api/pilot-interest":
                status, result = submit_pilot_enquiry(app, payload, self._client_ip())
                self._send_json(status, result)
                return
            if path == "/api/telemetry":
                device_key = self.headers.get("X-Device-Key") or payload.get("api_key")
                device = app.authenticate_device(device_key)
                user = self._current_user()
                if device:
                    # A device credential is bound to exactly one registered pond.
                    # Never trust caller-supplied pond/device identifiers.
                    if payload.get("pond_id") not in (None, device["pond_id"]):
                        self._send_json(403, {"error": "Device credential cannot submit telemetry for another pond"})
                        return
                    if payload.get("device_id") not in (None, device["id"]):
                        self._send_json(403, {"error": "Device credential cannot impersonate another device"})
                        return
                    actor_name = device["hardware_id"]
                    actor_role = "integrator"
                    payload["pond_id"] = device["pond_id"]
                    payload["device_id"] = device["id"]
                    # Device credentials are measurement-only; control policy
                    # and injected fault state remain server-owned.
                    for field in ("mode", "manual_aerator_on", "fault_injected"):
                        payload.pop(field, None)
                elif user and (
                    "ingest_telemetry" in user["permissions"]
                    or "command_aerator" in user["permissions"]
                    or "manage_faults" in user["permissions"]
                ):
                    actor_name = user["display_name"]
                    actor_role = user["role"]
                    # Telemetry ingestion must not imply control authority.
                    if "command_aerator" not in user["permissions"]:
                        payload.pop("mode", None)
                        payload.pop("manual_aerator_on", None)
                    if "manage_faults" not in user["permissions"]:
                        payload.pop("fault_injected", None)
                else:
                    self._send_json(401, {"error": "Valid user token with telemetry permission or X-Device-Key required"})
                    return
                if not device:
                    requested_pond = str(payload.get("pond_id") or "")
                    resolved_pond_id = app.resolve_pond_for_user(user, requested_pond)
                    if not resolved_pond_id:
                        self._send_json(404, {"error": "Pond not found"})
                        return
                    payload["pond_id"] = resolved_pond_id
                    requested_device = payload.get("device_id")
                    if requested_device and not app.device_belongs_to_pond(str(requested_device), resolved_pond_id):
                        self._send_json(404, {"error": "Device not found for this pond"})
                        return
                status, data = app.ingest_telemetry(
                    payload, actor_name, actor_role,
                    actor_user_id=user["id"] if not device and user else None,
                    actor_device_id=device["id"] if device else None,
                )
                self._send_json(status, data)
                return

            if path == "/api/reset-demo":
                user = self._require_permission("manage_users")
                if not user:
                    return
                if not app.demo_reset_enabled:
                    self._send_json(403, {"error": "Demo reset is disabled in production"})
                    return
                with app.lock:
                    farm_count = app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
                if farm_count > 1:
                    self._send_json(409, {"error": "Global demo reset is disabled when multiple farms exist"})
                    return
                res = app.reset_demo()
                self._send_json(200, res)
                return

            if path == "/api/calibrations":
                user = self._require_permission("calibrate_sensor")
                if not user:
                    return
                if not app.user_can_access_device(user, str(payload.get("device_id") or "")):
                    self._send_json(404, {"error": "Device not found"})
                    return
                status, data = app.record_calibration(payload, user)
                self._send_json(status, data)
                return

            if path == "/api/devices":
                user = self._require_permission("manage_devices")
                if not user:
                    return
                if not app.user_can_access_pond(user, str(payload.get("pond_id") or "")):
                    self._send_json(404, {"error": "Pond not found"})
                    return
                status, data = app.register_device(payload, user)
                self._send_json(status, data)
                return

            if path == "/api/handovers":
                user = self._require_permission("create_handover")
                if not user:
                    return
                status, data = app.create_handover(payload, user)
                self._send_json(status, data)
                return

            parts = [p for p in path.split("/") if p]
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "pilot-interest" and parts[3] == "status":
                user = self._require_permission("manage_users")
                if not user:
                    return
                if not app.can_manage_pilot_enquiries(user):
                    self._send_json(403, {"error": "Pilot enquiries require the designated platform inbox administrator"})
                    return
                status, result = app.update_pilot_enquiry_status(parts[2], str(payload.get("status") or ""), user)
                self._send_json(status, result)
                return
            # /api/memberships/<user-id> — remove access to active farm only
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "memberships":
                user = self._require_permission("manage_users")
                if not user:
                    return
                target_user_id = parts[2]
                if target_user_id == user["id"]:
                    self._send_json(409, {"error": "You cannot remove your own active membership"})
                    return
                status, data = app.remove_farm_membership(user["farm_id"], target_user_id, user)
                self._send_json(status, data)
                return

            # /api/devices/<id>/rotate-key | revoke-key
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "devices":
                user = self._require_permission("manage_devices")
                if not user:
                    return
                device_id, action = parts[2], parts[3]
                if not app.user_can_access_device(user, device_id):
                    self._send_json(404, {"error": "Device not found"})
                    return
                if action == "rotate-key":
                    status, data = app.rotate_device_key(device_id, user)
                    self._send_json(status, data)
                    return
                if action == "revoke-key":
                    status, data = app.revoke_device_key(device_id, user)
                    self._send_json(status, data)
                    return

            # /api/ponds/<id>/command | config | fault
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "ponds":
                pond_id, action = parts[2], parts[3]
                if action == "command":
                    user = self._require_permission("command_aerator")
                    if not user:
                        return
                    if not app.user_can_access_pond(user, pond_id):
                        self._send_json(404, {"error": "Pond not found"})
                        return
                    status, data = app.command_pond(pond_id, payload, user)
                    self._send_json(status, data)
                    return
                if action == "config":
                    user = self._require_permission("configure_pond")
                    if not user:
                        return
                    if not app.user_can_access_pond(user, pond_id):
                        self._send_json(404, {"error": "Pond not found"})
                        return
                    status, data = app.configure_pond(pond_id, payload, user)
                    self._send_json(status, data)
                    return
                if action == "fault":
                    user = self._require_permission("manage_faults")
                    if not user:
                        return
                    if not app.user_can_access_pond(user, pond_id):
                        self._send_json(404, {"error": "Pond not found"})
                        return
                    status, data = app.set_pond_fault(pond_id, payload, user)
                    self._send_json(status, data)
                    return

            # /api/alerts/<id>/acknowledge | verify
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "alerts":
                try:
                    alert_id = int(parts[2])
                except ValueError:
                    self._send_json(400, {"error": "Invalid alert ID"})
                    return
                action = parts[3]
                if action == "acknowledge":
                    user = self._require_permission("ack_alert")
                    if not user:
                        return
                    if not app.user_can_access_alert(user, alert_id):
                        self._send_json(404, {"error": "Alert not found"})
                        return
                    status, data = app.acknowledge_alert(alert_id, payload, user)
                    self._send_json(status, data)
                    return
                if action == "corrective-action":
                    user = self._require_permission("ack_alert")
                    if not user:
                        return
                    if not app.user_can_access_alert(user, alert_id):
                        self._send_json(404, {"error": "Alert not found"})
                        return
                    status, data = app.record_corrective_action(alert_id, payload, user)
                    self._send_json(status, data)
                    return
                if action == "verify":
                    user = self._require_permission("verify_recovery")
                    if not user:
                        return
                    if not app.user_can_access_alert(user, alert_id):
                        self._send_json(404, {"error": "Alert not found"})
                        return
                    status, data = app.verify_recovery(alert_id, payload, user)
                    self._send_json(status, data)
                    return

            self._send_json(404, {"error": f"Unknown endpoint {path}"})

        def _serve_static(self, req_path: str) -> None:
            clean = req_path.lstrip("/")
            if not clean:
                target = DOCS_DIR / "index.html"
            else:
                candidate = (DOCS_DIR / clean).resolve()
                if not candidate.is_relative_to(DOCS_DIR.resolve()):
                    self._send_text(403, "Forbidden")
                    return
                if candidate.is_dir():
                    target = candidate / "index.html"
                else:
                    target = candidate

            if not target.exists() or not target.is_file():
                self._send_text(404, f"Not Found: {req_path}")
                return

            mime, _ = mimetypes.guess_type(str(target))
            content = target.read_bytes()
            # Local full-stack development serves the browser client and API
            # from one origin. Keep the checked-in/deployed API origin intact;
            # rewrite only this public config response for loopback requests.
            if clean == "assets/config.js" and self.headers.get("Host", "").split(":", 1)[0] in {"127.0.0.1", "localhost"}:
                config_text = content.decode("utf-8")
                config_text = re.sub(
                    r"(apiBaseUrl\s*:\s*)['\"][^'\"]*['\"]",
                    r'\1""',
                    config_text,
                    count=1,
                )
                content = config_text.encode("utf-8")
            if (mime or "").startswith("text/html"):
                self.response_csp = build_content_security_policy(content.decode("utf-8", errors="replace"))
                # The local Hardware Lab may talk only to its loopback emulator bridge.
                # Keep deployed pages same-origin and do not expose this allowance remotely.
                if self.headers.get("Host", "").split(":", 1)[0] in {"127.0.0.1", "localhost"}:
                    self.response_csp = self.response_csp.replace(
                        "connect-src 'self';",
                        "connect-src 'self' http://127.0.0.1:8766 http://localhost:8766;",
                    )
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    return PondIQHandler


def run_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    db_path: Path | str = DEFAULT_DB_PATH,
    seed: Optional[bool] = None,
) -> None:
    if seed is None:
        seed = os.environ.get("PONDIQ_ENV", "development").strip().lower() != "production"
    app = PondIQApp(db_path=db_path, seed=seed)
    server = ThreadingHTTPServer((host, port), make_handler(app))
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(f"PondIQ server listening on http://{host}:{port}")
    print(f"  Landing page : http://{host}:{port}/")
    print(f"  Simulator    : http://{host}:{port}/simulator/")
    print(f"  Operations UI: http://{host}:{port}/app/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run PondIQ full-stack server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument(
        "--db",
        default=os.environ.get("DATABASE_URL") or os.environ.get("PONDIQ_DB_PATH", str(DEFAULT_DB_PATH)),
        help="PostgreSQL DATABASE_URL or local SQLite database path",
    )
    parser.add_argument("--seed-demo-data", dest="seed", action="store_true", default=None, help="Explicitly seed demonstration accounts and data")
    parser.add_argument("--no-seed", dest="seed", action="store_false", help="Do not create demonstration accounts or records")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, db_path=args.db, seed=args.seed)
