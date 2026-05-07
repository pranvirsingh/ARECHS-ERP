"""Gmail OAuth 2.0 integration + email sending. Ported from MPS Commercial.

Handles:
- OAuth authorization URL generation
- Token exchange (auth code -> access_token + refresh_token)
- Token refresh (automatic when expired, with retry on 401)
- Email sending via Gmail API with MIME construction
- Follow-up sending in existing threads (In-Reply-To threading)
- Template variable substitution: {{first_name}}, {{company_name}}, etc.
- Rate limiting: 10 emails/hour, configurable daily limit per account
"""

import re
import base64
import logging
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.outreach.models import OutEmailAccount, OutSendLog

logger = logging.getLogger(__name__)

# Google OAuth URLs
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


class RateLimitExceeded(Exception):
    """Raised when account hits hourly or daily send limit."""
    pass


class GmailService:
    """Gmail API service using OAuth tokens.
    Ported from MPS Commercial email_service.py GmailService class.
    Adapted: sync httpx -> async httpx, MPS models -> ARECHS OutEmailAccount.
    """

    HOURLY_LIMIT = 10       # Gmail recommends staying under this for new accounts
    DAILY_LIMIT_DEFAULT = 100

    def __init__(
        self,
        db: AsyncSession,
        account: OutEmailAccount,
    ):
        self.db = db
        self.account = account
        self.access_token = account.access_token
        self.refresh_token = account.refresh_token
        self.base_url = GMAIL_API_BASE

    # ------------------------------------------------------------------
    # Token refresh (ported from MPS GmailService._refresh_token_if_needed)
    # ------------------------------------------------------------------
    async def _refresh_token_if_needed(self, force: bool = False) -> bool:
        """Refresh access token if expired or about to expire (within 5 min).
        If force=True, refresh even if expiry hasn't been reached (for 401 retry).
        """
        if not self.refresh_token:
            return False

        needs_refresh = force or (
            self.account.token_expiry
            and self.account.token_expiry <= datetime.now(timezone.utc) + timedelta(minutes=5)
        )
        if not needs_refresh:
            return False

        async with httpx.AsyncClient() as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": self.refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=30.0,
            )

        if response.status_code == 200:
            tokens = response.json()
            self.access_token = tokens["access_token"]
            self.account.access_token = self.access_token
            self.account.token_expiry = datetime.now(timezone.utc) + timedelta(
                seconds=tokens.get("expires_in", 3600)
            )
            await self.db.commit()
            logger.info("Refreshed Gmail access token for %s", self.account.email)
            return True

        # Permanent failure modes — auto-deactivate the account so it stops
        # being polled every 5 minutes. Operator sees it inactive in the admin
        # UI and re-authorizes when they get to it.
        try:
            err_body = response.json()
        except Exception:
            err_body = {}
        err_code = (err_body or {}).get("error", "")
        permanent = response.status_code in (400, 401) and err_code in (
            "invalid_client",
            "invalid_grant",
            "unauthorized_client",
        )
        if permanent and self.account.is_active:
            self.account.is_active = False
            await self.db.commit()
            logger.warning(
                "Disabled %s — OAuth %s (%s). Re-authorize via /api/outreach/email-accounts/connect.",
                self.account.email, err_code, response.status_code,
            )
        else:
            logger.error(
                "Token refresh failed for %s: %s %s",
                self.account.email, response.status_code, err_code or response.text[:200],
            )
        return False

    # ------------------------------------------------------------------
    # Rate limiting (new for ARECHS, matches MPS 10/hour + daily limit)
    # ------------------------------------------------------------------
    async def check_rate_limit(self) -> None:
        """Check hourly and daily send limits. Raises RateLimitExceeded if over.

        Hourly: max 10 emails per hour per account.
        Daily: configurable per campaign (default 100).
        Counts are tracked on OutEmailAccount: daily_sent_count, hourly_sent_count.
        """
        now = datetime.now(timezone.utc)

        # Reset hourly counter if last reset was > 1 hour ago
        if (
            not self.account.last_hourly_reset
            or self.account.last_hourly_reset <= now - timedelta(hours=1)
        ):
            self.account.hourly_sent_count = 0
            self.account.last_hourly_reset = now
            await self.db.commit()

        # Reset daily counter if last reset was > 24 hours ago
        if (
            not self.account.last_daily_reset
            or self.account.last_daily_reset <= now - timedelta(hours=24)
        ):
            self.account.daily_sent_count = 0
            self.account.last_daily_reset = now
            await self.db.commit()

        if self.account.hourly_sent_count >= self.HOURLY_LIMIT:
            raise RateLimitExceeded(
                f"Hourly limit ({self.HOURLY_LIMIT}) reached for {self.account.email}"
            )

        daily_limit = self.DAILY_LIMIT_DEFAULT
        if self.account.daily_sent_count >= daily_limit:
            raise RateLimitExceeded(
                f"Daily limit ({daily_limit}) reached for {self.account.email}"
            )

    async def increment_send_count(self) -> None:
        """Increment hourly and daily send counters after a successful send."""
        self.account.hourly_sent_count = (self.account.hourly_sent_count or 0) + 1
        self.account.daily_sent_count = (self.account.daily_sent_count or 0) + 1
        self.account.last_used_at = datetime.now(timezone.utc)
        await self.db.commit()

    # ------------------------------------------------------------------
    # Email sending (ported from MPS GmailService.send_email_sync)
    # ------------------------------------------------------------------
    async def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        from_email: str | None = None,
        is_html: bool = False,
    ) -> dict:
        """Send an email via Gmail API.

        Constructs MIME message, base64-encodes, and POSTs to Gmail send endpoint.
        Retries once on 401 with a forced token refresh (matching MPS retry logic).
        """
        await self._refresh_token_if_needed()
        await self.check_rate_limit()

        # Build MIME message
        if is_html:
            message = MIMEMultipart("mixed")
            message.attach(MIMEText(body, "html"))
        else:
            message = MIMEText(body, "plain")

        message["to"] = to_email
        message["subject"] = subject
        if from_email:
            message["from"] = from_email

        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        # Send with retry on 401 (ported from MPS max_retries=2 pattern)
        for attempt in range(2):
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/users/me/messages/send",
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"raw": raw_message},
                    timeout=30.0,
                )

            if response.status_code in (200, 201):
                result = response.json()
                await self.increment_send_count()
                return {
                    "success": True,
                    "message_id": result.get("id"),
                    "thread_id": result.get("threadId"),
                    "to": to_email,
                    "subject": subject,
                }

            if response.status_code in (401, 403) and attempt == 0:
                logger.warning("Auth error %s, force-refreshing token...", response.status_code)
                await self._refresh_token_if_needed(force=True)
                continue

            return {
                "success": False,
                "error": f"Gmail API error: {response.status_code} - {response.text[:200]}",
                "to": to_email,
            }

        return {"success": False, "error": "Failed after all retry attempts", "to": to_email}

    # ------------------------------------------------------------------
    # Thread reply (ported from MPS GmailService.send_reply_in_thread)
    # ------------------------------------------------------------------
    async def send_reply_in_thread(
        self,
        to_email: str,
        subject: str,
        body: str,
        thread_id: str,
        in_reply_to_message_id: str,
        from_email: str | None = None,
        is_html: bool = False,
    ) -> dict:
        """Send a follow-up email in an existing Gmail thread.
        Uses In-Reply-To and References headers for proper threading.
        """
        await self._refresh_token_if_needed()
        await self.check_rate_limit()

        if is_html:
            message = MIMEMultipart("mixed")
            message.attach(MIMEText(body, "html"))
        else:
            message = MIMEText(body, "plain")

        message["to"] = to_email
        message["subject"] = subject
        if from_email:
            message["from"] = from_email
        message["In-Reply-To"] = in_reply_to_message_id
        message["References"] = in_reply_to_message_id

        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        for attempt in range(2):
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/users/me/messages/send",
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"raw": raw_message, "threadId": thread_id},
                    timeout=30.0,
                )

            if response.status_code in (200, 201):
                result = response.json()
                await self.increment_send_count()
                return {
                    "success": True,
                    "message_id": result.get("id"),
                    "thread_id": result.get("threadId"),
                    "to": to_email,
                }

            if response.status_code in (401, 403) and attempt == 0:
                await self._refresh_token_if_needed(force=True)
                continue

            return {
                "success": False,
                "error": f"Gmail API error: {response.status_code} - {response.text[:200]}",
                "to": to_email,
            }

        return {"success": False, "error": "Failed after all retry attempts", "to": to_email}


class EmailTemplateEngine:
    """Template variable substitution engine.
    Ported from MPS Commercial EmailTemplateEngine.
    """

    @staticmethod
    def substitute_variables(template: str, variables: dict[str, str]) -> str:
        """Replace {{variable}} placeholders with values.

        Example:
            template = "Hi {{first_name}}, welcome to {{company_name}}!"
            variables = {"first_name": "John", "company_name": "Acme Corp"}
            result = "Hi John, welcome to Acme Corp!"
        """
        result = template
        for var_name, var_value in variables.items():
            if var_value is None:
                var_value = ""
            pattern = r"\{\{" + re.escape(var_name) + r"\}\}"
            result = re.sub(pattern, str(var_value), result)

        remaining = re.findall(r"\{\{(\w+)\}\}", result)
        if remaining:
            logger.warning("Unsubstituted template variables: %s", remaining)

        return result

    @staticmethod
    def get_available_variables() -> list[str]:
        return [
            "first_name", "last_name", "company_name", "product_name",
            "your_name", "your_title", "your_company", "custom_message",
        ]

    @staticmethod
    def validate_template(template: str) -> dict:
        """Validate template and return analysis."""
        variables = re.findall(r"\{\{(\w+)\}\}", template)
        unique = list(set(variables))
        available = EmailTemplateEngine.get_available_variables()
        invalid = [v for v in unique if v not in available]
        return {
            "valid": len(invalid) == 0,
            "variables_found": unique,
            "invalid_variables": invalid,
            "variable_count": len(variables),
        }


# ------------------------------------------------------------------
# OAuth helper functions (used by outreach router)
# ------------------------------------------------------------------
async def generate_auth_url(user_email: str | None = None, login_hint: str | None = None) -> str:
    """Generate Google OAuth consent URL for popup flow.
    Ported from MPS gmail_oauth.py get_auth_url().
    """
    if not settings.GOOGLE_CLIENT_ID or settings.GOOGLE_CLIENT_ID == "not_configured":
        raise ValueError("Gmail integration requires Google OAuth setup")

    scope = " ".join(GMAIL_SCOPES)
    state = urllib.parse.quote(user_email or "")

    auth_url = (
        f"{GOOGLE_AUTH_URL}?"
        f"client_id={settings.GOOGLE_CLIENT_ID}&"
        f"redirect_uri={settings.GOOGLE_REDIRECT_URI}&"
        f"response_type=code&"
        f"scope={scope}&"
        f"access_type=offline&"
        f"prompt=consent&"
        f"state={state}"
    )
    if login_hint:
        auth_url += f"&login_hint={urllib.parse.quote(login_hint)}"

    return auth_url


async def exchange_code_for_tokens(code: str) -> dict:
    """Exchange authorization code for OAuth tokens.
    Ported from MPS gmail_oauth.py oauth_callback().
    """
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise ValueError(f"Token exchange failed: {token_resp.text}")

        tokens = token_resp.json()

        # Fetch user profile
        userinfo_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        if userinfo_resp.status_code != 200:
            raise ValueError(f"User info fetch failed: {userinfo_resp.text}")

        userinfo = userinfo_resp.json()

    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token", ""),
        "expires_in": tokens.get("expires_in", 3600),
        "email": userinfo["email"],
        "name": userinfo.get("name", ""),
        "google_user_id": userinfo.get("id", ""),
        "profile_picture": userinfo.get("picture", ""),
    }
