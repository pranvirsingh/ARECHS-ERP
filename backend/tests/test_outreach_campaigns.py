"""Tests for Outreach campaign CRUD, A/B variants, status transitions, and analytics."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.outreach.models import (
    OutCampaign,
    OutCampaignVariant,
    OutEmailAccount,
    OutSendLog,
)


@pytest_asyncio.fixture
async def test_email_account(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> OutEmailAccount:
    account = OutEmailAccount(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        owner_id=test_user.id,
        email="sender@rmc.in",
        provider="google",
        access_token="test_access_token",
        refresh_token="test_refresh_token",
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


@pytest.mark.asyncio
async def test_create_campaign(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    test_email_account: OutEmailAccount,
):
    campaign = OutCampaign(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        created_by=test_user.id,
        owner_id=test_user.id,
        sender_email_id=test_email_account.id,
        name="Test Campaign",
        subject_template="Hi {{first_name}}",
        body_template="Hello {{first_name}}, welcome to {{company_name}}.",
        status="draft",
    )
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)

    assert campaign.id is not None
    assert campaign.status == "draft"
    assert campaign.name == "Test Campaign"
    assert campaign.total_sent == 0


@pytest.mark.asyncio
async def test_campaign_with_ab_variants(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    test_email_account: OutEmailAccount,
):
    campaign = OutCampaign(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        created_by=test_user.id,
        owner_id=test_user.id,
        sender_email_id=test_email_account.id,
        name="AB Test Campaign",
        subject_template="Default Subject",
        body_template="Default body",
        is_ab_test=True,
        ab_test_metric="open_rate",
    )
    db.add(campaign)
    await db.flush()

    variant_a = OutCampaignVariant(
        campaign_id=campaign.id,
        variant_name="A",
        subject_template="Subject A",
        body_template="Body A",
        weight=0.5,
    )
    variant_b = OutCampaignVariant(
        campaign_id=campaign.id,
        variant_name="B",
        subject_template="Subject B",
        body_template="Body B",
        weight=0.5,
    )
    db.add_all([variant_a, variant_b])
    await db.commit()
    await db.refresh(campaign)

    assert campaign.is_ab_test is True
    assert campaign.ab_test_metric == "open_rate"


@pytest.mark.asyncio
async def test_campaign_status_transitions(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    test_email_account: OutEmailAccount,
):
    campaign = OutCampaign(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        created_by=test_user.id,
        owner_id=test_user.id,
        sender_email_id=test_email_account.id,
        name="Status Campaign",
        subject_template="Test",
        body_template="Test",
        status="draft",
    )
    db.add(campaign)
    await db.commit()

    # draft -> approved
    campaign.status = "approved"
    await db.commit()
    await db.refresh(campaign)
    assert campaign.status == "approved"

    # approved -> sending
    campaign.status = "sending"
    await db.commit()
    await db.refresh(campaign)
    assert campaign.status == "sending"

    # sending -> completed
    campaign.status = "completed"
    await db.commit()
    await db.refresh(campaign)
    assert campaign.status == "completed"


@pytest.mark.asyncio
async def test_campaign_analytics_aggregation(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    test_email_account: OutEmailAccount,
):
    campaign = OutCampaign(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        created_by=test_user.id,
        owner_id=test_user.id,
        sender_email_id=test_email_account.id,
        name="Analytics Campaign",
        subject_template="Test",
        body_template="Test",
        status="completed",
        total_recipients=100,
        total_sent=95,
        total_opened=40,
        total_clicked=10,
        total_replied=5,
        total_bounced=5,
        total_failed=0,
    )
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)

    assert campaign.total_sent == 95
    assert campaign.total_bounced == 5
    # Open rate = 40/95 ~= 42.1%
    open_rate = (campaign.total_opened / campaign.total_sent) * 100 if campaign.total_sent else 0
    assert 40 < open_rate < 45
    # Reply rate = 5/95 ~= 5.3%
    reply_rate = (campaign.total_replied / campaign.total_sent) * 100 if campaign.total_sent else 0
    assert 4 < reply_rate < 6
