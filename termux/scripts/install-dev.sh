#!/usr/bin/env bash
# Install the `dev` dependency group into the existing Termux venv.
#
# A separate script, because the group cannot go through install.sh or
# `uv sync`: its dependency chain reaches ipython -> psutil, whose setup.py
# refuses Android outright ("platform android is not supported"). The list
# is therefore installed package by package with an explicit exclusion set,
# exactly like install.sh does for the `tests` group.
#
# Idempotent: an already-installed requirement is a no-op for `uv pip install`.
#
# Usage: install-dev.sh [--skip-libsodium]
#   --skip-libsodium   do not apt-install libsodium (needed to build pynacl)
#
# Also installs the lint tooling used by lint.sh (isort + flake8 + plugins),
# which the lockfile does not carry - they come from .pre-commit-config.yaml.
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

SKIP_LIBSODIUM="false"
for arg in "$@"; do
    case "$arg" in
        --skip-libsodium) SKIP_LIBSODIUM="true" ;;
        *)
            echo "install-dev.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

step() { printf '\n==> %s\n' "$1"; }

cd "$REPO_ROOT/Python"
if [ ! -x .venv/bin/python ]; then
    echo "install-dev.sh: no .venv in $REPO_ROOT/Python - run install.sh first" >&2
    exit 1
fi

REQ="$PREFIX/tmp/termux-dev-requirements.txt"
mkdir -p "$(dirname "$REQ")"

step "Exporting the locked dev group"
# Packages never installed into the venv, on purpose (see install.sh):
#   numpy, pandas, cryptography, watchfiles -> pkg or absent by design
#   psutil -> sdist only, setup.py raises "platform android is not supported"
# Excluding them is what makes the group installable at all; everything
# else (traitlets, stack_data, ptyprocess, ...) is pure Python.
uv export --frozen --no-hashes --no-emit-project --no-default-groups --group dev \
    | sed 's/[[:space:]]*;.*//' \
    | grep -E '^[A-Za-z0-9][A-Za-z0-9._-]*==' \
    | grep -viE '^(numpy|pandas|cryptography|watchfiles|psutil)==' \
    | sort -u > "$REQ"

# pynacl is built against libsodium; the sdist expects the header/symlink to
# exist. Install the package first and treat a failure as non-fatal below -
# pynacl is only wanted by the dev tooling, nothing at runtime needs it.
if ! grep -q '^pynacl==' "$REQ"; then
    echo "install-dev.sh: pynacl not in the export, nothing special to do"
elif [ "$SKIP_LIBSODIUM" = "false" ]; then
    if dpkg -s libsodium >/dev/null 2>&1; then
        echo "install-dev.sh: libsodium already installed"
    else
        step "Installing libsodium (build dependency of pynacl)"
        # `|| true`: the script must still work offline or without a mirror.
        DEBIAN_FRONTEND=noninteractive apt-get install -y libsodium || {
            echo "install-dev.sh: warning: libsodium not installed, pynacl may fail" >&2
        }
    fi
fi

total="$(wc -l < "$REQ")"
echo "install-dev.sh: $total packages to install"
n=0
while IFS= read -r requirement; do
    n=$((n + 1))
    printf '\r  [%2d/%2d] %s' "$n" "$total" "$(printf '%-40s' "$requirement")"
    # pynacl goes last and is allowed to fail (it needs a native build);
    # everything else must install or the script aborts.
    if [ "${requirement%%==*}" = "pynacl" ]; then
        if ! UV_LINK_MODE=copy CARGO_BUILD_JOBS=2 uv pip install --no-deps --no-progress "$requirement" \
            >"$PREFIX/tmp/uv-pip-dev.out" 2>"$PREFIX/tmp/uv-pip-dev.err"; then
            printf '\n'
            echo "install-dev.sh: WARNING: pynacl failed to build (optional, continuing)" >&2
            tail -5 "$PREFIX/tmp/uv-pip-dev.err" >&2 || true
        fi
        continue
    fi
    if ! UV_LINK_MODE=copy uv pip install --no-deps --no-progress "$requirement" \
        >"$PREFIX/tmp/uv-pip-dev.out" 2>"$PREFIX/tmp/uv-pip-dev.err"; then
        printf '\n'
        echo "install-dev.sh: FAILED to install $requirement:" >&2
        cat "$PREFIX/tmp/uv-pip-dev.err" >&2
        exit 1
    fi
done < "$REQ"
printf '\n'

# Lint tooling for lint.sh. isort/flake8 are not part of the lockfile's dev
# group - .pre-commit-config.yaml brings them in as hook repos and
# additional_dependencies - so they are installed explicitly, pinned to the
# same revisions that config uses.
step "Installing lint tooling (isort + flake8 + plugins)"
LINT_PKGS=(
    isort==9.0.2
    flake8==7.3.0
    flake8-builtins flake8-comprehensions flake8-eradicate flake8-simplify
    flake8-bugbear flake8-print flake8-noqa flake8-broken-line
)
for requirement in "${LINT_PKGS[@]}"; do
    printf '  %-32s' "$requirement"
    # Dependencies of the plugins (pyflakes, pycodestyle, eradicate, ...)
    # are allowed here: they are pure Python and nothing pulls psutil.
    if UV_LINK_MODE=copy uv pip install --no-progress "$requirement" \
        >"$PREFIX/tmp/uv-pip-lint.out" 2>"$PREFIX/tmp/uv-pip-lint.err"; then
        echo "ok"
    else
        echo "FAILED" >&2
        cat "$PREFIX/tmp/uv-pip-lint.err" >&2
        exit 1
    fi
done

step "Verifying the dev tooling"
fail=0
for probe in \
    "./.venv/bin/black --version" \
    "./.venv/bin/pre-commit --version" \
    "./.venv/bin/ipython -c 'print(\"ipython ok\")'" \
    "./.venv/bin/isort --version-number" \
    "./.venv/bin/flake8 --version" \
    "./.venv/bin/python -c 'import traitlets, virtualenv; print(\"imports ok\")'"
do
    if sh -c "$probe" >/dev/null 2>&1; then
        echo "  ok:   $probe"
    else
        echo "  FAIL: $probe" >&2
        fail=1
    fi
done

cat <<EOF

Done. ipython is now usable (it only ever needed the packages above);
psutil remains unavailable on Android - that is an upstream limitation.
EOF

exit "$fail"
