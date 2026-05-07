# Register the Tally Bridge as a Windows scheduled task that runs at system startup as SYSTEM.
# Place this in C:\tally-bridge-app\ on the Tally server.
# Run from elevated PowerShell:
#   powershell -ExecutionPolicy Bypass -File C:\tally-bridge-app\install-task.ps1

$taskName = "Tally Bridge"
$batPath  = "C:\tally-bridge-app\start-bridge.bat"

if (-not (Test-Path $batPath)) {
    Write-Host "ERROR: $batPath not found. Copy start-bridge.bat to C:\tally-bridge-app\ first." -ForegroundColor Red
    exit 1
}

# Remove any existing task with the same name (idempotent re-runs)
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Host "Removed existing task '$taskName'."
}

$action    = New-ScheduledTaskAction -Execute $batPath
$trigger   = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings  = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero)

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Description "Tally Bridge FastAPI service - reads from local Tally XML, exposes REST on port 80" | Out-Null

Write-Host "Task '$taskName' registered." -ForegroundColor Green
Write-Host "Starting it now..." -ForegroundColor Cyan
Start-ScheduledTask -TaskName $taskName

Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $taskName | Get-ScheduledTaskInfo
