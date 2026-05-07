"""Simplified WhatsApp Bridge. Ported from ContactSwift Baileys integration.

ARECHS simplification vs ContactSwift:
- No Capacitor/mobile layer
- No SQLite offline sync
- Session credentials stored in out_whatsapp_session table (JSONB)
- WebSocket QR delivery via FastAPI WebSocket endpoint
- Message matching against sales_contact phone numbers

Key flows:
1. Connect: generate QR via Baileys -> user scans -> store credentials
2. Send: send text/media to a contact's phone via Baileys
3. Receive: incoming messages matched to contacts, stored in out_whatsapp_message
4. Sync: on-demand history sync for a specific contact

NOTE: Baileys is a Node.js library. This service acts as a thin Python wrapper
that communicates with a small Node.js sidecar process via HTTP or subprocess.
The sidecar runs Baileys and exposes a simple REST API. This is necessary because
Baileys cannot run in Python.

Sidecar endpoints (to be implemented in Node.js):
  POST /connect       -> returns { qr_data: string, session_id: string }
  POST /disconnect    -> disconnects session
  POST /send          -> sends a message { jid, text, type }
  GET  /status        -> returns connection status
  GET  /messages/:jid -> returns messages for a JID

The WHATSAPP_SIDECAR_URL setting controls where this service finds the sidecar.
Default: http://localhost:3001
"""

import logging
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.outreach.models import (
    OutWhatsAppSession,
    OutWhatsAppMessage,
)

logger = logging.getLogger(__name__)

SIDECAR_URL = getattr(settings, "WHATSAPP_SIDECAR_URL", "http://localhost:3001")


class WhatsAppService:
    """Simplified WhatsApp service wrapping the Baileys Node.js sidecar.

    All actual WhatsApp protocol handling happens in the Node.js sidecar.
    This Python service handles:
    - Database persistence (sessions, messages)
    - Contact matching (phone -> sales_contact)
    - Exposing a clean API to the outreach router
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_status(self, user_id: uuid.UUID) -> dict:
        """Get WhatsApp connection status for the current user."""
        result = await self.db.execute(
            select(OutWhatsAppSession).where(
                OutWhatsAppSession.owner_id == user_id
            )
        )
        session = result.scalar_one_or_none()
        if not session:
            return {
                "status": "disconnected",
                "phone_number": None,
                "session_id": None,
                "connected_at": None,
            }
        return {
            "status": session.status,
            "phone_number": session.phone_number,
            "session_id": str(session.id),
            "connected_at": session.connected_at,
        }

    async def connect(
        self, user_id: uuid.UUID, org_node_id: uuid.UUID
    ) -> dict:
        """Start WhatsApp connection. Calls the Node.js sidecar to generate a QR code.

        Returns QR data that the frontend renders for the user to scan.
        """
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{SIDECAR_URL}/connect",
                    json={"user_id": str(user_id)},
                    timeout=30.0,
                )
            if resp.status_code != 200:
                return {
                    "error": f"Sidecar returned {resp.status_code}: {resp.text[:200]}",
                    "qr_data": None,
                    "session_id": None,
                }
            data = resp.json()
        except httpx.ConnectError:
            logger.warning(
                "WhatsApp sidecar not available at %s. "
                "Deploy the Node.js Baileys sidecar to enable WhatsApp.",
                SIDECAR_URL,
            )
            return {
                "error": (
                    "WhatsApp sidecar not running. "
                    "Deploy the Node.js Baileys sidecar at "
                    f"{SIDECAR_URL} to enable WhatsApp integration."
                ),
                "qr_data": None,
                "session_id": None,
            }
        except Exception as e:
            logger.error("WhatsApp connect error: %s", e)
            return {"error": str(e), "qr_data": None, "session_id": None}

        # Upsert session
        result = await self.db.execute(
            select(OutWhatsAppSession).where(
                OutWhatsAppSession.owner_id == user_id
            )
        )
        session = result.scalar_one_or_none()
        if not session:
            session = OutWhatsAppSession(
                org_node_id=org_node_id,
                owner_id=user_id,
                status="connecting",
            )
            self.db.add(session)
        else:
            session.status = "connecting"

        await self.db.commit()
        await self.db.refresh(session)

        return {
            "qr_data": data.get("qr_data"),
            "session_id": str(session.id),
            "error": None,
        }

    async def disconnect(self, user_id: uuid.UUID) -> dict:
        """Disconnect WhatsApp session."""
        result = await self.db.execute(
            select(OutWhatsAppSession).where(
                OutWhatsAppSession.owner_id == user_id
            )
        )
        session = result.scalar_one_or_none()
        if not session:
            return {"message": "No active session found"}

        try:
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{SIDECAR_URL}/disconnect",
                    json={"session_id": str(session.id)},
                    timeout=10.0,
                )
        except Exception as e:
            logger.warning("Error disconnecting sidecar session: %s", e)

        session.status = "disconnected"
        await self.db.commit()
        return {"message": "WhatsApp disconnected"}

    async def send_message(
        self,
        user_id: uuid.UUID,
        contact_id: uuid.UUID,
        message: str,
        message_type: str = "text",
    ) -> dict:
        """Send a WhatsApp message to a contact."""
        # Look up contact phone
        from app.modules.sales.models import SalesContact

        contact_result = await self.db.execute(
            select(SalesContact).where(SalesContact.id == contact_id)
        )
        contact = contact_result.scalar_one_or_none()
        if not contact or not contact.phone:
            return {"success": False, "error": "Contact has no phone number"}

        # Look up session
        session_result = await self.db.execute(
            select(OutWhatsAppSession).where(
                OutWhatsAppSession.owner_id == user_id,
                OutWhatsAppSession.status == "connected",
            )
        )
        session = session_result.scalar_one_or_none()
        if not session:
            return {"success": False, "error": "No active WhatsApp session"}

        # Clean phone number to JID format
        phone_clean = contact.phone.replace("+", "").replace("-", "").replace(" ", "")
        jid = f"{phone_clean}@s.whatsapp.net"

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{SIDECAR_URL}/send",
                    json={
                        "session_id": str(session.id),
                        "jid": jid,
                        "text": message,
                        "type": message_type,
                    },
                    timeout=30.0,
                )
            if resp.status_code != 200:
                return {
                    "success": False,
                    "error": f"Sidecar error: {resp.status_code}",
                }
            data = resp.json()
        except httpx.ConnectError:
            return {
                "success": False,
                "error": "WhatsApp sidecar not available",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

        # Store message
        wa_msg = OutWhatsAppMessage(
            session_id=session.id,
            contact_id=contact_id,
            remote_jid=jid,
            direction="sent",
            message_type=message_type,
            content=message,
            wa_message_id=data.get("wa_message_id"),
            wa_timestamp=datetime.now(timezone.utc),
        )
        self.db.add(wa_msg)
        await self.db.commit()

        return {
            "success": True,
            "wa_message_id": data.get("wa_message_id"),
        }

    async def get_messages(
        self,
        contact_id: uuid.UUID,
        page: int = 1,
        page_size: int = 50,
    ) -> list:
        """Get WhatsApp messages for a contact, ordered by timestamp."""
        offset = (page - 1) * page_size
        result = await self.db.execute(
            select(OutWhatsAppMessage)
            .where(OutWhatsAppMessage.contact_id == contact_id)
            .order_by(OutWhatsAppMessage.wa_timestamp.desc())
            .offset(offset)
            .limit(page_size)
        )
        messages = result.scalars().all()
        return [
            {
                "id": str(m.id),
                "session_id": str(m.session_id),
                "contact_id": str(m.contact_id) if m.contact_id else None,
                "remote_jid": m.remote_jid,
                "direction": m.direction,
                "message_type": m.message_type,
                "content": m.content,
                "media_url": m.media_url,
                "wa_message_id": m.wa_message_id,
                "wa_timestamp": m.wa_timestamp,
                "created_at": m.created_at,
            }
            for m in messages
        ]
