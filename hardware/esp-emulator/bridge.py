#!/usr/bin/env python3
"""Loopback-only HTTP bridge from PondIQ Hardware Lab to Espressif esp-emu."""
from __future__ import annotations

import json
import os
import re
import socket
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HOST = "127.0.0.1"
PORT = int(os.environ.get("PONDIQ_EMU_BRIDGE_PORT", "8766"))
EMU_HOST = "127.0.0.1"
EMU_PORT = 5556
LOG_PATH = Path("/tmp/pondiq-esp-emulator.log")
ALLOWED_ORIGINS = {"http://127.0.0.1:8080", "http://localhost:8080"}
PARTS = {
    "do_sensor": "part do_sensor state",
    "aerator_led": "part aerator_led state",
    "fault_button": "part fault_button state",
    "mode_button": "part mode_button state",
}




EMULATOR_LOCK = threading.RLock()


def serialized_emulator_access(fn):
    """Serialize complete status reads and control transactions across HTTP threads."""
    def wrapped(*args, **kwargs):
        with EMULATOR_LOCK:
            return fn(*args, **kwargs)
    return wrapped


class EmulatorUnavailable(RuntimeError):
    pass


def emulator_command(command: str) -> str:
    if not command.startswith("part ") or "\n" in command or len(command) > 160:
        raise ValueError("Invalid emulator command")
    last_error = "Emulator returned no response"
    for attempt in range(2):
        try:
            with socket.create_connection((EMU_HOST, EMU_PORT), timeout=1.2) as conn:
                conn.settimeout(1.0)
                conn.sendall((command + "\n").encode("ascii"))
                chunks = []
                deadline = time.monotonic() + 1.0
                while time.monotonic() < deadline:
                    try:
                        chunk = conn.recv(2048)
                        if not chunk:
                            break
                        chunks.append(chunk)
                        if b"".join(chunks).startswith(b"ok"):
                            break
                    except socket.timeout:
                        break
                result = b"".join(chunks).decode("utf-8", errors="replace").strip()
                if result.startswith("ok"):
                    return result
                last_error = result or "Emulator returned no response"
        except (OSError, TimeoutError) as exc:
            last_error = str(exc)
        if attempt == 0:
            time.sleep(0.12)
    raise EmulatorUnavailable(last_error)

def read_firmware_state() -> dict:
    log = LOG_PATH.read_text(errors="replace")[-24000:] if LOG_PATH.exists() else ""
    mode = "AUTO"
    fault = False
    sample = None
    events = []
    for line in log.splitlines():
        if "MODE | MANUAL" in line:
            mode = "MANUAL"
            events.append("Manual override enabled")
        elif "MODE | AUTO" in line:
            mode = "AUTO"
            events.append("Automatic control resumed")
        if "SENSOR_FAULT | INJECTED" in line:
            fault = True
            events.append("Sensor fault injected")
        elif "SENSOR_FAULT | CLEARED" in line:
            fault = False
            events.append("Sensor fault cleared")
        match = re.search(r"SAMPLE \| DO=([0-9.]+) mg/L \| aerator=(ON|OFF)", line)
        if match:
            sample = {"do_mg_l": float(match.group(1)), "aerator": match.group(2) == "ON"}
    return {"mode": mode, "fault": fault, "last_sample": sample, "events": events[-8:]}


@serialized_emulator_access
def status() -> dict:
    try:
        raw = {}
        for key, command in PARTS.items():
            response = emulator_command(command)
            raw[key] = response
        mv = int(re.search(r"millivolts=(\d+)", raw["do_sensor"]).group(1))
        position = int(re.search(r"position=(\d+)", raw["do_sensor"]).group(1))
        lit = "lit=true" in raw["aerator_led"].lower()
        fault_pressed = "pressed=true" in raw["fault_button"].lower()
        mode_pressed = "pressed=true" in raw["mode_button"].lower()
        fw = read_firmware_state()
        return {
            "connected": True,
            "source": "Espressif esp-emu v1.3.0 · live firmware",
            "do_mg_l": round((mv / 3300) * 9, 2),
            "raw_mv": mv,
            "position": position,
            "aerator_on": lit,
            "fault_button_pressed": fault_pressed,
            "mode_button_pressed": mode_pressed,
            "mode": fw["mode"],
            "sensor_fault": fw["fault"],
            "last_sample": fw["last_sample"],
            "events": fw["events"],
        }
    except (EmulatorUnavailable, AttributeError, ValueError) as exc:
        return {"connected": False, "error": str(exc)}


@serialized_emulator_access
def act(payload: dict) -> dict:
    action = payload.get("action")
    if action == "set_do":
        value = payload.get("position")
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError("position must be an integer from 0 to 100")
        result = emulator_command(f"part do_sensor input set:position={value}")
    elif action in {"fault", "mode"}:
        part = "fault_button" if action == "fault" else "mode_button"
        emulator_command(f"part {part} input press")
        # The mode input has a 250 ms firmware debounce; allow emulator time to advance.
        time.sleep(1.5 if action == "mode" else 0.4)
        result = emulator_command(f"part {part} input release")
    else:
        raise ValueError("Unsupported action")
    # Firmware control decisions are emitted on a 1 s sample cadence. A fault
    # toggle can change the fault flag immediately, but its returned command
    # state is not current until the next sample has evaluated the new state.
    settle_seconds = 2.2 if action == "set_do" else 1.2
    time.sleep(settle_seconds)
    return {"ok": True, "result": result, "status": status()}


class Handler(BaseHTTPRequestHandler):
    server_version = "PondIQ-Emulator-Bridge/1.0"

    def _headers(self, status_code: int, origin: str | None = None):
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()

    def do_OPTIONS(self):
        origin = self.headers.get("Origin")
        if origin not in ALLOWED_ORIGINS:
            self._headers(403)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Vary", "Origin")
        self.end_headers()

    def do_GET(self):
        if urlparse(self.path).path != "/api/status":
            self._json(404, {"error": "Not found"})
            return
        self._json(200, status())

    def do_POST(self):
        if urlparse(self.path).path != "/api/action":
            self._json(404, {"error": "Not found"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size > 1024:
                raise ValueError("Request too large")
            payload = json.loads(self.rfile.read(size) or b"{}")
            self._json(200, act(payload))
        except (ValueError, json.JSONDecodeError, EmulatorUnavailable) as exc:
            self._json(400, {"ok": False, "error": str(exc)})

    def _json(self, code, payload):
        origin = self.headers.get("Origin")
        self._headers(code, origin)
        self.wfile.write(json.dumps(payload).encode())

    def log_message(self, fmt, *args):
        return


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"PondIQ local hardware bridge: http://{HOST}:{PORT} (loopback only)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
