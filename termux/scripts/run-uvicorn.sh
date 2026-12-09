#!/usr/bin/env bash
# Launch one of the FastAPI entrypoints on loopback.
#
# Termux counterpart of the docker `command:` of the calculator / auth /
# backadmin services. The docker image baked `WORKDIR /workspace` and used
# an absolute `--host 0.0.0.0`; here the repository is the workdir and the
# backends bind loopback only, leaving nginx (port @APP_PORT@) as the single
# entry point.
#
# Usage: run-uvicorn.sh <module:app> <port> [extra uvicorn args...]
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

export_shell_env

if [ "$#" -lt 2 ]; then
    echo "run-uvicorn.sh: usage: run-uvicorn.sh <module:app> <port> [args...]" >&2
    exit 2
fi

APP_MODULE="$1"
APP_PORT="$2"
shift 2

# In dev the marker written by start.sh makes uvicorn hot-reload,
# mirroring docker-compose.hot-dev.yml.
cd "$REPO_ROOT/Python"

if [ "$(current_mode)" = "dev" ]; then
    # uvicorn's --reload needs `watchfiles`, whose Rust extension is built
    # as an abi3 wheel and cannot load on Termux (see install.sh). Fall back
    # to plain serving instead of crashing on every start.
    if ./.venv/bin/python -c "import watchfiles" >/dev/null 2>&1; then
        RELOAD_ARGS=(--reload)
    else
        echo "run-uvicorn.sh: watchfiles unavailable -> --reload disabled (dev)" >&2
        RELOAD_ARGS=()
    fi
    exec ./.venv/bin/python -m uvicorn "$APP_MODULE" \
        --host 127.0.0.1 \
        --port "$APP_PORT" \
        "${RELOAD_ARGS[@]}" \
        "$@"
fi

exec ./.venv/bin/python -m uvicorn "$APP_MODULE" \
    --host 127.0.0.1 \
    --port "$APP_PORT" \
    "$@"
