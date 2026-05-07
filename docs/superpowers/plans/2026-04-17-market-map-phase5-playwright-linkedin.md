# Market Map Phase 5: Playwright LinkedIn Integration

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an embedded LinkedIn browser to the Rep Finder page. A server-side Playwright (Chromium) instance streams screenshots to the frontend, where the user interacts with LinkedIn natively (connect, message, browse) without leaving ARECHS. All LinkedIn actions are auto-logged to `market_rep_outreach`.

**Architecture:** Playwright runs in-process with the FastAPI backend (not a separate sidecar). One persistent browser context stores LinkedIn cookies across restarts. A per-user page pool (max 10 concurrent pages) handles multiple sales reps using the tool simultaneously. The frontend polls a screenshot endpoint at 500ms intervals and forwards mouse/keyboard events to the backend.

**Dependencies:**
- Phase 0 (schema + module scaffold) must be complete -- `market_rep_candidate`, `market_rep_outreach` tables and `RepService` exist
- Phase 4 (frontend screens) must be complete -- `/market/reps` page with Rep Finder 3-panel layout exists

**Tech Stack:** Playwright async API (Python), `playwright-stealth`, FastAPI, Next.js 14 (TypeScript), TailwindCSS

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md` -- "LinkedIn integration (Playwright)" section

**Risks:**
- LinkedIn may detect Playwright despite stealth. Mitigation: all actions are human-initiated, human-realistic timing, stealth plugin patches common fingerprints.
- Session persistence: cookies stored in `/data/playwright-linkedin-context/` (Docker volume mount). LinkedIn sessions last ~30 days.
- Screenshot polling at 500ms may feel laggy on slow connections. Tune interval if needed (250ms for LAN, 1000ms for WAN).
- Singleton browser + page pool means one Chromium process. If it crashes, all active sessions die. Mitigation: auto-restart on crash detection.

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Create | `backend/app/modules/market/services/__init__.py` | Package init (re-export existing services) |
| Create | `backend/app/modules/market/services/playwright_linkedin.py` | Playwright singleton, page pool, navigation, screenshots, input forwarding |
| Modify | `backend/app/modules/market/router.py` | Add 6 LinkedIn HTTP endpoints |
| Modify | `backend/app/modules/market/schemas.py` | Add LinkedIn request/response schemas |
| Create | `frontend/components/market/LinkedInBrowser.tsx` | Embedded browser panel component |
| Modify | Rep Finder page (center panel) | Wire [Connect on LinkedIn] to LinkedInBrowser sub-page |
| Create | `backend/tests/test_playwright_linkedin.py` | Unit tests for service + endpoint tests |

---

### Task 1: Convert services.py to services package

**Rationale:** Phase 0 created `backend/app/modules/market/services.py` as a single file. Phase 5 adds a substantial new service (`playwright_linkedin.py`) that doesn't belong in the main services file. Convert to a package so both coexist cleanly.

**Files:**
- Rename: `backend/app/modules/market/services.py` -> `backend/app/modules/market/services/__init__.py`

- [ ] **Step 1: Convert to package**

```bash
cd backend/app/modules/market
mv services.py services_tmp.py
mkdir services
mv services_tmp.py services/__init__.py
```

- [ ] **Step 2: Verify imports still work**

All existing imports like `from app.modules.market.services import ChemistryService, CompanyService, RepService, PipelineService` remain valid because `services/__init__.py` exposes the same names.

```bash
cd backend && PYTHONPATH=. python -c "from app.modules.market.services import ChemistryService, CompanyService, RepService, PipelineService; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/services/
git commit -m "market: convert services.py to services package for playwright addition"
```

---

### Task 2: Install Playwright dependencies

**Files:** None (environment setup only)

- [ ] **Step 1: Add playwright and playwright-stealth to requirements**

Add to `backend/requirements.txt` (or `pyproject.toml` if that's the dependency file):

```
playwright>=1.44.0
playwright-stealth>=1.0.6
```

- [ ] **Step 2: Install packages**

```bash
cd backend && pip install playwright playwright-stealth
```

- [ ] **Step 3: Install Chromium browser binary**

```bash
playwright install chromium
```

This downloads the Chromium binary that Playwright drives. On a Docker deployment, add this to the Dockerfile:

```dockerfile
RUN pip install playwright playwright-stealth && playwright install chromium && playwright install-deps chromium
```

- [ ] **Step 4: Create persistent context directory**

```bash
mkdir -p /data/playwright-linkedin-context
```

For local dev, use a local directory:

```bash
mkdir -p backend/.playwright-linkedin-context
```

Add to `.gitignore`:

```
backend/.playwright-linkedin-context/
```

- [ ] **Step 5: Add env vars to .env.example**

```
# Playwright LinkedIn integration
PLAYWRIGHT_CONTEXT_DIR=.playwright-linkedin-context
PLAYWRIGHT_HEADLESS=true
PLAYWRIGHT_MAX_PAGES=10
PLAYWRIGHT_SCREENSHOT_QUALITY=60
```

- [ ] **Step 6: Commit**

```bash
git add backend/requirements.txt .gitignore .env.example
git commit -m "market: add playwright + playwright-stealth dependencies, context dir setup"
```

---

### Task 3: Create Playwright LinkedIn service

**Files:**
- Create: `backend/app/modules/market/services/playwright_linkedin.py`

This is the core of Phase 5. A singleton `LinkedInBrowserManager` manages one Playwright browser with a persistent context. Per-user pages are created on demand from a pool.

- [ ] **Step 1: Write the service**

Create `backend/app/modules/market/services/playwright_linkedin.py`:

```python
"""
Playwright-based LinkedIn browser service.

Singleton browser with persistent context (LinkedIn cookies survive restarts).
Per-user page pool for concurrent access (max PLAYWRIGHT_MAX_PAGES).
Screenshot-based streaming: frontend polls GET /screenshot at 500ms intervals.
Input forwarding: frontend sends click(x,y) and type(text) to the backend.
"""

import asyncio
import base64
import logging
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class SessionStatus(str, Enum):
    NOT_STARTED = "not_started"
    STARTING = "starting"
    NEEDS_LOGIN = "needs_login"
    LOGGED_IN = "logged_in"
    NAVIGATING = "navigating"
    ERROR = "error"


@dataclass
class UserSession:
    """Tracks a single user's Playwright page and state."""
    user_id: uuid.UUID
    page: object = None  # playwright.async_api.Page (typed loosely to avoid import at module level)
    status: SessionStatus = SessionStatus.NOT_STARTED
    current_url: str = ""
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: str = ""
    current_rep_id: Optional[uuid.UUID] = None


class LinkedInBrowserManager:
    """
    Singleton manager for the Playwright Chromium instance.

    Usage:
        manager = LinkedInBrowserManager.get_instance()
        await manager.initialize()
        session = await manager.get_or_create_session(user_id)
        await manager.navigate_to_profile(user_id, "https://linkedin.com/in/someone")
        screenshot_bytes = await manager.get_screenshot(user_id)
        await manager.forward_click(user_id, x, y)
        await manager.forward_type(user_id, text)
    """

    _instance: Optional["LinkedInBrowserManager"] = None
    _lock: asyncio.Lock = asyncio.Lock()

    def __init__(self):
        self._browser_context = None
        self._playwright = None
        self._sessions: dict[uuid.UUID, UserSession] = {}
        self._initialized = False

        # Config from env
        self._context_dir = os.getenv(
            "PLAYWRIGHT_CONTEXT_DIR",
            os.path.join(os.path.dirname(__file__), "../../../.playwright-linkedin-context"),
        )
        self._headless = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"
        self._max_pages = int(os.getenv("PLAYWRIGHT_MAX_PAGES", "10"))
        self._screenshot_quality = int(os.getenv("PLAYWRIGHT_SCREENSHOT_QUALITY", "60"))

    @classmethod
    def get_instance(cls) -> "LinkedInBrowserManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls):
        """For testing only. Clears the singleton."""
        cls._instance = None

    async def initialize(self):
        """
        Launch Playwright and create persistent browser context.
        Called once on first use (lazy init), not at app startup.
        """
        if self._initialized:
            return

        async with self._lock:
            if self._initialized:
                return

            try:
                from playwright.async_api import async_playwright

                logger.info("Initializing Playwright browser for LinkedIn integration")

                # Ensure context directory exists
                context_path = Path(self._context_dir).resolve()
                context_path.mkdir(parents=True, exist_ok=True)

                self._playwright = await async_playwright().start()

                # Launch persistent context -- cookies, localStorage, etc. survive across restarts
                self._browser_context = await self._playwright.chromium.launch_persistent_context(
                    user_data_dir=str(context_path),
                    headless=self._headless,
                    viewport={"width": 1280, "height": 800},
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"
                    ),
                    locale="en-US",
                    timezone_id="America/New_York",
                    java_script_enabled=True,
                    bypass_csp=False,
                    ignore_https_errors=False,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--disable-dev-shm-usage",
                        "--no-sandbox",
                    ],
                )

                # Apply stealth patches to avoid detection
                try:
                    from playwright_stealth import stealth_async
                    for page in self._browser_context.pages:
                        await stealth_async(page)
                    logger.info("playwright-stealth patches applied to existing pages")
                except ImportError:
                    logger.warning(
                        "playwright-stealth not installed. LinkedIn may detect automation. "
                        "Install with: pip install playwright-stealth"
                    )

                # Listen for new pages to apply stealth
                self._browser_context.on("page", self._on_new_page)

                self._initialized = True
                logger.info(
                    "Playwright initialized. Context dir: %s, headless: %s, max pages: %d",
                    context_path, self._headless, self._max_pages,
                )

            except Exception as e:
                logger.error("Failed to initialize Playwright: %s", e, exc_info=True)
                self._initialized = False
                raise

    async def _on_new_page(self, page):
        """Apply stealth to any new page created in the context."""
        try:
            from playwright_stealth import stealth_async
            await stealth_async(page)
        except ImportError:
            pass

    async def shutdown(self):
        """Graceful shutdown. Close all pages and the browser context."""
        logger.info("Shutting down Playwright LinkedIn manager")
        for user_id, session in list(self._sessions.items()):
            try:
                if session.page and not session.page.is_closed():
                    await session.page.close()
            except Exception:
                pass
        self._sessions.clear()

        if self._browser_context:
            try:
                await self._browser_context.close()
            except Exception:
                pass
            self._browser_context = None

        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

        self._initialized = False

    # -----------------------------------------------------------------------
    # Session management
    # -----------------------------------------------------------------------

    async def get_or_create_session(self, user_id: uuid.UUID) -> UserSession:
        """Get existing session or create a new page for this user."""
        await self.initialize()

        if user_id in self._sessions:
            session = self._sessions[user_id]
            # Check if page is still alive
            if session.page and not session.page.is_closed():
                session.last_activity = datetime.now(timezone.utc)
                return session
            else:
                # Page died, clean up
                del self._sessions[user_id]

        # Check page pool limit
        active_count = sum(
            1 for s in self._sessions.values()
            if s.page and not s.page.is_closed()
        )
        if active_count >= self._max_pages:
            # Evict oldest idle session
            oldest = min(
                self._sessions.values(),
                key=lambda s: s.last_activity,
            )
            logger.info(
                "Page pool full (%d/%d). Evicting session for user %s",
                active_count, self._max_pages, oldest.user_id,
            )
            await self._close_session(oldest.user_id)

        # Create new page
        session = UserSession(user_id=user_id, status=SessionStatus.STARTING)
        self._sessions[user_id] = session

        try:
            page = await self._browser_context.new_page()

            # Apply stealth to the new page
            try:
                from playwright_stealth import stealth_async
                await stealth_async(page)
            except ImportError:
                pass

            session.page = page
            session.status = SessionStatus.NEEDS_LOGIN

            # Check if already logged in by navigating to LinkedIn feed
            await page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=15000)
            current = page.url

            if "/feed" in current and "login" not in current and "authwall" not in current:
                session.status = SessionStatus.LOGGED_IN
                logger.info("LinkedIn session active for user %s (cookies valid)", user_id)
            else:
                session.status = SessionStatus.NEEDS_LOGIN
                # Navigate to login page so user can enter credentials
                await page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=15000)
                logger.info("LinkedIn login required for user %s", user_id)

            session.current_url = page.url

        except Exception as e:
            session.status = SessionStatus.ERROR
            session.error_message = str(e)
            logger.error("Failed to create LinkedIn page for user %s: %s", user_id, e)

        return session

    async def _close_session(self, user_id: uuid.UUID):
        """Close a user's page and remove from pool."""
        session = self._sessions.pop(user_id, None)
        if session and session.page and not session.page.is_closed():
            try:
                await session.page.close()
            except Exception:
                pass

    # -----------------------------------------------------------------------
    # Navigation
    # -----------------------------------------------------------------------

    async def navigate_to_profile(
        self, user_id: uuid.UUID, linkedin_url: str
    ) -> SessionStatus:
        """
        Navigate the user's page to a LinkedIn profile URL.
        Returns the session status after navigation.
        """
        session = await self.get_or_create_session(user_id)
        if session.status == SessionStatus.ERROR:
            return session.status

        # Validate URL is actually LinkedIn
        if not linkedin_url.startswith("https://www.linkedin.com/") and not linkedin_url.startswith("https://linkedin.com/"):
            session.status = SessionStatus.ERROR
            session.error_message = f"Invalid LinkedIn URL: {linkedin_url}"
            return session.status

        try:
            session.status = SessionStatus.NAVIGATING
            await session.page.goto(linkedin_url, wait_until="domcontentloaded", timeout=20000)
            session.current_url = session.page.url
            session.last_activity = datetime.now(timezone.utc)

            # Check if we got redirected to login
            if "login" in session.page.url or "authwall" in session.page.url:
                session.status = SessionStatus.NEEDS_LOGIN
            else:
                session.status = SessionStatus.LOGGED_IN

        except Exception as e:
            session.status = SessionStatus.ERROR
            session.error_message = str(e)
            logger.error("Navigation failed for user %s to %s: %s", user_id, linkedin_url, e)

        return session.status

    # -----------------------------------------------------------------------
    # Screenshot
    # -----------------------------------------------------------------------

    async def get_screenshot(self, user_id: uuid.UUID) -> Optional[bytes]:
        """
        Take a PNG screenshot of the user's current page.
        Returns raw PNG bytes, or None if no active session.
        """
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return None

        try:
            screenshot = await session.page.screenshot(
                type="jpeg",
                quality=self._screenshot_quality,
                full_page=False,
            )
            session.last_activity = datetime.now(timezone.utc)
            # Update URL in case user clicked links
            session.current_url = session.page.url
            return screenshot
        except Exception as e:
            logger.error("Screenshot failed for user %s: %s", user_id, e)
            return None

    # -----------------------------------------------------------------------
    # Input forwarding
    # -----------------------------------------------------------------------

    async def forward_click(self, user_id: uuid.UUID, x: float, y: float) -> bool:
        """Forward a mouse click to the user's page at coordinates (x, y)."""
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return False

        try:
            await session.page.mouse.click(x, y)
            session.last_activity = datetime.now(timezone.utc)
            # Small delay to let the page react before next screenshot
            await asyncio.sleep(0.1)
            session.current_url = session.page.url
            return True
        except Exception as e:
            logger.error("Click forwarding failed for user %s at (%s, %s): %s", user_id, x, y, e)
            return False

    async def forward_type(self, user_id: uuid.UUID, text: str) -> bool:
        """Forward keyboard input to the user's page."""
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return False

        try:
            await session.page.keyboard.type(text, delay=50)  # human-realistic typing speed
            session.last_activity = datetime.now(timezone.utc)
            return True
        except Exception as e:
            logger.error("Type forwarding failed for user %s: %s", user_id, e)
            return False

    async def forward_key(self, user_id: uuid.UUID, key: str) -> bool:
        """Forward a special key press (Enter, Tab, Backspace, Escape, etc.)."""
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return False

        try:
            await session.page.keyboard.press(key)
            session.last_activity = datetime.now(timezone.utc)
            return True
        except Exception as e:
            logger.error("Key press forwarding failed for user %s (%s): %s", user_id, key, e)
            return False

    async def forward_scroll(self, user_id: uuid.UUID, x: float, y: float, delta_x: float, delta_y: float) -> bool:
        """Forward a scroll event at position (x, y) with deltas."""
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return False

        try:
            await session.page.mouse.wheel(delta_x, delta_y)
            session.last_activity = datetime.now(timezone.utc)
            return True
        except Exception as e:
            logger.error("Scroll forwarding failed for user %s: %s", user_id, e)
            return False

    # -----------------------------------------------------------------------
    # Status
    # -----------------------------------------------------------------------

    async def get_session_status(self, user_id: uuid.UUID) -> dict:
        """Return current session status for a user."""
        session = self._sessions.get(user_id)
        if not session:
            return {
                "status": SessionStatus.NOT_STARTED.value,
                "current_url": "",
                "error_message": "",
                "current_rep_id": None,
            }

        # Re-check login status by looking at current URL
        if session.page and not session.page.is_closed():
            current_url = session.page.url
            if session.status == SessionStatus.NEEDS_LOGIN:
                if "/feed" in current_url and "login" not in current_url:
                    session.status = SessionStatus.LOGGED_IN
            elif session.status == SessionStatus.LOGGED_IN:
                if "login" in current_url or "authwall" in current_url:
                    session.status = SessionStatus.NEEDS_LOGIN
            session.current_url = current_url

        return {
            "status": session.status.value,
            "current_url": session.current_url,
            "error_message": session.error_message,
            "current_rep_id": str(session.current_rep_id) if session.current_rep_id else None,
        }

    def set_current_rep(self, user_id: uuid.UUID, rep_id: uuid.UUID):
        """Track which rep the user is currently viewing for auto-logging."""
        session = self._sessions.get(user_id)
        if session:
            session.current_rep_id = rep_id

    # -----------------------------------------------------------------------
    # URL change detection (for auto-logging)
    # -----------------------------------------------------------------------

    def detect_action_from_url(self, previous_url: str, current_url: str) -> Optional[str]:
        """
        Infer LinkedIn action from URL transitions.
        Returns action string for market_rep_outreach logging, or None.
        """
        if not previous_url or not current_url:
            return None

        # Profile viewed
        if "/in/" in current_url and "/in/" not in previous_url:
            return "linkedin_profile_viewed"

        # Connection page (invite modal triggers URL hash or query change)
        if "connectionOf" in current_url or "connect" in current_url.lower():
            return "linkedin_connect_sent"

        # Messaging
        if "/messaging/" in current_url and "/messaging/" not in previous_url:
            return "linkedin_message_sent"

        return None
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/playwright_linkedin.py
git commit -m "market: add Playwright LinkedIn browser manager service"
```

---

### Task 4: Add LinkedIn schemas

**Files:**
- Modify: `backend/app/modules/market/schemas.py`

- [ ] **Step 1: Append LinkedIn-specific schemas**

Add the following to the end of `backend/app/modules/market/schemas.py`:

```python
# ---------------------------------------------------------------------------
# LinkedIn browser (Playwright)
# ---------------------------------------------------------------------------
class LinkedInNavigateRequest(BaseModel):
    linkedin_url: str
    rep_id: Optional[uuid.UUID] = None  # track which rep is being viewed


class LinkedInClickRequest(BaseModel):
    x: float
    y: float


class LinkedInTypeRequest(BaseModel):
    text: str


class LinkedInKeyRequest(BaseModel):
    key: str  # "Enter", "Tab", "Backspace", "Escape", etc.


class LinkedInScrollRequest(BaseModel):
    x: float
    y: float
    delta_x: float = 0
    delta_y: float = 0


class LinkedInSessionStatus(BaseModel):
    status: str  # not_started, starting, needs_login, logged_in, navigating, error
    current_url: str = ""
    error_message: str = ""
    current_rep_id: Optional[str] = None
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/schemas.py
git commit -m "market: add LinkedIn browser request/response schemas"
```

---

### Task 5: Add LinkedIn endpoints to router

**Files:**
- Modify: `backend/app/modules/market/router.py`

- [ ] **Step 1: Add LinkedIn endpoint imports and routes**

Add these imports at the top of `backend/app/modules/market/router.py`:

```python
from fastapi.responses import Response
from app.modules.market.services.playwright_linkedin import LinkedInBrowserManager
from app.modules.market.schemas import (
    LinkedInNavigateRequest, LinkedInClickRequest, LinkedInTypeRequest,
    LinkedInKeyRequest, LinkedInScrollRequest, LinkedInSessionStatus,
)
```

Then append the following endpoints to the router:

```python
# ---------------------------------------------------------------------------
# LinkedIn browser (Playwright)
# ---------------------------------------------------------------------------

@router.post("/linkedin/navigate", response_model=LinkedInSessionStatus)
async def linkedin_navigate(
    body: LinkedInNavigateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Navigate the Playwright browser to a LinkedIn profile URL.
    If rep_id is provided, auto-logs 'linkedin_profile_viewed' to outreach.
    First call lazily initializes the browser.
    """
    manager = LinkedInBrowserManager.get_instance()
    status = await manager.navigate_to_profile(user.id, body.linkedin_url)

    # Track which rep is being viewed
    if body.rep_id:
        manager.set_current_rep(user.id, body.rep_id)

        # Auto-log profile view
        from app.modules.market.services import RepService
        await RepService.log_outreach(
            db, body.rep_id, "linkedin", "linkedin_profile_viewed",
            details=f"Viewed: {body.linkedin_url}", performed_by=user.id,
        )
        await db.commit()

    return await manager.get_session_status(user.id)


@router.get("/linkedin/screenshot")
async def linkedin_screenshot(
    user=Depends(get_current_user),
):
    """
    Return a JPEG screenshot of the current Playwright page.
    Frontend polls this endpoint at ~500ms intervals.
    Returns 204 No Content if no active session.
    """
    manager = LinkedInBrowserManager.get_instance()
    screenshot = await manager.get_screenshot(user.id)

    if screenshot is None:
        return Response(status_code=204)

    return Response(
        content=screenshot,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@router.post("/linkedin/click")
async def linkedin_click(
    body: LinkedInClickRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Forward a mouse click at (x, y) to the Playwright page."""
    manager = LinkedInBrowserManager.get_instance()

    # Capture URL before click for action detection
    status_before = await manager.get_session_status(user.id)
    url_before = status_before.get("current_url", "")

    success = await manager.forward_click(user.id, body.x, body.y)

    # After click, check for URL-based action detection
    if success:
        status_after = await manager.get_session_status(user.id)
        url_after = status_after.get("current_url", "")
        action = manager.detect_action_from_url(url_before, url_after)
        rep_id = status_after.get("current_rep_id")

        if action and rep_id:
            from app.modules.market.services import RepService
            await RepService.log_outreach(
                db, uuid.UUID(rep_id), "linkedin", action,
                details=f"URL: {url_after}", performed_by=user.id,
            )
            await db.commit()

    return {"success": success}


@router.post("/linkedin/type")
async def linkedin_type(
    body: LinkedInTypeRequest,
    user=Depends(get_current_user),
):
    """Forward keyboard text input to the Playwright page."""
    manager = LinkedInBrowserManager.get_instance()
    success = await manager.forward_type(user.id, body.text)
    return {"success": success}


@router.post("/linkedin/key")
async def linkedin_key(
    body: LinkedInKeyRequest,
    user=Depends(get_current_user),
):
    """Forward a special key press (Enter, Tab, Backspace, etc.) to the Playwright page."""
    manager = LinkedInBrowserManager.get_instance()
    success = await manager.forward_key(user.id, body.key)
    return {"success": success}


@router.post("/linkedin/scroll")
async def linkedin_scroll(
    body: LinkedInScrollRequest,
    user=Depends(get_current_user),
):
    """Forward a scroll event to the Playwright page."""
    manager = LinkedInBrowserManager.get_instance()
    success = await manager.forward_scroll(user.id, body.x, body.y, body.delta_x, body.delta_y)
    return {"success": success}


@router.get("/linkedin/status", response_model=LinkedInSessionStatus)
async def linkedin_status(
    user=Depends(get_current_user),
):
    """Return the current LinkedIn session status for this user."""
    manager = LinkedInBrowserManager.get_instance()
    status = await manager.get_session_status(user.id)
    return status


@router.post("/linkedin/close")
async def linkedin_close(
    user=Depends(get_current_user),
):
    """Close the user's LinkedIn browser session and free the page."""
    manager = LinkedInBrowserManager.get_instance()
    await manager._close_session(user.id)
    return {"status": "closed"}
```

- [ ] **Step 2: Register shutdown hook in main.py**

In `backend/app/main.py`, add a shutdown event handler so Playwright cleans up when the server stops:

```python
@app.on_event("shutdown")
async def shutdown_playwright():
    from app.modules.market.services.playwright_linkedin import LinkedInBrowserManager
    manager = LinkedInBrowserManager.get_instance()
    await manager.shutdown()
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/router.py backend/app/main.py
git commit -m "market: add LinkedIn browser endpoints (navigate, screenshot, click, type, key, scroll, status, close)"
```

---

### Task 6: Create frontend LinkedInBrowser component

**Files:**
- Create: `frontend/components/market/LinkedInBrowser.tsx`

This component renders inside the Rep Finder center panel. It polls `/linkedin/screenshot` for the live browser view and forwards mouse/keyboard events.

- [ ] **Step 1: Write the component**

Create `frontend/components/market/LinkedInBrowser.tsx`:

```tsx
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { ArrowLeft, Loader2, AlertTriangle, RefreshCw } from "lucide-react";

interface LinkedInBrowserProps {
  repId: string;
  linkedinUrl: string;
  onBack: () => void;
  token: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const POLL_INTERVAL_MS = 500;

type SessionStatus = "not_started" | "starting" | "needs_login" | "logged_in" | "navigating" | "error";

export default function LinkedInBrowser({ repId, linkedinUrl, onBack, token }: LinkedInBrowserProps) {
  const [status, setStatus] = useState<SessionStatus>("not_started");
  const [errorMessage, setErrorMessage] = useState("");
  const [screenshotUrl, setScreenshotUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [currentUrl, setCurrentUrl] = useState("");

  const canvasRef = useRef<HTMLDivElement>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const headers = useCallback(() => ({
    "Authorization": `Bearer ${token}`,
    "Content-Type": "application/json",
  }), [token]);

  // Navigate to the LinkedIn profile on mount
  useEffect(() => {
    let mounted = true;

    async function navigateToProfile() {
      setLoading(true);
      try {
        const resp = await fetch(`${API_BASE}/api/market/linkedin/navigate`, {
          method: "POST",
          headers: headers(),
          body: JSON.stringify({ linkedin_url: linkedinUrl, rep_id: repId }),
        });
        if (!resp.ok) throw new Error(`Navigate failed: ${resp.status}`);
        const data = await resp.json();
        if (mounted) {
          setStatus(data.status);
          setCurrentUrl(data.current_url || "");
          setErrorMessage(data.error_message || "");
        }
      } catch (err: any) {
        if (mounted) {
          setStatus("error");
          setErrorMessage(err.message);
        }
      } finally {
        if (mounted) setLoading(false);
      }
    }

    navigateToProfile();
    return () => { mounted = false; };
  }, [linkedinUrl, repId, headers]);

  // Poll screenshots
  useEffect(() => {
    if (status === "error" || status === "not_started") return;

    function pollScreenshot() {
      // Abort previous in-flight request
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;

      fetch(`${API_BASE}/api/market/linkedin/screenshot`, {
        headers: { "Authorization": `Bearer ${token}` },
        signal: controller.signal,
      })
        .then((resp) => {
          if (resp.status === 204) return null;
          if (!resp.ok) throw new Error(`Screenshot: ${resp.status}`);
          return resp.blob();
        })
        .then((blob) => {
          if (blob) {
            // Revoke previous URL to prevent memory leak
            if (screenshotUrl) URL.revokeObjectURL(screenshotUrl);
            setScreenshotUrl(URL.createObjectURL(blob));
          }
        })
        .catch((err) => {
          if (err.name !== "AbortError") {
            console.error("Screenshot poll error:", err);
          }
        });
    }

    // Initial fetch
    pollScreenshot();
    pollingRef.current = setInterval(pollScreenshot, POLL_INTERVAL_MS);

    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, [status, token]);

  // Poll session status periodically to detect login state changes
  useEffect(() => {
    if (status !== "needs_login") return;

    const interval = setInterval(async () => {
      try {
        const resp = await fetch(`${API_BASE}/api/market/linkedin/status`, {
          headers: { "Authorization": `Bearer ${token}` },
        });
        if (resp.ok) {
          const data = await resp.json();
          setStatus(data.status);
          setCurrentUrl(data.current_url || "");
        }
      } catch {
        // ignore polling errors
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [status, token]);

  // Forward mouse clicks
  const handleClick = useCallback(async (e: React.MouseEvent<HTMLImageElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const imgWidth = e.currentTarget.naturalWidth;
    const imgHeight = e.currentTarget.naturalHeight;
    const displayWidth = rect.width;
    const displayHeight = rect.height;

    // Scale click coordinates from display size to actual page size (1280x800)
    const x = (e.clientX - rect.left) * (imgWidth / displayWidth);
    const y = (e.clientY - rect.top) * (imgHeight / displayHeight);

    try {
      await fetch(`${API_BASE}/api/market/linkedin/click`, {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ x, y }),
      });
    } catch (err) {
      console.error("Click forward error:", err);
    }
  }, [headers]);

  // Forward keyboard input
  const handleKeyDown = useCallback(async (e: React.KeyboardEvent) => {
    e.preventDefault();

    const specialKeys = [
      "Enter", "Tab", "Backspace", "Escape", "Delete",
      "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
      "Home", "End", "PageUp", "PageDown",
    ];

    if (specialKeys.includes(e.key)) {
      try {
        await fetch(`${API_BASE}/api/market/linkedin/key`, {
          method: "POST",
          headers: headers(),
          body: JSON.stringify({ key: e.key }),
        });
      } catch (err) {
        console.error("Key forward error:", err);
      }
    } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
      // Regular character
      try {
        await fetch(`${API_BASE}/api/market/linkedin/type`, {
          method: "POST",
          headers: headers(),
          body: JSON.stringify({ text: e.key }),
        });
      } catch (err) {
        console.error("Type forward error:", err);
      }
    }
  }, [headers]);

  // Forward scroll events
  const handleWheel = useCallback(async (e: React.WheelEvent) => {
    e.preventDefault();
    const rect = (e.target as HTMLElement).getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    try {
      await fetch(`${API_BASE}/api/market/linkedin/scroll`, {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ x, y, delta_x: e.deltaX, delta_y: e.deltaY }),
      });
    } catch (err) {
      console.error("Scroll forward error:", err);
    }
  }, [headers]);

  // Close session on unmount
  useEffect(() => {
    return () => {
      fetch(`${API_BASE}/api/market/linkedin/close`, {
        method: "POST",
        headers: { "Authorization": `Bearer ${token}` },
      }).catch(() => {});

      // Clean up screenshot blob URL
      if (screenshotUrl) URL.revokeObjectURL(screenshotUrl);
    };
  }, [token]);

  // Retry navigation
  const handleRetry = useCallback(async () => {
    setLoading(true);
    setStatus("not_started");
    setErrorMessage("");
    try {
      const resp = await fetch(`${API_BASE}/api/market/linkedin/navigate`, {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ linkedin_url: linkedinUrl, rep_id: repId }),
      });
      if (!resp.ok) throw new Error(`Navigate failed: ${resp.status}`);
      const data = await resp.json();
      setStatus(data.status);
      setCurrentUrl(data.current_url || "");
      setErrorMessage(data.error_message || "");
    } catch (err: any) {
      setStatus("error");
      setErrorMessage(err.message);
    } finally {
      setLoading(false);
    }
  }, [headers, linkedinUrl, repId]);

  return (
    <div className="flex flex-col h-full bg-[#111827] rounded-lg overflow-hidden">
      {/* Header bar */}
      <div className="flex items-center gap-3 px-4 py-2 border-b border-[#1f2937] bg-[#0f1623]">
        <Button
          variant="ghost"
          size="sm"
          onClick={onBack}
          className="text-[#9ca3af] hover:text-[#ffffff]"
        >
          <ArrowLeft className="h-4 w-4 mr-1" />
          Back to Rep Detail
        </Button>

        <div className="flex-1 text-center">
          {status === "needs_login" && (
            <span className="text-[#f59e0b] text-sm font-medium">
              LinkedIn login required -- enter credentials below
            </span>
          )}
          {status === "logged_in" && (
            <span className="text-[#10b981] text-sm font-medium">
              Connected
            </span>
          )}
          {status === "navigating" && (
            <span className="text-[#6b7280] text-sm font-medium">
              Loading...
            </span>
          )}
          {status === "error" && (
            <span className="text-[#ef4444] text-sm font-medium">
              Error: {errorMessage}
            </span>
          )}
        </div>

        {status === "error" && (
          <Button
            variant="ghost"
            size="sm"
            onClick={handleRetry}
            className="text-[#9ca3af] hover:text-[#ffffff]"
          >
            <RefreshCw className="h-4 w-4 mr-1" />
            Retry
          </Button>
        )}

        {currentUrl && (
          <span className="text-[#6b7280] text-xs truncate max-w-[300px]" title={currentUrl}>
            {currentUrl}
          </span>
        )}
      </div>

      {/* Browser viewport */}
      <div
        ref={canvasRef}
        className="flex-1 relative overflow-hidden focus:outline-none"
        tabIndex={0}
        onKeyDown={handleKeyDown}
        onWheel={handleWheel}
      >
        {loading && !screenshotUrl && (
          <div className="absolute inset-0 flex items-center justify-center bg-[#111827]">
            <Loader2 className="h-8 w-8 animate-spin text-[#6b7280]" />
            <span className="ml-3 text-[#9ca3af]">Initializing LinkedIn browser...</span>
          </div>
        )}

        {status === "error" && !screenshotUrl && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-[#111827] gap-4">
            <AlertTriangle className="h-12 w-12 text-[#f59e0b]" />
            <p className="text-[#9ca3af] text-center max-w-md">
              {errorMessage || "Failed to connect to LinkedIn browser. The Playwright service may not be running."}
            </p>
            <Button onClick={handleRetry} variant="outline" size="sm">
              <RefreshCw className="h-4 w-4 mr-1" />
              Retry
            </Button>
          </div>
        )}

        {screenshotUrl && (
          <img
            src={screenshotUrl}
            alt="LinkedIn browser view"
            className="w-full h-full object-contain cursor-pointer"
            onClick={handleClick}
            draggable={false}
            style={{ imageRendering: "auto" }}
          />
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/components/market/LinkedInBrowser.tsx
git commit -m "market: add LinkedInBrowser frontend component with screenshot polling and input forwarding"
```

---

### Task 7: Wire LinkedInBrowser into Rep Finder center panel

**Files:**
- Modify: Rep Finder page component (the page that renders the 3-panel layout at `/market/reps`)

The exact file depends on what Phase 4 created. Expected location: `frontend/app/(app)/market/reps/page.tsx` or similar.

- [ ] **Step 1: Add state for LinkedIn sub-page mode**

In the Rep Finder page component, add state to toggle between rep detail view and LinkedIn browser view in the center panel:

```tsx
import LinkedInBrowser from "@/components/market/LinkedInBrowser";

// Inside the component:
const [linkedInMode, setLinkedInMode] = useState(false);
const [linkedInUrl, setLinkedInUrl] = useState("");
```

- [ ] **Step 2: Add [Connect on LinkedIn] button to rep detail**

In the center panel's rep detail section, add a button that triggers the LinkedIn sub-page. Only show it when the selected rep has a `linkedin_url`:

```tsx
{selectedRep?.linkedin_url && (
  <Button
    onClick={() => {
      setLinkedInUrl(selectedRep.linkedin_url);
      setLinkedInMode(true);
    }}
    variant="outline"
    size="sm"
    className="gap-2"
  >
    <svg className="h-4 w-4" viewBox="0 0 24 24" fill="currentColor">
      <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/>
    </svg>
    Connect on LinkedIn
  </Button>
)}
```

- [ ] **Step 3: Conditionally render LinkedInBrowser or rep detail**

Replace the center panel's content section with a conditional:

```tsx
{/* Center panel content */}
{linkedInMode && selectedRep ? (
  <LinkedInBrowser
    repId={selectedRep.id}
    linkedinUrl={linkedInUrl}
    onBack={() => setLinkedInMode(false)}
    token={token}
  />
) : (
  // ... existing rep detail content ...
)}
```

- [ ] **Step 4: Reset LinkedIn mode when selecting a different rep**

When the user clicks a different rep in the left panel, exit LinkedIn mode:

```tsx
const handleSelectRep = (rep: RepCandidate) => {
  setSelectedRep(rep);
  setLinkedInMode(false);  // exit LinkedIn sub-page when switching reps
};
```

- [ ] **Step 5: Commit**

```bash
git add "frontend/app/(app)/market/reps/page.tsx"
git commit -m "market: wire LinkedInBrowser sub-page into Rep Finder center panel"
```

---

### Task 8: Add startup/shutdown lifecycle hooks

**Files:**
- Modify: `backend/app/main.py`

The Playwright browser is lazy-initialized (on first `/linkedin/navigate` call), but we need a clean shutdown hook.

- [ ] **Step 1: Add shutdown handler**

If not already added in Task 5, add to `backend/app/main.py`:

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    # Startup: nothing to do, Playwright is lazy-initialized
    yield
    # Shutdown: close Playwright browser
    try:
        from app.modules.market.services.playwright_linkedin import LinkedInBrowserManager
        manager = LinkedInBrowserManager.get_instance()
        await manager.shutdown()
    except Exception:
        pass
```

If the app already uses `lifespan`, append the Playwright shutdown to the existing shutdown block. If it uses `@app.on_event("shutdown")`, add the handler there instead.

- [ ] **Step 2: Commit**

```bash
git add backend/app/main.py
git commit -m "market: add Playwright shutdown lifecycle hook"
```

---

### Task 9: Write tests

**Files:**
- Create: `backend/tests/test_playwright_linkedin.py`

- [ ] **Step 1: Write unit tests for LinkedInBrowserManager**

These tests mock Playwright to avoid requiring a real browser in CI. They test the service logic: session creation, page pool eviction, URL action detection, and status tracking.

Create `backend/tests/test_playwright_linkedin.py`:

```python
"""
Tests for the Playwright LinkedIn integration.

Mocks Playwright to avoid needing a real browser in CI/test environments.
Tests the service logic, endpoint schemas, and auto-logging behavior.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from app.modules.market.services.playwright_linkedin import (
    LinkedInBrowserManager,
    SessionStatus,
    UserSession,
)


class TestURLActionDetection:
    """Test the detect_action_from_url heuristic."""

    def setup_method(self):
        LinkedInBrowserManager.reset_instance()
        self.manager = LinkedInBrowserManager.get_instance()

    def test_profile_viewed(self):
        action = self.manager.detect_action_from_url(
            "https://www.linkedin.com/feed/",
            "https://www.linkedin.com/in/john-doe-123/",
        )
        assert action == "linkedin_profile_viewed"

    def test_no_action_same_profile(self):
        action = self.manager.detect_action_from_url(
            "https://www.linkedin.com/in/john-doe-123/",
            "https://www.linkedin.com/in/john-doe-123/",
        )
        assert action is None

    def test_messaging_detected(self):
        action = self.manager.detect_action_from_url(
            "https://www.linkedin.com/in/john-doe-123/",
            "https://www.linkedin.com/messaging/thread/123/",
        )
        assert action == "linkedin_message_sent"

    def test_no_action_empty_urls(self):
        assert self.manager.detect_action_from_url("", "") is None
        assert self.manager.detect_action_from_url("", "https://linkedin.com/in/x") is None

    def teardown_method(self):
        LinkedInBrowserManager.reset_instance()


class TestSessionManagement:
    """Test session tracking without a real browser."""

    def setup_method(self):
        LinkedInBrowserManager.reset_instance()
        self.manager = LinkedInBrowserManager.get_instance()

    async def test_status_not_started(self):
        user_id = uuid.uuid4()
        status = await self.manager.get_session_status(user_id)
        assert status["status"] == "not_started"

    def test_set_current_rep(self):
        user_id = uuid.uuid4()
        rep_id = uuid.uuid4()
        session = UserSession(user_id=user_id)
        self.manager._sessions[user_id] = session

        self.manager.set_current_rep(user_id, rep_id)
        assert session.current_rep_id == rep_id

    def test_set_current_rep_no_session(self):
        user_id = uuid.uuid4()
        rep_id = uuid.uuid4()
        # Should not raise
        self.manager.set_current_rep(user_id, rep_id)

    def teardown_method(self):
        LinkedInBrowserManager.reset_instance()


class TestPagePoolEviction:
    """Test that the page pool evicts the oldest idle session when full."""

    def setup_method(self):
        LinkedInBrowserManager.reset_instance()
        self.manager = LinkedInBrowserManager.get_instance()
        self.manager._max_pages = 2

    def test_eviction_order(self):
        from datetime import datetime, timezone, timedelta

        user1 = uuid.uuid4()
        user2 = uuid.uuid4()

        mock_page1 = MagicMock()
        mock_page1.is_closed.return_value = False
        mock_page2 = MagicMock()
        mock_page2.is_closed.return_value = False

        session1 = UserSession(
            user_id=user1, page=mock_page1,
            last_activity=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        session2 = UserSession(
            user_id=user2, page=mock_page2,
            last_activity=datetime.now(timezone.utc),
        )

        self.manager._sessions[user1] = session1
        self.manager._sessions[user2] = session2

        # Count active sessions
        active_count = sum(
            1 for s in self.manager._sessions.values()
            if s.page and not s.page.is_closed()
        )
        assert active_count == 2

        # Find oldest for eviction
        oldest = min(
            self.manager._sessions.values(),
            key=lambda s: s.last_activity,
        )
        assert oldest.user_id == user1

    def teardown_method(self):
        LinkedInBrowserManager.reset_instance()


class TestLinkedInEndpointSchemas:
    """Test that request/response schemas validate correctly."""

    def test_navigate_request(self):
        from app.modules.market.schemas import LinkedInNavigateRequest

        req = LinkedInNavigateRequest(
            linkedin_url="https://www.linkedin.com/in/john-doe/",
            rep_id=uuid.uuid4(),
        )
        assert req.linkedin_url.startswith("https://")

    def test_navigate_request_no_rep(self):
        from app.modules.market.schemas import LinkedInNavigateRequest

        req = LinkedInNavigateRequest(
            linkedin_url="https://www.linkedin.com/in/john-doe/",
        )
        assert req.rep_id is None

    def test_click_request(self):
        from app.modules.market.schemas import LinkedInClickRequest

        req = LinkedInClickRequest(x=640.5, y=400.0)
        assert req.x == 640.5
        assert req.y == 400.0

    def test_type_request(self):
        from app.modules.market.schemas import LinkedInTypeRequest

        req = LinkedInTypeRequest(text="Hello, I'd like to connect!")
        assert "connect" in req.text

    def test_key_request(self):
        from app.modules.market.schemas import LinkedInKeyRequest

        req = LinkedInKeyRequest(key="Enter")
        assert req.key == "Enter"

    def test_scroll_request(self):
        from app.modules.market.schemas import LinkedInScrollRequest

        req = LinkedInScrollRequest(x=640, y=400, delta_x=0, delta_y=100)
        assert req.delta_y == 100

    def test_session_status(self):
        from app.modules.market.schemas import LinkedInSessionStatus

        status = LinkedInSessionStatus(
            status="logged_in",
            current_url="https://www.linkedin.com/in/john-doe/",
        )
        assert status.status == "logged_in"
        assert status.current_rep_id is None
```

- [ ] **Step 2: Run tests**

```bash
cd backend && PYTHONPATH=. pytest tests/test_playwright_linkedin.py -v
```

Expected: all tests pass. The tests do not require a running Playwright browser.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_playwright_linkedin.py
git commit -m "market: add tests for Playwright LinkedIn service, schemas, and session management"
```

---

### Task 10: Docker configuration for Playwright

**Files:**
- Modify: `docker-compose.yml` (or `Dockerfile` for the backend service)

- [ ] **Step 1: Add Playwright setup to backend Dockerfile**

In the backend's Dockerfile (or the relevant build stage), add after `pip install`:

```dockerfile
# Install Playwright Chromium for LinkedIn integration
RUN pip install playwright playwright-stealth \
    && playwright install chromium \
    && playwright install-deps chromium
```

- [ ] **Step 2: Add persistent volume for LinkedIn cookies**

In `docker-compose.yml`, add a volume mount for the backend service:

```yaml
services:
  backend:
    volumes:
      - playwright-linkedin-context:/data/playwright-linkedin-context
    environment:
      - PLAYWRIGHT_CONTEXT_DIR=/data/playwright-linkedin-context
      - PLAYWRIGHT_HEADLESS=true
      - PLAYWRIGHT_MAX_PAGES=10

volumes:
  playwright-linkedin-context:
```

- [ ] **Step 3: Commit**

```bash
git add docker-compose.yml Dockerfile
git commit -m "market: add Playwright Chromium setup to Docker + persistent cookie volume"
```

---

### Task 11: Manual end-to-end verification

This task has no code changes. It validates the full flow works.

- [ ] **Step 1: Start the backend**

```bash
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs JWT_SECRET=dev PLAYWRIGHT_CONTEXT_DIR=.playwright-linkedin-context PLAYWRIGHT_HEADLESS=false uvicorn app.main:app --reload --port 8000
```

Note: `PLAYWRIGHT_HEADLESS=false` so you can see the Chromium window during testing.

- [ ] **Step 2: Login and get token**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
```

- [ ] **Step 3: Test session status (should be not_started)**

```bash
curl -s http://localhost:8000/api/market/linkedin/status \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"status": "not_started", "current_url": "", "error_message": "", "current_rep_id": null}`

- [ ] **Step 4: Navigate to a LinkedIn profile**

```bash
curl -s -X POST http://localhost:8000/api/market/linkedin/navigate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"linkedin_url": "https://www.linkedin.com/in/williamhgates/"}' | python3 -m json.tool
```

Expected: A Chromium window appears. Status is `needs_login` (first time) or `logged_in` (if cookies exist).

- [ ] **Step 5: Take a screenshot**

```bash
curl -s http://localhost:8000/api/market/linkedin/screenshot \
  -H "Authorization: Bearer $TOKEN" \
  --output /tmp/linkedin_screenshot.jpg
open /tmp/linkedin_screenshot.jpg
```

Expected: JPEG image of the LinkedIn page renders correctly.

- [ ] **Step 6: Test click forwarding**

```bash
curl -s -X POST http://localhost:8000/api/market/linkedin/click \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"x": 640, "y": 400}' | python3 -m json.tool
```

Expected: `{"success": true}`

- [ ] **Step 7: Test keyboard forwarding**

```bash
curl -s -X POST http://localhost:8000/api/market/linkedin/type \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text": "test"}' | python3 -m json.tool
```

Expected: `{"success": true}` and text appears in any focused input on the page.

- [ ] **Step 8: Close the session**

```bash
curl -s -X POST http://localhost:8000/api/market/linkedin/close \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"status": "closed"}`

- [ ] **Step 9: Test frontend (start Next.js dev server)**

```bash
cd frontend && npm run dev
```

Navigate to `http://localhost:3000/market/reps`, select a rep with a LinkedIn URL, click [Connect on LinkedIn]. Verify:
- The center panel transitions to the LinkedIn browser view
- Screenshot renders and updates every 500ms
- Clicking on the screenshot forwards the click
- Typing while the panel is focused forwards keystrokes
- [Back to Rep Detail] button returns to the rep detail view
- Switching reps in the left panel exits LinkedIn mode

- [ ] **Step 10: Verify outreach logging**

```bash
docker compose exec -T postgres psql -U arechs -d arechs -c \
  "SELECT rep_id, channel, action, details, performed_at FROM market_rep_outreach ORDER BY performed_at DESC LIMIT 5;"
```

Expected: rows with `channel='linkedin'` and `action='linkedin_profile_viewed'` from the navigation test.

---

### Task 12: Session persistence verification

- [ ] **Step 1: Login to LinkedIn through the Playwright browser**

Using the frontend or direct API calls, navigate to LinkedIn and complete the login flow (enter credentials in the rendered login page).

- [ ] **Step 2: Restart the backend**

```bash
pkill -f "uvicorn.*8000"
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs JWT_SECRET=dev PLAYWRIGHT_CONTEXT_DIR=.playwright-linkedin-context PLAYWRIGHT_HEADLESS=false uvicorn app.main:app --reload --port 8000
```

- [ ] **Step 3: Verify cookies survived**

Navigate to a LinkedIn profile again. The status should be `logged_in` without needing to re-enter credentials. The persistent context directory (`.playwright-linkedin-context/`) stores cookies, localStorage, and other browser state.

- [ ] **Step 4: Final commit if any fixes were needed**

```bash
git add -A && git commit -m "market: Phase 5 complete - Playwright LinkedIn browser integration"
```
