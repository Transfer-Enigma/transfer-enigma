#!/usr/bin/env bash
# Render the Termux nginx configuration into $PREFIX/etc/nginx/nginx.conf.
#
# This is the Termux equivalent of the official nginx image entrypoint
# (`/docker-entrypoint.d/20-envsubst-on-templates.sh`), which the docker
# deployment relied on to turn config/nginx/conf/*.template into a live
# server block. Unlike envsubst, placeholders here use the @VAR@ form
# (`@APP_PORT@`, ...) instead of ${VAR}: an nginx config is full of its own
# `$request_uri`/`$uri` variables that must survive untouched.
#
# Usage:
#   render-nginx.sh            # production (serves Node/apps/*/dist)
#   render-nginx.sh --dev      # development (proxies to the vite servers)
#   render-nginx.sh --check    # validate the config without writing it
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
            echo "render-nginx.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

export_shell_env

if [ "$MODE" = "dev" ]; then
    TEMPLATE="$TERMUX_DIR/nginx/nginx-dev.conf"
    DEFAULT_FRONTEND_PORT=5173
    DEFAULT_ADMIN_FRONT_PORT=3001
else
    TEMPLATE="$TERMUX_DIR/nginx/nginx.conf"
    # Dev ports are meaningless in prod mode, but the placeholders exist,
    # so keep them defined to make the substitution total.
    DEFAULT_FRONTEND_PORT=5173
    DEFAULT_ADMIN_FRONT_PORT=3001
fi

if [ ! -f "$TEMPLATE" ]; then
    echo "render-nginx.sh: template not found: $TEMPLATE" >&2
    exit 1
fi

OUT="${NGINX_CONF:-$PREFIX/etc/nginx/nginx.conf}"
APP_PORT_VALUE="$(port_or 8090 "${APP_PORT:-}")"
FRONTEND_PORT_VALUE="$(port_or "$DEFAULT_FRONTEND_PORT" "${FRONTEND_PORT:-}")"
ADMIN_FRONT_PORT_VALUE="$(port_or "$DEFAULT_ADMIN_FRONT_PORT" "${ADMIN_FRONT_PORT:-}")"

# Fail early on values that would produce a broken config.
case "$APP_PORT_VALUE" in
    ''|*[!0-9]*)
        echo "render-nginx.sh: APP_PORT is not numeric: '$APP_PORT_VALUE'" >&2
        exit 1
        ;;
esac

render() {
    sed \
        -e "s|@PREFIX@|$PREFIX|g" \
        -e "s|@REPO_ROOT@|$REPO_ROOT|g" \
        -e "s|@APP_PORT@|$APP_PORT_VALUE|g" \
        -e "s|@FRONTEND_PORT@|$FRONTEND_PORT_VALUE|g" \
        -e "s|@ADMIN_FRONT_PORT@|$ADMIN_FRONT_PORT_VALUE|g" \
        "$TEMPLATE"
}

if [ "$CHECK_ONLY" = "true" ]; then
    TMP_OUT="$PREFIX/tmp/nginx-$$.conf"
    mkdir -p "$(dirname "$TMP_OUT")"
    render > "$TMP_OUT"
    nginx -t -c "$TMP_OUT"
    rm -f "$TMP_OUT"
    exit 0
fi

mkdir -p "$(dirname "$OUT")"
render > "$OUT"
echo "render-nginx.sh: wrote $OUT ($MODE, port $APP_PORT_VALUE)"

# Validate before anyone restarts the service.
if ! nginx -t -c "$OUT"; then
    echo "render-nginx.sh: nginx -t failed, $OUT left in place for inspection" >&2
    exit 1
fi

# Apply it to an already-running master. start.sh renders *before* it calls
# `sv up nginx`, and `sv up` on an already-running service is a no-op, so
# without this a mode switch (prod <-> dev) would leave the old server block
# serving - e.g. dist instead of the vite dev server.
if pgrep nginx >/dev/null 2>&1; then
    if sv reload nginx >/dev/null 2>&1; then
        echo "render-nginx.sh: reloaded the running nginx (sv reload)"
    elif nginx -s reload -c "$OUT" >/dev/null 2>&1; then
        echo "render-nginx.sh: reloaded the running nginx (nginx -s reload)"
    else
        echo "render-nginx.sh: warning: nginx is running but was not reloaded; restart it manually" >&2
    fi
fi
