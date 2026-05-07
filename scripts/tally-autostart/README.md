# Tally Prime Auto-Start Setup

## How the Tally connection works

```
ARECHS Backend                     Tally Prime (Windows)
      |                                   |
      v                                   v
 tally-bridge  ---HTTP POST--->  port 19097 (XML server)
 (Docker)          (no auth)     (built into Tally Prime)
      |                                   |
      v                                   v
 Parses XML                      Returns XML data
 Returns JSON                    (read-only, no login needed)
```

There is NO authentication on Tally's XML server. The bridge just hits
`http://203.115.112.60:19097` with XML payloads and gets data back.

The ONLY requirement: **Tally Prime must be running with companies loaded.**

## Problem: Server restart kills Tally

Tally Prime is a desktop app. If the server reboots, Tally stops and the
XML API goes down. We need Tally to:
1. Start automatically when Windows boots
2. Load all 3 companies (RMCPL, SCPL, CETL)
3. Enable the XML server on port 19097
4. Do all this without a user logging in

## Solution: 3-step setup

### Step 1: Configure Tally to auto-enable XML server

Edit the Tally Prime configuration file:
`C:\Users\<user>\AppData\Local\Tally\Tally.ini`

Add or modify these lines:
```ini
[Tally]
; Enable XML server on port 19097
XMLPort=19097
; Auto-load last used company
AutoLoadCompany=Yes
```

If `Tally.ini` doesn't have XMLPort, create a `tdl` file instead.
See Step 1b below.

### Step 1b: Alternative — use a startup TDL

Create file: `C:\TallyPrime\TDL\ARECHS_Server.tdl`
```tdl
[#FORM: Company Menu]
  Set as : $$SVCurrentCompany:##SVCurrentCompany

[System: Formula]
  XMLPort : 19097
```

Then in Tally: Gateway > F1 Help > TDL & Add-On > Manage Local TDLs > Add
Point it to `C:\TallyPrime\TDL\ARECHS_Server.tdl`

### Step 2: Create Windows Task to auto-start Tally

Save as `C:\Scripts\start-tally.bat`:
```bat
@echo off
echo Starting Tally Prime for ARECHS integration...

REM Wait for network to be ready
timeout /t 15 /nobreak

REM Kill any existing Tally process
taskkill /f /im tally.exe 2>nul
timeout /t 3 /nobreak

REM Start Tally Prime
start "" "C:\TallyPrime\tally.exe"

echo Tally started at %date% %time%
```

Then create a Windows Scheduled Task:
1. Open Task Scheduler (taskschd.msc)
2. Create Task (not Basic Task)
3. General tab:
   - Name: "ARECHS Tally Autostart"
   - Run whether user is logged on or not
   - Run with highest privileges
   - Configure for: Windows Server 2016/2019/2022
4. Triggers tab:
   - New > At system startup
   - Delay task for: 30 seconds
5. Actions tab:
   - Start a program: C:\Scripts\start-tally.bat
6. Settings tab:
   - Allow task to be run on demand
   - If the task fails, restart every: 5 minutes
   - Stop the task if it runs longer than: (uncheck)

### Step 3: Health monitoring from ARECHS

The tally-bridge has a /health endpoint that checks Tally connectivity.
ARECHS backend can poll this to detect when Tally goes down.

To verify Tally is responding:
```powershell
# Quick test from the Tally host
Invoke-WebRequest -Uri "http://localhost:19097" -Method POST `
  -Body "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>List of Companies</ID></HEADER></ENVELOPE>" `
  -ContentType "text/xml" -UseBasicParsing -TimeoutSec 5
```

## Important notes

- Tally Prime Gold can only have ONE instance running per machine
- All 3 companies (RMCPL, SCPL, CETL) must be in the SAME Tally data directory
- The XML server serves ALL loaded companies — you don't need 3 instances
- Port 19097 must be open in Windows Firewall for the bridge to connect
- The bridge runs in Docker on the ARECHS server (27.107.115.66), not on the Tally host (203.115.112.60)
