#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.." || exit 1

# Rollback to the pre-deploy state recorded by prod-update.sh, or to an
# explicitly given tag (first argument). The state file is parsed, never
# sourced, and left untouched, so repeated rollbacks are idempotent.
STATE_FILE=".deploy-state"

TARGET_TAG="${1:-}"
if [ -z "$TARGET_TAG" ]; then
    if [ ! -f "$STATE_FILE" ]; then
        echo "ERROR: no deploy state found at $STATE_FILE. Roll back by passing a tag explicitly." >&2
        exit 1
    fi
    TARGET_TAG="$(grep -oP '^PREV_TAG="?\K[^"]+' "$STATE_FILE" || true)"
fi

if [ -z "$TARGET_TAG" ]; then
    echo "ERROR: deploy state has no previous tag. Roll back by passing a tag explicitly." >&2
    exit 1
fi

# Moving aliases (latest/latest-stable) are docker tags, not git refs:
# deploy them from the master checkout instead of a nonexistent git tag.
GIT_REF="$TARGET_TAG"
if [ "$TARGET_TAG" = "latest" ] || [ "$TARGET_TAG" = "latest-stable" ]; then
    GIT_REF="master"
fi

echo "=== Rolling back to tag: $TARGET_TAG ==="
# Pass the tag as the git ref too, so no branch pull can block the rollback.
ROLLBACK=1 ./scripts/prod-update.sh "$GIT_REF" "$TARGET_TAG"
