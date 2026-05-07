@echo off
REM Master Tally backfill — runs cleanup + 4 (company, FY) dumps with prompts.
REM Place this file anywhere on the .66 box. Run by double-click or `tally_dump_all.bat` in cmd.
REM Requires: docker compose stack running, ARECHS repo at C:\Users\Administrator\Desktop\ARECHS.

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS

echo.
echo ============================================================
echo  Tally Backfill — RMCPL/SCPL x FY24-25/FY25-26
echo ============================================================
echo.
echo  This will:
echo    1. WIPE prior tally-dumped invoices/links so we can reload cleanly.
echo    2. Pull each (company, FY) one at a time, prompting you to set
echo       that company active in Tally first.
echo.
echo  Make sure all 4 companies are loaded in Tally Prime first.
echo.
pause

echo.
echo === Step 1: Cleanup ===
docker compose exec -T postgres psql -U arechs -d arechs -c "DELETE FROM tally_link WHERE arechs_table='ops_invoice' AND arechs_id IN (SELECT id FROM ops_invoice WHERE created_from_tally=true); DELETE FROM ops_invoice WHERE created_from_tally=true; DELETE FROM tally_voucher_review; UPDATE tally_sync_state SET last_alter_id=0;"

echo.
echo === Step 2: RMCPL (25-26) — FY 2025-26 ===
echo.
echo  ^>^>^> In Tally, set RMCPL (25-26) as the active (top) company.
echo  ^>^>^> CRITICAL: it must be the BOLD/TOP entry on the Gateway screen,
echo       not just an open Day Book. Press F3 -^> Select Company -^> click it.
echo  ^>^>^> Press any key when ready.
pause >nul
docker compose exec backend python scripts/tally_dump.py --company RMCPL_2526 --from 2025-04-01 --to 2026-03-31

echo.
echo === Step 3: RMCPL (24-25) — FY 2024-25 ===
echo.
echo  ^>^>^> In Tally, switch active company to RMCPL (24-25).
echo  ^>^>^> CRITICAL: it must be the BOLD/TOP entry on the Gateway screen,
echo       not just an open Day Book. Press F3 -^> Select Company -^> click it.
echo  ^>^>^> Press any key when ready.
pause >nul
docker compose exec backend python scripts/tally_dump.py --company RMCPL_2425 --from 2024-04-01 --to 2025-03-31

echo.
echo === Step 4: SCPL (25-26) — FY 2025-26 ===
echo.
echo  ^>^>^> In Tally, switch active company to SCPL (25-26).
echo  ^>^>^> CRITICAL: it must be the BOLD/TOP entry on the Gateway screen,
echo       not just an open Day Book. Press F3 -^> Select Company -^> click it.
echo  ^>^>^> Press any key when ready.
pause >nul
docker compose exec backend python scripts/tally_dump.py --company SCPL_2526 --from 2025-04-01 --to 2026-03-31

echo.
echo === Step 5: SCPL (24-25) — FY 2024-25 ===
echo.
echo  ^>^>^> In Tally, switch active company to SCPL (24-25).
echo  ^>^>^> CRITICAL: it must be the BOLD/TOP entry on the Gateway screen,
echo       not just an open Day Book. Press F3 -^> Select Company -^> click it.
echo  ^>^>^> Press any key when ready.
pause >nul
docker compose exec backend python scripts/tally_dump.py --company SCPL_2425 --from 2024-04-01 --to 2025-03-31

echo.
echo === All done. Summary: ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name, COUNT(*) AS vouchers FROM tally_link tl JOIN org_node o ON o.id = tl.org_node_id WHERE tl.match_method = 'tally_dump' GROUP BY o.name ORDER BY o.name;"

echo.
echo Done. Press any key to close.
pause >nul
endlocal
