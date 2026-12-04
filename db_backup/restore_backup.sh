#!/bin/bash
set -e

cd "$(dirname "$0")/.."
docker compose exec -T db psql -U postgres -d gamesvault -v ON_ERROR_STOP=1 -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
docker compose exec -T db pg_restore -U postgres -d gamesvault --no-owner < db_backup/db_backup.backup
