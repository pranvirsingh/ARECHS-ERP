@echo off
REM Pull EVERYTHING (vouchers + ledgers + stock items) for FY25-26 companies via the bridge.
REM Run once now; cron handles incremental from here on.

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS

echo.
echo === RMCPL_2526 — make RMCPL (25-26) the gateway-active in Tally first ===
echo Press any key when ready.
pause >nul
docker compose exec backend python scripts/tally_pull_full.py --company RMCPL_2526 --from 2025-04-01 --to 2026-03-31

echo.
echo === SCPL_2526 — make SCPL (25-26) the gateway-active in Tally first ===
echo Press any key when ready.
pause >nul
docker compose exec backend python scripts/tally_pull_full.py --company SCPL_2526 --from 2025-04-01 --to 2026-03-31

echo.
echo === Summary ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT 'tally_link' AS type, o.name, COUNT(*) FROM tally_link tl JOIN org_node o ON o.id=tl.org_node_id WHERE tl.match_method IN ('tally_dump','tally_bridge_pull','tally_xml_import') GROUP BY o.name UNION ALL SELECT 'sales_contact', o.name, COUNT(*) FROM sales_contact sc JOIN org_node o ON o.id=sc.org_node_id GROUP BY o.name UNION ALL SELECT 'proc_vendor', o.name, COUNT(*) FROM proc_vendor pv JOIN org_node o ON o.id=pv.org_node_id GROUP BY o.name UNION ALL SELECT 'inv_stock_item', o.name, COUNT(*) FROM inv_stock_item isi JOIN org_node o ON o.id=isi.org_node_id GROUP BY o.name ORDER BY 1, 2;"

pause
endlocal
