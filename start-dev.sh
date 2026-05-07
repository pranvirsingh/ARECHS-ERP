#!/bin/bash
# ARECHS Dev Start Script
# Starts all services for local development

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_ROOT"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}=== ARECHS Dev Environment ===${NC}"

# Check .env exists
if [ ! -f .env ]; then
    echo -e "${RED}.env file not found. Copying from .env.example...${NC}"
    if [ -f .env.example ]; then
        cp .env.example .env
        echo -e "${YELLOW}Edit .env with your values, then re-run this script.${NC}"
        exit 1
    else
        echo -e "${RED}.env.example not found either. Create .env manually.${NC}"
        exit 1
    fi
fi

# Source .env for local commands
set -a
source .env
set +a

# 1. Start Postgres + Tally bridges via Docker
echo -e "\n${GREEN}[1/5] Starting Postgres...${NC}"
docker compose up -d postgres
echo "Waiting for Postgres to be healthy..."
until docker compose exec -T postgres pg_isready -U "${DB_USER:-arechs}" >/dev/null 2>&1; do
    sleep 1
done
echo -e "${GREEN}Postgres ready.${NC}"

# 2. Install backend deps if needed
echo -e "\n${GREEN}[2/5] Backend setup...${NC}"
if [ ! -d backend/venv ]; then
    echo "Creating Python venv..."
    python3 -m venv backend/venv
fi
source backend/venv/bin/activate
pip install -q -r backend/requirements.txt 2>/dev/null

# 3. Run migrations
echo -e "\n${GREEN}[3/5] Running Alembic migrations...${NC}"
cd backend
DATABASE_URL="postgresql+asyncpg://${DB_USER:-arechs}:${DB_PASSWORD}@localhost:5432/${DB_NAME:-arechs}"
export DATABASE_URL
alembic upgrade head 2>/dev/null || echo -e "${YELLOW}Migrations skipped (may need to generate first)${NC}"
cd "$PROJECT_ROOT"

# 4. Install frontend deps if needed
echo -e "\n${GREEN}[4/5] Frontend setup...${NC}"
cd frontend
if [ ! -d node_modules ]; then
    echo "Installing npm dependencies..."
    npm install
fi
cd "$PROJECT_ROOT"

# 5. Start all services
echo -e "\n${GREEN}[5/5] Starting services...${NC}"

# Backend
echo "Starting backend on :8000..."
cd backend
DATABASE_URL="postgresql+asyncpg://${DB_USER:-arechs}:${DB_PASSWORD}@localhost:5432/${DB_NAME:-arechs}" \
JWT_SECRET="${JWT_SECRET}" \
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
cd "$PROJECT_ROOT"

# Frontend
echo "Starting frontend on :3000..."
cd frontend
NEXT_PUBLIC_API_URL="http://localhost:8000" npm run dev &
FRONTEND_PID=$!
cd "$PROJECT_ROOT"

echo -e "\n${GREEN}=== ARECHS Running ===${NC}"
echo -e "  Backend:  http://localhost:8000"
echo -e "  Frontend: http://localhost:3000"
echo -e "  Postgres: localhost:5432"
echo -e "\nPress Ctrl+C to stop all services."

# Cleanup on exit
cleanup() {
    echo -e "\n${YELLOW}Shutting down...${NC}"
    kill $BACKEND_PID 2>/dev/null
    kill $FRONTEND_PID 2>/dev/null
    docker compose stop postgres 2>/dev/null
    echo -e "${GREEN}Done.${NC}"
}
trap cleanup EXIT INT TERM

# Wait for any process to exit
wait
