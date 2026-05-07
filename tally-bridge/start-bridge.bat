@echo off
REM Tally Bridge startup script
REM Place this in C:\tally-bridge-app\ on the Tally server
REM Run via Task Scheduler at system startup, as SYSTEM, with highest privileges

set TALLY_HOST=127.0.0.1
set TALLY_PORT=19097

cd /d C:\tally-bridge-app

C:\tally-bridge\python.exe -m uvicorn main:app --host 0.0.0.0 --port 80
