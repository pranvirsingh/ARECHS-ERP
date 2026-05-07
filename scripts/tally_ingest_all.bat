@echo off
REM Ingest ALL known Tally XML exports on .66 in correct order:
REM   masters first (RMCPL + SCPL), then FY24-25 day books (vouchers).
REM Single-paste convenience wrapper around tally_ingest_one.bat / tally_ingest_stream.bat.
REM
REM Run from C:\Users\Administrator\Desktop\ARECHS\

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS
set "EXPORT_DIR=C:\Users\Administrator\Desktop\ARECHS\backend\export"

echo.
echo ============================================================
echo  STEP 1/4  Master RMC.xml  (RMCPL FY24-25 ledgers + stock + groups)
echo ============================================================
call scripts\tally_ingest_one.bat "%EXPORT_DIR%\Master RMC.xml" RMCPL_2425
if errorlevel 1 ( echo STEP 1 FAILED & exit /b 1 )

echo.
echo ============================================================
echo  STEP 2/4  Master SCPL.xml  (SCPL FY24-25 ledgers + stock + groups)
echo ============================================================
call scripts\tally_ingest_one.bat "%EXPORT_DIR%\Master SCPL.xml" SCPL_2425
if errorlevel 1 ( echo STEP 2 FAILED & exit /b 1 )

echo.
echo ============================================================
echo  STEP 3/4  DayBook_24-25_rmcpl.xml  (RMCPL FY24-25 vouchers, ~806MB streamed)
echo ============================================================
call scripts\tally_ingest_stream.bat "%EXPORT_DIR%\DayBook_24-25_rmcpl.xml" RMCPL_2425
if errorlevel 1 ( echo STEP 3 FAILED & exit /b 1 )

echo.
echo ============================================================
echo  STEP 4/4  daybook_scpl_24-25.xml  (SCPL FY24-25 vouchers, ~1.07GB streamed)
echo ============================================================
call scripts\tally_ingest_stream.bat "%EXPORT_DIR%\daybook_scpl_24-25.xml" SCPL_2425
if errorlevel 1 ( echo STEP 4 FAILED & exit /b 1 )

echo.
echo ============================================================
echo  FINAL SUMMARY
echo ============================================================
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name AS company, tl.match_method, COUNT(*) AS rows FROM tally_link tl JOIN org_node o ON o.id = tl.org_node_id GROUP BY o.name, tl.match_method ORDER BY o.name, tl.match_method;"
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name, COUNT(*) AS xml_exports FROM tally_xml_export txe JOIN org_node o ON o.id = txe.org_node_id GROUP BY o.name ORDER BY o.name;"
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT 'sales_contact' AS table_, o.name, COUNT(*) FROM sales_contact sc JOIN org_node o ON o.id=sc.org_node_id GROUP BY o.name UNION ALL SELECT 'proc_vendor', o.name, COUNT(*) FROM proc_vendor pv JOIN org_node o ON o.id=pv.org_node_id GROUP BY o.name UNION ALL SELECT 'inv_stock_item', o.name, COUNT(*) FROM inv_stock_item isi JOIN org_node o ON o.id=isi.org_node_id GROUP BY o.name ORDER BY 1,2;"

echo.
echo Done.
endlocal
