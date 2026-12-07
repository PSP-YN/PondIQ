#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
probe(){ python3 - "$1" <<'PY'
import socket,sys
s=socket.socket();s.settimeout(.2)
try:s.connect(("127.0.0.1",int(sys.argv[1])))
except OSError:sys.exit(1)
else:sys.exit(0)
finally:s.close()
PY
}
if ! probe 5556; then PATH="$HOME/.local/bin:$PATH" nohup ./tools/run_esp_emulator.sh >/tmp/pondiq-esp-emulator.log 2>&1 </dev/null & echo "Starting emulator; log: /tmp/pondiq-esp-emulator.log"; fi
for _ in $(seq 1 40); do probe 5556 && break; sleep 1; done
probe 5556 || { echo "Emulator did not start; inspect /tmp/pondiq-esp-emulator.log" >&2; exit 1; }
if ! probe 8766; then nohup .venv/bin/python hardware/esp-emulator/bridge.py >/tmp/pondiq-hardware-bridge.log 2>&1 </dev/null & echo "Starting local bridge; log: /tmp/pondiq-hardware-bridge.log"; fi
for _ in $(seq 1 15); do probe 8766 && break; sleep 1; done
probe 8766 || { echo "Bridge did not start; inspect /tmp/pondiq-hardware-bridge.log" >&2; exit 1; }
if ! curl -fsS --max-time 2 http://127.0.0.1:8080/api/health/ready >/dev/null 2>&1; then
  if probe 8080; then
    echo "Port 8080 is occupied by a server that is not the PondIQ API. Stop it and rerun this helper." >&2
    exit 1
  fi
  PONDIQ_ENV=development PONDIQ_ENABLE_ACTUATION=false nohup .venv/bin/python -m backend.server --host 127.0.0.1 --port 8080 --db /tmp/pondiq-presentation.sqlite3 --seed-demo-data >/tmp/pondiq-app-server.log 2>&1 </dev/null &
  echo "Starting local full-stack demo server; log: /tmp/pondiq-app-server.log"
fi
for _ in $(seq 1 15); do curl -fsS --max-time 2 http://127.0.0.1:8080/api/health/ready >/dev/null 2>&1 && break; sleep 1; done
curl -fsS --max-time 2 http://127.0.0.1:8080/api/health/ready >/dev/null 2>&1 || { echo "PondIQ local API did not become ready; inspect /tmp/pondiq-app-server.log" >&2; exit 1; }
echo "PondIQ full-stack demo ready: http://127.0.0.1:8080/"
echo "Hardware Lab: http://127.0.0.1:8080/hardware/"
echo "Both emulator and bridge are loopback-only (127.0.0.1)."
