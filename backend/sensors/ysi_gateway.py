"""Read-only YSI ODO RTU serial gateway prototype.

This module only reads Modbus input registers and forwards canonical telemetry.
It contains no register writes, calibration commands, or actuator controls.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from .contracts import ObservationError, _decode_float32_register_pair, normalize_ysi_odo_rtu_registers


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_ysi_sample(
    client: Any,
    *,
    pond_id: str,
    device_id: str,
    sensor_serial: str,
    slave_address: int = 1,
    observed_at: str | None = None,
    sequence_id: str | None = None,
    expected_salinity_ppt: float,
) -> dict[str, Any]:
    """Verify configured salinity read-only, then read input registers 0x0002..0x0007."""
    try:
        expected_salinity = float(expected_salinity_ppt)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ObservationError("a site-confirmed salinity value in ppt is required") from exc
    if not math.isfinite(expected_salinity) or not 0 <= expected_salinity <= 70:
        raise ObservationError("site-confirmed salinity must be finite and between 0 and 70 ppt")

    # ODO/T stores user salinity in holding registers 0x0400..0x0401.
    # Read-only verification: never write sensor configuration from this gateway.
    salinity_response = client.read_holding_registers(address=0x0400, count=2, slave=slave_address)
    if salinity_response is None or salinity_response.isError():
        raise RuntimeError(f"YSI ODO RTU salinity verification read failed: {salinity_response}")
    salinity_registers = getattr(salinity_response, "registers", None)
    if not isinstance(salinity_registers, list) or len(salinity_registers) != 2:
        raise RuntimeError("YSI ODO RTU returned an incomplete salinity register pair")
    sensor_salinity = _decode_float32_register_pair(
        {0x0400: salinity_registers[0], 0x0401: salinity_registers[1]},
        0x0400,
        "YSI ODO/T configured salinity",
    )
    if abs(sensor_salinity - expected_salinity) > 0.01:
        raise ObservationError(
            f"YSI ODO/T salinity mismatch: sensor={sensor_salinity:g} ppt, "
            f"site configuration={expected_salinity:g} ppt (tolerance 0.01 ppt)"
        )

    response = client.read_input_registers(address=0x0002, count=6, slave=slave_address)
    if response is None or response.isError():
        raise RuntimeError(f"YSI ODO RTU Modbus input-register read failed: {response}")
    registers_list = getattr(response, "registers", None)
    if not isinstance(registers_list, list) or len(registers_list) != 6:
        raise RuntimeError("YSI ODO RTU returned an incomplete input-register block")
    register_map = {0x0002 + index: value for index, value in enumerate(registers_list)}
    observed = observed_at or utc_timestamp()
    sequence = sequence_id or f"{sensor_serial}:{uuid.uuid4().hex}"
    decoded = normalize_ysi_odo_rtu_registers(
        register_map,
        pond_id=pond_id,
        device_id=device_id,
        sequence_id=sequence,
        observed_at=observed,
        sensor_serial=sensor_serial or None,
        slave_address=slave_address,
        salinity_ppt=expected_salinity,
    )
    return {
        "schema_version": "1.0",
        "pond_id": pond_id,
        "device_id": device_id,
        "sequence_id": decoded["sequence_id"],
        "observed_at": decoded["observed_at"],
        "source": decoded["source"],
        "sensor": {
            "vendor": decoded["sensor_vendor"],
            "model": decoded["sensor_model"],
            "serial_number": decoded["sensor_serial"],
            "interface": decoded["sensor_interface"],
        },
        "measurements": [{
            "parameter": "dissolved_oxygen",
            "value": decoded["do_mg_l"],
            "unit": "mg/L",
            "quality": "UNSPECIFIED",
        }],
        "environment": {"temperature_c": decoded["temp_c"], "salinity_ppt": decoded["salinity_ppt"]},
    }


class GatewayOutbox:
    """Small durable SQLite queue; device credentials are never stored with payloads."""

    def __init__(self, path: str, *, max_pending: int = 10000):
        self.path = path
        self.max_pending = max_pending
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, mode=0o700, exist_ok=True)
        self.conn = sqlite3.connect(path)
        os.chmod(path, 0o600)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS outbox (
                sequence_id TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT
            )
        """)
        self.conn.commit()

    def enqueue(self, payload: dict[str, Any]) -> None:
        sequence_id = str(payload.get("sequence_id") or "")
        if not sequence_id:
            raise ValueError("outbox payload requires sequence_id")
        count = self.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
        existing = self.conn.execute(
            "SELECT 1 FROM outbox WHERE sequence_id = ?", (sequence_id,)
        ).fetchone()
        if existing:
            return
        if count >= self.max_pending:
            raise RuntimeError("gateway outbox is full; refusing to discard queued observations")
        self.conn.execute(
            "INSERT INTO outbox (sequence_id, payload_json, created_at) VALUES (?, ?, ?)",
            (sequence_id, json.dumps(payload, separators=(",", ":")), utc_timestamp()),
        )
        self.conn.commit()

    def pending(self, limit: int = 100) -> list[tuple[str, dict[str, Any]]]:
        rows = self.conn.execute(
            "SELECT sequence_id, payload_json FROM outbox ORDER BY created_at, rowid LIMIT ?",
            (limit,),
        ).fetchall()
        return [(row[0], json.loads(row[1])) for row in rows]

    def delivered(self, sequence_id: str) -> None:
        self.conn.execute("DELETE FROM outbox WHERE sequence_id = ?", (sequence_id,))
        self.conn.commit()

    def failed(self, sequence_id: str, error: str) -> None:
        self.conn.execute(
            "UPDATE outbox SET attempts = attempts + 1, last_error = ? WHERE sequence_id = ?",
            (error[:1000], sequence_id),
        )
        self.conn.commit()

    def size(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0])

    def close(self) -> None:
        self.conn.close()


def post_observation(api_url: str, device_key: str, payload: dict[str, Any], *, timeout: float = 10.0) -> dict[str, Any]:
    """Send one observation using the device-scoped credential."""
    parsed_url = urlsplit(api_url)
    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    if not parsed_url.hostname or parsed_url.username or parsed_url.password:
        raise ValueError("PONDIQ_API_URL must be an absolute URL without embedded credentials")
    if parsed_url.scheme != "https" and not (
        parsed_url.scheme == "http" and parsed_url.hostname in loopback_hosts
    ):
        raise ValueError("PONDIQ_API_URL must use HTTPS (HTTP is allowed only for loopback development)")
    request = Request(
        api_url.rstrip("/") + "/api/telemetry",
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Device-Key": device_key,
            "User-Agent": "PondIQ-YSI-ODO-RTU-Gateway/0.1",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"PondIQ API rejected observation: HTTP {response.status}: {result}")
            return result
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"PondIQ API rejected observation: HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"PondIQ API connection failed: {exc}") from exc


def flush_outbox(outbox: GatewayOutbox, api_url: str, device_key: str) -> int:
    """Deliver queued observations in order; retain the failed item and everything after it."""
    delivered_count = 0
    for sequence_id, queued_payload in outbox.pending():
        try:
            result = post_observation(api_url, device_key, queued_payload)
        except RuntimeError as exc:
            outbox.failed(sequence_id, str(exc))
            raise
        outbox.delivered(sequence_id)
        delivered_count += 1
        print(json.dumps({
            "accepted": True,
            "sequence_id": sequence_id,
            "quality": queued_payload["measurements"][0]["quality"],
            "api_result": result,
        }, default=str))
    return delivered_count


def run_from_environment(*, once: bool = True, client_factory: Callable[..., Any] | None = None) -> int:
    """Run the YSI serial reader. Hardware dependencies are imported only when invoked."""
    required = ("PONDIQ_API_URL", "PONDIQ_DEVICE_KEY", "PONDIQ_POND_ID", "PONDIQ_DEVICE_ID", "PONDIQ_SENSOR_SERIAL", "PONDIQ_YSI_SALINITY_PPT")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        print("Missing required environment variables: " + ", ".join(missing), file=sys.stderr)
        return 2

    if client_factory is None:
        try:
            from pymodbus.client import ModbusSerialClient
        except ImportError:
            print("Install the isolated gateway dependencies: pip install -r requirements-gateway.txt", file=sys.stderr)
            return 2
        client_factory = ModbusSerialClient

    port = os.environ.get("PONDIQ_MODBUS_PORT", "/dev/ttyUSB0")
    slave = int(os.environ.get("PONDIQ_MODBUS_SLAVE", "1"))
    try:
        expected_salinity_ppt = float(os.environ["PONDIQ_YSI_SALINITY_PPT"])
    except (TypeError, ValueError, OverflowError):
        print("PONDIQ_YSI_SALINITY_PPT must be a site-confirmed numeric value in ppt", file=sys.stderr)
        return 2
    if not math.isfinite(expected_salinity_ppt) or not 0 <= expected_salinity_ppt <= 70:
        print("PONDIQ_YSI_SALINITY_PPT must be finite and between 0 and 70 ppt", file=sys.stderr)
        return 2
    interval = max(5, int(os.environ.get("PONDIQ_POLL_INTERVAL_SECONDS", "30")))
    client = client_factory(
        port=port,
        baudrate=9600,
        bytesize=8,
        parity="E",
        stopbits=1,
        timeout=2,
        retries=1,
    )
    outbox_path = os.environ.get(
        "PONDIQ_GATEWAY_OUTBOX",
        os.path.join(os.path.expanduser("~"), ".local", "state", "pondiq-gateway", "outbox.sqlite3"),
    )
    outbox = GatewayOutbox(outbox_path)
    if not client.connect():
        print(f"Could not open Modbus serial port {port}", file=sys.stderr)
        outbox.close()
        return 1
    try:
        while True:
            cycle_failed = False
            delivered_count = 0
            try:
                delivered_count += flush_outbox(
                    outbox, os.environ["PONDIQ_API_URL"], os.environ["PONDIQ_DEVICE_KEY"]
                )
            except RuntimeError as exc:
                cycle_failed = True
                print(f"Outbox delivery deferred; observations retained: {exc}", file=sys.stderr)

            try:
                payload = read_ysi_sample(
                    client,
                    pond_id=os.environ["PONDIQ_POND_ID"],
                    device_id=os.environ["PONDIQ_DEVICE_ID"],
                    sensor_serial=os.environ["PONDIQ_SENSOR_SERIAL"],
                    slave_address=slave,
                    expected_salinity_ppt=expected_salinity_ppt,
                )
                outbox.enqueue(payload)
            except (RuntimeError, ObservationError, ValueError) as exc:
                cycle_failed = True
                print(f"Sensor read/queue failed: {exc}", file=sys.stderr)

            # Flush even if the sensor read failed, so an existing backlog can recover.
            try:
                delivered_count += flush_outbox(
                    outbox, os.environ["PONDIQ_API_URL"], os.environ["PONDIQ_DEVICE_KEY"]
                )
            except RuntimeError as exc:
                cycle_failed = True
                print(f"Outbox delivery deferred; observations retained: {exc}", file=sys.stderr)

            print(json.dumps({"outbox_pending": outbox.size(), "delivered_this_cycle": delivered_count}))
            if once:
                return 1 if cycle_failed else 0
            time.sleep(interval)
    finally:
        client.close()
        outbox.close()
