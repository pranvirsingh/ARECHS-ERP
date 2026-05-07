@echo off
:: ============================================
::  ARECHS Auto-Deploy
::  Polls GitHub every 2 minutes.
::  When new commits are found, pulls and redeploys.
::  Leave this running in a CMD window or add to Task Scheduler.
:: ============================================

cd /d "%~dp0"
echo ARECHS Auto-Deploy started. Checking every 2 minutes...
echo Press Ctrl+C to stop.
echo.

:loop
git fetch origin main 2>nul

:: Compare local HEAD with remote
for /f %%i in ('git rev-parse HEAD') do set LOCAL=%%i
for /f %%i in ('git rev-parse origin/main') do set REMOTE=%%i

if not "%LOCAL%"=="%REMOTE%" (
    echo [%date% %time%] New commits found. Deploying...
    git pull origin main
    docker compose build
    docker compose up -d --remove-orphans
    docker compose exec -T backend alembic upgrade head
    echo [%date% %time%] Deploy complete.
    echo.
) else (
    echo [%date% %time%] Up to date.
)

timeout /t 120 /nobreak >nul
goto loop
