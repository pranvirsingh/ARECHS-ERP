import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


# --- Org Nodes ---


class OrgNodeCreate(BaseModel):
    parent_id: str | None = None
    node_type: str
    name: str
    code: str | None = None
    sort_order: int = 0


class OrgNodeUpdate(BaseModel):
    name: str | None = None
    code: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class OrgNodeResponse(BaseModel):
    id: str
    parent_id: str | None
    node_type: str
    name: str
    code: str | None
    is_active: bool
    sort_order: int


# --- Users ---


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    phone: str | None = None
    title: str | None = None
    org_node_id: str | None = None
    reports_to: str | None = None
    is_superadmin: bool = False


class UserUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    title: str | None = None
    org_node_id: str | None = None
    reports_to: str | None = None
    is_active: bool | None = None
    is_superadmin: bool | None = None


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    phone: str | None = None
    title: str | None = None
    org_node_id: str | None
    reports_to: str | None
    is_active: bool
    is_superadmin: bool


# --- Roles ---


class RoleCreate(BaseModel):
    name: str
    description: str | None = None
    company_id: str
    permission_ids: list[str] = []


class RoleResponse(BaseModel):
    id: str
    name: str
    description: str | None
    company_id: str


# --- Notifications ---


class NotificationResponse(BaseModel):
    id: str
    title: str
    body: str | None
    module: str | None
    entity_type: str | None
    is_read: bool
    created_at: str


# --- Tally Mappings ---


class TallyMappingCreate(BaseModel):
    org_node_id: str
    tally_company_name: str
    tally_bridge_url: str = "http://localhost:9090"


class TallyMappingResponse(BaseModel):
    id: str
    org_node_id: str
    tally_company_name: str
    tally_bridge_url: str
    is_active: bool


# --- Integration Status ---


class IntegrationStatusResponse(BaseModel):
    id: str
    module: str
    integration: str
    status: str
    notes: str | None


class IntegrationStatusUpdate(BaseModel):
    status: str
    notes: str | None = None


# --- Error Logs ---


class ErrorLogResponse(BaseModel):
    id: str
    module: str
    endpoint: str | None
    method: str | None
    error_type: str
    error_message: str
    traceback: str | None
    user_id: str | None
    company_id: str | None
    is_resolved: bool
    resolved_by: str | None
    resolved_at: str | None
    resolution_notes: str | None
    created_at: str


class ErrorLogResolve(BaseModel):
    resolution_notes: str | None = None


# ====================================================================
# Phase 4 additions below.
# ====================================================================

from datetime import date
from typing import Optional

from pydantic import Field


# --- Master Entity (generic for all admin masters) ---
class MasterEntityCreate(BaseModel):
    name: str = Field(..., max_length=255)
    code: Optional[str] = None
    is_active: bool = True
    extra: Optional[dict] = None  # entity-specific additional fields


class MasterEntityUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    is_active: Optional[bool] = None
    extra: Optional[dict] = None


class MasterEntityResponse(BaseModel):
    id: uuid.UUID
    name: str
    code: Optional[str]
    is_active: bool
    org_node_id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


# --- Task ---
class TaskCreate(BaseModel):
    title: str = Field(..., max_length=500)
    description: Optional[str] = None
    category: Optional[str] = None
    priority: str = "medium"
    assigned_to: Optional[uuid.UUID] = None
    estimated_hours: Optional[int] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    manager_remark: Optional[str] = None


class TaskResponse(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    priority: str
    assigned_to: Optional[uuid.UUID]
    assigned_by: Optional[uuid.UUID]
    start_date: Optional[date]
    end_date: Optional[date]
    created_at: datetime

    class Config:
        from_attributes = True


# --- Notice ---
class NoticeCreate(BaseModel):
    title: str = Field(..., max_length=500)
    body: Optional[str] = None
    category: Optional[str] = None
    is_pinned: bool = False
    publish_date: date
    expiry_date: Optional[date] = None


class NoticeResponse(BaseModel):
    id: uuid.UUID
    title: str
    body: Optional[str]
    category: Optional[str]
    is_pinned: bool
    publish_date: date
    expiry_date: Optional[date]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# --- Holiday ---
class HolidayCreate(BaseModel):
    name: str = Field(..., max_length=255)
    holiday_date: date
    is_optional: bool = False


class HolidayResponse(BaseModel):
    id: uuid.UUID
    name: str
    holiday_date: date
    is_optional: bool
    org_node_id: uuid.UUID

    class Config:
        from_attributes = True


# --- Bulk Upload ---
class BulkUploadValidateResponse(BaseModel):
    upload_id: uuid.UUID
    entity_type: str
    total_rows: int
    valid_rows: int
    error_rows: int
    errors: list[dict]
