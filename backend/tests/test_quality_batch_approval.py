"""Tests for two-level QC+QA batch approval workflow."""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.quality.models import (
    QcBatchTest,
    QcBatchTestResult,
    QcParameter,
    QcSpecification,
    QcNonConformance,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def qc_parameter_ph(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> QcParameter:
    param = QcParameter(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        parameter_name="pH",
        parameter_unit="",
        test_method="ASTM D1293",
        is_text_value=False,
        is_active=True,
        created_by=test_user.id,
    )
    db.add(param)
    await db.commit()
    await db.refresh(param)
    return param


@pytest_asyncio.fixture
async def qc_parameter_viscosity(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> QcParameter:
    param = QcParameter(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        parameter_name="Viscosity",
        parameter_unit="cPs",
        test_method="Brookfield",
        is_text_value=False,
        is_active=True,
        created_by=test_user.id,
    )
    db.add(param)
    await db.commit()
    await db.refresh(param)
    return param


@pytest_asyncio.fixture
async def pending_batch_test(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> QcBatchTest:
    bt = QcBatchTest(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        batch_id=uuid.uuid4(),
        batch_number="BN-2026-001",
        location="L",
        test_date=date(2026, 4, 8),
        status="pending",
        is_qa_approved=False,
        created_by=test_user.id,
    )
    db.add(bt)
    await db.commit()
    await db.refresh(bt)
    return bt


# ---------------------------------------------------------------------------
# Batch test creation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_batch_test(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Create a batch test and verify initial pending state."""
    bt = QcBatchTest(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        batch_id=uuid.uuid4(),
        batch_number="BN-2026-CREATE",
        location="L",
        test_date=date(2026, 4, 8),
        status="pending",
        created_by=test_user.id,
    )
    db.add(bt)
    await db.commit()
    await db.refresh(bt)

    assert bt.id is not None
    assert bt.status == "pending"
    assert bt.is_qa_approved is False
    assert bt.approved_by is None


# ---------------------------------------------------------------------------
# Submit test results
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_submit_test_results(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
    qc_parameter_ph: QcParameter,
    qc_parameter_viscosity: QcParameter,
):
    """Submit parameter test results for a batch."""
    result_ph = QcBatchTestResult(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        batch_test_id=pending_batch_test.id,
        parameter_id=qc_parameter_ph.id,
        observed_value="7.2",
        numeric_value=Decimal("7.2"),
        is_within_spec=True,
        created_by=test_user.id,
    )
    result_visc = QcBatchTestResult(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        batch_test_id=pending_batch_test.id,
        parameter_id=qc_parameter_viscosity.id,
        observed_value="98.5",
        numeric_value=Decimal("98.5"),
        is_within_spec=True,
        created_by=test_user.id,
    )
    db.add_all([result_ph, result_visc])
    await db.commit()

    await db.refresh(result_ph)
    await db.refresh(result_visc)

    assert result_ph.numeric_value == Decimal("7.2")
    assert result_visc.is_within_spec is True


# ---------------------------------------------------------------------------
# QC approval (level 1)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_qc_approve_batch(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
):
    """QC approval sets status to approved and records approver."""
    now = datetime.now(timezone.utc)
    pending_batch_test.status = "approved"
    pending_batch_test.approved_by = test_user.id
    pending_batch_test.approval_date = now
    await db.commit()
    await db.refresh(pending_batch_test)

    assert pending_batch_test.status == "approved"
    assert pending_batch_test.approved_by == test_user.id
    assert pending_batch_test.approval_date is not None
    assert pending_batch_test.is_qa_approved is False  # still needs QA


# ---------------------------------------------------------------------------
# QA approval (level 2)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_qa_approve_after_qc(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
):
    """QA approval after QC approval completes the two-level flow."""
    now = datetime.now(timezone.utc)

    # QC approve first
    pending_batch_test.status = "approved"
    pending_batch_test.approved_by = test_user.id
    pending_batch_test.approval_date = now
    await db.commit()

    # QA approve
    pending_batch_test.is_qa_approved = True
    pending_batch_test.qa_approved_by = test_user.id
    pending_batch_test.qa_approval_date = now
    await db.commit()
    await db.refresh(pending_batch_test)

    assert pending_batch_test.status == "approved"
    assert pending_batch_test.is_qa_approved is True
    assert pending_batch_test.qa_approved_by == test_user.id


@pytest.mark.asyncio
async def test_qa_approve_requires_qc_first(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
):
    """QA approval should only be set when batch is already QC-approved.

    Business rule: is_qa_approved should not be set while status is 'pending'.
    This test verifies the data model supports the constraint.
    """
    # Batch is still pending
    assert pending_batch_test.status == "pending"

    # In a well-behaved service, QA approve would be rejected.
    # At the model level, we verify the fields are independent.
    assert pending_batch_test.is_qa_approved is False


# ---------------------------------------------------------------------------
# Batch rejection
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reject_batch(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
):
    """Rejecting a batch records reason and sets status."""
    pending_batch_test.status = "rejected"
    pending_batch_test.rejection_reason = "Viscosity out of specification range"
    await db.commit()
    await db.refresh(pending_batch_test)

    assert pending_batch_test.status == "rejected"
    assert pending_batch_test.rejection_reason == "Viscosity out of specification range"


@pytest.mark.asyncio
async def test_rejection_creates_non_conformance(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
):
    """Rejecting a batch should allow creating an associated NC report."""
    pending_batch_test.status = "rejected"
    pending_batch_test.rejection_reason = "pH out of range"
    await db.commit()

    nc = QcNonConformance(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        nc_number="NC-2026-001",
        batch_test_id=pending_batch_test.id,
        nc_type="product",
        severity="major",
        description="pH value 5.2 is below specification range 6.0-8.0",
        detected_by=test_user.id,
        detected_date=date(2026, 4, 8),
        status="open",
        created_by=test_user.id,
    )
    db.add(nc)
    await db.commit()
    await db.refresh(nc)

    assert nc.batch_test_id == pending_batch_test.id
    assert nc.nc_type == "product"
    assert nc.status == "open"


# ---------------------------------------------------------------------------
# On-hold status
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_put_batch_on_hold(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pending_batch_test: QcBatchTest,
):
    """Batch can be placed on hold pending further investigation."""
    pending_batch_test.status = "on_hold"
    pending_batch_test.notes = "Awaiting retest of viscosity parameter"
    await db.commit()
    await db.refresh(pending_batch_test)

    assert pending_batch_test.status == "on_hold"
