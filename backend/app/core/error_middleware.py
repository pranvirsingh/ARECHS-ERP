import asyncio
import logging
import traceback
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.database import async_session
from app.core.models.error_log import ErrorLog
from app.core.security import decode_token
from app.core.services.email_service import send_error_alert

logger = logging.getLogger(__name__)


def _extract_module_from_path(path: str) -> str:
    """Extract the module name from the request path.

    /api/operations/dispatch -> 'operations'
    /api/auth/login -> 'auth'
    /health -> 'core'
    """
    parts = path.strip("/").split("/")
    if len(parts) >= 2 and parts[0] == "api":
        return parts[1]
    return "core"


def _extract_user_id_from_request(request: Request) -> uuid.UUID | None:
    """Try to extract user_id from the Authorization header JWT."""
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:]
    payload = decode_token(token)
    if payload and payload.get("sub"):
        try:
            return uuid.UUID(payload["sub"])
        except (ValueError, TypeError):
            return None
    return None


class ErrorLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            response = await call_next(request)
            return response
        except Exception as exc:
            error_id = uuid.uuid4()
            module = _extract_module_from_path(request.url.path)
            error_type = type(exc).__name__
            error_message = str(exc)
            tb = traceback.format_exc()
            user_id = _extract_user_id_from_request(request)
            ip_address = request.client.host if request.client else None
            user_agent = request.headers.get("user-agent", "")[:500]

            # Log to stderr immediately
            logger.error(
                "Unhandled exception [%s] in %s %s: %s",
                error_id,
                request.method,
                request.url.path,
                error_message,
                exc_info=True,
            )

            # Store in ErrorLog table
            try:
                async with async_session() as db:
                    error_log = ErrorLog(
                        id=error_id,
                        module=module,
                        endpoint=str(request.url.path),
                        method=request.method,
                        error_type=error_type,
                        error_message=error_message,
                        traceback=tb,
                        user_id=user_id,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        email_sent=False,
                    )
                    db.add(error_log)
                    await db.commit()

                    # Send email alert asynchronously (fire and forget)
                    asyncio.create_task(
                        _send_alert_and_update(
                            error_id=error_id,
                            module=module,
                            endpoint=str(request.url.path),
                            error_type=error_type,
                            error_message=error_message,
                        )
                    )
            except Exception:
                logger.exception("Failed to store error log for [%s]", error_id)

            return JSONResponse(
                status_code=500,
                content={
                    "detail": "Internal server error",
                    "error_id": str(error_id),
                },
            )


async def _send_alert_and_update(
    error_id: uuid.UUID,
    module: str,
    endpoint: str,
    error_type: str,
    error_message: str,
) -> None:
    """Send the alert email and update the error_log row's email_sent flag."""
    try:
        sent = await send_error_alert(
            error_id=str(error_id),
            module=module,
            endpoint=endpoint,
            error_type=error_type,
            error_message=error_message,
        )
        if sent:
            async with async_session() as db:
                from sqlalchemy import update
                await db.execute(
                    update(ErrorLog)
                    .where(ErrorLog.id == error_id)
                    .values(email_sent=True)
                )
                await db.commit()
    except Exception:
        logger.exception("Failed to send error alert email for [%s]", error_id)
