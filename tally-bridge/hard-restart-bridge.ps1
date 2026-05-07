# Nuclear restart: kill anything bound to port 80, all python processes,
# clear bytecode cache, restart the scheduled task, verify.
# Run from elevated PowerShell:
#   powershell -ExecutionPolicy Bypass -File C:\tally-bridge\hard-restart-bridge.ps1

Write-Host "=== Before restart ===" -ForegroundColor Cyan
$port80 = Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue
if ($port80) {
    $port80 | ForEach-Object {
        $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
        if ($p) {
            Write-Host ("Port 80 held by PID {0} ({1}) started {2}" -f $p.Id, $p.ProcessName, $p.StartTime)
        }
    }
} else {
    Write-Host "Nothing on port 80."
}

Write-Host ""
Write-Host "=== Stopping scheduled task ===" -ForegroundColor Cyan
Stop-ScheduledTask -TaskName "Tally Bridge" -ErrorAction SilentlyContinue
Start-Sleep 2

Write-Host "=== Killing every python.exe ===" -ForegroundColor Cyan
Get-Process | Where-Object { $_.ProcessName -match "python" } | ForEach-Object {
    Write-Host ("  Killing PID {0} ({1})" -f $_.Id, $_.ProcessName)
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}
Start-Sleep 2

Write-Host "=== Killing whatever still owns port 80 ===" -ForegroundColor Cyan
Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
    $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
    if ($p) {
        Write-Host ("  Killing PID {0} ({1}) on port 80" -f $p.Id, $p.ProcessName)
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    }
}
Start-Sleep 2

Write-Host "=== Clearing __pycache__ ===" -ForegroundColor Cyan
Remove-Item -Recurse -Force C:\tally-bridge\__pycache__ -ErrorAction SilentlyContinue

Write-Host "=== Starting scheduled task ===" -ForegroundColor Cyan
Start-ScheduledTask -TaskName "Tally Bridge"
Start-Sleep 6

Write-Host ""
Write-Host "=== After restart ===" -ForegroundColor Green
Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
    $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
    if ($p) {
        Write-Host ("Port 80 held by PID {0} ({1}) started {2}" -f $p.Id, $p.ProcessName, $p.StartTime)
    }
}

Write-Host ""
Write-Host "=== Verify endpoints ===" -ForegroundColor Green
foreach ($co in @("RMCPL","SCPL")) {
    try {
        $r = Invoke-WebRequest "http://127.0.0.1/vouchers/recent?company=$co&days=30" -TimeoutSec 120 -UseBasicParsing
        Write-Host "  $co = $($r.Content.Length) bytes"
        if ($r.Content.Length -lt 200) {
            Write-Host "    raw: $($r.Content)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "  $co FAILED: $($_.Exception.Message)" -ForegroundColor Red
    }
}
