# Tally Bridge Troubleshooting Notes

## What we are trying to do

We built a small Python/FastAPI Tally bridge so the new ERP server can read Tally data from a separate Tally server.

Target setup:

- Tally server: `203.115.112.60` / `.60`
- ERP server: `27.107.115.66` / `.66`
- Tally appears to be listening locally on `.60` at TCP port `19097`
- Bridge should run on the Tally server `.60`
- Bridge should listen on TCP port `9090`
- ERP server `.66` should call the bridge at `http://203.115.112.60:9090`
- The bridge should connect to Tally locally using `127.0.0.1:19097`

Important: the goal is read-only data feeding. Do not test write/update endpoints against Tally unless explicitly approved.

## Current recommendation

Run the bridge on `.60`, not on `.66`.

Reason: `.60` can reach Tally locally at `127.0.0.1:19097`, while remote TCP access from `.66` to `.60:19097` has been failing. The bridge should sit beside Tally and expose only its own API port `9090` to the ERP server.

Network manager should allow:

- Inbound TCP `9090` on `203.115.112.60`
- Source restricted to `27.107.115.66` if possible

Network manager should not need to expose Tally port `19097` publicly.

## What has already been found

From the Tally server `.60` when Computer Use/RDP access was working:

- `203.115.112.60:19097` / local Tally port appears to be listening.
- `Test-NetConnection 127.0.0.1 -Port 19097` succeeded.
- `Test-NetConnection 127.0.0.1 -Port 9090` failed because the bridge was not running yet.
- `Get-NetTCPConnection -LocalPort 19097 -State Listen` showed listeners including `0.0.0.0:19097`.
- `Get-NetTCPConnection -LocalPort 9000 -State Listen` showed nothing.
- Windows Firewall profiles appeared OFF at one point, but later a firewall allow rule for port `9090` was created by the network engineer.
- No usable Python installation was found in PATH at that time.
- No obvious existing bridge folder was found on `.60`.

From the ERP server `.66` when Computer Use/RDP access was working:

- `Test-NetConnection 203.115.112.60 -Port 19097` failed.
- `Test-NetConnection 203.115.112.60 -Port 3389` succeeded.
- `Test-NetConnection 192.168.0.60 -Port 19097` failed.

From the local Mac:

- `203.115.112.60:3389` was reachable.
- `203.115.112.60:19097` timed out.
- `203.115.112.60:9090` timed out after the network engineer added a Windows firewall rule, likely because the bridge is still not actually listening on port `9090`, or because an upstream/provider firewall is still blocking access.

## Why TCP is failing right now

There are two separate issues that should not be confused:

1. Port `9090` will fail until a bridge process is actually running and listening on `.60:9090`.
2. Even after Windows Firewall allows `9090`, the hosting/provider/network firewall must also allow inbound TCP `9090` from `.66` to `.60`.

The screenshot from the network engineer only proves this Windows Firewall rule was created on `.60`:

```powershell
New-NetFirewallRule -DisplayName "Allow Port 9090" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 9090
```

That rule is useful, but it does not prove a process is listening on `9090`, and it does not prove any upstream firewall has been opened.

## Current blocker

Codex Computer Use cannot access the Windows App/RDP window.

The error repeatedly returned was:

```text
Computer Use approval denied via MCP elicitation for app 'com.microsoft.rdc.macos'.
```

This is a local macOS/Codex/Computer Use permission issue, not a server networking issue.

Before continuing in a new chat, fix this by approving Computer Use access to Windows App / Microsoft Remote Desktop. If needed, check macOS:

- System Settings -> Privacy & Security -> Accessibility
- System Settings -> Privacy & Security -> Screen Recording
- Make sure Codex / Computer Use helper has access
- Restart Codex and Windows App if the permission prompt is stuck

## Files in this bridge folder

- `main.py` - FastAPI app exposing the bridge API
- `tally_client.py` - Tally XML/HTTP client logic
- `config.py` - default host/port configuration
- `requirements.txt` - Python dependencies
- `Dockerfile` - present, but do not use Docker for this server setup

Important user instruction: do not perform git operations, and do not populate the server with Docker. If code is needed on `.60`, copy/create new files manually in a fresh folder.

## Bridge defaults seen locally

In `config.py`:

- `TALLY_HOST` defaults to `203.115.112.60`
- `TALLY_PORT` defaults to `19097`
- `API_HOST` defaults to `0.0.0.0`
- `API_PORT` defaults to `9090`

For running on `.60`, prefer overriding/configuring:

```text
TALLY_HOST=127.0.0.1
TALLY_PORT=19097
API_HOST=0.0.0.0
API_PORT=9090
```

## Next steps for the new chat

1. Restore Computer Use access to Windows App.
2. On `.60`, check whether Python is installed.
3. If Python is missing, install Python on `.60` without Docker and without git.
4. Copy/create the bridge files into a fresh folder on `.60`.
5. Install only required Python packages from `requirements.txt`.
6. Start bridge on `.60` with Tally host set to `127.0.0.1` and bridge API port `9090`.
7. Test locally on `.60`:

```powershell
Test-NetConnection 127.0.0.1 -Port 19097
Test-NetConnection 127.0.0.1 -Port 9090
Invoke-WebRequest http://127.0.0.1:9090/health
```

8. Test from `.66`:

```powershell
Test-NetConnection 203.115.112.60 -Port 9090
Invoke-WebRequest http://203.115.112.60:9090/health
```

9. Only after `/health` works, test read-only data endpoints such as companies/list endpoints. Avoid any create/update/delete endpoints.

## Information to give the network manager

Please open/confirm:

```text
Destination server: 203.115.112.60
Destination port: TCP 9090
Source server: 27.107.115.66
Purpose: ERP server reads Tally data through bridge API
Do not expose Tally port 19097 externally
```

If `.66` still cannot connect after the bridge is running and listening, ask the network manager to verify both Windows Firewall and upstream/provider firewall rules for TCP `9090` from `27.107.115.66` to `203.115.112.60`.
