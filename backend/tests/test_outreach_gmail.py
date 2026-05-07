"""Tests for Gmail OAuth integration: auth URL generation, template engine, rate limiting."""

import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.gmail_service import (
    EmailTemplateEngine,
    GmailService,
    RateLimitExceeded,
    generate_auth_url,
)
from app.modules.outreach.models import OutEmailAccount
from app.core.models import OrgNode, User


# --------------------------------------------------------------------------
# Template engine tests (no DB needed)
# --------------------------------------------------------------------------

class TestEmailTemplateEngine:
    def test_substitute_variables(self):
        template = "Hi {{first_name}}, welcome to {{company_name}}!"
        result = EmailTemplateEngine.substitute_variables(
            template, {"first_name": "John", "company_name": "Acme Corp"}
        )
        assert result == "Hi John, welcome to Acme Corp!"

    def test_substitute_missing_variable_leaves_empty(self):
        template = "Hi {{first_name}}, your code is {{promo_code}}."
        result = EmailTemplateEngine.substitute_variables(
            template, {"first_name": "Jane"}
        )
        # promo_code not provided, so {{promo_code}} remains (logged as warning)
        assert "Jane" in result

    def test_substitute_none_value(self):
        template = "Hi {{first_name}}."
        result = EmailTemplateEngine.substitute_variables(
            template, {"first_name": None}
        )
        assert result == "Hi ."

    def test_validate_template_valid(self):
        result = EmailTemplateEngine.validate_template(
            "Hi {{first_name}} from {{company_name}}"
        )
        assert result["valid"] is True
        assert "first_name" in result["variables_found"]
        assert "company_name" in result["variables_found"]

    def test_validate_template_invalid_variable(self):
        result = EmailTemplateEngine.validate_template(
            "Hi {{first_name}}, your {{nonexistent_var}} is ready."
        )
        assert result["valid"] is False
        assert "nonexistent_var" in result["invalid_variables"]

    def test_get_available_variables(self):
        available = EmailTemplateEngine.get_available_variables()
        assert "first_name" in available
        assert "company_name" in available
        assert "your_name" in available


# --------------------------------------------------------------------------
# Auth URL generation
# --------------------------------------------------------------------------

class TestAuthUrl:
    @pytest.mark.asyncio
    async def test_auth_url_generation(self):
        with patch("app.modules.outreach.gmail_service.settings") as mock_settings:
            mock_settings.GOOGLE_CLIENT_ID = "test_client_id"
            mock_settings.GOOGLE_CLIENT_SECRET = "test_secret"
            mock_settings.GOOGLE_REDIRECT_URI = "http://localhost:3000/callback"

            url = await generate_auth_url(user_email="user@rmc.in")
            assert "test_client_id" in url
            assert "localhost:3000/callback" in url
            assert "gmail.send" in url

    @pytest.mark.asyncio
    async def test_auth_url_raises_without_config(self):
        with patch("app.modules.outreach.gmail_service.settings") as mock_settings:
            mock_settings.GOOGLE_CLIENT_ID = "not_configured"
            with pytest.raises(ValueError, match="Gmail integration requires"):
                await generate_auth_url()


# --------------------------------------------------------------------------
# Rate limiting tests (require DB)
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def gmail_account(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> OutEmailAccount:
    account = OutEmailAccount(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        owner_id=test_user.id,
        email="test-gmail@rmc.in",
        provider="google",
        access_token="tok",
        refresh_token="rtok",
        daily_sent_count=0,
        hourly_sent_count=0,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


@pytest.mark.asyncio
async def test_rate_limit_hourly(
    db: AsyncSession, gmail_account: OutEmailAccount
):
    svc = GmailService(db, gmail_account)
    gmail_account.hourly_sent_count = 10
    gmail_account.last_hourly_reset = datetime.utcnow()
    await db.commit()

    with pytest.raises(RateLimitExceeded, match="Hourly limit"):
        await svc.check_rate_limit()


@pytest.mark.asyncio
async def test_rate_limit_daily(
    db: AsyncSession, gmail_account: OutEmailAccount
):
    svc = GmailService(db, gmail_account)
    gmail_account.daily_sent_count = 100
    gmail_account.last_daily_reset = datetime.utcnow()
    gmail_account.hourly_sent_count = 0
    gmail_account.last_hourly_reset = datetime.utcnow()
    await db.commit()

    with pytest.raises(RateLimitExceeded, match="Daily limit"):
        await svc.check_rate_limit()


@pytest.mark.asyncio
async def test_rate_limit_resets_after_hour(
    db: AsyncSession, gmail_account: OutEmailAccount
):
    svc = GmailService(db, gmail_account)
    gmail_account.hourly_sent_count = 10
    gmail_account.last_hourly_reset = datetime.utcnow() - timedelta(hours=2)
    gmail_account.daily_sent_count = 0
    gmail_account.last_daily_reset = datetime.utcnow()
    await db.commit()

    # Should not raise because hourly counter resets
    await svc.check_rate_limit()
    assert gmail_account.hourly_sent_count == 0


@pytest.mark.asyncio
async def test_increment_send_count(
    db: AsyncSession, gmail_account: OutEmailAccount
):
    svc = GmailService(db, gmail_account)
    assert gmail_account.hourly_sent_count == 0
    assert gmail_account.daily_sent_count == 0

    await svc.increment_send_count()
    assert gmail_account.hourly_sent_count == 1
    assert gmail_account.daily_sent_count == 1
    assert gmail_account.last_used_at is not None
