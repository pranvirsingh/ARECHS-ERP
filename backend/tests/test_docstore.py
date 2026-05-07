"""Tests for Document Store: file upload metadata, tags, soft delete."""

import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.docstore.models import DocAuditLog, DocFile, DocFileType, DocTag


# ---------------------------------------------------------------------------
# File record creation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_file_record(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """File metadata is stored correctly."""
    f = DocFile(
        id=uuid.uuid4(),
        name="test-contract.pdf",
        original_name="test-contract.pdf",
        file_type=DocFileType.CONTRACT,
        mime_type="application/pdf",
        size_bytes=1024,
        storage_path="/app/uploads/documents/test/test.pdf",
        uploaded_by=test_user.id,
        org_node_id=test_company.id,
    )
    db.add(f)
    await db.commit()
    await db.refresh(f)

    assert f.id is not None
    assert f.file_type == DocFileType.CONTRACT
    assert f.mime_type == "application/pdf"
    assert f.size_bytes == 1024
    assert f.is_deleted is False


@pytest.mark.asyncio
async def test_create_file_all_types(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """All DocFileType enum values can be used."""
    for ft in DocFileType:
        f = DocFile(
            id=uuid.uuid4(),
            name=f"test-{ft.value}.pdf",
            original_name=f"test-{ft.value}.pdf",
            file_type=ft,
            storage_path=f"/tmp/{ft.value}.pdf",
            uploaded_by=test_user.id,
            org_node_id=test_company.id,
        )
        db.add(f)

    await db.commit()

    files = (await db.scalars(
        select(DocFile).where(DocFile.org_node_id == test_company.id)
    )).all()
    assert len(files) == len(DocFileType)


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_tag(db: AsyncSession, test_company: OrgNode):
    """Create a tag with name and color."""
    tag = DocTag(
        id=uuid.uuid4(),
        name="Legal",
        color="#ef4444",
        org_node_id=test_company.id,
    )
    db.add(tag)
    await db.commit()
    await db.refresh(tag)

    assert tag.id is not None
    assert tag.name == "Legal"
    assert tag.color == "#ef4444"


@pytest.mark.asyncio
async def test_file_tag_association(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """File can be associated with multiple tags."""
    tag1 = DocTag(id=uuid.uuid4(), name="Urgent", color="#f59e0b", org_node_id=test_company.id)
    tag2 = DocTag(id=uuid.uuid4(), name="Finance", color="#3b82f6", org_node_id=test_company.id)
    db.add_all([tag1, tag2])
    await db.flush()

    f = DocFile(
        id=uuid.uuid4(),
        name="nda.pdf",
        original_name="nda.pdf",
        file_type=DocFileType.NDA,
        storage_path="/tmp/nda.pdf",
        uploaded_by=test_user.id,
        org_node_id=test_company.id,
    )
    f.tags.append(tag1)
    f.tags.append(tag2)
    db.add(f)
    await db.commit()
    await db.refresh(f)

    assert len(f.tags) == 2
    tag_names = {t.name for t in f.tags}
    assert "Urgent" in tag_names
    assert "Finance" in tag_names


@pytest.mark.asyncio
async def test_tag_shared_across_files(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """A single tag can be applied to multiple files."""
    tag = DocTag(id=uuid.uuid4(), name="Shared", color="#10b981", org_node_id=test_company.id)
    db.add(tag)
    await db.flush()

    f1 = DocFile(
        id=uuid.uuid4(), name="file1.pdf", original_name="file1.pdf",
        file_type=DocFileType.REPORT, storage_path="/tmp/f1.pdf",
        uploaded_by=test_user.id, org_node_id=test_company.id,
    )
    f2 = DocFile(
        id=uuid.uuid4(), name="file2.pdf", original_name="file2.pdf",
        file_type=DocFileType.INVOICE, storage_path="/tmp/f2.pdf",
        uploaded_by=test_user.id, org_node_id=test_company.id,
    )
    f1.tags.append(tag)
    f2.tags.append(tag)
    db.add_all([f1, f2])
    await db.commit()
    await db.refresh(tag)

    assert len(tag.files) == 2


# ---------------------------------------------------------------------------
# Soft delete
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_soft_delete(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Soft delete sets is_deleted, deleted_at, deleted_by without removing the row."""
    f = DocFile(
        id=uuid.uuid4(),
        name="delete-me.pdf",
        original_name="delete-me.pdf",
        file_type=DocFileType.OTHER,
        storage_path="/tmp/del.pdf",
        uploaded_by=test_user.id,
        org_node_id=test_company.id,
    )
    db.add(f)
    await db.flush()

    assert f.is_deleted is False

    f.is_deleted = True
    f.deleted_at = datetime.now(timezone.utc)
    f.deleted_by = test_user.id
    await db.commit()
    await db.refresh(f)

    assert f.is_deleted is True
    assert f.deleted_at is not None
    assert f.deleted_by == test_user.id

    # Row still exists in DB
    result = await db.get(DocFile, f.id)
    assert result is not None


@pytest.mark.asyncio
async def test_query_excludes_soft_deleted(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Active file query should filter out soft-deleted files."""
    active = DocFile(
        id=uuid.uuid4(), name="active.pdf", original_name="active.pdf",
        file_type=DocFileType.REPORT, storage_path="/tmp/active.pdf",
        uploaded_by=test_user.id, org_node_id=test_company.id,
    )
    deleted = DocFile(
        id=uuid.uuid4(), name="deleted.pdf", original_name="deleted.pdf",
        file_type=DocFileType.REPORT, storage_path="/tmp/deleted.pdf",
        uploaded_by=test_user.id, org_node_id=test_company.id,
        is_deleted=True, deleted_at=datetime.now(timezone.utc), deleted_by=test_user.id,
    )
    db.add_all([active, deleted])
    await db.commit()

    active_files = (await db.scalars(
        select(DocFile).where(
            DocFile.org_node_id == test_company.id,
            DocFile.is_deleted == False,  # noqa: E712
        )
    )).all()

    names = [f.name for f in active_files]
    assert "active.pdf" in names
    assert "deleted.pdf" not in names


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_audit_log_on_upload(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Audit log records file upload action."""
    f = DocFile(
        id=uuid.uuid4(),
        name="audited.pdf",
        original_name="audited.pdf",
        file_type=DocFileType.CERTIFICATE,
        storage_path="/tmp/audited.pdf",
        uploaded_by=test_user.id,
        org_node_id=test_company.id,
    )
    db.add(f)
    await db.flush()

    audit = DocAuditLog(
        id=uuid.uuid4(),
        file_id=f.id,
        action="upload",
        user_id=test_user.id,
        details="Uploaded certificate document",
        ip_address="192.168.1.100",
    )
    db.add(audit)
    await db.commit()
    await db.refresh(audit)

    assert audit.action == "upload"
    assert audit.file_id == f.id
    assert audit.timestamp is not None


@pytest.mark.asyncio
async def test_audit_log_on_delete(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Audit log records file deletion."""
    f = DocFile(
        id=uuid.uuid4(),
        name="to-delete.pdf",
        original_name="to-delete.pdf",
        file_type=DocFileType.OTHER,
        storage_path="/tmp/to-delete.pdf",
        uploaded_by=test_user.id,
        org_node_id=test_company.id,
    )
    db.add(f)
    await db.flush()

    audit = DocAuditLog(
        id=uuid.uuid4(),
        file_id=f.id,
        action="delete",
        user_id=test_user.id,
        details="Soft deleted by user",
    )
    db.add(audit)
    await db.commit()
    await db.refresh(audit)

    assert audit.action == "delete"
