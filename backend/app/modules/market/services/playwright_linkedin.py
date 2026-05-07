"""
Playwright-based LinkedIn browser service.

Singleton browser with persistent context (LinkedIn cookies survive restarts).
Per-user page pool for concurrent access (max PLAYWRIGHT_MAX_PAGES).
Screenshot-based streaming: frontend polls GET /screenshot at 500ms intervals.
Input forwarding: frontend sends click(x,y) and type(text) to the backend.

Playwright dependency is optional -- if not installed, all methods return
graceful error responses instead of crashing.
"""

import asyncio
import logging
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Check if playwright is available at import time
_PLAYWRIGHT_AVAILABLE = False
try:
    from playwright.async_api import async_playwright  # noqa: F401
    _PLAYWRIGHT_AVAILABLE = True
except ImportError:
    logger.warning(
        "playwright is not installed. LinkedIn browser integration will be unavailable. "
        "Install with: pip install playwright && playwright install chromium"
    )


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
    page: object = None  # playwright.async_api.Page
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
        await manager.navigate(user_id, "https://linkedin.com/in/someone")
        screenshot_bytes = await manager.screenshot(user_id)
        await manager.click(user_id, x, y)
        await manager.type_text(user_id, text)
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
            os.path.join(
                os.path.dirname(__file__),
                "../../../../.playwright-linkedin-context",
            ),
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

        if not _PLAYWRIGHT_AVAILABLE:
            raise RuntimeError(
                "Playwright is not installed. Install with: "
                "pip install playwright && playwright install chromium"
            )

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

                # Launch persistent context -- cookies, localStorage, etc. survive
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
            await self.close_page(oldest.user_id)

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
            await page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=15000,
            )
            current = page.url

            if "/feed" in current and "login" not in current and "authwall" not in current:
                session.status = SessionStatus.LOGGED_IN
                logger.info("LinkedIn session active for user %s (cookies valid)", user_id)
            else:
                session.status = SessionStatus.NEEDS_LOGIN
                # Navigate to login page so user can enter credentials
                await page.goto(
                    "https://www.linkedin.com/login",
                    wait_until="domcontentloaded",
                    timeout=15000,
                )
                logger.info("LinkedIn login required for user %s", user_id)

            session.current_url = page.url

        except Exception as e:
            session.status = SessionStatus.ERROR
            session.error_message = str(e)
            logger.error("Failed to create LinkedIn page for user %s: %s", user_id, e)

        return session

    async def close_page(self, user_id: uuid.UUID):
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

    async def navigate(
        self, user_id: uuid.UUID, url: str
    ) -> SessionStatus:
        """
        Navigate the user's page to a LinkedIn URL.
        Returns the session status after navigation.
        """
        session = await self.get_or_create_session(user_id)
        if session.status == SessionStatus.ERROR:
            return session.status

        # Validate URL is actually LinkedIn
        if not url.startswith("https://www.linkedin.com/") and not url.startswith("https://linkedin.com/"):
            session.status = SessionStatus.ERROR
            session.error_message = f"Invalid LinkedIn URL: {url}"
            return session.status

        try:
            session.status = SessionStatus.NAVIGATING
            await session.page.goto(url, wait_until="domcontentloaded", timeout=20000)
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
            logger.error("Navigation failed for user %s to %s: %s", user_id, url, e)

        return session.status

    # -----------------------------------------------------------------------
    # Screenshot
    # -----------------------------------------------------------------------

    async def screenshot(self, user_id: uuid.UUID) -> Optional[bytes]:
        """
        Take a JPEG screenshot of the user's current page.
        Returns raw JPEG bytes, or None if no active session.
        """
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return None

        try:
            data = await session.page.screenshot(
                type="jpeg",
                quality=self._screenshot_quality,
                full_page=False,
            )
            session.last_activity = datetime.now(timezone.utc)
            # Update URL in case user clicked links
            session.current_url = session.page.url
            return data
        except Exception as e:
            logger.error("Screenshot failed for user %s: %s", user_id, e)
            return None

    # -----------------------------------------------------------------------
    # Input forwarding
    # -----------------------------------------------------------------------

    async def click(self, user_id: uuid.UUID, x: float, y: float) -> bool:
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

    async def type_text(self, user_id: uuid.UUID, text: str) -> bool:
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

    async def key_press(self, user_id: uuid.UUID, key: str) -> bool:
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

    async def scroll(self, user_id: uuid.UUID, delta_y: float) -> bool:
        """Forward a scroll event with delta_y."""
        session = self._sessions.get(user_id)
        if not session or not session.page or session.page.is_closed():
            return False

        try:
            await session.page.mouse.wheel(0, delta_y)
            session.last_activity = datetime.now(timezone.utc)
            return True
        except Exception as e:
            logger.error("Scroll forwarding failed for user %s: %s", user_id, e)
            return False

    # -----------------------------------------------------------------------
    # Status
    # -----------------------------------------------------------------------

    async def get_status(self, user_id: uuid.UUID) -> dict:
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

        # Connection page
        if "connectionOf" in current_url or "connect" in current_url.lower():
            return "linkedin_connect_sent"

        # Messaging
        if "/messaging/" in current_url and "/messaging/" not in previous_url:
            return "linkedin_message_sent"

        return None
