# Tally Bridge Firewall Rule
# Place this in C:\tally-bridge-app\ on the Tally server
# Run from elevated PowerShell: powershell -ExecutionPolicy Bypass -File C:\tally-bridge-app\add-firewall-rule.ps1

New-NetFirewallRule -DisplayName "Tally Bridge 80 from ERP" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 80 -RemoteAddress 27.107.115.66

Write-Host "Firewall rule created. Inbound TCP 80 allowed from 27.107.115.66 only." -ForegroundColor Green
