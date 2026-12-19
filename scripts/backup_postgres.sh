#!/usr/bin/env bash
set -euo pipefail

# TravelMind AI PostgreSQL backup script for EC2 host (uses EC2 IAM instance role, no static AWS keys).
APP_DIR="${APP_DIR:-/opt/travelmind}"
COMPOSE_FILE="${COMPOSE_FILE:-${APP_DIR}/docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-${APP_DIR}/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"

if [ -f "${APP_DIR}/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    source "${APP_DIR}/.env"
    set +a
fi

: "${POSTGRES_USER:?POSTGRES_USER must be set in .env}"
: "${POSTGRES_DB:=travelmind}"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="${BACKUP_DIR}/travelmind_${POSTGRES_DB}_${STAMP}.dump"

docker compose -f "${COMPOSE_FILE}" exec -T postgres \
    pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -F c --no-owner --no-privileges \
    > "${DUMP_FILE}"

# Verify archive table of contents before retaining/uploading
docker compose -f "${COMPOSE_FILE}" exec -T postgres pg_restore --list < "${DUMP_FILE}" > /dev/null
chmod 600 "${DUMP_FILE}"

if [ -n "${BACKUP_S3_BUCKET:-}" ]; then
    BACKUP_S3_PREFIX="${BACKUP_S3_PREFIX:-postgres-backups}"
    aws s3 cp "${DUMP_FILE}" \
        "s3://${BACKUP_S3_BUCKET}/${BACKUP_S3_PREFIX}/$(basename "${DUMP_FILE}")" \
        --sse AES256 \
        --region "${AWS_REGION:-ap-south-1}"
fi

find "${BACKUP_DIR}" -type f -name "travelmind_*.dump" -mtime "+${RETENTION_DAYS}" -delete
echo "Backup verified: $(basename "${DUMP_FILE}")"
