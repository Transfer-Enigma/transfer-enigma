#!/usr/bin/env bash
# Apply database migrations.
#
# Termux counterpart of the `dbmigrator` service in
# docker-compose.migrate.yml (image entrypoint `python3 -m alembic`).
# The repository ships no SQL dump for the app database, so this is the
# step that actually creates the schema on an empty database.
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

export_shell_env

cd "$REPO_ROOT/Python"
# Direct venv binary instead of `uv run`: with UV_NO_SYNC=1 both are equal,
# but the direct path can never be tricked into a background `uv sync`.
exec ./.venv/bin/alembic upgrade head
