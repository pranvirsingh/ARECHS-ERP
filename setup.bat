@echo off
echo ============================================
echo  ARECHS First-Time Setup
echo ============================================
echo.

cd /d "%~dp0"

:: Check for .env
if not exist .env (
    echo Creating .env from .env.production...
    copy .env.production .env
    echo.
    echo IMPORTANT: Open .env in Notepad and set these passwords:
    echo   - DB_PASSWORD
    echo   - JWT_SECRET
    echo   - SMTP_PASSWORD
    echo.
    echo Then run this script again.
    notepad .env
    pause
    exit /b 1
)

echo Building containers (this takes 5-10 minutes first time)...
docker compose build

echo Starting services...
docker compose up -d

echo Waiting for database to start...
timeout /t 15 /nobreak >nul

echo Running database migrations...
docker compose exec -T backend alembic upgrade head

echo Seeding admin user and org structure...
docker compose exec -T backend python seed.py

echo Seeding test users and approval chains...
docker compose exec -T backend python seed_test_hierarchy.py

echo.
echo ============================================
echo  SETUP COMPLETE
echo ============================================
echo.
echo  Open in browser:  http://27.107.115.66
echo  API docs:          http://27.107.115.66/docs
echo.
echo  Login: admin@rmc.in / admin123
echo ============================================
pause
