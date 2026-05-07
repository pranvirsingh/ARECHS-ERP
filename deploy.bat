@echo off
echo ============================================
echo  ARECHS Deploy
echo ============================================
cd /d "%~dp0"

echo [1/5] Pulling latest code...
git pull origin main

echo [2/5] Building containers...
docker compose build

echo [3/5] Starting services...
docker compose up -d --remove-orphans

echo [4/5] Waiting for database to be ready...
timeout /t 15 /nobreak >nul

echo [5/5] Running migrations and seed...
docker compose exec -T backend alembic upgrade head
docker compose exec -T backend python seed.py

echo.
echo ============================================
echo  DEPLOY COMPLETE
echo ============================================
docker compose ps
echo.
echo  App: http://27.107.115.66:9000
echo  API: http://27.107.115.66:9000/docs
echo  Login: admin@rmc.in / admin123
echo ============================================
pause
