#!/bin/bash
set -e

cd "$(dirname "$0")"
curl -f -o db_backup.backup "https://gamesvaultstorage.blob.core.windows.net/backup/db_backup.backup?sp=r&st=2026-12-09T10:59:09Z&se=2027-03-24T19:14:09Z&spr=https&sv=2026-02-06&sr=b&sig=v94DpS6NRVd%2BiFyjYIhoZEQjcrR23lP5NeeApszvBHA%3D"
