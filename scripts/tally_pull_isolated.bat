@echo off
REM Pull FY24-25 vouchers (with inventory details) via the bridge.
REM Requires the FY25-26 sibling to be SHUT in Tally so the (24-25) name is unique.
REM
REM Procedure for each FY24-25 company (do one at a time):
REM   1. Tally on .60: F3 -> Shut Company -> close the (25-26) sibling for that name.
REM   2. F3 -> ChanGe -> click the (24-25) so it's BOLD/TOP active.
REM   3. Run this bat with the right args.
REM   4. After done, F3 -> Select Company -> reload (25-26) for FY25-26 sync to resume.

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS

if "%~1"=="" (
  echo Usage:  scripts\tally_pull_isolated.bat ^<company-key^> ^<expect-name^>
  echo Example: scripts\tally_pull_isolated.bat RMCPL_2425 RISHABH
  echo Example: scripts\tally_pull_isolated.bat SCPL_2425 SIDDHARTH
  exit /b 1
)
set "COMPANY=%~1"
set "EXPECT=%~2"

echo.
echo === Pulling %COMPANY% via bridge (vouchers + inventory details) ===
echo Make sure Tally has only ONE company loaded with %EXPECT% in the name.
echo Press any key when ready.
pause >nul

docker compose exec backend python scripts/tally_pull_isolated.py --company-key %COMPANY% --expect-name %EXPECT% --from 2024-04-01 --to 2025-03-31

echo.
echo === Summary for %COMPANY% ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT match_method, COUNT(*) AS rows, COUNT(*) FILTER (WHERE voucher_data ? 'detail') AS with_detail FROM tally_link WHERE org_node_id IN (SELECT id FROM org_node WHERE %COMPANY% = ANY(tally_company_keys)) GROUP BY match_method;"

echo.
echo Done. After completion, reload the FY25-26 sibling in Tally so cron sync resumes.
pause
endlocal
