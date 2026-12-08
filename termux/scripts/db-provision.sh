#!/usr/bin/env bash
# Provision the application database and role (idempotent).
#
# In docker this was done by the MariaDB image entrypoint from the
# compose environment (MYSQL_USER / MYSQL_PASSWORD / MYSQL_DATABASE);
# the Termux `mariadb` package has no such entrypoint, so the equivalent
# is done explicitly here. Nothing is imported: the database starts empty
# and is then migrated by `migrate.sh` and seeded by the initializer.
set -eu

# shellcheck source=lib.sh
. "$(dirname -- "$0")/lib.sh"

export_shell_env

DB_NAME_VALUE="${DB_NAME:?DB_NAME is not set in .env}"
DB_USER_VALUE="${DB_USER:?DB_USER is not set in .env}"
DB_PASS_VALUE="${DB_PASS:?DB_PASS is not set in .env}"
DB_COLLATE_VALUE="${DB_COLLATE:-utf8mb4_unicode_ci}"
# .env ships utf8mb4_uca1400_ai_ci, which needs MariaDB >= 10.6.
DB_CHARSET_VALUE="utf8mb4"

if ! mariadb-admin ping --protocol=socket -u root --silent 2>/dev/null; then
    echo "db-provision: mariadb is not answering on the unix socket" >&2
    exit 1
fi

# shellcheck disable=SC2016
mariadb --protocol=socket -u root <<SQL
CREATE DATABASE IF NOT EXISTS \`$DB_NAME_VALUE\`
    CHARACTER SET $DB_CHARSET_VALUE COLLATE $DB_COLLATE_VALUE;

CREATE USER IF NOT EXISTS '$DB_USER_VALUE'@'%' IDENTIFIED BY '$DB_PASS_VALUE';
CREATE USER IF NOT EXISTS '$DB_USER_VALUE'@'localhost' IDENTIFIED BY '$DB_PASS_VALUE';
-- Keep the password in sync with .env on every run.
ALTER USER '$DB_USER_VALUE'@'%' IDENTIFIED BY '$DB_PASS_VALUE';
ALTER USER '$DB_USER_VALUE'@'localhost' IDENTIFIED BY '$DB_PASS_VALUE';

GRANT ALL PRIVILEGES ON \`$DB_NAME_VALUE\`.* TO '$DB_USER_VALUE'@'%';
GRANT ALL PRIVILEGES ON \`$DB_NAME_VALUE\`.* TO '$DB_USER_VALUE'@'localhost';
FLUSH PRIVILEGES;
SQL

echo "db-provision: database '$DB_NAME_VALUE' ready for user '$DB_USER_VALUE'"
