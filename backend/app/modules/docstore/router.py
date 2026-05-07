"""
Document Store endpoints.  Ported from TandemX Store main.py.
"""
import io
import uuid as uuid_mod
from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.modules.docstore import schemas, services
from app.modules.docstore.models import DocAuditLog, DocFile, DocFileType, DocTag

router = APIRouter(prefix="/api/documents", tags=["Document Store"])

MAX_FILE_SIZE_MB = 100


@router.post("/upload", response_model=schemas.FileResponse)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    file_type: DocFileType = Form(...),
    note: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "create")),
):
    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(status_code=400, detail=f"File size exceeds {MAX_FILE_SIZE_MB}MB limit")

    file_id = uuid_mod.uuid4()
    storage_path = services.get_storage_path(user.current_company_id, file_id, file.filename)
    await services.save_file(contents, storage_path)

    db_file = DocFile(
        id=file_id,
        name=file.filename,
        original_name=file.filename,
        file_type=file_type,
        mime_type=file.content_type,
        size_bytes=len(contents),
        storage_path=storage_path,
        note=note,
        uploaded_by=user.id,
        org_node_id=user.current_company_id,
    )

    if tags:
        tag_names = [t.strip() for t in tags.split(",") if t.strip()]
        for tag_name in tag_names:
            tag = await db.scalar(
                select(DocTag).where(
                    DocTag.name == tag_name,
                    DocTag.org_node_id == user.current_company_id,
                )
            )
            if not tag:
                tag = DocTag(name=tag_name, org_node_id=user.current_company_id)
                db.add(tag)
                await db.flush()
            db_file.tags.append(tag)

    db.add(db_file)

    audit = DocAuditLog(
        file_id=file_id,
        action="upload",
        user_id=user.id,
        details=f"Uploaded: {file.filename}",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(db_file)
    return db_file


@router.get("/", response_model=schemas.FileListResponse)
async def list_files(
    search: Optional[str] = None,
    file_type: Optional[DocFileType] = None,
    tag: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    query = select(DocFile).where(
        DocFile.org_node_id == user.current_company_id,
        DocFile.is_deleted.is_(False),
    )
    if search:
        query = query.where(DocFile.name.ilike(f"%{search}%"))
    if file_type:
        query = query.where(DocFile.file_type == file_type)
    if tag:
        query = query.join(DocFile.tags).where(DocTag.name == tag)

    total = await db.scalar(
        select(func.count()).select_from(query.subquery())
    )

    query = query.order_by(DocFile.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)

    return schemas.FileListResponse(
        files=list(result.all()),
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{file_id}", response_model=schemas.FileResponse)
async def get_file(
    file_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")
    return f


@router.get("/{file_id}/download")
async def download_file(
    file_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")

    content = await services.read_file(f.storage_path)

    audit = DocAuditLog(
        file_id=file_id, action="download", user_id=user.id,
        details=f"Downloaded: {f.name}",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()

    return StreamingResponse(
        io.BytesIO(content),
        media_type=f.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{f.original_name}"'},
    )


@router.put("/{file_id}", response_model=schemas.FileResponse)
async def update_file(
    file_id: UUID,
    data: schemas.FileUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "edit")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")

    if data.name is not None:
        f.name = data.name
    if data.file_type is not None:
        f.file_type = data.file_type
    if data.note is not None:
        f.note = data.note
    if data.tags is not None:
        f.tags.clear()
        for tag_name in data.tags:
            tag = await db.scalar(
                select(DocTag).where(DocTag.name == tag_name, DocTag.org_node_id == user.current_company_id)
            )
            if not tag:
                tag = DocTag(name=tag_name, org_node_id=user.current_company_id)
                db.add(tag)
                await db.flush()
            f.tags.append(tag)

    await db.commit()
    await db.refresh(f)
    return f


@router.delete("/{file_id}")
async def delete_file(
    file_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "delete")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")

    f.is_deleted = True
    f.deleted_at = datetime.utcnow()
    f.deleted_by = user.id

    audit = DocAuditLog(
        file_id=file_id, action="delete", user_id=user.id,
        details=f"Soft deleted: {f.name}",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()
    return {"message": "File deleted"}


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


@router.get("/tags/", response_model=list[schemas.TagResponse])
async def list_tags(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    result = await db.scalars(
        select(DocTag).where(DocTag.org_node_id == user.current_company_id).order_by(DocTag.name)
    )
    return list(result.all())


@router.post("/tags/", response_model=schemas.TagResponse)
async def create_tag(
    data: schemas.TagCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "create")),
):
    existing = await db.scalar(
        select(DocTag).where(DocTag.name == data.name, DocTag.org_node_id == user.current_company_id)
    )
    if existing:
        raise HTTPException(status_code=400, detail="Tag already exists")
    tag = DocTag(name=data.name, color=data.color, org_node_id=user.current_company_id)
    db.add(tag)
    await db.commit()
    await db.refresh(tag)
    return tag
