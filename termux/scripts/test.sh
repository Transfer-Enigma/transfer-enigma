#!/usr/bin/env bash
# Run the Python test suite natively (no Docker).
#
# Termux counterpart of `make test` (docker compose ... test-runner).
# Tests use SQLite in-memory, so no database service is required - which
# matters, because running them *alongside* the full stack was enough to get
# the OOM killer interested (mysqld and the three uvicorns died while pytest
# was green).
#
# Usage: test.sh [--stop-stack] [pytest args...]
#   --stop-stack   stop the stack first (frees ~1.5 GB), then run the tests
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

STOP_STACK="false"
PYTEST_ARGS=()
for arg in "$@"; do
    case "$arg" in
        --stop-stack) STOP_STACK="true" ;;
        *) PYTEST_ARGS+=("$arg") ;;
    esac
done

stack_is_up() {
    _up=""
    for svc in mysqld redis calculator auth backadmin; do
        if sv status "$svc" 2>/dev/null | grep -q '^run:'; then
            _up="$_up $svc"
        fi
    done
    [ -n "$_up" ]
}

if [ "$STOP_STACK" = "true" ]; then
    echo "test.sh: stopping the stack to free memory"
    "$TERMUX_DIR/scripts/stop.sh" >/dev/null 2>&1 || true
elif stack_is_up; then
    echo "test.sh: WARNING - the stack is running (mysqld + 3 backends, ~375 MB together)." >&2
    echo "test.sh:          The OOM killer has already taken them during a test run." >&2
    echo "test.sh:          Re-run with --stop-stack if you hit a silent kill." >&2
    echo >&2
fi

cd "$REPO_ROOT/Python"
exec ./.venv/bin/pytest "${PYTEST_ARGS[@]}"
