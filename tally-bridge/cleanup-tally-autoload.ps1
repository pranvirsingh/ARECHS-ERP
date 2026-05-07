# cleanup-tally-autoload.ps1
# One-shot: remove the "Tally Auto Load Companies" scheduled task on .60.
#
# Why: launching tally.exe with /LOAD:<num> twice at logon (45s apart) is a
# race-prone way to pre-load companies. Tally Prime Gold can wedge when
# multiple /LOAD calls hit the same instance, especially after a Windows
# reboot when the saved-password state is uncertain. Manual F1-load in Tally
# Prime UI is more reliable.
#
# What this DOES NOT touch:
#   - the "Tally Bridge" scheduled task (the one that runs uvicorn on port 80)
#   - C:\tally-bridge\ python source
#   - C:\tally-bridge-app\start-bridge.bat
#
# Usage on .60 (RDP, elevated PowerShell):
#   powershell -ExecutionPolicy Bypass -File C:\tally-bridge\cleanup-tally-autoload.ps1

$ErrorActionPreference = 'Continue'
$taskName = 'Tally Auto Load Companies'
$batPaths = @(
    'C:\tally-bridge-app\start-tally-companies.bat',
    'C:\tally-bridge\start-tally-companies.bat',
    'C:\tally-bridge-app\install-tally-task.ps1',
    'C:\tally-bridge\install-tally-task.ps1'
)

Write-Host "--- removing scheduled task '$taskName' ---"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($task) {
    try {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        Write-Host "   removed."
    } catch {
        Write-Host "   ERROR: $($_.Exception.Message)" -ForegroundColor Red
    }
} else {
    Write-Host "   not registered (already clean)."
}

Write-Host ""
Write-Host "--- removing leftover .bat / install scripts ---"
foreach ($p in $batPaths) {
    if (Test-Path $p) {
        try {
            Remove-Item -Path $p -Force
            Write-Host "   deleted $p"
        } catch {
            Write-Host "   ERROR removing ${p}: $($_.Exception.Message)" -ForegroundColor Red
        }
    } else {
        Write-Host "   $p not present"
    }
}

Write-Host ""
Write-Host "--- final state ---"
Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue |
    Format-List TaskName, State, LastTaskResult
Write-Host ""
Write-Host "Done. To pre-load companies, F1 inside Tally Prime UI." -ForegroundColor Green
