#!/bin/bash
set -e

# ============================================================
# ARECHS Production Deployment Script
# ============================================================
# Run this ON the production server (27.107.115.66)
#
# First-time setup:
#   ./deploy-production.sh setup
#
# Subsequent updates:
#   ./deploy-production.sh
#
# ============================================================

cd "$(dirname "$0")"
ACTION=${1:-update}

echo ""
echo "============================================"
echo " ARECHS Deployment - $(date)"
echo "============================================"
echo ""

# --- First-time setup ---
if [ "$ACTION" = "setup" ]; then
    echo "=== FIRST-TIME SETUP ==="
    echo ""

    # 1. Copy production env
    if [ ! -f .env ]; then
        echo "1. Creating .env from .env.production template..."
        cp .env.production .env
        echo "   IMPORTANT: Edit .env with real passwords before continuing!"
        echo "   Run: nano .env"
        echo "   Then re-run: ./deploy-production.sh setup"
        exit 1
    fi

    # 2. Build and start
    echo "2. Building containers..."
    docker compose build

    echo "3. Starting services..."
    docker compose up -d

    echo "4. Waiting for Postgres to be healthy..."
    sleep 10

    echo "5. Running database migrations..."
    docker compose exec backend alembic upgrade head

    echo "6. Running seed script (org nodes, admin user, roles)..."
    docker compose exec backend python seed.py

    echo "7. Running test hierarchy seed (users, roles, approval chains)..."
    docker compose exec backend python seed_test_hierarchy.py || true

    echo ""
    echo "=== SETUP COMPLETE ==="
    echo ""
    echo "Access the system:"
    echo "  Frontend: http://$(hostname -I | awk '{print $1}'):3000"
    echo "  Backend:  http://$(hostname -I | awk '{print $1}'):8000"
    echo "  API Docs: http://$(hostname -I | awk '{print $1}'):8000/docs"
    echo ""
    echo "Login: admin@rmc.in (set password during seed)"
    echo ""
    echo "Tally Bridge status:"
    echo "  Chemicals: http://$(hostname -I | awk '{print $1}'):9090/docs"
    echo ""
    exit 0
fi

# --- Regular update ---
echo "=== UPDATING ==="
echo ""

echo "1. Pulling latest code..."
git pull origin main 2>/dev/null || echo "   (not a git repo, skipping pull)"

echo "2. Building containers..."
docker compose build

echo "3. Restarting services..."
docker compose up -d --remove-orphans

echo "4. Running migrations..."
docker compose exec backend alembic upgrade head

echo ""
echo "=== UPDATE COMPLETE ==="
docker compose ps
