#!/usr/bin/env bash
# Shared helpers for the Termux scripts.
#
# Sourced by every script in termux/scripts/ and by the runit `run`
# scripts under termux/sv/. Locations are derived from this file's own
# path (BASH_SOURCE) rather than from `$0`, so it does not matter who
# sources us: `$0` would point at the caller, not at termux/scripts/.
#
# Responsibilities:
#   * resolve TERMUX_DIR / REPO_ROOT without hardcoding absolute paths,
#   * load the repository `.env` followed by the Termux overrides in a
#     single export scope (export_shell_env).

_LIB_SELF="${BASH_SOURCE[0]:-$0}"

# termux/scripts/lib.sh -> termux/ -> repo root
TERMUX_DIR="$(CDPATH='' cd -- "$(dirname -- "$_LIB_SELF")/.." && pwd)"
REPO_ROOT="$(CDPATH='' cd -- "$TERMUX_DIR/.." && pwd)"

# The Docker image does `COPY ./apps/ ./` into /workspace, so top-level
# packages (`entrypoints`, `shared`, `services`, `data`) resolve from the
# working directory there. In the repository they live under Python/apps,
# which has to be on sys.path for uvicorn and the initializer.
# (alembic does not need this: alembic/env.py appends it itself.)
PYTHONPATH="$REPO_ROOT/Python/apps${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH

# runit (sv/sv-enable/svlogger) only reads SVDIR and LOGDIR from the
# environment. termux-services sets them in /etc/profile.d/, which is not
# sourced by non-login shells, so define the same defaults here.
# shellcheck disable=SC2034
SVDIR="${SVDIR:-${PREFIX:-/data/data/com.termux/files/usr}/var/service}"
LOGDIR="${LOGDIR:-${PREFIX:-/data/data/com.termux/files/usr}/var/log}"
export SVDIR LOGDIR

# Never let `uv run` re-sync the environment. install.sh builds .venv
# explicitly (see below); a background sync triggered by `uv run` would
# start compiling sdists behind our back - on this device that means an
# OOM kill with no error message. UV_LINK_MODE=copy avoids hardlinks, which
# uv's cache and the venv sit on the same filesystem here.
export UV_NO_SYNC=1
export UV_LINK_MODE=copy

# Android API level. Termux never exports ANDROID_API_LEVEL, but maturin
# (the build backend of pydantic-core, watchfiles, ...) refuses to build a
# wheel without it: "Failed to determine Android API level". Derive it from
# the interpreter instead of hardcoding, since sysconfig reports e.g.
# android-24-arm64_v8a. Exported for build tools and for the runit services.
export_android_api_level() {
    if [ -n "${ANDROID_API_LEVEL:-}" ]; then
        return 0
    fi
    if command -v python >/dev/null 2>&1; then
        ANDROID_API_LEVEL="$(
            python -c 'import sysconfig; print(sysconfig.get_platform().split("-")[1])' 2>/dev/null || true
        )"
    fi
    export ANDROID_API_LEVEL="${ANDROID_API_LEVEL:-24}"
}

# Raise the *compile* target from Termux's default android24 to android31
# (the API level of this device: `getprop ro.build.version.sdk`).
#
# Termux clang targets aarch64-linux-android24, and bionic hides the C99
# long-double complex functions (csinl, cpowl, cexpl, ...) behind
# `__BIONIC_AVAILABILITY_GUARD(26)`, so numpy's npymath fails with
# "call to undeclared library function 'csinl'". Passing -D__ANDROID_API__
# does not help (clang redefines it from the target triple), only changing
# the target itself does. Note this is a *compile-time* view only: the
# resulting extensions link against $PREFIX/lib and run on any device with
# an API level >= the one compiled for.
#
# Kept to CFLAGS/CXXFLAGS: meson/setuptools pick them up, while the link
# step keeps the default target and never performs availability checks.
export_android_cflags() {
    _target_flag="--target=aarch64-linux-android31"
    case " ${CFLAGS:-} " in *" $_target_flag "*) ;; *) CFLAGS="$_target_flag ${CFLAGS:-}" ;; esac
    case " ${CXXFLAGS:-} " in *" $_target_flag "*) ;; *) CXXFLAGS="$_target_flag ${CXXFLAGS:-}" ;; esac
    export CFLAGS CXXFLAGS
}

# The docker images set RESOURCES_BASE_PATH=/workspace; here it is the
# repository root (shared/resources.py appends /resources to it).
export_shell_env() {
    export_android_api_level
    if [ ! -f "$REPO_ROOT/.env" ]; then        echo "termux: missing $REPO_ROOT/.env (copy .env.example first)" >&2
        return 1
    fi
    set -a
    # shellcheck disable=SC1091
    . "$REPO_ROOT/.env"
    # shellcheck disable=SC1091
    . "$TERMUX_DIR/.env.termux"
    set +a
    RESOURCES_BASE_PATH="$REPO_ROOT"
    export RESOURCES_BASE_PATH
    # shared/logger.py defaults to docker's /var/log/app, which does not
    # exist on Termux. Point it at termux/logs/ instead of the repository's
    # ./logs/: every port artifact must stay inside termux/ (the root
    # .gitignore's `logs/` pattern covers it either way).
    LOG_DIR="${LOG_DIR:-$TERMUX_DIR/logs}"
    export LOG_DIR
    mkdir -p "$LOG_DIR"
}

# Resolve a port variable with a fallback, e.g. port_or 5173 "$FRONTEND_PORT".
port_or() {
    _default="$1"
    _value="${2:-}"
    printf '%s' "${_value:-$_default}"
}

# Runtime mode written by start.sh (dev|prod), default prod.
# runit has no notion of "profile", so the marker file is how the `run`
# scripts learn whether uvicorn should get --reload.
current_mode() {
    if [ -f "$TERMUX_DIR/.runtime-mode" ]; then
        tr -d ' \t\r\n' < "$TERMUX_DIR/.runtime-mode"
    else
        printf 'prod'
    fi
}

# Make sure the runit supervisor is running.
#
# termux-services starts runsvdir from /etc/profile.d/start-services.sh,
# i.e. only inside a *login* shell. Every script here runs in a non-login
# shell, where `sv up` would fail with "fail: <svc>: runsv not running".
# service-daemon itself just launches `runsvdir $SVDIR`.
# procps-ng 4.0.7 on this Android build has a broken `pgrep -x`: it returns
# no match even when /proc/<pid>/comm equals the pattern exactly (verified
# for runsvdir, nginx and redis-server), so every `-x` test here would
# always report "not running". Plain `pgrep <name>` (substring on comm)
# works, so use that.
runsvdir_running() {
    pgrep runsvdir >/dev/null 2>&1
}

ensure_runit() {
    if runsvdir_running; then
        return 0
    fi
    echo "termux: runsvdir is not running, starting it (SVDIR=$SVDIR)" >&2
    # `service-daemon start` exits 1 when it believes the daemon is already
    # up (stale pidfile), and `set -e` must not abort us here - the loop
    # below is the actual check.
    "$PREFIX/bin/service-daemon" start >/dev/null 2>&1 || true
    _i=0
    while [ "$_i" -lt 20 ]; do
        if runsvdir_running; then
            return 0
        fi
        _i=$((_i + 1))
        sleep 1
    done
    echo "termux: runsvdir did not start" >&2
    return 1
}

# Start one service, tolerating the window in which runsvdir has been
# spawned but has not yet created <svc>/supervise ("runsv not running").
sv_up() {
    _svc="$1"
    _i=0
    while [ "$_i" -lt 30 ]; do
        if sv up "$_svc" >/dev/null 2>&1; then
            return 0
        fi
        _i=$((_i + 1))
        sleep 1
    done
    echo "termux: could not start service '$_svc'" >&2
    return 1
}

# Wait until a TCP host answers, e.g. wait_for_port 127.0.0.1 3306 60.# Returns 1 after the timeout. Used by start.sh to reproduce the
# `depends_on: condition: service_*` ordering that runit cannot express.
wait_for_port() {
    _host="$1"
    _port="$2"
    _retries="${3:-60}"
    _i=0
    while [ "$_i" -lt "$_retries" ]; do
        if (exec 3<>"/dev/tcp/$_host/$_port") 2>/dev/null; then
            exec 3>&- 3<&- 2>/dev/null || true
            return 0
        fi
        _i=$((_i + 1))
        sleep 1
    done
    echo "termux: $_host:$_port did not open after ${_retries}s" >&2
    return 1
}
