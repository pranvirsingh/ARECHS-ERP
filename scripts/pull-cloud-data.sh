#!/bin/bash
# Pull TandemX Cloud SQL data into a local shadow database.
#
# This script:
#   1. Starts cloud-sql-proxy on port 5433
#   2. pg_dumps tandemx-480119:us-central1:tandemx-db -> mps_db
#   3. Restores into local docker postgres as `mps_shadow`
#
# The ARECHS data migration scripts (backend/migrations/data/010, 011, 013)
# then read from mps_shadow as the MPS source.
#
# Prereqs:
#   - gcloud auth application-default login (as shaurya@rmc.in)
#   - cloud-sql-proxy binary at ~/bin/cloud-sql-proxy
#   - arechs-postgres-1 docker container running
#   - Docker Desktop running
#
# Usage: ./scripts/pull-cloud-data.sh
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

# --- Config ---
CLOUD_INSTANCE="tandemx-480119:us-central1:tandemx-db"
PROXY_BIN="${HOME}/bin/cloud-sql-proxy"
PROXY_PORT=5433

CLOUD_DB_NAME="mps_db"
CLOUD_DB_USER="app_user"
# From READMES/CREDENTIALS.md - application user password
CLOUD_DB_PASSWORD='+/qOTOyBHCvWbpNj2Hrv//yodW5pyJIKnAARtql9Y6c='

LOCAL_CONTAINER="arechs-postgres-1"
LOCAL_DB_USER="arechs"
LOCAL_DB_PASSWORD="arechs_dev_2026"
LOCAL_SHADOW_DB="mps_shadow"

DUMP_DIR="/tmp/arechs-dumps"
DUMP_FILE="${DUMP_DIR}/mps_db.dump"

# --- Colors ---
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}=== ARECHS Cloud Data Pull ===${NC}"

# --- 1. Sanity checks ---
if [ ! -x "${PROXY_BIN}" ]; then
    echo -e "${RED}cloud-sql-proxy not found at ${PROXY_BIN}${NC}"
    echo "Install: mkdir -p ~/bin && curl -fsSL 'https://storage.googleapis.com/cloud-sql-connectors/cloud-sql-proxy/v2.14.0/cloud-sql-proxy.darwin.arm64' -o ~/bin/cloud-sql-proxy && chmod +x ~/bin/cloud-sql-proxy"
    exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -q "^${LOCAL_CONTAINER}$"; then
    echo -e "${RED}Local postgres container '${LOCAL_CONTAINER}' not running.${NC}"
    echo "Run: docker compose up -d postgres"
    exit 1
fi

# --- 2. Start proxy (or reuse existing) ---
if lsof -iTCP:${PROXY_PORT} -sTCP:LISTEN >/dev/null 2>&1; then
    echo -e "${YELLOW}Cloud SQL proxy already listening on :${PROXY_PORT}, reusing.${NC}"
    PROXY_PID=""
else
    echo -e "${GREEN}[1/4] Starting Cloud SQL proxy...${NC}"
    "${PROXY_BIN}" "${CLOUD_INSTANCE}" --address 127.0.0.1 --port ${PROXY_PORT} \
        > /tmp/cloud-sql-proxy.log 2>&1 &
    PROXY_PID=$!
    sleep 4
    if ! lsof -iTCP:${PROXY_PORT} -sTCP:LISTEN >/dev/null 2>&1; then
        echo -e "${RED}Proxy failed to start.${NC}"
        tail -20 /tmp/cloud-sql-proxy.log
        exit 1
    fi
    echo "Proxy PID ${PROXY_PID} listening on :${PROXY_PORT}"
fi

# --- 3. Dump ---
echo -e "${GREEN}[2/4] Dumping ${CLOUD_DB_NAME} from Cloud SQL...${NC}"
mkdir -p "${DUMP_DIR}"
docker run --rm -e PGPASSWORD="${CLOUD_DB_PASSWORD}" postgres:16 \
    pg_dump -h host.docker.internal -p ${PROXY_PORT} -U "${CLOUD_DB_USER}" -d "${CLOUD_DB_NAME}" \
    --no-owner --no-acl --format=custom --compress=9 \
    > "${DUMP_FILE}"
DUMP_SIZE=$(ls -lh "${DUMP_FILE}" | awk '{print $5}')
echo "Dump file: ${DUMP_FILE} (${DUMP_SIZE})"

# --- 4. Recreate shadow DB ---
echo -e "${GREEN}[3/4] Recreating local shadow DB '${LOCAL_SHADOW_DB}'...${NC}"
docker exec -e PGPASSWORD="${LOCAL_DB_PASSWORD}" "${LOCAL_CONTAINER}" \
    psql -U "${LOCAL_DB_USER}" -d postgres -c \
    "DROP DATABASE IF EXISTS ${LOCAL_SHADOW_DB}; CREATE DATABASE ${LOCAL_SHADOW_DB} OWNER ${LOCAL_DB_USER};" >/dev/null

# --- 5. Restore ---
echo -e "${GREEN}[4/4] Restoring into ${LOCAL_SHADOW_DB}...${NC}"
cat "${DUMP_FILE}" | docker exec -i -e PGPASSWORD="${LOCAL_DB_PASSWORD}" "${LOCAL_CONTAINER}" \
    pg_restore -U "${LOCAL_DB_USER}" -d "${LOCAL_SHADOW_DB}" --no-owner --no-acl 2>&1 \
    | tail -5 || true

# --- 6. Verify ---
echo ""
echo -e "${GREEN}=== Verification ===${NC}"
docker exec -e PGPASSWORD="${LOCAL_DB_PASSWORD}" "${LOCAL_CONTAINER}" \
    psql -U "${LOCAL_DB_USER}" -d "${LOCAL_SHADOW_DB}" -c "
SELECT pg_size_pretty(pg_database_size('${LOCAL_SHADOW_DB}')) AS size;
SELECT 'distributors' AS t, count(*) FROM distributors
UNION ALL SELECT 'generated_leads', count(*) FROM generated_leads
UNION ALL SELECT 'cosmetics_leads', count(*) FROM cosmetics_leads
UNION ALL SELECT 'campaigns', count(*) FROM campaigns
UNION ALL SELECT 'outreach_log', count(*) FROM outreach_log
UNION ALL SELECT 'email_accounts', count(*) FROM email_accounts
ORDER BY 2 DESC;
"

# --- Cleanup ---
if [ -n "${PROXY_PID}" ]; then
    echo ""
    echo -e "${YELLOW}Leaving cloud-sql-proxy (PID ${PROXY_PID}) running.${NC}"
    echo "Kill manually when done: kill ${PROXY_PID}"
fi

echo -e "${GREEN}Done. Shadow DB: postgresql://arechs:arechs_dev_2026@localhost:5432/${LOCAL_SHADOW_DB}${NC}"
