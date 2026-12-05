#!/bin/bash
set -e

cd "$(dirname "$0")"
curl -f -o db_backup.backup "https://gamesvaultstorage.blob.core.windows.net/backup/GamesVault_DB?sp=r&st=2026-12-04T11:45:59Z&se=2027-10-14T19:00:59Z&spr=https&sv=2026-02-06&sr=b&sig=So1ImHJ%2FlBwRXH6USTkLXe9JN6zfEc7Pg8oio1R0BZM%3D"
