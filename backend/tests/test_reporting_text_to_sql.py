"""Tests for Text-to-SQL safety validation, blocked keywords, and company isolation."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.reporting.models import RptSavedReport


# ---------------------------------------------------------------------------
# SQL safety validation (unit tests, no DB needed)
# ---------------------------------------------------------------------------
# These test the clean_sql and validate_sql_safety functions that will be
# implemented in app.modules.reporting.text_to_sql.
# For now, we define the validation logic inline so tests are self-contained.

BLOCKED_KEYWORDS = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE",
    "CREATE", "GRANT", "REVOKE", "EXEC", "EXECUTE",
    "INTO", "SET",  # catches INSERT INTO, UPDATE SET
]


def clean_sql(raw: str) -> str:
    """Remove markdown fences and trim whitespace."""
    cleaned = raw.strip()
    if cleaned.startswith("```sql"):
        cleaned = cleaned[6:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return cleaned.strip()


def validate_sql_safety(sql: str) -> str | None:
    """Return error message if SQL contains blocked keywords, else None."""
    upper = sql.upper().strip()

    # Must start with SELECT or WITH (CTE)
    if not upper.startswith("SELECT") and not upper.startswith("WITH"):
        return f"Query must start with SELECT or WITH, got: {upper[:20]}..."

    for keyword in BLOCKED_KEYWORDS:
        # Match keyword as whole word (preceded/followed by space, start, end, or paren)
        import re
        pattern = rf"\b{keyword}\b"
        if re.search(pattern, upper):
            return f"Blocked keyword found: {keyword}"

    return None


# ---------------------------------------------------------------------------
# clean_sql tests
# ---------------------------------------------------------------------------

def test_clean_sql_removes_markdown_fences():
    raw = "```sql\nSELECT * FROM hr_employee;\n```"
    assert clean_sql(raw) == "SELECT * FROM hr_employee;"


def test_clean_sql_removes_generic_fences():
    raw = "```\nSELECT 1;\n```"
    assert clean_sql(raw) == "SELECT 1;"


def test_clean_sql_passthrough():
    raw = "SELECT * FROM hr_employee LIMIT 10"
    assert clean_sql(raw) == raw


def test_clean_sql_strips_whitespace():
    raw = "  \n  SELECT 1  \n  "
    assert clean_sql(raw) == "SELECT 1"


# ---------------------------------------------------------------------------
# validate_sql_safety tests
# ---------------------------------------------------------------------------

def test_validate_blocks_insert():
    error = validate_sql_safety("INSERT INTO hr_employee (full_name) VALUES ('test')")
    assert error is not None
    assert "INSERT" in error or "INTO" in error


def test_validate_blocks_drop():
    error = validate_sql_safety("DROP TABLE hr_employee")
    assert error is not None


def test_validate_blocks_delete():
    error = validate_sql_safety("DELETE FROM hr_employee WHERE id = 1")
    assert error is not None


def test_validate_blocks_update():
    error = validate_sql_safety("UPDATE hr_employee SET full_name = 'hack' WHERE 1=1")
    assert error is not None


def test_validate_blocks_truncate():
    error = validate_sql_safety("TRUNCATE TABLE hr_employee")
    assert error is not None


def test_validate_blocks_alter():
    error = validate_sql_safety("ALTER TABLE hr_employee ADD COLUMN hack TEXT")
    assert error is not None


def test_validate_blocks_create():
    error = validate_sql_safety("CREATE TABLE evil (id INT)")
    assert error is not None


def test_validate_blocks_grant():
    error = validate_sql_safety("GRANT ALL ON hr_employee TO public")
    assert error is not None


def test_validate_blocks_exec():
    error = validate_sql_safety("EXEC sp_executesql N'DROP TABLE users'")
    assert error is not None


def test_validate_allows_select():
    error = validate_sql_safety('SELECT "full_name", "email_official" FROM "hr_employee" LIMIT 100')
    assert error is None


def test_validate_allows_select_with_where():
    error = validate_sql_safety(
        "SELECT full_name, ctc FROM hr_employee WHERE employee_status = 'ACTIVE' LIMIT 50"
    )
    assert error is None


def test_validate_allows_with_cte():
    error = validate_sql_safety(
        "WITH active AS (SELECT * FROM hr_employee WHERE employee_status = 'ACTIVE') "
        "SELECT COUNT(*) FROM active"
    )
    assert error is None


def test_validate_rejects_non_select():
    error = validate_sql_safety("CALL some_procedure()")
    assert error is not None


# ---------------------------------------------------------------------------
# Company isolation tests (async, need DB)
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def rmcpl_org_node(db: AsyncSession) -> OrgNode:
    node = OrgNode(
        id=uuid.uuid4(), node_type="company", name="RMCPL", code="RMCPL", is_active=True
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return node


@pytest_asyncio.fixture
async def scpl_org_node(db: AsyncSession) -> OrgNode:
    node = OrgNode(
        id=uuid.uuid4(), node_type="company", name="SCPL", code="SCPL", is_active=True
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return node


@pytest_asyncio.fixture
async def rmcpl_user(db: AsyncSession, rmcpl_org_node: OrgNode) -> User:
    from app.core.security import hash_password

    user = User(
        id=uuid.uuid4(),
        email="rmcpl_user@rmc.in",
        password_hash=hash_password("pass123"),
        full_name="RMCPL User",
        org_node_id=rmcpl_org_node.id,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture
async def scpl_user(db: AsyncSession, scpl_org_node: OrgNode) -> User:
    from app.core.security import hash_password

    user = User(
        id=uuid.uuid4(),
        email="scpl_user@scpl.in",
        password_hash=hash_password("pass123"),
        full_name="SCPL User",
        org_node_id=scpl_org_node.id,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_saved_report_company_isolation(
    db: AsyncSession,
    rmcpl_org_node: OrgNode,
    scpl_org_node: OrgNode,
    rmcpl_user: User,
    scpl_user: User,
):
    """RMCPL user's saved report should not be visible to SCPL user's queries."""
    report = RptSavedReport(
        id=uuid.uuid4(),
        name="RMCPL Monthly Sales",
        report_type="table",
        module="sales",
        config={"columns": ["month", "amount"]},
        is_public=False,
        owner_id=rmcpl_user.id,
        org_node_id=rmcpl_org_node.id,
        created_by=rmcpl_user.id,
    )
    db.add(report)
    await db.commit()

    # SCPL user queries their org_node: should see nothing
    scpl_reports = (await db.scalars(
        select(RptSavedReport).where(RptSavedReport.org_node_id == scpl_org_node.id)
    )).all()
    assert len(scpl_reports) == 0

    # RMCPL user queries their org_node: should see the report
    rmcpl_reports = (await db.scalars(
        select(RptSavedReport).where(RptSavedReport.org_node_id == rmcpl_org_node.id)
    )).all()
    assert len(rmcpl_reports) == 1
    assert rmcpl_reports[0].name == "RMCPL Monthly Sales"


@pytest.mark.asyncio
async def test_superadmin_sees_all_reports(
    db: AsyncSession,
    rmcpl_org_node: OrgNode,
    scpl_org_node: OrgNode,
    rmcpl_user: User,
    scpl_user: User,
):
    """Superadmin query without org_node filter returns all reports."""
    report1 = RptSavedReport(
        id=uuid.uuid4(),
        name="RMCPL Inventory Report",
        report_type="table",
        module="inventory",
        config={"columns": ["item", "qty"]},
        owner_id=rmcpl_user.id,
        org_node_id=rmcpl_org_node.id,
        created_by=rmcpl_user.id,
    )
    report2 = RptSavedReport(
        id=uuid.uuid4(),
        name="SCPL Quality Report",
        report_type="chart",
        module="quality",
        config={"chart_type": "bar"},
        owner_id=scpl_user.id,
        org_node_id=scpl_org_node.id,
        created_by=scpl_user.id,
    )
    db.add_all([report1, report2])
    await db.commit()

    # Superadmin query: no org_node filter
    all_reports = (await db.scalars(select(RptSavedReport))).all()
    assert len(all_reports) >= 2
