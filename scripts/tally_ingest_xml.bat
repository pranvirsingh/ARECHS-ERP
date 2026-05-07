@echo off
REM Ingest a complete Tally export (Masters + Vouchers) per FY24-25 closed-book company.
REM
REM PREREQ — on the .60 Tally box, for EACH FY24-25 company:
REM   1. Make the company the gateway-active company (F3 -> ChanGe -> click).
REM   2. From Gateway, press Alt+E (Export).
REM   3. Choose: Masters: Yes, Vouchers: Yes (so it dumps masters + day book together).
REM      Period: 1-Apr-24 to 31-Mar-25 for the vouchers section.
REM   4. Format: XML.
REM   5. Save the file as:
REM        - RMCPL (24-25) -> rmcpl_2425.xml
REM        - SCPL  (24-25) -> scpl_2425.xml
REM   6. Move both files to .66 box at C:\tally_imports\ (create folder if missing).
REM
REM This bat docker-cps them into the backend container and runs the ingester for each.
REM What gets ingested per file:
REM   - tally_xml_export: full raw XML (lossless)
REM   - ops_invoice + tally_link: every VOUCHER (master_id dedup)
REM   - sales_contact: LEDGER under "Sundry Debtors"
REM   - proc_vendor:   LEDGER under "Sundry Creditors"
REM   - inv_stock_item: every STOCKITEM
REM Other masters (groups, voucher types, units, godowns) preserved in raw XML for later.

setlocal
cd /d C:\Users\Administrator\Desktop\ARECHS

if not exist C:\tally_imports\rmcpl_2425.xml (
  echo MISSING: C:\tally_imports\rmcpl_2425.xml
  echo Export from Tally first. See header of this bat.
  pause
  exit /b 1
)
if not exist C:\tally_imports\scpl_2425.xml (
  echo MISSING: C:\tally_imports\scpl_2425.xml
  echo Export from Tally first. See header of this bat.
  pause
  exit /b 1
)

echo.
echo === Copying XML files into backend container ===
docker compose exec -T backend mkdir -p /app/tally_imports
docker cp C:\tally_imports\rmcpl_2425.xml arechs-backend-1:/app/tally_imports/rmcpl_2425.xml
docker cp C:\tally_imports\scpl_2425.xml arechs-backend-1:/app/tally_imports/scpl_2425.xml

echo.
echo === Ingesting RMCPL_2425 (vouchers + ledgers + stock items) ===
docker compose exec backend python scripts/tally_ingest_xml.py --xml /app/tally_imports/rmcpl_2425.xml --company RMCPL_2425

echo.
echo === Ingesting SCPL_2425 (vouchers + ledgers + stock items) ===
docker compose exec backend python scripts/tally_ingest_xml.py --xml /app/tally_imports/scpl_2425.xml --company SCPL_2425

echo.
echo === Summary: vouchers ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name, tl.match_method, COUNT(*) AS vouchers FROM tally_link tl JOIN org_node o ON o.id = tl.org_node_id WHERE tl.match_method IN ('tally_dump','tally_xml_import') GROUP BY o.name, tl.match_method ORDER BY o.name, tl.match_method;"
echo.
echo === Summary: ledgers ===
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT o.name, 'sales_contact' AS type, COUNT(*) FROM sales_contact sc JOIN org_node o ON o.id = sc.org_node_id GROUP BY o.name UNION ALL SELECT o.name, 'proc_vendor', COUNT(*) FROM proc_vendor pv JOIN org_node o ON o.id = pv.org_node_id GROUP BY o.name UNION ALL SELECT o.name, 'inv_stock_item', COUNT(*) FROM inv_stock_item isi JOIN org_node o ON o.id = isi.org_node_id GROUP BY o.name ORDER BY 1, 2;"

echo.
echo Done.
pause
endlocal
