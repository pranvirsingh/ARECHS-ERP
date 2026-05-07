#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "Pulling latest code..."
git pull origin main
echo "Building containers..."
docker compose build
echo "Starting services..."
docker compose up -d --remove-orphans
echo "Running migrations..."
docker compose exec backend alembic upgrade head
echo "Deploy complete."
