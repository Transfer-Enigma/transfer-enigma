#!/usr/bin/env bash
# Stop every service belonging to this stack (the inverse of start.sh).
#
# The database is left alone by default because on Termux it is a shared,
# hand-installed service; pass --all to stop it too.
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

STOP_DB="false"
for arg in "$@"; do
    case "$arg" in
        --all) STOP_DB="true" ;;
        *)
            echo "stop.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

SERVICES="nginx frontend adminfront backadmin auth calculator redis"
if [ "$STOP_DB" = "true" ]; then
    SERVICES="$SERVICES mysqld"
fi

FAILED=""
for svc in $SERVICES; do
    if [ ! -d "$SVDIR/$svc" ]; then
        echo "stop.sh: $svc not installed, skipping"
        continue
    fi
    if sv stop "$svc" 2>/dev/null; then
        echo "stop.sh: $svc stopped"
    else
        # Already down or not supervised - not an error worth aborting for.
        echo "stop.sh: $svc not running"
    fi
done

if command -v termux-wake-unlock >/dev/null 2>&1; then
    termux-wake-unlock || true
fi

[ -z "$FAILED" ] || exit 1
