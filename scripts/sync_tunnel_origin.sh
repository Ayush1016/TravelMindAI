#!/usr/bin/env bash
set -euo pipefail

# Sync active Cloudflare Quick Tunnel HTTPS origin into /opt/travelmind/.env
# and recreate travelmind-backend only when the trycloudflare.com URL rotated.

APP_DIR="${APP_DIR:-/opt/travelmind}"
COMPOSE_FILE="${COMPOSE_FILE:-${APP_DIR}/docker-compose.prod.yml}"
TUNNEL_UNIT="${TUNNEL_UNIT:-travelmind-tunnel.service}"
NON_FATAL="${1:-}"

TUNNEL_URL=""
for _ in $(seq 1 15); do
    TUNNEL_URL="$(journalctl -u "${TUNNEL_UNIT}" -n 50 --no-pager 2>/dev/null | grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -n 1 || true)"
    if [ -n "${TUNNEL_URL}" ]; then
        break
    fi
    sleep 2
done

if [ -z "${TUNNEL_URL}" ]; then
    echo "WARN: Could not find an active trycloudflare.com URL in ${TUNNEL_UNIT} logs." >&2
    if [ "${NON_FATAL}" = "--post-start" ]; then
        exit 0
    fi
    exit 1
fi

CURRENT_URL="$(grep -E '^APP_BASE_URL=' "${APP_DIR}/.env" 2>/dev/null | tail -n 1 | cut -d= -f2- || true)"
if [ "${CURRENT_URL}" = "${TUNNEL_URL}" ]; then
    echo "Tunnel origin unchanged (${TUNNEL_URL}); no backend restart required."
    exit 0
fi

sed -i "/^CORS_ORIGINS=/d;/^APP_BASE_URL=/d" "${APP_DIR}/.env"
{
    printf "CORS_ORIGINS=%s\n" "${TUNNEL_URL}"
    printf "APP_BASE_URL=%s\n" "${TUNNEL_URL}"
} >> "${APP_DIR}/.env"
chmod 600 "${APP_DIR}/.env"

cd "${APP_DIR}"
docker compose -f "${COMPOSE_FILE}" up -d backend
echo "Updated CORS_ORIGINS and APP_BASE_URL to ${TUNNEL_URL}"
