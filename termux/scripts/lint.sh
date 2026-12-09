#!/usr/bin/env bash
# Project linters, run natively (no Docker, no isolated pre-commit envs).
#
# Termux counterpart of `make lint-backend`, which does
# `uv run --group dev pre-commit run --all-files`: uv would have to install
# the whole dev group (it dies on psutil, see install-dev.sh) and
# pre-commit would build its own isolated hook environments (an extra
# network + venv build per hook, on a device that OOMs easily).
#
# The same tools are invoked directly from the venv instead:
#   isort   import order, profile = black (Python/pyproject.toml)
#   flake8  + the 8 plugins pinned in .pre-commit-config.yaml,
#           configured by the repository's .flake8
# These two are exactly what `.pre-commit-config.yaml` enforces on Python.
#
# Deliberately NOT here:
#   mypy   - not packaged for Termux, no wheels; run it on CI/PC
#   black  - not part of the project's checks at all (absent from
#            .pre-commit-config.yaml, so CI never runs it and 84 files
#            would fail); installed in the venv for manual use only
#   pre-commit hook suites (pyupgrade, pygrep, ...) - would each need an
#            isolated environment; run `make lint-backend` on a PC/CI
#
# Exit code: 0 = everything passed, 1 = at least one linter failed.
#
# Usage: lint.sh [--fix] [--only isort|flake8] [paths...]
#   --fix   apply isort fixes in place instead of only checking
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

FIX="false"
ONLY=""
PY_PATHS=()
while [ $# -gt 0 ]; do
    case "$1" in
        --fix) FIX="true" ;;
        --only) shift; ONLY="${1:-}" ;;
        --help | -h)
            sed -n '2,27p' "$0" | sed 's/^# \{0,1\}//'
            exit 0
            ;;
        *) PY_PATHS+=("$1") ;;
    esac
    shift
done

cd "$REPO_ROOT"
# Scope mirrors .pre-commit-config.yaml: repo-wide files filter with
# alembic excluded (generated, MySQL-specific migrations).
PY="${PY_PATHS[*]:-Python/apps Python/tests Python/cli tools}"

VENV_BIN="$REPO_ROOT/Python/.venv/bin"
if [ ! -x "$VENV_BIN/flake8" ] || [ ! -x "$VENV_BIN/isort" ]; then
    echo "lint.sh: isort/flake8 missing from $VENV_BIN" >&2
    echo "lint.sh: they are not in the dev group - install them with:" >&2
    echo "lint.sh:   cd Python && uv pip install isort==9.0.2 flake8==7.3.0" >&2
    echo "lint.sh:   (+ flake8-{builtins,comprehensions,eradicate,simplify,bugbear,print,noqa,broken-line})" >&2
    exit 1
fi

ISORT_ARGS=(--check-only)
if [ "$FIX" = "true" ]; then
    ISORT_ARGS=()
fi

FAILED=""

run_step() {
    # run_step <name> <command...>
    local name="$1"
    shift
    printf '\n==> %s\n' "$name"
    if "$@"; then
        echo "    $name: OK"
    else
        echo "    $name: FAILED" >&2
        FAILED="$FAILED $name"
    fi
}

if [ -z "$ONLY" ] || [ "$ONLY" = "isort" ]; then
    # shellcheck disable=SC2086
    run_step isort "$VENV_BIN/isort" "${ISORT_ARGS[@]}" $PY
fi

if [ -z "$ONLY" ] || [ "$ONLY" = "flake8" ]; then
    run_step flake8 "$VENV_BIN/flake8" $PY
fi

printf '\n'
if [ -n "$FAILED" ]; then
    echo "lint.sh: FAILED:$FAILED" >&2
    echo "lint.sh: (mypy is not run here - unavailable on Termux, use CI)" >&2
    exit 1
fi
echo "lint.sh: all checks passed (mypy skipped: not available on Termux)"
