@echo off
REM Ingest a single Tally XML export file into ARECHS for a single company.
REM
REM Usage:
REM   scripts\tally_ingest_one.bat <path-to-xml> <company-key>
REM
REM Example:
REM   scripts\tally_ingest_one.bat C:\Users\Administrator\Desktop\ARECHS\backend\export\Master.xml RMCPL_2425
REM
REM company-key options: RMCPL_2526, RMCPL_2425, SCPL_2526, SCPL_2425, CETL

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS

if "%~1"=="" (
  echo USAGE: %~nx0 ^<path-to-xml^> ^<company-key^>
  echo Example: %~nx0 C:\path\to\Master.xml RMCPL_2425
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
echo === Ingesting "%~nx1" as %COMPANY% ===

docker compose exec backend mkdir -p /app/tally_imports
docker cp "%XML_PATH%" "arechs-backend-1:/app/tally_imports/%COMPANY%.xml"
if errorlevel 1 (
  echo docker cp failed. Aborting.
  exit /b 1
)
docker compose exec backend python scripts/tally_ingest_xml.py --xml /app/tally_imports/%COMPANY%.xml --company %COMPANY%

echo.
echo === Running totals across all companies ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name, tl.match_method, COUNT(*) AS rows FROM tally_link tl JOIN org_node o ON o.id = tl.org_node_id WHERE tl.match_method IN ('tally_dump','tally_xml_import') GROUP BY o.name, tl.match_method ORDER BY o.name, tl.match_method;"
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT 'sales_contact' AS type, o.name, COUNT(*) FROM sales_contact sc JOIN org_node o ON o.id = sc.org_node_id GROUP BY o.name UNION ALL SELECT 'proc_vendor', o.name, COUNT(*) FROM proc_vendor pv JOIN org_node o ON o.id = pv.org_node_id GROUP BY o.name UNION ALL SELECT 'inv_stock_item', o.name, COUNT(*) FROM inv_stock_item isi JOIN org_node o ON o.id = isi.org_node_id GROUP BY o.name ORDER BY 1, 2;"

echo.
echo Done.
endlocal
