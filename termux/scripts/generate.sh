#!/usr/bin/env bash
# Render the Termux nginx configuration into $PREFIX/etc/nginx/nginx.conf.
#
# This is the Termux equivalent of the official nginx image entrypoint
# (`/docker-entrypoint.d/20-envsubst-on-templates.sh`), which the docker
# deployment relies on to turn config/nginx/conf/*.template into a live
# server block. The rendering itself is done by tools/stackgen, the shared
# @VAR@ generator: an nginx config is full of its own `$request_uri`/`$uri`
# variables, so placeholders use @VAR@, never ${VAR}.
#
# Usage:
#   generate.sh            # production (serves Node/apps/*/dist)
#   generate.sh --dev      # development (proxies to the vite servers)
#   generate.sh --check    # validate the config without writing it
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

MODE="prod"
CHECK_ONLY="false"
for arg in "$@"; do
    case "$arg" in
        --dev) MODE="dev" ;;
        --check) CHECK_ONLY="true" ;;
        *)
            echo "generate.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

export_shell_env

if [ "$MODE" = "dev" ]; then
    PRESET="termux-dev"
else
    PRESET="termux-prod"
fi

OUT="${NGINX_CONF:-$PREFIX/etc/nginx/nginx.conf}"
OUT_DIR="$(dirname -- "$OUT")"
APP_PORT_VALUE="$(port_or 8090 "${APP_PORT:-}")"
FRONTEND_PORT_VALUE="$(port_or 5173 "${FRONTEND_PORT:-}")"
ADMIN_FRONT_PORT_VALUE="$(port_or 3001 "${ADMIN_FRONT_PORT:-}")"

# Fail early on values that would produce a broken config.
case "$APP_PORT_VALUE" in
    ''|*[!0-9]*)
        echo "generate.sh: APP_PORT is not numeric: '$APP_PORT_VALUE'" >&2
        exit 1
        ;;
esac

GENERATE_ARGS=(
    --preset "$PRESET"
    --app-port "$APP_PORT_VALUE"
    --frontend-port "$FRONTEND_PORT_VALUE"
    --admin-front-port "$ADMIN_FRONT_PORT_VALUE"
)

if [ "$CHECK_ONLY" = "true" ]; then
    TMP_DIR="$PREFIX/tmp/nginx-check-$$"
    mkdir -p "$TMP_DIR"
    trap 'rm -rf "$TMP_DIR"' EXIT
    python3 "$REPO_ROOT/tools/stackgen/stackgen.py" generate \
        --out "$TMP_DIR" "${GENERATE_ARGS[@]}" >/dev/null
    nginx -t -c "$TMP_DIR/nginx.conf"
    exit 0
fi

python3 "$REPO_ROOT/tools/stackgen/stackgen.py" generate \
    --out "$OUT_DIR" "${GENERATE_ARGS[@]}"
echo "generate.sh: wrote $OUT ($MODE, port $APP_PORT_VALUE)"

# Validate before anyone restarts the service.
if ! nginx -t -c "$OUT"; then
    echo "generate.sh: nginx -t failed, $OUT left in place for inspection" >&2
    exit 1
fi

# Apply it to an already-running master. start.sh generates *before* it calls
# `sv up nginx`, and `sv up` on an already-running service is a no-op, so
# without this a mode switch (prod <-> dev) would leave the old server block
# serving - e.g. dist instead of the vite dev server.
if pgrep nginx >/dev/null 2>&1; then
    if sv reload nginx >/dev/null 2>&1; then
        echo "generate.sh: reloaded the running nginx (sv reload)"
    elif nginx -s reload -c "$OUT" >/dev/null 2>&1; then
        echo "generate.sh: reloaded the running nginx (nginx -s reload)"
    else
        echo "generate.sh: warning: nginx is running but was not reloaded; restart it manually" >&2
    fi
fi
