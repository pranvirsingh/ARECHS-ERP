"""Reply polling and classification. Ported from MPS Commercial.

Polls Gmail API for new messages in tracked threads.
Classifies replies: bounce, auto_reply_left, human_reply.
Extracts alternate contacts from auto-replies.
Updates out_send_log and creates out_reply records.
"""

import re
import base64
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.models import (
    OutEmailAccount,
    OutSendLog,
    OutReply,
    OutCampaign,
    MessageDirection,
)

logger = logging.getLogger(__name__)


# ============================================================
# Reply Classifier (ported from MPS reply_classifier.py)
# ============================================================

EMAIL_REGEX = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Patterns marking the start of quoted/forwarded text (strip before classifying)
QUOTE_START_PATTERNS = [
    re.compile(r"^-{3,}\s*Original Message\s*-{3,}", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^-{3,}\s*Forwarded message\s*-{3,}", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^_{10,}", re.MULTILINE),
    re.compile(r"^On .{10,80} wrote:\s*$", re.MULTILINE),
    re.compile(r"^From:\s+\S+@\S+", re.MULTILINE),
    re.compile(r"^>{1,2}\s", re.MULTILINE),
]

SYSTEM_EMAIL_PREFIXES = {
    "mailer-daemon", "postmaster", "noreply", "no-reply",
    "donotreply", "do-not-reply", "bounce", "mail-daemon",
    "auto", "daemon", "administrator",
}

# --- Bounce detection ---
BOUNCE_FROM_PATTERNS = {"mailer-daemon", "postmaster", "mail-daemon"}

BOUNCE_SUBJECT_PATTERNS = [
    re.compile(r"delivery status notification", re.IGNORECASE),
    re.compile(r"undeliverable", re.IGNORECASE),
    re.compile(r"mail delivery failed", re.IGNORECASE),
    re.compile(r"returned mail", re.IGNORECASE),
    re.compile(r"failure notice", re.IGNORECASE),
    re.compile(r"delivery failure", re.IGNORECASE),
    re.compile(r"undelivered mail", re.IGNORECASE),
]

BOUNCE_BODY_PATTERNS = [
    re.compile(r"\b5[0-5]\d\b"),
    re.compile(r"550\s", re.IGNORECASE),
    re.compile(r"553\s", re.IGNORECASE),
    re.compile(r"mailbox not found", re.IGNORECASE),
    re.compile(r"user unknown", re.IGNORECASE),
    re.compile(r"does not exist", re.IGNORECASE),
    re.compile(r"address rejected", re.IGNORECASE),
    re.compile(r"permanent failure", re.IGNORECASE),
]

# --- Left-company / auto-reply ---
LEFT_COMPANY_PATTERNS = [
    re.compile(r"no longer with", re.IGNORECASE),
    re.compile(r"has left", re.IGNORECASE),
    re.compile(r"is no longer at", re.IGNORECASE),
    re.compile(r"is no longer employed", re.IGNORECASE),
    re.compile(r"no longer (works?|employed)", re.IGNORECASE),
    re.compile(r"has (departed|moved on|transitioned)", re.IGNORECASE),
    re.compile(r"left the (company|organization|firm)", re.IGNORECASE),
]

REDIRECT_PATTERNS = [
    re.compile(r"please contact", re.IGNORECASE),
    re.compile(r"reach out to", re.IGNORECASE),
    re.compile(r"please (email|reach|direct)", re.IGNORECASE),
    re.compile(r"you (can|may) (contact|reach|email)", re.IGNORECASE),
    re.compile(r"forward.{0,20}to", re.IGNORECASE),
]

# --- Bounce recipient extraction ---
BOUNCED_RECIPIENT_PATTERNS = [
    re.compile(r"wasn['\u2019]t delivered to\s+(\S+@\S+)", re.IGNORECASE),
    re.compile(r"could not be delivered to\s+(\S+@\S+)", re.IGNORECASE),
    re.compile(r"not delivered to\s+(\S+@\S+)", re.IGNORECASE),
    re.compile(
        r"Delivery has failed to these recipients.*?[\n\r]+\s*(\S+@\S+)",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(r"Address not found.*?(\S+@\S+)", re.IGNORECASE | re.DOTALL),
    re.compile(r"RCPT TO:\s*<?(\S+@\S+?)>?", re.IGNORECASE),
    re.compile(r"Original-Recipient:\s*(?:rfc822;)?\s*(\S+@\S+)", re.IGNORECASE),
    re.compile(r"Final-Recipient:\s*(?:rfc822;)?\s*(\S+@\S+)", re.IGNORECASE),
]

BOUNCE_REASON_PATTERNS = [
    re.compile(r"(5[0-5]\d[\s.]+\d\.\d\.\d+\s+.{10,80})", re.IGNORECASE),
    re.compile(r"(5[0-5]\d\s+\S.{10,80})", re.IGNORECASE),
    re.compile(
        r"Remote server returned[:\s]+['\"]?(.*?)['\"]?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    re.compile(r"Diagnostic-Code:\s*(?:smtp;)?\s*(.{10,120})", re.IGNORECASE),
]

# --- Contact extraction patterns ---
CONTACT_WITH_CONTEXT = re.compile(
    r"(?:please\s+)?contact\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+<?(\S+@\S+?)>?\s+for\s+(?:any\s+)?(.+?)(?:\.\s|\.$)",
    re.IGNORECASE | re.DOTALL,
)
REACH_OUT_PATTERN = re.compile(
    r"reach\s+out\s+to\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+(?:at\s+|<?)([\w.+-]+@[\w-]+(?:\.[\w-]+)+)>?",
    re.IGNORECASE,
)
NAME_EMAIL_PATTERN = re.compile(
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+[<(]([\w.+-]+@[\w-]+(?:\.[\w-]+)+)[>)]"
)


def strip_quoted_text(body_text: str) -> str:
    """Strip quoted/forwarded email text. Returns only the fresh reply."""
    if not body_text:
        return ""
    earliest_pos = len(body_text)
    for pattern in QUOTE_START_PATTERNS:
        match = pattern.search(body_text)
        if match and match.start() < earliest_pos:
            earliest_pos = match.start()
    return body_text[:earliest_pos].strip()


def extract_bounced_recipient(body_text: str, headers: dict | None = None) -> str | None:
    """Extract the bounced recipient email from a bounce notification."""
    if headers:
        failed = headers.get("x-failed-recipients", "")
        if failed and "@" in failed:
            m = EMAIL_REGEX.search(failed)
            if m:
                return m.group(0).lower().strip()

    if not body_text:
        return None

    for pattern in BOUNCED_RECIPIENT_PATTERNS:
        match = pattern.search(body_text)
        if match:
            candidate = match.group(1).strip().strip("<>").lower()
            if EMAIL_REGEX.match(candidate):
                local = candidate.split("@")[0]
                if not any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
                    return candidate

    for addr in EMAIL_REGEX.findall(body_text):
        local = addr.lower().split("@")[0]
        if not any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
            return addr.lower()

    return None


def extract_bounce_reason(body_text: str) -> str | None:
    """Extract SMTP error reason from bounce body."""
    if not body_text:
        return None
    for pattern in BOUNCE_REASON_PATTERNS:
        match = pattern.search(body_text)
        if match:
            reason = match.group(1).strip().rstrip(".,;:")
            return reason[:200] + "..." if len(reason) > 200 else reason
    return None


def extract_all_contacts(
    body_text: str, from_email: str = "", recipient_email: str = ""
) -> list[dict]:
    """Extract all alternate contacts from a reply body with names and context."""
    if not body_text:
        return []
    from_email = from_email.lower().strip()
    recipient_email = recipient_email.lower().strip()
    seen: set[str] = set()
    contacts: list[dict] = []

    for match in CONTACT_WITH_CONTEXT.finditer(body_text):
        name = match.group(1).strip()
        email_addr = match.group(2).strip().lower().rstrip(">")
        context = match.group(3).strip()
        local = email_addr.split("@")[0]
        if email_addr in seen or any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
            continue
        if email_addr in (from_email, recipient_email):
            continue
        seen.add(email_addr)
        contacts.append({"email": email_addr, "name": name, "context": context})

    for match in REACH_OUT_PATTERN.finditer(body_text):
        name = match.group(1).strip()
        email_addr = match.group(2).strip().lower()
        if email_addr in seen or email_addr in (from_email, recipient_email):
            continue
        seen.add(email_addr)
        contacts.append({"email": email_addr, "name": name, "context": ""})

    for match in NAME_EMAIL_PATTERN.finditer(body_text):
        name = match.group(1).strip()
        email_addr = match.group(2).strip().lower()
        if email_addr in seen or email_addr in (from_email, recipient_email):
            continue
        seen.add(email_addr)
        contacts.append({"email": email_addr, "name": name, "context": ""})

    for addr in EMAIL_REGEX.findall(body_text):
        addr_lower = addr.lower()
        local = addr_lower.split("@")[0]
        if addr_lower in seen or any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
            continue
        if addr_lower in (from_email, recipient_email):
            continue
        seen.add(addr_lower)
        contacts.append({"email": addr_lower, "name": "", "context": ""})

    return contacts


@dataclass
class ClassificationResult:
    classification: str  # "bounce", "auto_reply_left", "human_reply"
    extracted_email: str | None = None
    extracted_name: str | None = None
    extracted_contacts: list | None = None
    bounce_reason: str | None = None


class ReplyClassifier:
    """Classifies email replies. Ported from MPS reply_classifier.py.

    Priority chain:
    1. Bounce: mailer-daemon/postmaster sender, delivery failure subjects, SMTP 5xx codes
    2. Bounce (secondary): recipient email in body + bounce subject/body signals
    3. Auto-reply left: "no longer with" / "has left" patterns + contact extraction
    4. Redirect: different email in body + redirect language
    5. Default: human_reply
    """

    @staticmethod
    def classify(
        from_email: str, subject: str, body_text: str, recipient_email: str = ""
    ) -> ClassificationResult:
        from_email = (from_email or "").lower().strip()
        subject = subject or ""
        body_text = body_text or ""
        recipient_email = (recipient_email or "").lower().strip()

        # --- BOUNCE ---
        from_local = from_email.split("@")[0] if "@" in from_email else from_email
        if from_local in BOUNCE_FROM_PATTERNS:
            return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        for p in BOUNCE_SUBJECT_PATTERNS:
            if p.search(subject):
                return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        for p in BOUNCE_BODY_PATTERNS:
            if p.search(body_text):
                return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        # Secondary bounce: recipient email in body + bounce signals
        if recipient_email and recipient_email in body_text.lower():
            has_bounce_subj = any(p.search(subject) for p in BOUNCE_SUBJECT_PATTERNS)
            has_bounce_body = any(p.search(body_text) for p in BOUNCE_BODY_PATTERNS)
            if has_bounce_subj or has_bounce_body:
                return ClassificationResult(
                    "bounce", bounce_reason=extract_bounce_reason(body_text)
                )

        # --- LEFT / REFERRED ---
        fresh_text = strip_quoted_text(body_text)
        combined = f"{subject} {fresh_text}"

        has_left = any(p.search(combined) for p in LEFT_COMPANY_PATTERNS)
        if has_left:
            all_contacts = extract_all_contacts(
                fresh_text, from_email=from_email, recipient_email=recipient_email
            )
            return ClassificationResult(
                "auto_reply_left",
                extracted_email=all_contacts[0]["email"] if all_contacts else None,
                extracted_name=all_contacts[0]["name"] if all_contacts else None,
                extracted_contacts=all_contacts or None,
            )

        # Check for redirect: different email in body + redirect language
        other_emails = [
            addr.lower()
            for addr in EMAIL_REGEX.findall(fresh_text)
            if addr.lower() not in (from_email, recipient_email)
            and not any(
                addr.lower().split("@")[0].startswith(p) for p in SYSTEM_EMAIL_PREFIXES
            )
        ]
        if other_emails:
            has_redirect = any(p.search(combined) for p in REDIRECT_PATTERNS)
            if has_redirect:
                all_contacts = extract_all_contacts(
                    fresh_text, from_email=from_email, recipient_email=recipient_email
                )
                return ClassificationResult(
                    "auto_reply_left",
                    extracted_email=(
                        all_contacts[0]["email"] if all_contacts else other_emails[0]
                    ),
                    extracted_name=all_contacts[0]["name"] if all_contacts else None,
                    extracted_contacts=all_contacts or None,
                )

        return ClassificationResult("human_reply")


# ============================================================
# Gmail Reply Polling Service (ported from MPS GmailReplyService)
# ============================================================


class ReplyPollingService:
    """Polls Gmail threads for new replies and classifies them.
    Ported from MPS GmailReplyService, adapted to async + ARECHS models.
    """

    def __init__(self, db: AsyncSession, account: OutEmailAccount):
        self.db = db
        self.account = account
        self.access_token = account.access_token
        self.base_url = "https://gmail.googleapis.com/gmail/v1"

    async def _refresh_if_needed(self) -> None:
        """Delegate to GmailService refresh logic."""
        from app.modules.outreach.gmail_service import GmailService

        svc = GmailService(self.db, self.account)
        await svc._refresh_token_if_needed()
        self.access_token = self.account.access_token

    async def check_for_replies(self, since_days: int = 7) -> int:
        """Check all tracked threads for this account for new replies."""
        await self._refresh_if_needed()
        since_date = datetime.now(timezone.utc) - timedelta(days=since_days)

        # Get sent logs for this account's campaigns
        result = await self.db.execute(
            select(OutSendLog)
            .join(OutCampaign, OutSendLog.campaign_id == OutCampaign.id)
            .where(
                OutSendLog.message_id.isnot(None),
                OutSendLog.thread_id.isnot(None),
                OutSendLog.status.in_(["sent", "bounced"]),
                OutSendLog.sent_at >= since_date,
                OutCampaign.sender_email_id == self.account.id,
            )
        )
        sent_logs = list(result.scalars().all())

        if not sent_logs:
            return 0

        thread_ids = list({log.thread_id for log in sent_logs})
        replies_found = 0

        for thread_id in thread_ids:
            try:
                count = await self._check_thread(thread_id)
                replies_found += count
            except Exception as e:
                logger.error("Error checking thread %s: %s", thread_id, e)

        return replies_found

    async def _check_thread(self, thread_id: str) -> int:
        """Check a single thread for new messages. Returns count of new replies."""
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.base_url}/users/me/threads/{thread_id}",
                headers={"Authorization": f"Bearer {self.access_token}"},
                timeout=30.0,
            )
        if resp.status_code != 200:
            return 0

        messages = resp.json().get("messages", [])
        if len(messages) <= 1:
            return 0

        send_log_result = await self.db.execute(
            select(OutSendLog).where(OutSendLog.thread_id == thread_id)
        )
        send_log = send_log_result.scalar_one_or_none()
        if not send_log:
            return 0

        replies_found = 0
        for msg_data in messages[1:]:
            msg_id = msg_data.get("id")
            existing = await self.db.execute(
                select(OutReply).where(OutReply.message_id == msg_id)
            )
            if existing.scalar_one_or_none():
                continue

            parsed = self._parse_message(msg_data)
            if parsed:
                await self._store_reply(send_log, parsed)
                replies_found += 1

        return replies_found

    def _parse_message(self, message_data: dict) -> dict | None:
        """Parse Gmail message and extract headers + body.
        Ported from MPS GmailReplyService._parse_gmail_message().
        """
        try:
            payload = message_data.get("payload", {})
            headers = {
                h["name"].lower(): h["value"] for h in payload.get("headers", [])
            }
            from_raw = headers.get("from", "")
            from_email = (
                from_raw.split("<")[1].split(">")[0] if "<" in from_raw else from_raw
            )
            to_raw = headers.get("to", "")
            to_email = (
                to_raw.split("<")[1].split(">")[0] if "<" in to_raw else to_raw
            )

            body_text, body_html = "", ""

            def extract(part: dict) -> None:
                nonlocal body_text, body_html
                if "parts" in part:
                    for sub in part["parts"]:
                        extract(sub)
                else:
                    data = part.get("body", {}).get("data", "")
                    if data:
                        decoded = base64.urlsafe_b64decode(data).decode(
                            "utf-8", errors="ignore"
                        )
                        if part.get("mimeType") == "text/plain":
                            body_text = decoded
                        elif part.get("mimeType") == "text/html":
                            body_html = decoded

            extract(payload)

            received_at = datetime.now(timezone.utc)
            if "date" in headers:
                try:
                    from email.utils import parsedate_to_datetime

                    parsed = parsedate_to_datetime(headers["date"])
                    # parsedate_to_datetime can return naive if header lacks
                    # a timezone offset; force UTC so all column writes line
                    # up with DateTime(timezone=True) on the model.
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    received_at = parsed.astimezone(timezone.utc)
                except Exception:
                    pass

            return {
                "message_id": message_data["id"],
                "thread_id": message_data.get("threadId"),
                "from_email": from_email,
                "to_email": to_email,
                "subject": headers.get("subject"),
                "body_text": body_text,
                "body_html": body_html,
                "received_at": received_at,
            }
        except Exception as e:
            logger.error("Error parsing message: %s", e)
            return None

    async def _store_reply(self, send_log: OutSendLog, reply: dict) -> None:
        """Store reply and classify. Ported from MPS GmailReplyService._store_reply()."""
        classification = ReplyClassifier.classify(
            from_email=reply["from_email"] or "",
            subject=reply["subject"] or "",
            body_text=reply["body_text"] or "",
            recipient_email=send_log.recipient_email or "",
        )

        # Store reply content on send log (first reply only)
        if not send_log.reply_content:
            send_log.reply_content = reply["body_text"] or reply["body_html"]
        send_log.reply_classification = classification.classification

        # Create OutReply record
        out_reply = OutReply(
            send_log_id=send_log.id,
            message_id=reply["message_id"],
            thread_id=reply["thread_id"],
            in_reply_to=send_log.message_id,
            direction=MessageDirection.RECEIVED,
            from_email=reply["from_email"],
            to_email=reply["to_email"],
            subject=reply["subject"],
            body=reply["body_text"],
            html_body=reply["body_html"],
            received_at=reply["received_at"],
        )
        self.db.add(out_reply)

        # --- BOUNCE ---
        if classification.classification == "bounce":
            send_log.status = "bounced"
            if classification.bounce_reason:
                send_log.error_message = classification.bounce_reason
            campaign = await self._get_campaign(send_log.campaign_id)
            if campaign:
                campaign.total_bounced = (campaign.total_bounced or 0) + 1
            await self.db.commit()
            return

        # --- AUTO_REPLY_LEFT ---
        if classification.classification == "auto_reply_left":
            send_log.replied_at = reply["received_at"]
            send_log.extracted_email = classification.extracted_email
            send_log.extracted_name = classification.extracted_name
            send_log.extracted_contacts = classification.extracted_contacts
            await self.db.commit()
            return

        # --- HUMAN REPLY ---
        send_log.replied_at = reply["received_at"]
        campaign = await self._get_campaign(send_log.campaign_id)
        if campaign:
            campaign.total_replied = (campaign.total_replied or 0) + 1
        await self.db.commit()

    async def _get_campaign(self, campaign_id) -> OutCampaign | None:
        if not campaign_id:
            return None
        result = await self.db.execute(
            select(OutCampaign).where(OutCampaign.id == campaign_id)
        )
        return result.scalar_one_or_none()
