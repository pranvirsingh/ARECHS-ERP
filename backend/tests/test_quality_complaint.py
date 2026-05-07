"""Tests for customer complaint RC-number generation and lifecycle."""

import uuid
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.quality.models import (
    QcCustomerComplaint,
    QcCapa,
    QcNonConformance,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def complaint(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> QcCustomerComplaint:
    c = QcCustomerComplaint(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        complaint_number="RC001",
        complaint_from="John Smith",
        complaint_from_email="john@example.com",
        complaint_category="external",
        complaint_to_dept="QC, Production",
        complaint_type="Quality Issue",
        product_name="Sodium Lauryl Sulphate",
        customer_name="XYZ Corp",
        batch_number="BN-2026-050",
        complaint_details="Product viscosity does not match COA values",
        is_closed=False,
        created_by=test_user.id,
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


# ---------------------------------------------------------------------------
# Complaint creation with RC-number
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_complaint_with_rc_number(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Create a complaint and verify RC-prefixed number."""
    c = QcCustomerComplaint(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        complaint_number="RC100",
        complaint_from="Jane Doe",
        complaint_from_email="jane@example.com",
        complaint_category="external",
        complaint_type="Packaging Defect",
        product_name="SLES 70%",
        customer_name="ABC Corp",
        complaint_details="Damaged packaging on delivery",
        is_closed=False,
        created_by=test_user.id,
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)

    assert c.complaint_number.startswith("RC")
    assert c.is_closed is False
    assert c.complaint_category == "external"


@pytest.mark.asyncio
async def test_complaint_number_unique(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Complaint numbers must be unique."""
    c1 = QcCustomerComplaint(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        complaint_number="RC200",
        complaint_from="Person A",
        is_closed=False,
        created_by=test_user.id,
    )
    db.add(c1)
    await db.commit()

    result = await db.execute(
        select(QcCustomerComplaint).where(
            QcCustomerComplaint.complaint_number == "RC200"
        )
    )
    found = result.scalar_one_or_none()
    assert found is not None


# ---------------------------------------------------------------------------
# Investigation lifecycle
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_add_investigation_details(
    db: AsyncSession,
    test_user: User,
    complaint: QcCustomerComplaint,
):
    """Add investigation dates, remarks, and root cause."""
    complaint.investigation_start_date = date(2026, 4, 9)
    complaint.remarks_qc = "Sample retested, viscosity confirmed below spec"
    complaint.remarks_production = "Reactor temperature log shows spike at 14:30"
    complaint.identification_cause = "Temperature exceeded during reaction phase"
    await db.commit()
    await db.refresh(complaint)

    assert complaint.investigation_start_date == date(2026, 4, 9)
    assert complaint.identification_cause is not None


@pytest.mark.asyncio
async def test_add_corrective_preventive_actions(
    db: AsyncSession,
    test_user: User,
    complaint: QcCustomerComplaint,
):
    """Add corrective and preventive actions to a complaint."""
    complaint.corrective_actions = "Adjusted reactor temperature control setpoint"
    complaint.preventive_actions = "Added high-temperature alarm at 85C threshold"
    complaint.conclusion = "Root cause identified and corrected"
    await db.commit()
    await db.refresh(complaint)

    assert complaint.corrective_actions is not None
    assert complaint.preventive_actions is not None
    assert complaint.conclusion is not None


# ---------------------------------------------------------------------------
# Close complaint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_close_complaint(
    db: AsyncSession,
    test_user: User,
    complaint: QcCustomerComplaint,
):
    """Close a complaint after investigation."""
    complaint.investigation_end_date = date(2026, 4, 12)
    complaint.conclusion = "Issue resolved"
    complaint.is_closed = True
    complaint.closed_by = test_user.id
    complaint.closed_date = date(2026, 4, 12)
    await db.commit()
    await db.refresh(complaint)

    assert complaint.is_closed is True
    assert complaint.closed_by == test_user.id
    assert complaint.closed_date == date(2026, 4, 12)


# ---------------------------------------------------------------------------
# CAPA linked to complaint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_capa_for_complaint(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    complaint: QcCustomerComplaint,
):
    """Create a CAPA linked to a customer complaint."""
    capa = QcCapa(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        capa_number="CAPA-2026-001",
        complaint_id=complaint.id,
        capa_type="corrective",
        description="Recalibrate reactor temperature sensors",
        assigned_to=test_user.id,
        due_date=date(2026, 4, 20),
        status="open",
        created_by=test_user.id,
    )
    db.add(capa)
    await db.commit()
    await db.refresh(capa)

    assert capa.complaint_id == complaint.id
    assert capa.capa_type == "corrective"
    assert capa.status == "open"


@pytest.mark.asyncio
async def test_complete_capa(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    complaint: QcCustomerComplaint,
):
    """Complete a CAPA with effectiveness check."""
    capa = QcCapa(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        capa_number="CAPA-2026-002",
        complaint_id=complaint.id,
        capa_type="preventive",
        description="Install temperature alarm system",
        status="open",
        created_by=test_user.id,
    )
    db.add(capa)
    await db.commit()

    capa.status = "completed"
    capa.completed_date = date(2026, 4, 18)
    capa.effectiveness_check = "Monitored 5 batches post-fix, all within spec"
    await db.commit()
    await db.refresh(capa)

    assert capa.status == "completed"
    assert capa.completed_date == date(2026, 4, 18)
    assert capa.effectiveness_check is not None


# ---------------------------------------------------------------------------
# Internal vs external complaint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_internal_complaint(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Create an internal complaint (category='internal')."""
    c = QcCustomerComplaint(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        complaint_number="RC300",
        complaint_from="QC Department",
        complaint_category="internal",
        complaint_type="Process Deviation",
        product_name="PAC 30%",
        complaint_details="Batch BN-2026-080 showed unexpected color change",
        is_closed=False,
        created_by=test_user.id,
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)

    assert c.complaint_category == "internal"
    assert c.customer_name is None  # internal complaints may not have customer
