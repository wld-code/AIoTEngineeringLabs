# Shared helpers for per-lab smoke tests.
#
# Each lab's tests/smoke.sh sources this file, then calls the helpers.
#
# Modes:
#   FULL=1   — actually pull images, bring the stack up, assert, tear down.
#   default  — fast: validate compose file and Dockerfiles, no images pulled.
#
# Usage:
#   #!/usr/bin/env bash
#   set -euo pipefail
#   HERE="$(cd "$(dirname "$0")" && pwd)"
#   source "$HERE/../../tests/_smoke_lib.sh"
#   smoke_lab_dir "$HERE/.."
#   smoke_validate_compose
#   if smoke_full_mode; then
#       smoke_compose_up
#       trap smoke_compose_down EXIT
#       wait_for_http http://localhost:8501/ 60
#       echo "OK: streamlit is up"
#   fi

set -euo pipefail

# ---- mode + paths -------------------------------------------------------------

smoke_full_mode() { [[ "${FULL:-0}" == "1" ]]; }

smoke_lab_dir() {
    SMOKE_LAB_DIR="$(cd "$1" && pwd)"
    SMOKE_LAB_NAME="$(basename "$SMOKE_LAB_DIR")"
}

smoke_log() {
    echo "  [smoke:$SMOKE_LAB_NAME] $*"
}

smoke_skip() {
    echo "  [smoke:$SMOKE_LAB_NAME] SKIP — $*"
    exit 0
}

smoke_fail() {
    echo "  [smoke:$SMOKE_LAB_NAME] FAIL — $*" >&2
    exit 1
}

# ---- compose validation -------------------------------------------------------

smoke_validate_compose() {
    local compose="$SMOKE_LAB_DIR/docker-compose.yml"
    [[ -f "$compose" ]] || smoke_fail "no docker-compose.yml"
    if ! command -v docker >/dev/null 2>&1; then
        smoke_log "docker not on PATH — skipping compose validation"
        return 0
    fi
    (cd "$SMOKE_LAB_DIR" && docker compose config -q) \
        || smoke_fail "docker compose config failed"
    smoke_log "compose syntax OK"
}

# ---- compose up / down --------------------------------------------------------

smoke_compose_up() {
    smoke_log "docker compose up -d (this may pull images)"
    (cd "$SMOKE_LAB_DIR" && docker compose up -d)
}

smoke_compose_down() {
    smoke_log "docker compose down -v"
    (cd "$SMOKE_LAB_DIR" && docker compose down -v --remove-orphans) || true
}

# ---- wait helpers -------------------------------------------------------------

# wait_for_http URL TIMEOUT_S — poll until URL returns 2xx/3xx.
wait_for_http() {
    local url="$1" timeout="${2:-60}" elapsed=0
    smoke_log "waiting for HTTP $url (timeout ${timeout}s)"
    while (( elapsed < timeout )); do
        if curl -fsS --max-time 2 -o /dev/null "$url" 2>/dev/null; then
            smoke_log "HTTP $url is up after ${elapsed}s"
            return 0
        fi
        sleep 2
        elapsed=$((elapsed + 2))
    done
    smoke_fail "HTTP $url did not become available in ${timeout}s"
}

# wait_for_tcp HOST PORT TIMEOUT_S — poll until TCP port accepts.
wait_for_tcp() {
    local host="$1" port="$2" timeout="${3:-60}" elapsed=0
    smoke_log "waiting for TCP $host:$port (timeout ${timeout}s)"
    while (( elapsed < timeout )); do
        if (echo > /dev/tcp/"$host"/"$port") 2>/dev/null; then
            smoke_log "TCP $host:$port is up after ${elapsed}s"
            return 0
        fi
        sleep 2
        elapsed=$((elapsed + 2))
    done
    smoke_fail "TCP $host:$port did not become available in ${timeout}s"
}

# Service health via container exec.
wait_for_compose_healthy() {
    local svc="$1" timeout="${2:-90}" elapsed=0
    smoke_log "waiting for service '$svc' (timeout ${timeout}s)"
    while (( elapsed < timeout )); do
        local state
        state=$(cd "$SMOKE_LAB_DIR" && docker compose ps --format '{{.Service}} {{.State}}' 2>/dev/null \
                  | awk -v s="$svc" '$1==s {print $2}')
        case "$state" in
            running) smoke_log "service '$svc' running"; return 0 ;;
            "")      ;;
            *)       smoke_log "service '$svc' state=$state" ;;
        esac
        sleep 2
        elapsed=$((elapsed + 2))
    done
    smoke_fail "service '$svc' did not reach running state in ${timeout}s"
}
