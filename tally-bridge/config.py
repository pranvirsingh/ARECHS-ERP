"""
Tally Bridge - Configuration
Reads from environment variables for Docker deployment.
"""
import os

# Tally XML Server.
# Default 127.0.0.1: bridge runs on the SAME Windows box as Tally Prime
# Gold, so localhost is the only correct target. Tally Prime binds to
# 127.0.0.1 by default for security; using the external IP failed with
# WinError 10061 "actively refused" on 2026-05-06 after a Tally restart
# re-bound it to localhost-only. Earlier sessions worked only because a
# TALLY_HOST=127.0.0.1 env var was set in start-bridge.bat (which can
# get lost across redeploys). Override via env var only if Tally is on
# a different host than the bridge.
TALLY_HOST = os.getenv("TALLY_HOST", "127.0.0.1")
TALLY_PORT = int(os.getenv("TALLY_PORT", "19097"))
TALLY_URL = f"http://{TALLY_HOST}:{TALLY_PORT}"

# Companies in Tally (exact names as they appear).
# Per-FY companies have their own keys; same legal entity, different books.
COMPANIES = {
    "RMCPL_2526": "RISHABH METALS & CHEMICALS PVT. LTD. (25-26)",
    "RMCPL_2425": "RISHABH METALS & CHEMICALS PVT. LTD. (24-25)",
    "SCPL_2526":  "SIDDHARTH CARBOCHEM PRODUCTS LTD. (25-26)",
    "SCPL_2425":  "SIDDHARTH CARBOCHEM PRODUCTS LTD. (24-25)",
    "CETL":       os.getenv("TALLY_CETL_COMPANY", "CETL (25-26)"),
    "RMCPCPL":    "RMC PERFORMANCE CHEMICALS PVT LTD - (from 2024)",
    # Aliases for back-compat with anything still calling "RMCPL"/"SCPL"
    "RMCPL":      "RISHABH METALS & CHEMICALS PVT. LTD. (25-26)",
    "SCPL":       "SIDDHARTH CARBOCHEM PRODUCTS LTD. (25-26)",
}

# Default company for API calls
DEFAULT_COMPANY = os.getenv("DEFAULT_COMPANY", "RMCPL")


# Background sync interval (seconds). Set to 0 to disable background polling.
# On-demand requests always fetch fresh data regardless of this setting.
SYNC_INTERVAL = int(os.getenv("SYNC_INTERVAL", "300"))  # 5 minutes

# API server
API_HOST = "0.0.0.0"
API_PORT = int(os.getenv("API_PORT", "9090"))
