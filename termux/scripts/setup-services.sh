#!/usr/bin/env bash
# Install the repository's runit services into $PREFIX/var/service.
#
# This replaces the per-service blocks of docker-compose.yml: instead of
# `docker compose up`, each long-running service becomes a runit service
# managed by termux-services (already running on this device).
#
# Services installed here:
#   redis, calculator, auth, backadmin        (prod + dev)
#   frontend, adminfront                      (dev only)
# nginx is NOT installed here: the `nginx` package ships its own
# $PREFIX/var/service/nginx/run, which reads
# $PREFIX/etc/nginx/nginx.conf written by render-nginx.sh.
#
# Services are installed DISABLED (a `down` marker) so that a fresh install
# never races ahead of migrate.sh/db-provision.sh. Use `start.sh` for an
# ordered bring-up, or pass --autostart to mimic `restart: always`.
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

AUTOSTART="false"
MODE=""
for arg in "$@"; do
    case "$arg" in
        --autostart) AUTOSTART="true" ;;
        --dev) MODE="dev" ;;
        --prod) MODE="prod" ;;
        *)
            echo "setup-services.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

MODE="${MODE:-$(current_mode)}"
echo "setup-services.sh: mode=$MODE"

SERVICES="redis calculator auth backadmin"
if [ "$MODE" = "dev" ]; then
    SERVICES="$SERVICES frontend adminfront"
fi

SVDIR_PATH="${SVDIR:-$PREFIX/var/service}"
mkdir -p "$SVDIR_PATH"

link_service() {
    _name="$1"
    _src="$TERMUX_DIR/sv/$_name/run"
    if [ ! -f "$_src" ]; then
        echo "setup-services.sh: missing service script $_src" >&2
        return 1
    fi
    chmod +x "$_src"

    _dir="$SVDIR_PATH/$_name"
    mkdir -p "$_dir/log"
    # The `run`/`log/run` entries are symlinks so the repository stays the
    # single source of truth, while the directory itself is real: sv-enable/
    # sv-disable create the `down` marker inside it, and that marker must
    # not appear in the working tree.
    ln -sfn "$_src" "$_dir/run"
    ln -sfn "$TERMUX_DIR/sv/svlogger-run" "$_dir/log/run"

    if [ "$AUTOSTART" = "true" ]; then
        rm -f "$_dir/down"
    else
        touch "$_dir/down"
    fi
    echo "setup-services.sh: installed $_name ($([ "$AUTOSTART" = "true" ] && echo autostart || echo disabled))"
}

for svc in $SERVICES; do
    link_service "$svc"
done

# nginx: packaged service, made consistent with the chosen autostart mode.
NGINX_DIR="$SVDIR_PATH/nginx"
if [ -d "$NGINX_DIR" ]; then
    if [ "$AUTOSTART" = "true" ]; then
        rm -f "$NGINX_DIR/down"
    else
        touch "$NGINX_DIR/down"
    fi
    echo "setup-services.sh: installed nginx (packaged service)"
else
    echo "setup-services.sh: warning: nginx service directory missing; is the 'nginx' package installed?" >&2
fi

# The packaged apache2 `httpd` service listens on 8080, which collides with
# the calculator backend. Keep it stopped so the port stays free.
HTTPD_DIR="$SVDIR_PATH/httpd"
if [ -d "$HTTPD_DIR" ]; then
    touch "$HTTPD_DIR/down" 2>/dev/null || true
    echo "setup-services.sh: disabled httpd (port 8080 belongs to calculator)"
fi

# MariaDB memory budget: the package ships an empty $PREFIX/etc/my.cnf.d, so
# mysqld would run on server-class defaults (performance_schema on, 128M
# buffer pool). Install the repository's tuned profile next to it.
MYSQL_CNF_SRC="$TERMUX_DIR/mysql/termux-memory.cnf"
MYSQL_CNF_DIR="$PREFIX/etc/my.cnf.d"
MYSQL_CNF_DST="$MYSQL_CNF_DIR/termux-memory.cnf"
if [ -f "$MYSQL_CNF_SRC" ] && [ -d "$MYSQL_CNF_DIR" ]; then
    if ! cmp -s "$MYSQL_CNF_SRC" "$MYSQL_CNF_DST" 2>/dev/null; then
        cp "$MYSQL_CNF_SRC" "$MYSQL_CNF_DST"
        echo "setup-services.sh: installed MariaDB memory profile -> $MYSQL_CNF_DST"
        if pgrep mysqld >/dev/null 2>&1; then
            echo "setup-services.sh: note: mysqld is running; restart it to apply (termux-stop/start)"
        fi
    fi
fi

if [ "$AUTOSTART" = "false" ]; then
    echo
    echo "Services are installed but disabled."
    echo "Start everything in dependency order with: termux/scripts/start.sh [--dev]"
    echo "Enable autostart for future Termux sessions with: termux/scripts/setup-services.sh --autostart"
fi
