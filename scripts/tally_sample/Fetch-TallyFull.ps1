# Fetch Tally export for ACTIVE company. Switch company in Tally Prime first.
# Run: powershell -ExecutionPolicy Bypass -File test.ps1 rmcpl
param([string]$Slug = "current")

$tally = "http://localhost:19097"
$base  = Join-Path $env:USERPROFILE "TallyDump"
$out   = Join-Path $base $Slug
New-Item -ItemType Directory -Path $out -Force | Out-Null

$from   = "20250401"
$to     = "20260410"
$dollar = [char]36

Write-Host ""
Write-Host ("=== Fetching Tally export -> " + $Slug + " ===") -ForegroundColor Cyan
Write-Host ("Output: " + $out) -ForegroundColor Cyan
Write-Host ""

function Send-Tally($body, $name, $file) {
    Write-Host ("  ... sending " + $name) -ForegroundColor DarkGray
    try {
        $resp = Invoke-WebRequest -Uri $tally -Method POST -Body $body -ContentType "text/xml; charset=utf-8" -UseBasicParsing -TimeoutSec 600
        $content = $resp.Content
        if ($content -match "LINEERROR" -or $content -match "Unknown Request") {
            $snip = $content.Substring(0, [Math]::Min(250, $content.Length)) -replace "\s+", " "
            Write-Host ("  FAIL " + $name + " -> " + $snip) -ForegroundColor Red
            return
        }
        $path = Join-Path $out $file
        [System.IO.File]::WriteAllText($path, $content, [System.Text.Encoding]::UTF8)
        $kb = [math]::Round($resp.Content.Length/1024, 1)
        Write-Host ("  OK   " + $name + "  " + $kb + " KB  -> " + $file) -ForegroundColor Green
    } catch {
        Write-Host ("  FAIL " + $name + "  " + $_.Exception.Message) -ForegroundColor Red
    }
}

# --- 1. Transactions (loop over simple array, same shape as original working script) ---
Write-Host "--- Transactions ---" -ForegroundColor Yellow
$reports = @(
    @{ Name="Day Book";          File="day_book.xml" },
    @{ Name="Trial Balance";     File="trial_balance.xml" },
    @{ Name="Sales Register";    File="sales_register.xml" },
    @{ Name="Purchase Register"; File="purchase_register.xml" },
    @{ Name="Receipts Register"; File="receipts_register.xml" },
    @{ Name="Payment Register";  File="payment_register.xml" },
    @{ Name="Journal Register";  File="journal_register.xml" },
    @{ Name="Stock Summary";     File="stock_summary.xml" },
    @{ Name="Balance Sheet";     File="balance_sheet.xml" }
)
foreach ($r in $reports) {
    $body = "<ENVELOPE>" +
            "<HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>" + $r.Name + "</ID></HEADER>" +
            "<BODY><DESC><STATICVARIABLES>" +
              "<SVEXPORTFORMAT>" + $dollar + $dollar + "SysName:XML</SVEXPORTFORMAT>" +
              "<SVFROMDATE>" + $from + "</SVFROMDATE>" +
              "<SVTODATE>" + $to + "</SVTODATE>" +
            "</STATICVARIABLES></DESC></BODY>" +
            "</ENVELOPE>"
    Send-Tally $body $r.Name $r.File
}

# P&L has an ampersand in the report ID - escape it
$pnlBody = "<ENVELOPE>" +
           "<HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>Profit &amp; Loss A/c</ID></HEADER>" +
           "<BODY><DESC><STATICVARIABLES>" +
             "<SVEXPORTFORMAT>" + $dollar + $dollar + "SysName:XML</SVEXPORTFORMAT>" +
             "<SVFROMDATE>" + $from + "</SVFROMDATE>" +
             "<SVTODATE>" + $to + "</SVTODATE>" +
           "</STATICVARIABLES></DESC></BODY>" +
           "</ENVELOPE>"
Send-Tally $pnlBody "P&L" "pnl.xml"

# --- 2. Ledger master (custom TDL as one-line single-quoted string) ---------
Write-Host ""
Write-Host "--- Ledger master (custom TDL) ---" -ForegroundColor Yellow
$ledgerTdl = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>ArechsLedgerList</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><REPORT NAME="ArechsLedgerList"><FORMS>ArechsLedgerListForm</FORMS></REPORT><FORM NAME="ArechsLedgerListForm"><PARTS>ArechsLedgerListPart</PARTS><XMLTAG>"ENVELOPE"</XMLTAG></FORM><PART NAME="ArechsLedgerListPart"><LINES>ArechsLedgerListLine</LINES><REPEAT>ArechsLedgerListLine : ArechsLedgerListCollection</REPEAT><SCROLLED>Vertical</SCROLLED></PART><LINE NAME="ArechsLedgerListLine"><FIELDS>FldName,FldParent,FldOpen,FldClose,FldMailName,FldState,FldCountry,FldPin,FldEmail,FldPhone,FldMobile,FldGstin,FldPan</FIELDS><XMLTAG>"LEDGER"</XMLTAG></LINE><FIELD NAME="FldName"><SET>$Name</SET><XMLTAG>"NAME"</XMLTAG></FIELD><FIELD NAME="FldParent"><SET>$Parent</SET><XMLTAG>"PARENT"</XMLTAG></FIELD><FIELD NAME="FldOpen"><SET>$$String:$OpeningBalance</SET><XMLTAG>"OPENINGBALANCE"</XMLTAG></FIELD><FIELD NAME="FldClose"><SET>$$String:$ClosingBalance</SET><XMLTAG>"CLOSINGBALANCE"</XMLTAG></FIELD><FIELD NAME="FldMailName"><SET>$MailingName</SET><XMLTAG>"MAILINGNAME"</XMLTAG></FIELD><FIELD NAME="FldState"><SET>$LedStateName</SET><XMLTAG>"STATE"</XMLTAG></FIELD><FIELD NAME="FldCountry"><SET>$CountryName</SET><XMLTAG>"COUNTRY"</XMLTAG></FIELD><FIELD NAME="FldPin"><SET>$Pincode</SET><XMLTAG>"PINCODE"</XMLTAG></FIELD><FIELD NAME="FldEmail"><SET>$Email</SET><XMLTAG>"EMAIL"</XMLTAG></FIELD><FIELD NAME="FldPhone"><SET>$LedgerPhone</SET><XMLTAG>"PHONE"</XMLTAG></FIELD><FIELD NAME="FldMobile"><SET>$LedgerMobile</SET><XMLTAG>"MOBILE"</XMLTAG></FIELD><FIELD NAME="FldGstin"><SET>$PartyGSTIN</SET><XMLTAG>"GSTIN"</XMLTAG></FIELD><FIELD NAME="FldPan"><SET>$IncomeTaxNumber</SET><XMLTAG>"PAN"</XMLTAG></FIELD><COLLECTION NAME="ArechsLedgerListCollection"><TYPE>Ledger</TYPE></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
Send-Tally $ledgerTdl "Ledger master" "ledgers.xml"

# --- 3. Group master --------------------------------------------------------
Write-Host ""
Write-Host "--- Group master (custom TDL) ---" -ForegroundColor Yellow
$groupTdl = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>ArechsGroupList</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><REPORT NAME="ArechsGroupList"><FORMS>ArechsGroupListForm</FORMS></REPORT><FORM NAME="ArechsGroupListForm"><PARTS>ArechsGroupListPart</PARTS><XMLTAG>"ENVELOPE"</XMLTAG></FORM><PART NAME="ArechsGroupListPart"><LINES>ArechsGroupListLine</LINES><REPEAT>ArechsGroupListLine : ArechsGroupListCollection</REPEAT><SCROLLED>Vertical</SCROLLED></PART><LINE NAME="ArechsGroupListLine"><FIELDS>GFldName,GFldParent,GFldPrimary,GFldReserved</FIELDS><XMLTAG>"GROUP"</XMLTAG></LINE><FIELD NAME="GFldName"><SET>$Name</SET><XMLTAG>"NAME"</XMLTAG></FIELD><FIELD NAME="GFldParent"><SET>$Parent</SET><XMLTAG>"PARENT"</XMLTAG></FIELD><FIELD NAME="GFldPrimary"><SET>$$String:$IsSubLedger</SET><XMLTAG>"ISSUBLEDGER"</XMLTAG></FIELD><FIELD NAME="GFldReserved"><SET>$$String:$IsReserved</SET><XMLTAG>"ISRESERVED"</XMLTAG></FIELD><COLLECTION NAME="ArechsGroupListCollection"><TYPE>Group</TYPE></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
Send-Tally $groupTdl "Group master" "groups.xml"

# --- 4. Stock Item master ---------------------------------------------------
Write-Host ""
Write-Host "--- Stock Item master (custom TDL) ---" -ForegroundColor Yellow
$stockTdl = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>ArechsStockList</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><REPORT NAME="ArechsStockList"><FORMS>ArechsStockListForm</FORMS></REPORT><FORM NAME="ArechsStockListForm"><PARTS>ArechsStockListPart</PARTS><XMLTAG>"ENVELOPE"</XMLTAG></FORM><PART NAME="ArechsStockListPart"><LINES>ArechsStockListLine</LINES><REPEAT>ArechsStockListLine : ArechsStockListCollection</REPEAT><SCROLLED>Vertical</SCROLLED></PART><LINE NAME="ArechsStockListLine"><FIELDS>SFldName,SFldParent,SFldUnit,SFldHsn,SFldOpen,SFldClose,SFldCloseVal</FIELDS><XMLTAG>"STOCKITEM"</XMLTAG></LINE><FIELD NAME="SFldName"><SET>$Name</SET><XMLTAG>"NAME"</XMLTAG></FIELD><FIELD NAME="SFldParent"><SET>$Parent</SET><XMLTAG>"PARENT"</XMLTAG></FIELD><FIELD NAME="SFldUnit"><SET>$BaseUnits</SET><XMLTAG>"BASEUNITS"</XMLTAG></FIELD><FIELD NAME="SFldHsn"><SET>$HSNCode</SET><XMLTAG>"HSNCODE"</XMLTAG></FIELD><FIELD NAME="SFldOpen"><SET>$$String:$OpeningBalance</SET><XMLTAG>"OPENINGBALANCE"</XMLTAG></FIELD><FIELD NAME="SFldClose"><SET>$$String:$ClosingBalance</SET><XMLTAG>"CLOSINGBALANCE"</XMLTAG></FIELD><FIELD NAME="SFldCloseVal"><SET>$$String:$ClosingValue</SET><XMLTAG>"CLOSINGVALUE"</XMLTAG></FIELD><COLLECTION NAME="ArechsStockListCollection"><TYPE>Stock Item</TYPE></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
Send-Tally $stockTdl "Stock Item master" "stock_items.xml"

# --- 5. Voucher Type master -------------------------------------------------
Write-Host ""
Write-Host "--- Voucher Type master (custom TDL) ---" -ForegroundColor Yellow
$vtTdl = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>ArechsVTList</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><REPORT NAME="ArechsVTList"><FORMS>ArechsVTListForm</FORMS></REPORT><FORM NAME="ArechsVTListForm"><PARTS>ArechsVTListPart</PARTS><XMLTAG>"ENVELOPE"</XMLTAG></FORM><PART NAME="ArechsVTListPart"><LINES>ArechsVTListLine</LINES><REPEAT>ArechsVTListLine : ArechsVTListCollection</REPEAT><SCROLLED>Vertical</SCROLLED></PART><LINE NAME="ArechsVTListLine"><FIELDS>VTFldName,VTFldParent</FIELDS><XMLTAG>"VOUCHERTYPE"</XMLTAG></LINE><FIELD NAME="VTFldName"><SET>$Name</SET><XMLTAG>"NAME"</XMLTAG></FIELD><FIELD NAME="VTFldParent"><SET>$Parent</SET><XMLTAG>"PARENT"</XMLTAG></FIELD><COLLECTION NAME="ArechsVTListCollection"><TYPE>VoucherType</TYPE></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
Send-Tally $vtTdl "Voucher Type master" "voucher_types.xml"

Write-Host ""
Write-Host ("Output folder: " + $out) -ForegroundColor Cyan
Write-Host ""
Write-Host "Done. Next:" -ForegroundColor Cyan
Write-Host "  1. Switch Tally active company (F1 > Select Company)"
Write-Host "  2. Re-run with new slug: .\test.ps1 scpl"
Write-Host "  3. Copy %USERPROFILE%\TallyDump back to dev machine"
