#!/usr/bin/env bash
set -euo pipefail

if [[ "${RESTORE_CONFIRM:-}" != "YES" ]]; then
  echo "Refusing destructive restore. Set RESTORE_CONFIRM=YES after reviewing the target database."
  exit 2
fi

if [[ $# -ne 1 || ! -f "$1" ]]; then
  echo "Usage: RESTORE_CONFIRM=YES $0 path/to/backup.dump"
  exit 2
fi

POSTGRES_DB="${POSTGRES_DB:-enterprise_rag}"
POSTGRES_USER="${POSTGRES_USER:-enterprise_rag}"

docker compose exec -T db pg_restore --clean --if-exists --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB" < "$1"
echo "Restore command completed. Verify application data and migration state before reopening traffic."
