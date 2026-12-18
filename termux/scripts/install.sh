#!/usr/bin/env bash
# One-shot bootstrap: system packages, Python environment, frontends.
#
# Replaces the parts of the docker workflow that happen at image build
# time (`uv sync --frozen` in Python/Dockerfile, `npm ci` in
# Node/Dockerfile) - docker itself is not available on Termux.
#
# Idempotent: safe to re-run after a `pkg upgrade` or a lockfile change.
#
# Usage: install.sh [--skip-frontends] [--skip-python] [--skip-apt]
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

SKIP_FRONTENDS="false"
SKIP_PYTHON="false"
SKIP_APT="false"
for arg in "$@"; do
    case "$arg" in
        --skip-frontends) SKIP_FRONTENDS="true" ;;
        --skip-python) SKIP_PYTHON="true" ;;
        --skip-apt) SKIP_APT="true" ;;
        *)
            echo "install.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

step() { printf '\n==> %s\n' "$1"; }

if [ "$SKIP_APT" = "false" ]; then
    step "Refreshing package lists"
    # The mirror configured on this device was unreachable; official
    # packages-cf.termux.dev is used instead (see docs/termux/workarounds.md).
    apt-get update

    step "Installing system packages"
    # `mariadb`, `python`, `uv`, `nodejs`/`npm` are expected to be present.
    # - `redis` stands in for docker-compose's valkey/valkey:alpine image:
    #   the Termux repo ships no valkey *server* package (only
    #   valkey-static), and RESP is wire-compatible.
    # - `python-pandas` gives us a prebuilt pandas/numpy instead of
    #   compiling them (pandas' isolated build spawns a full numpy build,
    #   which OOM-kills the device - see docs/termux/workarounds.md).
    DEBIAN_FRONTEND=noninteractive apt-get install -y nginx redis python-pandas
fi

for tool in mariadbd uv node npm nginx redis-server; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "install.sh: required tool '$tool' not found" >&2
        exit 1
    fi
done
echo "install.sh: all required tools present"

if [ "$SKIP_PYTHON" = "false" ]; then
    step "Creating the Python environment"
    # `--system-site-packages` lets the venv reuse the prebuilt numpy and
    # pandas from `pkg`; without it uv would compile its own copies.
    # The default `dev` group is never installed: ipython -> psutil fails
    # on Android ("platform android is not supported").
    cd "$REPO_ROOT/Python"
    export_android_api_level
    export_android_cflags
    echo "install.sh: ANDROID_API_LEVEL=$ANDROID_API_LEVEL CFLAGS=$CFLAGS"

    # Recreate only when necessary: `--clear` would wipe packages that a
    # previous run already compiled (pydantic-core alone takes ~6 minutes).
    if [ -f .venv/pyvenv.cfg ] && grep -q '^include-system-site-packages = true' .venv/pyvenv.cfg; then
        echo "install.sh: reusing .venv (system-site-packages enabled)"
    else
        uv venv --clear --system-site-packages .venv
    fi

    step "Installing locked dependencies (one package at a time)"
    # `uv sync` builds every sdist simultaneously - eight parallel
    # compilations on an 8-core phone. `ninja` alone can eat several GB and
    # the kernel kills Termux (SIGKILL, no error message). Installing one
    # requirement per invocation bounds peak memory to a single build, and
    # everything already compiled is reused from the uv cache.
    # `--no-default-groups` is essential: uv's default group set is `dev`,
    # which pulls ipython -> psutil, and psutil's setup.py refuses Android.
    # Only the `tests` group is wanted here (that is what the Dockerfile's
    # builder-tests stage installs).
    REQ="$PREFIX/tmp/termux-requirements.txt"
    mkdir -p "$(dirname "$REQ")"
    # Packages never installed into the venv, on purpose:
    #   numpy, pandas     -> `pkg` (python-pandas/python-numpy); compiling them
    #                        is what OOM-killed the device in the first place.
    #   cryptography      -> `pkg` (python-cryptography, 50.0.2, same version).
    #                        uv builds it as an **abi3** wheel, and abi3
    #                        extensions cannot work on Termux: the python
    #                        executable does not export the C API symbols
    #                        (PyBaseObject_Type, ...) and such wheels carry no
    #                        NEEDED on libpython3.14.so, so dlopen fails.
    #                        Plain cp314 wheels link libpython and are fine
    #                        (that is why pydantic-core, bcrypt, uvloop work).
    #   watchfiles        -> same abi3 problem; there is no Termux package for
    #                        it. Only `uvicorn --reload` needs it, and
    #                        run-uvicorn.sh falls back gracefully (see there).
    uv export --frozen --no-hashes --no-emit-project --no-default-groups --group tests \
        | sed 's/[[:space:]]*;.*//' \
        | grep -E '^[A-Za-z0-9][A-Za-z0-9._-]*==' \
        | grep -viE '^(numpy|pandas|cryptography|watchfiles)==' \
        | sort -u > "$REQ"

    total="$(wc -l < "$REQ")"
    echo "install.sh: $total packages to install"
    n=0
    while IFS= read -r requirement; do
        n=$((n + 1))
        printf '\r  [%2d/%2d] %s' "$n" "$total" "$(printf '%-40s' "$requirement")"
        if ! UV_LINK_MODE=copy uv pip install --no-deps --no-progress "$requirement" >/dev/null 2>"$PREFIX/tmp/uv-pip.err"; then
            printf '\n'
            echo "install.sh: FAILED to install $requirement:" >&2
            cat "$PREFIX/tmp/uv-pip.err" >&2
            exit 1
        fi
    done < "$REQ"
    printf '\n'
    echo "install.sh: Python environment ready"
fi

if [ "$SKIP_FRONTENDS" = "false" ]; then
    step "Installing and building frontends"
    "$TERMUX_DIR/scripts/build-front.sh"
fi

step "Installing runit services"
"$TERMUX_DIR/scripts/setup-services.sh"

cat <<EOF

Done. Next:
  start.sh [--dev]   bring the stack up in dependency order
  status.sh          show service states and listening ports
  stop.sh            stop the stack
EOF
