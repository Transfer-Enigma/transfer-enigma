#!/usr/bin/env bash
# Install npm dependencies and build the frontends.
#
# Termux counterpart of the `frontend-builder` / `frontadmin-builder`
# targets in Node/Dockerfile (`npm ci` + `npm run build`).
#
# Android-specific problem handled here:
#   user-frontend depends on `sass-embedded`, which resolves a platform
#   package (`sass-embedded-linux-arm64`) containing a glibc-only dart-sass
#   binary. On Termux `process.platform` is `android`, so npm cannot select
#   a usable binary and vite fails when it tries sass-embedded first. Vite
#   falls back to the pure-JS `sass` package when sass-embedded is absent,
#   so we swap one for the other locally (node_modules only - package.json
#   and package-lock.json stay untouched).
#
# Usage: build-front.sh [--dev]
#   --dev  only `npm ci` (vite serves sources directly, no dist needed)
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

export_shell_env

DEV_ONLY="false"
for arg in "$@"; do
    case "$arg" in
        --dev) DEV_ONLY="true" ;;
        *)
            echo "build-front.sh: unknown argument '$arg'" >&2
            exit 2
            ;;
    esac
done

# Android sets ANDROID_ROOT=/system; Termux is the only supported target.
is_android() { [ -n "${ANDROID_ROOT:-}" ]; }

repair_sass() {
    if ! is_android || [ ! -d node_modules/sass-embedded ]; then
        return 0
    fi
    echo "build-front.sh: replacing sass-embedded with pure-JS sass (Android has no usable embedded dart-sass binary)"
    npm install --no-save sass
    rm -rf node_modules/sass-embedded
}

build_app() {
    _app="$1"
    _dir="$REPO_ROOT/Node/apps/$_app"
    if [ ! -f "$_dir/package-lock.json" ]; then
        echo "build-front.sh: $_dir/package-lock.json not found" >&2
        return 1
    fi

    printf '\n==> %s: npm ci\n' "$_app"
    cd "$_dir"
    npm ci
    repair_sass

    if [ "$DEV_ONLY" = "true" ]; then
        echo "build-front.sh: $_app dependencies installed (dev mode, no build)"
        return 0
    fi

    printf '==> %s: npm run build\n' "$_app"
    if [ "$_app" = "admin-frontend" ]; then
        # Node/Dockerfile sets VITE_PUBLIC_URL=/admin for the admin build;
        # vite.config.js uses it as `base`.
        VITE_PUBLIC_URL=/admin npm run build
    else
        npm run build
    fi
    echo "build-front.sh: $_app built"
}

build_app user-frontend
build_app admin-frontend

echo
echo "Frontends ready:"
echo "  user  -> $REPO_ROOT/Node/apps/user-frontend/dist"
echo "  admin -> $REPO_ROOT/Node/apps/admin-frontend/dist"
