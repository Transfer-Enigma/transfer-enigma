#!/usr/bin/env bash
# Render the stack configuration, then bring docker compose up with it.
#
# The rendered files stay on disk once the stack stops: they are the runtime
# configuration, not a build artefact (.gitignore keeps them out of git).
# Stopping the stack is the caller's job - see the stop-* targets in Makefile.
#
# Compose output goes to the repository root, because compose resolves
# include, extends and bind mounts from the project directory; nginx output
# goes to generated/nginx. Both are produced by tools/stackgen.
#
# Usage:
#   stack-up.sh [--preset prod|hot-dev|hot-dev-backend] [compose args...]
#
# Environment (optional, forwarded to the generator):
#   SSL_CERT, SSL_KEY, SSL_CA   nginx certificate paths
#   CERT_DIR                   host directory mounted at /etc/ssl
set -eu

REPO_ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
STACKGEN="$REPO_ROOT/tools/stackgen/stackgen.py"

usage() {
    sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
}

PRESET="prod"
while [ $# -gt 0 ]; do
    case "$1" in
        --preset)
            PRESET="${2:?stack-up.sh: --preset needs a value}"
            shift 2
            ;;
        --preset=*)
            PRESET="${1#--preset=}"
            shift
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            break
            ;;
    esac
done

# Generator naming convention: docker-compose.generated[.preset].yml, with
# prod as the unsuffixed default (see PRESETS in tools/stackgen/stackgen.py).
case "$PRESET" in
    prod) COMPOSE_NAME="docker-compose.generated.yml" ;;
    *) COMPOSE_NAME="docker-compose.generated.$PRESET.yml" ;;
esac

GENERATE_ARGS=(--preset "$PRESET")
if [ -n "${SSL_CERT:-}" ]; then
    GENERATE_ARGS+=(--ssl-cert "$SSL_CERT")
fi
if [ -n "${SSL_KEY:-}" ]; then
    GENERATE_ARGS+=(--ssl-key "$SSL_KEY")
fi
if [ -n "${SSL_CA:-}" ]; then
    GENERATE_ARGS+=(--ssl-ca "$SSL_CA")
fi
if [ -n "${CERT_DIR:-}" ]; then
    GENERATE_ARGS+=(--cert-dir "$CERT_DIR")
fi

cd "$REPO_ROOT"
python3 "$STACKGEN" generate "${GENERATE_ARGS[@]}"

if [ ! -f "$COMPOSE_NAME" ]; then
    echo "stack-up.sh: generator produced no $COMPOSE_NAME for preset '$PRESET'" >&2
    exit 1
fi

exec docker compose -f "$COMPOSE_NAME" up "$@"
