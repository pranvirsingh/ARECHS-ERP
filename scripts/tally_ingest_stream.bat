@echo off
REM Streaming ingester for LARGE Tally Day Book XML exports (FY24-25 closed books).
REM Use this when the XML file is too big for tally_ingest_one.bat (which loads
REM the whole tree). This script streams via XMLPullParser, ~constant memory.
REM
REM Usage:
REM   scripts\tally_ingest_stream.bat <path-to-xml> <company-key>
REM
REM Example:
REM   scripts\tally_ingest_stream.bat "C:\Users\Administrator\Desktop\ARECHS\backend\export\Daybook RMC.xml" RMCPL_2425

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS

if "%~1"=="" (
  echo USAGE: %~nx0 ^<path-to-xml^> ^<company-key^>
  exit /b 1
)
if "%~2"=="" (
  echo USAGE: %~nx0 ^<path-to-xml^> ^<company-key^>
  exit /b 1
)
if not exist "%~1" (
  echo MISSING FILE: %~1
  exit /b 1
)

set "XML_PATH=%~1"
set "COMPANY=%~2"

echo.
echo === Streaming-ingest "%~nx1" as %COMPANY% ===

docker compose exec backend mkdir -p /app/tally_imports
docker cp "%XML_PATH%" "arechs-backend-1:/app/tally_imports/%COMPANY%_daybook.xml"
if errorlevel 1 (
  echo docker cp failed. Aborting.
  exit /b 1
)
docker compose exec backend python scripts/tally_ingest_xml_stream.py --xml /app/tally_imports/%COMPANY%_daybook.xml --company %COMPANY%

echo.
echo === Summary across all companies ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name, tl.match_method, COUNT(*) AS rows, COUNT(*) FILTER (WHERE voucher_data ? '_children') AS with_inventory FROM tally_link tl JOIN org_node o ON o.id=tl.org_node_id WHERE tl.match_method IN ('tally_dump','tally_xml_import','tally_xml_stream','tally_bridge_pull') GROUP BY o.name, tl.match_method ORDER BY o.name, tl.match_method;"

echo.
echo Done.
endlocal
