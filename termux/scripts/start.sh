#!/usr/bin/env bash
# Bring the whole stack up in dependency order.
#
# runit has no notion of `depends_on`, so the ordering that
# docker-compose.yml expressed declaratively is reproduced here:
#
#   mysqld -> redis -> provision db -> alembic -> initializer
#        -> (dev) frontend/adminfront -> backends -> nginx
#
# The one-shot services (initializer, dbmigrator) deliberately do NOT run
# under runit: runsv would restart them forever. They run in this script,
# mirroring `condition: service_completed_successfully`.
#
# Usage: start.sh [--dev] [--no-autostart]
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

MODE=""
for arg in "$@"; do
    case "$arg" in
        --dev) MODE="dev" ;;
        --prod) MODE="prod" ;;
        *)
            echo "start.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

MODE="${MODE:-$(current_mode)}"
echo "$MODE" > "$TERMUX_DIR/.runtime-mode"
export_shell_env
APP_PORT_VALUE="$(port_or 8090 "${APP_PORT:-}")"
FRONTEND_PORT_VALUE="$(port_or 5173 "${FRONTEND_PORT:-}")"
ADMIN_FRONT_PORT_VALUE="$(port_or 3001 "${ADMIN_FRONT_PORT:-}")"

# Keep the CPU awake while the stack runs; harmless if the plugin is absent.
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock >/dev/null 2>&1 || true
fi

if [ ! -f "$TERMUX_DIR/../.env" ]; then
    echo "start.sh: $REPO_ROOT/.env not found" >&2
    exit 1
fi

# Install service definitions on first run.
if [ ! -f "$SVDIR/calculator/run" ] || [ ! -f "$SVDIR/redis/run" ]; then
    echo "start.sh: services not installed yet, running setup-services.sh"
    if [ "$MODE" = "dev" ]; then
        "$TERMUX_DIR/scripts/setup-services.sh" --dev
    else
        "$TERMUX_DIR/scripts/setup-services.sh"
    fi
fi

step() { printf '\n==> %s\n' "$1"; }

step "Waiting for MariaDB (127.0.0.1:3306)"
ensure_runit
sv_up mysqld
wait_for_port 127.0.0.1 3306 90

step "Provisioning database and role"
"$TERMUX_DIR/scripts/db-provision.sh"

step "Waiting for redis (127.0.0.1:6379)"
sv_up redis
wait_for_port 127.0.0.1 6379 60

step "Applying migrations (alembic upgrade head)"
"$TERMUX_DIR/scripts/migrate.sh"

step "Running initializer (cache policies + settings)"
(
    cd "$REPO_ROOT/Python"
    ./.venv/bin/python -m entrypoints.initializer.main
)

step "Rendering nginx configuration"
if [ "$MODE" = "dev" ]; then
    "$TERMUX_DIR/scripts/render-nginx.sh" --dev
else
    "$TERMUX_DIR/scripts/render-nginx.sh"
fi

if [ "$MODE" = "dev" ]; then
    step "Starting vite dev servers"
    sv_up frontend
    sv_up adminfront
    wait_for_port 127.0.0.1 "$FRONTEND_PORT_VALUE" 120
    wait_for_port 127.0.0.1 "$ADMIN_FRONT_PORT_VALUE" 120
fi

step "Starting backends (calculator 8080, auth 8081, backadmin 8082)"
sv_up calculator
sv_up auth
sv_up backadmin
wait_for_port 127.0.0.1 8080 120
wait_for_port 127.0.0.1 8081 120
wait_for_port 127.0.0.1 8082 120

step "Starting nginx"
sv_up nginx
wait_for_port 127.0.0.1 "$APP_PORT_VALUE" 60

echo
echo "Stack is up (mode: $MODE)"
echo "  app  -> http://127.0.0.1:$APP_PORT_VALUE/"
echo "  api  -> http://127.0.0.1:$APP_PORT_VALUE/api/"
if [ "$MODE" = "dev" ]; then
    echo "  vite user  -> http://127.0.0.1:$FRONTEND_PORT_VALUE/"
    echo "  vite admin -> http://127.0.0.1:$ADMIN_FRONT_PORT_VALUE/"
fi
echo
echo "Inspect with: termux/scripts/status.sh"
