#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
POSTGRES_DB="${POSTGRES_DB:-enterprise_rag}"
POSTGRES_USER="${POSTGRES_USER:-enterprise_rag}"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_file="$BACKUP_DIR/${POSTGRES_DB}_$timestamp.dump"

docker compose exec -T db pg_dump --format=custom --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB" > "$backup_file"
test -s "$backup_file"
printf 'Backup created: %s\n' "$backup_file"
