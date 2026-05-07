# Fetch-TallySample.ps1
# Downloads a small, curated slice of Tally data via the XML API.
# Run on any Windows machine with network access to the Tally server.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File Fetch-TallySample.ps1 `
#       -TallyHost "localhost" -TallyPort 9000 `
#       -Company "RMCPL" `
#       -DateFrom "20260403" -DateTo "20260410" `
#       -OutDir "C:\TallyDump"

param(
    [Parameter(Mandatory=$true)][string]$TallyHost,
    [int]$TallyPort = 9000,
    [string]$Company = "",
    [string]$DateFrom = "",
    [string]$DateTo = "",
    [string]$OutDir = "C:\TallyDump"
)

$reports = @(
    @{ Name = "List of Companies";   File = "companies.xml";         NeedsDates = $false },
    @{ Name = "List of Groups";      File = "groups.xml";            NeedsDates = $false },
    @{ Name = "List of Ledgers";     File = "ledgers.xml";           NeedsDates = $false },
    @{ Name = "List of Stock Items"; File = "stock_items.xml";       NeedsDates = $false },
    @{ Name = "Trial Balance";       File = "trial_balance.xml";     NeedsDates = $true },
    @{ Name = "Day Book";            File = "day_book.xml";          NeedsDates = $true },
    @{ Name = "Sales Register";      File = "sales_register.xml";    NeedsDates = $true },
    @{ Name = "Purchase Register";   File = "purchase_register.xml"; NeedsDates = $true }
)

function Build-Envelope {
    param([string]$ReportName, [string]$Company, [string]$From, [string]$To)
    $svcompany = ""
    if ($Company) { $svcompany = "<SVCURRENTCOMPANY>$Company</SVCURRENTCOMPANY>" }
    $dateBlock = ""
    if ($From -and $To) { $dateBlock = "<SVFROMDATE>$From</SVFROMDATE><SVTODATE>$To</SVTODATE>" }

    return @"
<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>$ReportName</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>`$`$SysName:XML</SVEXPORTFORMAT>
        $svcompany
        $dateBlock
      </STATICVARIABLES>
    </DESC>
  </BODY>
</ENVELOPE>
"@
}

$companySlug = if ($Company) { ($Company -replace "[^A-Za-z0-9_-]", "_") } else { "default" }
$target = Join-Path $OutDir $companySlug
New-Item -ItemType Directory -Path $target -Force | Out-Null

Write-Host "Target:  http://${TallyHost}:${TallyPort}" -ForegroundColor Cyan
Write-Host "Company: $(if ($Company) { $Company } else { '(active)' })"
Write-Host "Dates:   $DateFrom -> $DateTo"
Write-Host "Output:  $target"
Write-Host ""

$ok = 0; $fail = 0
foreach ($r in $reports) {
    if ($r.NeedsDates -and (-not $DateFrom -or -not $DateTo)) {
        Write-Host ("SKIP {0,-22} (needs -DateFrom/-DateTo)" -f $r.Name) -ForegroundColor Yellow
        continue
    }
    $df = if ($r.NeedsDates) { $DateFrom } else { "" }
    $dt = if ($r.NeedsDates) { $DateTo }   else { "" }
    $payload = Build-Envelope -ReportName $r.Name -Company $Company -From $df -To $dt

    try {
        $resp = Invoke-WebRequest -Uri "http://${TallyHost}:${TallyPort}" `
            -Method POST -Body $payload -ContentType "text/xml; charset=utf-8" `
            -TimeoutSec 120 -UseBasicParsing
        $outFile = Join-Path $target $r.File
        [System.IO.File]::WriteAllBytes($outFile, $resp.Content)
        $sizeKb = [math]::Round($resp.RawContentLength / 1024, 1)
        Write-Host ("OK   {0,-22} {1,10} KB  -> {2}" -f $r.Name, $sizeKb, $r.File) -ForegroundColor Green
        $ok++
    } catch {
        Write-Host ("FAIL {0,-22} {1}" -f $r.Name, $_.Exception.Message) -ForegroundColor Red
        $fail++
    }
}

Write-Host ""
Write-Host "Done. $ok ok, $fail fail." -ForegroundColor Cyan
