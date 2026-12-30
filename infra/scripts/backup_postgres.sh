#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "${BACKUP_DIR}"

docker exec ekip-postgres pg_dump \
  -U "${POSTGRES_USER:-ekip}" \
  -d "${POSTGRES_DB:-ekip_rag}" \
  --format=custom \
  > "${BACKUP_DIR}/ekip_rag_${TIMESTAMP}.dump"

echo "Backup saved to ${BACKUP_DIR}/ekip_rag_${TIMESTAMP}.dump"
