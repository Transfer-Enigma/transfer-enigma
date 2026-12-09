#!/usr/bin/env bash
# Print the state of every service in this stack plus the listening ports
# (Android denies reading /proc/net/tcp, so `ss`/`netstat` are useless here).
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

printf '%-14s %-10s %s\n' "SERVICE" "STATE" "SUPervISE"
printf '%s\n' "-----------------------------------------------------------"

if ! runsvdir_running; then
    echo "WARNING: runsvdir is not running - no service can be supervised."
    echo "         It is started by termux/scripts/start.sh (or by a login shell)."
    echo
fi

SERVICES="mysqld redis nginx calculator auth backadmin frontend adminfront"
for svc in $SERVICES; do
    if [ ! -d "$SVDIR/$svc" ]; then
        printf '%-14s %-10s %s\n' "$svc" "-" "(not installed)"
        continue
    fi
    # `sv status` prints "run: <svc>: (pid N) Xs" | "down: ... | "fail: ... runsv not running"
    state="$(sv status "$svc" 2>&1 | awk -F: '{ gsub(/^[ \t]+|[ \t]+$/, "", $1); print $1; exit }')"
    [ -f "$SVDIR/$svc/down" ] && autostart="disabled" || autostart="autostart"
    case "$state" in
        run) state="up" ;;
        down) state="down" ;;
        fail|warning) state="error ($state)" ;;
        *) state="${state:-?}" ;;
    esac
    printf '%-14s %-10s %s\n' "$svc" "$state" "$autostart"
done

echo
echo "Ports probed on 127.0.0.1:"
PORTS="${APP_PORT:-8090} 8080 8081 8082 6379 3306 ${FRONTEND_PORT:-5173} ${ADMIN_FRONT_PORT:-3001}"
for port in $PORTS; do
    if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
        exec 3>&- 3<&- 2>/dev/null || true
        printf '  %-6s LISTENING\n' "$port"
    else
        printf '  %-6s closed\n' "$port"
    fi
done

echo
echo "Mode: $(current_mode)"
