"""Production ASGI interface for PondIQ.

The standard-library HTTP server remains available for local development and
legacy tests. Production deployments use this FastAPI/ASGI entry point.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import logging
import mimetypes
import os
import secrets
from time import perf_counter
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import Body, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.bootstrap import bootstrap_first_admin
from backend.database import DEFAULT_DB_PATH, ROLE_PERMISSIONS, utc_now_iso
from backend.server import (
    MAX_REQUEST_BODY_BYTES,
    PondIQApp,
    RateLimitUnavailable,
    build_content_security_policy,
    normalize_manual_reading,
    submit_pilot_enquiry,
)

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
logger = logging.getLogger("pondiq.access")


def _normalize_allowed_origins(raw_value: str, production: bool = False) -> list[str]:
    """Accept explicit browser origins only; reject paths, credentials and wildcards."""
    raw_origins = [item.strip() for item in raw_value.split(",") if item.strip()]
    if "*" in raw_origins:
        raise RuntimeError("PONDIQ_ALLOWED_ORIGINS must use explicit origins, not '*'.")

    normalized: list[str] = []
    for origin in raw_origins:
        try:
            parsed = urlsplit(origin)
            port = parsed.port
        except ValueError as exc:
            raise RuntimeError("PONDIQ_ALLOWED_ORIGINS contains an invalid origin.") from exc
        if (
            "*" in origin
            or parsed.scheme.lower() not in {"https", "http"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or "?" in origin
            or "#" in origin
            or any(char.isspace() for char in origin)
        ):
            raise RuntimeError("PONDIQ_ALLOWED_ORIGINS entries must be exact origins without paths or credentials.")
        scheme = parsed.scheme.lower()
        if production and scheme != "https":
            raise RuntimeError("Production CORS origins must use HTTPS.")
        try:
            host = parsed.hostname.encode("idna").decode("ascii").lower()
        except UnicodeError as exc:
            raise RuntimeError("PONDIQ_ALLOWED_ORIGINS contains an invalid hostname.") from exc
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        if port is not None and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
            host = f"{host}:{port}"
        normalized_origin = f"{scheme}://{host}"
        if normalized_origin not in normalized:
            normalized.append(normalized_origin)
    return normalized


class APIError(Exception):
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self.payload = payload


def _safe_request_path(request: Request) -> str:
    """Return a route template, never caller-controlled resource identifiers."""
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    return route_path if isinstance(route_path, str) else "<unmatched>"


def _client_ip(request: Request, pond_app: PondIQApp) -> str:
    remote = request.client.host if request.client else "unknown"

    # Render routes public traffic through Cloudflare. Render documents that
    # CF-Connecting-IP is overwritten at its edge, unlike caller-controlled XFF.
    if os.environ.get("PONDIQ_TRUST_RENDER_CLIENT_IP", "").strip().lower() == "true":
        forwarded_client = request.headers.get("cf-connecting-ip", "").strip()
        try:
            return str(ipaddress.ip_address(forwarded_client))
        except ValueError:
            pass

    try:
        remote_ip = ipaddress.ip_address(remote)
    except ValueError:
        return "unknown"

    if not any(remote_ip in network for network in pond_app.trusted_proxy_networks):
        return str(remote_ip)

    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return str(remote_ip)
    try:
        chain = [ipaddress.ip_address(item.strip()) for item in forwarded.split(",")]
    except ValueError:
        return str(remote_ip)

    for candidate in reversed(chain + [remote_ip]):
        if any(candidate in network for network in pond_app.trusted_proxy_networks):
            continue
        return str(candidate)
    return str(remote_ip)


def _current_user(request: Request, pond_app: PondIQApp) -> Optional[dict[str, Any]]:
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        return None
    user = pond_app.authenticate_token(authorization[7:].strip())
    if not user or not user.get("farm_ids"):
        return None

    requested_farm = request.headers.get("x-farm-id")
    if requested_farm:
        if requested_farm not in user["farm_ids"]:
            return None
        user["farm_id"] = requested_farm
    elif len(user["farm_ids"]) == 1:
        user["farm_id"] = user["farm_ids"][0]
    else:
        return None

    with pond_app.lock:
        membership = pond_app.conn.execute(
            "SELECT role FROM farm_memberships WHERE user_id = ? AND farm_id = ?",
            (user["id"], user["farm_id"]),
        ).fetchone()
    if not membership:
        return None
    user["role"] = membership["role"]
    user["permissions"] = sorted(ROLE_PERMISSIONS.get(user["role"], set()))
    return user


def _require_permission(
    request: Request, pond_app: PondIQApp, permission: str
) -> dict[str, Any]:
    user = _current_user(request, pond_app)
    if not user:
        raise APIError(401, {"error": "Authentication required"})
    if permission not in user["permissions"]:
        raise APIError(
            403,
            {
                "error": f"Role '{user['role']}' lacks permission '{permission}'",
                "required_permission": permission,
            },
        )
    return user


def _result(status: int, payload: dict[str, Any]) -> JSONResponse:
    return JSONResponse(status_code=status, content=payload)


def _static_response(request_path: str) -> Response:
    clean = request_path.lstrip("/")
    if not clean:
        target = DOCS_DIR / "index.html"
    else:
        candidate = (DOCS_DIR / clean).resolve()
        if not candidate.is_relative_to(DOCS_DIR.resolve()):
            return Response("Forbidden", status_code=403, media_type="text/plain")
        target = candidate / "index.html" if candidate.is_dir() else candidate

    if not target.exists() or not target.is_file():
        return Response(f"Not Found: /{request_path}", status_code=404, media_type="text/plain")

    mime, _ = mimetypes.guess_type(str(target))
    content = target.read_bytes()
    headers = {}
    if (mime or "").startswith("text/html"):
        headers["Content-Security-Policy"] = build_content_security_policy(
            content.decode("utf-8", errors="replace")
        )
    return Response(content, media_type=mime or "application/octet-stream", headers=headers)


def create_asgi_app(pond_app: Optional[PondIQApp] = None) -> FastAPI:
    """Create the ASGI application; pass an app instance for integration tests."""
    @asynccontextmanager
    async def lifespan(api: FastAPI):
        if api.state.pond_app is None:
            seed = os.environ.get("PONDIQ_ENV", "development").strip().lower() != "production"
            database_url = os.environ.get("DATABASE_URL", "").strip()
            api.state.pond_app = PondIQApp(
                db_path=database_url or os.environ.get("PONDIQ_DB_PATH", str(DEFAULT_DB_PATH)),
                seed=seed,
            )
            api.state.owns_pond_app = True
        try:
            yield
        finally:
            if getattr(api.state, "owns_pond_app", False):
                api.state.pond_app.close()
                api.state.pond_app = None

    api = FastAPI(
        title="PondIQ API",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    api.state.pond_app = pond_app
    api.state.owns_pond_app = False

    is_production = os.environ.get("PONDIQ_ENV", "development").strip().lower() == "production"
    allowed_origins = _normalize_allowed_origins(
        os.environ.get("PONDIQ_ALLOWED_ORIGINS", ""), production=is_production,
    )
    if allowed_origins:
        api.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Farm-ID", "X-Device-Key", "X-Deletion-Token"],
            max_age=600,
        )

    @api.exception_handler(APIError)
    async def handle_api_error(_request: Request, exc: APIError):
        return JSONResponse(status_code=exc.status_code, content=exc.payload)

    @api.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse(status_code=400, content={"error": "Invalid request payload"})

    @api.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})

    @api.middleware("http")
    async def request_security_and_access_log(request: Request, call_next):
        started_at = perf_counter()
        request_id = secrets.token_hex(16)
        request.state.request_id = request_id

        chunks: list[bytes] = []
        body_size = 0
        async for chunk in request.stream():
            body_size += len(chunk)
            if body_size > MAX_REQUEST_BODY_BYTES:
                response = JSONResponse(
                    status_code=413,
                    content={"error": "Request body exceeds the 1 MiB limit"},
                )
                response.headers["Connection"] = "close"
                response.headers["X-Request-ID"] = request_id
                response.headers["Cache-Control"] = "no-store"
                response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
                response.headers["X-Content-Type-Options"] = "nosniff"
                response.headers["X-Frame-Options"] = "DENY"
                response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
                pond_app_for_log = api.state.pond_app
                remote_ip = _client_ip(request, pond_app_for_log) if pond_app_for_log else (
                    request.client.host if request.client else "unknown"
                )
                logger.warning(json.dumps({
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": _safe_request_path(request),
                    "status": 413,
                    "response_bytes": response.headers.get("content-length", "-"),
                    "request_body_bytes": body_size,
                    "client_ip": remote_ip,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 3),
                }, separators=(",", ":")))
                return response
            chunks.append(chunk)

        request._body = b"".join(chunks)

        async def replay_body():
            return {"type": "http.request", "body": request._body, "more_body": False}

        request._receive = replay_body
        try:
            response = await call_next(request)
        except Exception as exc:
            pond_app_for_transaction = api.state.pond_app
            if pond_app_for_transaction is not None and getattr(
                pond_app_for_transaction.conn, "is_postgres", False
            ):
                with pond_app_for_transaction.lock:
                    pond_app_for_transaction.conn.rollback()
            pond_app_for_log = api.state.pond_app
            remote_ip = _client_ip(request, pond_app_for_log) if pond_app_for_log else (
                request.client.host if request.client else "unknown"
            )
            logger.error(json.dumps({
                "event": "http_request_exception",
                "request_id": request_id,
                "method": request.method,
                "path": _safe_request_path(request),
                "exception_type": type(exc).__name__,
                "client_ip": remote_ip,
                "duration_ms": round((perf_counter() - started_at) * 1000, 3),
            }, separators=(",", ":")))
            raise

        pond_app_for_transaction = api.state.pond_app
        if pond_app_for_transaction is not None and getattr(
            pond_app_for_transaction.conn, "is_postgres", False
        ):
            # psycopg starts a transaction for reads as well as writes. Close it at
            # the request boundary so idle requests do not retain stale snapshots.
            with pond_app_for_transaction.lock:
                if response.status_code < 400:
                    pond_app_for_transaction.conn.commit()
                else:
                    pond_app_for_transaction.conn.rollback()

        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=()")
        if response.headers.get("content-type", "").startswith("application/json"):
            response.headers["Cache-Control"] = "no-store"

        pond_app_for_log = api.state.pond_app
        remote_ip = _client_ip(request, pond_app_for_log) if pond_app_for_log else (
            request.client.host if request.client else "unknown"
        )
        log_level = (
            logging.ERROR if response.status_code >= 500
            else (logging.WARNING if response.status_code >= 400 else logging.INFO)
        )
        logger.log(log_level, json.dumps({
            "event": "http_request",
            "request_id": request_id,
            "method": request.method,
            "path": _safe_request_path(request),
            "status": response.status_code,
            "response_bytes": response.headers.get("content-length", "-"),
            "client_ip": remote_ip,
            "duration_ms": round((perf_counter() - started_at) * 1000, 3),
        }, separators=(",", ":")))
        return response

    def get_app(request: Request) -> PondIQApp:
        pond_app = request.app.state.pond_app
        if pond_app is None:
            raise APIError(503, {"error": "Application is not ready"})
        return pond_app

    @api.get("/api/health")
    def health(request: Request):
        return {"status": "ok", "service": "PondIQ", "time": utc_now_iso()}

    @api.get("/api/health/ready")
    def readiness(request: Request):
        pond_app = get_app(request)
        try:
            with pond_app.lock:
                pond_app.conn.execute("SELECT 1").fetchone()
            pond_app.login_limiter.ready()
            return {"status": "ready", "service": "PondIQ", "time": utc_now_iso()}
        except Exception:
            raise APIError(503, {"status": "not_ready", "service": "PondIQ", "time": utc_now_iso()})

    @api.post("/api/bootstrap")
    def bootstrap_installation(request: Request, payload: dict[str, Any] = Body(default={})):
        """One-time remote first-admin setup for hosts without shell access."""
        expected_token = os.environ.get("PONDIQ_BOOTSTRAP_TOKEN", "")
        supplied_token = request.headers.get("x-bootstrap-token", "")
        if not expected_token:
            raise APIError(404, {"error": "Bootstrap is disabled"})
        if not supplied_token or not hmac.compare_digest(
            supplied_token.encode("utf-8"), expected_token.encode("utf-8")
        ):
            raise APIError(403, {"error": "Invalid bootstrap token"})

        pond_app = get_app(request)
        try:
            with pond_app.lock:
                farm_id, user_id = bootstrap_first_admin(
                    pond_app.db_path,
                    str(payload.get("farm_name") or ""),
                    str(payload.get("location") or ""),
                    str(payload.get("district") or ""),
                    str(payload.get("hatchery_type") or ""),
                    str(payload.get("username") or ""),
                    str(payload.get("display_name") or ""),
                    str(payload.get("password") or ""),
                )
        except RuntimeError as exc:
            raise APIError(409, {"error": str(exc)})
        except ValueError as exc:
            raise APIError(400, {"error": str(exc)})

        # Remove the in-process copy immediately. Remove the dashboard variable
        # after setup as well; the database guard prevents a second bootstrap.
        os.environ.pop("PONDIQ_BOOTSTRAP_TOKEN", None)
        return JSONResponse(
            status_code=201,
            content={"ok": True, "farm_id": farm_id, "user_id": user_id},
        )

    @api.get("/api/overview")
    def overview(request: Request):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "view_ponds")
        return pond_app.get_overview(user["farm_id"], user["permissions"])

    @api.get("/api/users")
    def users(request: Request):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_users")
        return {"users": pond_app.list_users(user["farm_id"]), "roles": sorted(ROLE_PERMISSIONS)}

    @api.get("/api/pilot-interest")
    def list_pilot_interest(request: Request):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_users")
        if not pond_app.can_manage_pilot_enquiries(user):
            raise APIError(403, {"error": "Pilot enquiries require the designated platform inbox administrator"})
        return {"enquiries": pond_app.list_pilot_enquiries()}

    @api.get("/api/auth/me")
    def auth_me(request: Request):
        user = _current_user(request, get_app(request))
        if not user:
            raise APIError(401, {"error": "Not authenticated"})
        return {"user": user}

    @api.get("/api/reports/export")
    def export_report(request: Request, format: str = "csv"):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "export_reports")
        if format == "json":
            return pond_app.get_overview(user["farm_id"], user["permissions"])
        csv_data = pond_app.export_report_csv(user["farm_id"])
        return Response(
            csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="pondiq-hatchery-report.csv"'},
        )

    @api.post("/api/auth/login")
    def login(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        username = str(payload.get("username") or "")
        password = str(payload.get("password") or "")
        client_ip = _client_ip(request, pond_app)
        try:
            allowed, retry_after, reservation = pond_app.login_limiter.check(client_ip, username)
        except RateLimitUnavailable:
            raise APIError(503, {"error": "Login protection is temporarily unavailable"})
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"error": "Too many login attempts. Try again later.", "retry_after_seconds": retry_after},
                headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
            )
        result = pond_app.login(username, password)
        if not result:
            raise APIError(401, {"error": "Invalid username or password"})
        try:
            pond_app.login_limiter.clear_identity(client_ip, username, reservation)
        except RateLimitUnavailable:
            pond_app.logout(result["token"])
            raise APIError(503, {"error": "Login protection is temporarily unavailable"})
        return result

    @api.post("/api/auth/logout")
    def logout(request: Request):
        pond_app = get_app(request)
        authorization = request.headers.get("authorization", "")
        token = authorization[7:].strip() if authorization.startswith("Bearer ") else None
        if not pond_app.logout(token):
            raise APIError(401, {"error": "Session is already invalid or expired"})
        return {"ok": True}

    @api.post("/api/auth/change-password")
    def change_password(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _current_user(request, pond_app)
        if not user:
            raise APIError(401, {"error": "Not authenticated"})
        authorization = request.headers.get("authorization", "")
        token = authorization[7:].strip() if authorization.startswith("Bearer ") else ""
        status, result = pond_app.change_own_password(
            user,
            str(payload.get("current_password") or ""),
            str(payload.get("new_password") or ""),
            token,
        )
        return _result(status, result)

    @api.post("/api/users")
    def create_user(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_users")
        status, result = pond_app.create_farm_user(
            user["farm_id"],
            str(payload.get("username") or ""),
            str(payload.get("display_name") or ""),
            str(payload.get("password") or ""),
            str(payload.get("role") or "operator"),
            user,
        )
        return _result(status, result)

    @api.post("/api/memberships")
    def update_membership(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_users")
        status, result = pond_app.update_farm_membership(
            user["farm_id"],
            str(payload.get("user_id") or ""),
            str(payload.get("role") or ""),
            user,
        )
        return _result(status, result)

    @api.post("/api/memberships/{target_user_id}")
    def remove_membership(target_user_id: str, request: Request):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_users")
        if target_user_id == user["id"]:
            raise APIError(409, {"error": "You cannot remove your own active membership"})
        status, result = pond_app.remove_farm_membership(user["farm_id"], target_user_id, user)
        return _result(status, result)

    @api.post("/api/readings/manual")
    def manual_reading(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "record_readings")
        status, observation = normalize_manual_reading(payload)
        if status != 200:
            return _result(status, observation)
        if not pond_app.user_can_access_pond(user, observation["pond_id"]):
            raise APIError(404, {"error": "Pond not found"})
        status, result = pond_app.ingest_telemetry(
            observation, user["display_name"], user["role"], actor_user_id=user["id"]
        )
        return _result(status, result)

    @api.post("/api/pilot-interest")
    def create_pilot_interest(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        status, result = submit_pilot_enquiry(pond_app, payload, _client_ip(request, pond_app))
        return _result(status, result)

    @api.delete("/api/pilot-interest/{enquiry_id}")
    def delete_pilot_interest(enquiry_id: str, request: Request):
        pond_app = get_app(request)
        status, result = pond_app.delete_pilot_enquiry(
            enquiry_id, request.headers.get("x-deletion-token", "")
        )
        return _result(status, result)

    @api.post("/api/pilot-interest/{enquiry_id}/status")
    def update_pilot_interest_status(enquiry_id: str, request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_users")
        if not pond_app.can_manage_pilot_enquiries(user):
            raise APIError(403, {"error": "Pilot enquiries require the designated platform inbox administrator"})
        status, result = pond_app.update_pilot_enquiry_status(
            enquiry_id, str(payload.get("status") or ""), user
        )
        return _result(status, result)

    @api.post("/api/telemetry")
    def telemetry(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        device_key = request.headers.get("x-device-key") or payload.get("api_key")
        device = pond_app.authenticate_device(device_key)
        user = _current_user(request, pond_app)

        if device:
            if payload.get("pond_id") not in (None, device["pond_id"]):
                raise APIError(403, {"error": "Device credential cannot submit telemetry for another pond"})
            if payload.get("device_id") not in (None, device["id"]):
                raise APIError(403, {"error": "Device credential cannot impersonate another device"})
            actor_name = device["hardware_id"]
            actor_role = "integrator"
            payload["pond_id"] = device["pond_id"]
            payload["device_id"] = device["id"]
            # Device credentials report measurements only. Control policy and
            # fault state remain server-owned and cannot be overridden by a payload.
            for field in ("mode", "manual_aerator_on", "fault_injected"):
                payload.pop(field, None)
        elif user and (
            "ingest_telemetry" in user["permissions"]
            or "command_aerator" in user["permissions"]
            or "manage_faults" in user["permissions"]
        ):
            actor_name = user["display_name"]
            actor_role = user["role"]
            # Ingestion permission alone must never grant control authority.
            if "command_aerator" not in user["permissions"]:
                payload.pop("mode", None)
                payload.pop("manual_aerator_on", None)
            if "manage_faults" not in user["permissions"]:
                payload.pop("fault_injected", None)
        else:
            raise APIError(401, {"error": "Valid user token with telemetry permission or X-Device-Key required"})

        if not device:
            requested_pond = str(payload.get("pond_id") or "")
            resolved_pond_id = pond_app.resolve_pond_for_user(user, requested_pond)
            if not resolved_pond_id:
                raise APIError(404, {"error": "Pond not found"})
            payload["pond_id"] = resolved_pond_id
            requested_device = payload.get("device_id")
            if requested_device and not pond_app.device_belongs_to_pond(str(requested_device), resolved_pond_id):
                raise APIError(404, {"error": "Device not found for this pond"})

        status, result = pond_app.ingest_telemetry(
            payload, actor_name, actor_role,
            actor_user_id=user["id"] if not device and user else None,
            actor_device_id=device["id"] if device else None,
        )
        return _result(status, result)

    @api.post("/api/reset-demo")
    def reset_demo(request: Request):
        pond_app = get_app(request)
        _require_permission(request, pond_app, "manage_users")
        if not pond_app.demo_reset_enabled:
            raise APIError(403, {"error": "Demo reset is disabled in production"})
        with pond_app.lock:
            farm_count = pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
        if farm_count > 1:
            raise APIError(409, {"error": "Global demo reset is disabled when multiple farms exist"})
        return pond_app.reset_demo()

    @api.post("/api/calibrations")
    def calibration(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "calibrate_sensor")
        if not pond_app.user_can_access_device(user, str(payload.get("device_id") or "")):
            raise APIError(404, {"error": "Device not found"})
        status, result = pond_app.record_calibration(payload, user)
        return _result(status, result)

    @api.post("/api/devices")
    def register_device(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_devices")
        if not pond_app.user_can_access_pond(user, str(payload.get("pond_id") or "")):
            raise APIError(404, {"error": "Pond not found"})
        status, result = pond_app.register_device(payload, user)
        return _result(status, result)

    @api.post("/api/devices/{device_id}/{action}")
    def device_action(device_id: str, action: str, request: Request):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "manage_devices")
        if not pond_app.user_can_access_device(user, device_id):
            raise APIError(404, {"error": "Device not found"})
        if action == "rotate-key":
            status, result = pond_app.rotate_device_key(device_id, user)
            return _result(status, result)
        if action == "revoke-key":
            status, result = pond_app.revoke_device_key(device_id, user)
            return _result(status, result)
        raise APIError(404, {"error": f"Unknown device action {action}"})

    @api.post("/api/handovers")
    def handover(request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        user = _require_permission(request, pond_app, "create_handover")
        status, result = pond_app.create_handover(payload, user)
        return _result(status, result)

    @api.post("/api/ponds/{pond_id}/{action}")
    def pond_action(pond_id: str, action: str, request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        permissions = {
            "command": "command_aerator",
            "config": "configure_pond",
            "fault": "manage_faults",
        }
        permission = permissions.get(action)
        if not permission:
            raise APIError(404, {"error": f"Unknown pond action {action}"})
        user = _require_permission(request, pond_app, permission)
        if not pond_app.user_can_access_pond(user, pond_id):
            raise APIError(404, {"error": "Pond not found"})
        actions = {
            "command": pond_app.command_pond,
            "config": pond_app.configure_pond,
            "fault": pond_app.set_pond_fault,
        }
        status, result = actions[action](pond_id, payload, user)
        return _result(status, result)

    @api.post("/api/alerts/{alert_id}/{action}")
    def alert_action(alert_id: str, action: str, request: Request, payload: dict[str, Any] = Body(default={})):
        pond_app = get_app(request)
        try:
            numeric_alert_id = int(alert_id)
        except ValueError:
            raise APIError(400, {"error": "Invalid alert ID"})
        permissions = {"acknowledge": "ack_alert", "corrective-action": "ack_alert", "verify": "verify_recovery"}
        permission = permissions.get(action)
        if not permission:
            raise APIError(404, {"error": f"Unknown alert action {action}"})
        user = _require_permission(request, pond_app, permission)
        if not pond_app.user_can_access_alert(user, numeric_alert_id):
            raise APIError(404, {"error": "Alert not found"})
        action_methods = {
            "acknowledge": pond_app.acknowledge_alert,
            "corrective-action": pond_app.record_corrective_action,
            "verify": pond_app.verify_recovery,
        }
        status, result = action_methods[action](numeric_alert_id, payload, user)
        return _result(status, result)

    @api.options("/{path:path}")
    def options_preflight(path: str):
        return Response(status_code=204)

    @api.get("/")
    def root():
        return _static_response("")

    @api.get("/{path:path}")
    def static_path(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"error": f"Unknown endpoint /{path}"})
        return _static_response(path)

    return api


app = create_asgi_app()
