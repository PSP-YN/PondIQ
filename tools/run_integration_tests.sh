#!/usr/bin/env bash
# Complete PondIQ tests with disposable local PostgreSQL 16 and Redis 7.
# No Compose project, named volume, external database, or fixed host port is used.
set -Eeuo pipefail

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd -P)"
cd "$REPO_ROOT"

command -v docker >/dev/null 2>&1 || fail "Docker CLI is required."
docker info >/dev/null 2>&1 || fail "Docker Engine is not running or this user cannot access it."
DOCKER_CONTEXT="$(docker context show)"
DOCKER_ENDPOINT="$(docker context inspect --format '{{(index .Endpoints "docker").Host}}' "$DOCKER_CONTEXT")"
[[ "$DOCKER_ENDPOINT" == unix://* ]] || fail "This harness requires a local Linux Docker Engine using a Unix socket; current endpoint is $DOCKER_ENDPOINT."
command -v python >/dev/null 2>&1 || fail "Activate the PondIQ Python virtual environment first."
python - <<'PY' || fail "Activate .venv first and install requirements-dev.txt."
import sys
if sys.version_info < (3, 12):
    print("PondIQ requires Python 3.12 or newer.")
    raise SystemExit(1)
if sys.prefix == sys.base_prefix:
    raise SystemExit(1)
PY
python - <<'PY' || fail "Install test dependencies with: python -m pip install -r requirements-dev.txt"
import importlib.util
missing = [name for name in ("playwright", "psycopg", "redis") if importlib.util.find_spec(name) is None]
if missing:
    print("Missing Python modules: " + ", ".join(missing))
    raise SystemExit(1)
PY

# Never reuse caller-provided endpoints: they might refer to valuable remote DBs.
if [[ -n "${PONDIQ_TEST_POSTGRES_URL:-}" || -n "${PONDIQ_TEST_REDIS_URL:-}" ]]; then
  fail "PONDIQ_TEST_POSTGRES_URL/PONDIQ_TEST_REDIS_URL are already set. Unset both first."
fi

RUN_ID="$(python -c 'import secrets; print(secrets.token_hex(6))')"
LABEL_KEY="io.pondiq.integration-run"
PG_CONTAINER="pondiq-it-pg-$RUN_ID"
REDIS_CONTAINER="pondiq-it-redis-$RUN_ID"
DB_NAME="pondiq_it_$RUN_ID"
DB_USER="pondiq_it_$RUN_ID"
DB_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(24))')"
TEMP_BASE="${TMPDIR:-/tmp}"
[[ "$TEMP_BASE" = /* ]] || fail "TMPDIR must be an absolute path."
TEMP_BASE="$(python -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$TEMP_BASE")"
RUN_TMP="$(mktemp -d "${TEMP_BASE%/}/pondiq-integration-$RUN_ID.XXXXXX")"
chmod 700 "$RUN_TMP"
export TMPDIR="$RUN_TMP"

cleanup() {
  local result=$?
  trap - EXIT INT TERM
  set +e
  for name in "$PG_CONTAINER" "$REDIS_CONTAINER"; do
    if docker inspect "$name" >/dev/null 2>&1; then
      local owner_label
      owner_label="$(docker inspect --format "{{ index .Config.Labels \"$LABEL_KEY\" }}" "$name" 2>/dev/null)"
      if [[ "$owner_label" == "$RUN_ID" ]]; then
        # -v removes anonymous volumes attached to this exact container only.
        docker rm --force --volumes "$name" >/dev/null 2>&1
        printf 'Removed disposable container: %s\n' "$name"
      else
        printf 'WARNING: left container untouched; safety label mismatch: %s\n' "$name" >&2
      fi
    fi
  done
  if [[ -n "${RUN_TMP:-}" && -d "$RUN_TMP" ]]; then
    case "$RUN_TMP" in
      "${TEMP_BASE%/}/pondiq-integration-$RUN_ID."*)
        rm -rf -- "$RUN_TMP"
        printf 'Removed temporary test directory.\n'
        ;;
      *)
        printf 'WARNING: refused to remove unexpected temp path: %s\n' "$RUN_TMP" >&2
        ;;
    esac
  fi
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

for name in "$PG_CONTAINER" "$REDIS_CONTAINER"; do
  if docker inspect "$name" >/dev/null 2>&1; then
    fail "Refusing to use existing Docker container $name."
  fi
done

printf 'Starting isolated PostgreSQL 16 and Redis 7 services (run %s).\n' "$RUN_ID"
docker run --pull=missing --detach \
  --name "$PG_CONTAINER" \
  --label "$LABEL_KEY=$RUN_ID" \
  --publish 127.0.0.1::5432 \
  --tmpfs /var/lib/postgresql/data:rw,noexec,nosuid,nodev,size=512m \
  --tmpfs /var/run/postgresql:rw,noexec,nosuid,nodev,size=16m \
  --env "POSTGRES_DB=$DB_NAME" \
  --env "POSTGRES_USER=$DB_USER" \
  --env "POSTGRES_PASSWORD=$DB_PASSWORD" \
  postgres:16-alpine >/dev/null

docker run --pull=missing --detach \
  --name "$REDIS_CONTAINER" \
  --label "$LABEL_KEY=$RUN_ID" \
  --publish 127.0.0.1::6379 \
  --tmpfs /data:rw,noexec,nosuid,nodev,size=32m \
  redis:7-alpine redis-server --save '' --appendonly no >/dev/null

# Assert tmpfs-only mounts: these disposable databases must not create or
# attach Docker named or anonymous volumes. Check both actual mounts and the
# container HostConfig tmpfs targets.
pg_mounts="$(docker inspect --format '{{range .Mounts}}{{println .Type .Destination}}{{end}}' "$PG_CONTAINER")"
redis_mounts="$(docker inspect --format '{{range .Mounts}}{{println .Type .Destination}}{{end}}' "$REDIS_CONTAINER")"
if grep -q '^volume ' <<<"$pg_mounts$redis_mounts"; then
  fail "Unexpected Docker volume attached to disposable integration container."
fi
python - "$PG_CONTAINER" "$REDIS_CONTAINER" <<'PY'
import json
import subprocess
import sys

pg_name, redis_name = sys.argv[1:]
expected = {
    pg_name: {"/var/lib/postgresql/data", "/var/run/postgresql"},
    redis_name: {"/data"},
}
for name, required in expected.items():
    raw = subprocess.check_output(
        ["docker", "inspect", "--format", "{{json .HostConfig.Tmpfs}}", name],
        text=True,
    ).strip()
    configured = set(json.loads(raw or "{}"))
    missing = required - configured
    if missing:
        raise SystemExit(f"{name} is missing required tmpfs mount(s): {sorted(missing)}")
print("Disposable PostgreSQL and Redis storage is tmpfs-only.")
PY

PG_BIND="$(docker inspect --format '{{(index (index .HostConfig.PortBindings "5432/tcp") 0).HostIp}}' "$PG_CONTAINER")"
REDIS_BIND="$(docker inspect --format '{{(index (index .HostConfig.PortBindings "6379/tcp") 0).HostIp}}' "$REDIS_CONTAINER")"
[[ "$PG_BIND" == "127.0.0.1" ]] || fail "PostgreSQL is not bound exclusively to localhost (got $PG_BIND)."
[[ "$REDIS_BIND" == "127.0.0.1" ]] || fail "Redis is not bound exclusively to localhost (got $REDIS_BIND)."
PG_PORT="$(docker port "$PG_CONTAINER" 5432/tcp | sed 's/.*://')"
REDIS_PORT="$(docker port "$REDIS_CONTAINER" 6379/tcp | sed 's/.*://')"
[[ "$PG_PORT" =~ ^[0-9]+$ && "$REDIS_PORT" =~ ^[0-9]+$ ]] || fail "Could not determine Docker-assigned ports."

printf 'Waiting for PostgreSQL and Redis health checks.\n'
ready=0
for attempt in $(seq 1 60); do
  if docker exec "$PG_CONTAINER" pg_isready --quiet -U "$DB_USER" -d "$DB_NAME" >/dev/null 2>&1 \
    && [[ "$(docker exec "$REDIS_CONTAINER" redis-cli ping 2>/dev/null || true)" == "PONG" ]]; then
    ready=1
    break
  fi
  sleep 1
done
[[ "$ready" == "1" ]] || fail "Disposable PostgreSQL/Redis did not become ready."

# The PostgreSQL backup tests need pg_dump and pg_restore. Run the matching
# PostgreSQL 16 clients in ephemeral containers; mount only this run's temp
# directory, which also contains the mode-0600 pgpass files and dump archive.
# Linux host networking lets those clients reach the localhost-published port.
for client in pg_dump pg_restore; do
  cat >"$RUN_TMP/$client" <<'WRAPPER'
#!/usr/bin/env bash
set -Eeuo pipefail
: "${TMPDIR:?temporary directory is not configured}"
args=(
  --rm
  --network host
  --user "$(id -u):$(id -g)"
  --volume "$TMPDIR:$TMPDIR:Z"
  --workdir "$PWD"
  --env PGHOST
  --env PGPORT
  --env PGUSER
  --env PGDATABASE
  --env PGSSLMODE
  --env PGCHANNELBINDING
  --env PGPASSFILE
)
exec docker run "${args[@]}" postgres:16-alpine CLIENT_PLACEHOLDER "$@"
WRAPPER
  sed -i "s/CLIENT_PLACEHOLDER/$client/" "$RUN_TMP/$client"
  chmod 700 "$RUN_TMP/$client"
done

export PONDIQ_TEST_POSTGRES_URL="postgresql://$DB_USER:$DB_PASSWORD@127.0.0.1:$PG_PORT/$DB_NAME"
export PONDIQ_TEST_REDIS_URL="redis://127.0.0.1:$REDIS_PORT/15"
export PATH="$RUN_TMP:$PATH"

printf 'PostgreSQL 16 and Redis 7 are ready on localhost-only ephemeral ports.\n'
printf '%s\n' 'Running all unit, integration, and browser tests.'
printf '%s\n' 'Temporary database credentials are generated per run and are not printed.'
if (($# > 0)); then
  printf 'Running selected integration-test targets: %s\n' "$*"
  python -m unittest "$@" -v
else
  python -m unittest discover -s tests -v
fi
