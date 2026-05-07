import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.modules.docstore.models import DocFileType


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(default="#6366f1", pattern="^#[0-9a-fA-F]{6}$")


class TagResponse(BaseModel):
    id: uuid.UUID
    name: str
    color: str
    created_at: datetime

    class Config:
        from_attributes = True


class FileResponse(BaseModel):
    id: uuid.UUID
    name: str
    original_name: str
    file_type: DocFileType
    mime_type: Optional[str]
    size_bytes: Optional[int]
    note: Optional[str]
    uploaded_by: uuid.UUID
    created_at: datetime
    updated_at: Optional[datetime]
    tags: list[TagResponse] = []

    class Config:
        from_attributes = True


class FileListResponse(BaseModel):
    files: list[FileResponse]
    total: int
    page: int
    page_size: int


class FileUpdateRequest(BaseModel):
    name: Optional[str] = None
    file_type: Optional[DocFileType] = None
    note: Optional[str] = None
    tags: Optional[list[str]] = None  # tag names


class BulkUploadResult(BaseModel):
    success: list[FileResponse]
    failed: list[dict]
