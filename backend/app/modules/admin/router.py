import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.core.models.error_log import ErrorLog
from app.core.models.integration_status import ModuleIntegrationStatus
from app.core.models.org import OrgNode
from app.core.models.user import User, UserOrgAccess
from app.core.security import hash_password
from app.core.services.notification_service import (
    get_notifications,
    get_unread_count,
    mark_all_as_read,
    mark_as_read,
)
from app.core.services.tally_service import get_all_mappings, map_company_to_tally
from app.modules.admin.schemas import (
    BulkUploadValidateResponse,
    ErrorLogResolve,
    ErrorLogResponse,
    HolidayCreate,
    HolidayResponse,
    IntegrationStatusResponse,
    IntegrationStatusUpdate,
    MasterEntityCreate,
    MasterEntityResponse,
    NoticeCreate,
    NoticeResponse,
    NotificationResponse,
    OrgNodeCreate,
    OrgNodeResponse,
    OrgNodeUpdate,
    TallyMappingCreate,
    TallyMappingResponse,
    TaskCreate,
    TaskResponse,
    TaskUpdate,
    UserCreate,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# Org Nodes
# ---------------------------------------------------------------------------


@router.get("/org-nodes", response_model=list[OrgNodeResponse])
async def list_org_nodes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    result = await db.execute(
        select(OrgNode)
        .where(OrgNode.is_active == True)  # noqa: E712
        .order_by(OrgNode.sort_order)
    )
    nodes = result.scalars().all()
    return [
        OrgNodeResponse(
            id=str(n.id),
            parent_id=str(n.parent_id) if n.parent_id else None,
            node_type=n.node_type,
            name=n.name,
            code=n.code,
            is_active=n.is_active,
            sort_order=n.sort_order,
        )
        for n in nodes
    ]


@router.post(
    "/org-nodes",
    response_model=OrgNodeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_org_node(
    data: OrgNodeCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "create")),
):
    node = OrgNode(
        id=uuid.uuid4(),
        parent_id=uuid.UUID(data.parent_id) if data.parent_id else None,
        node_type=data.node_type,
        name=data.name,
        code=data.code,
        sort_order=data.sort_order,
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return OrgNodeResponse(
        id=str(node.id),
        parent_id=str(node.parent_id) if node.parent_id else None,
        node_type=node.node_type,
        name=node.name,
        code=node.code,
        is_active=node.is_active,
        sort_order=node.sort_order,
    )


@router.put("/org-nodes/{node_id}", response_model=OrgNodeResponse)
async def update_org_node(
    node_id: str,
    data: OrgNodeUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    result = await db.execute(
        select(OrgNode).where(OrgNode.id == uuid.UUID(node_id))
    )
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Org node not found")

    if data.name is not None:
        node.name = data.name
    if data.code is not None:
        node.code = data.code
    if data.sort_order is not None:
        node.sort_order = data.sort_order
    if data.is_active is not None:
        node.is_active = data.is_active

    await db.commit()
    await db.refresh(node)
    return OrgNodeResponse(
        id=str(node.id),
        parent_id=str(node.parent_id) if node.parent_id else None,
        node_type=node.node_type,
        name=node.name,
        code=node.code,
        is_active=node.is_active,
        sort_order=node.sort_order,
    )


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    org_node_id: str | None = None,
    include_descendants: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    """List users, optionally filtered by org_node_id.

    When include_descendants=True, also includes users in child org nodes
    (useful for showing all users under a company).
    """
    from sqlalchemy import or_
    from app.core.services.org_service import get_org_subtree_ids

    query = select(User).where(User.is_active == True)  # noqa: E712

    if org_node_id:
        target_uuid = uuid.UUID(org_node_id)
        if include_descendants:
            descendant_ids = await get_org_subtree_ids(db, target_uuid)
            # Match users whose org_node_id is in the subtree
            # OR whose user_org_access links to any node in the subtree
            access_users = await db.execute(
                select(UserOrgAccess.user_id).where(
                    UserOrgAccess.org_node_id.in_(descendant_ids)
                )
            )
            access_user_ids = [row[0] for row in access_users.fetchall()]
            query = query.where(
                or_(
                    User.org_node_id.in_(descendant_ids),
                    User.id.in_(access_user_ids) if access_user_ids else False,
                )
            )
        else:
            query = query.where(User.org_node_id == target_uuid)

    query = query.order_by(User.full_name)
    result = await db.execute(query)
    users = result.scalars().all()
    return [
        UserResponse(
            id=str(u.id),
            email=u.email,
            full_name=u.full_name,
            phone=u.phone,
            title=u.title,
            org_node_id=str(u.org_node_id) if u.org_node_id else None,
            reports_to=str(u.reports_to) if u.reports_to else None,
            is_active=u.is_active,
            is_superadmin=u.is_superadmin,
        )
        for u in users
    ]


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    data: UserCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "create")),
):
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already exists")

    new_user = User(
        id=uuid.uuid4(),
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        phone=data.phone,
        title=data.title,
        org_node_id=uuid.UUID(data.org_node_id) if data.org_node_id else None,
        reports_to=uuid.UUID(data.reports_to) if data.reports_to else None,
        is_superadmin=data.is_superadmin,
    )
    db.add(new_user)
    await db.flush()

    if data.org_node_id:
        access = UserOrgAccess(
            user_id=new_user.id,
            org_node_id=uuid.UUID(data.org_node_id),
            is_default=True,
        )
        db.add(access)

    await db.commit()
    await db.refresh(new_user)
    return UserResponse(
        id=str(new_user.id),
        email=new_user.email,
        full_name=new_user.full_name,
        phone=new_user.phone,
        title=new_user.title,
        org_node_id=str(new_user.org_node_id) if new_user.org_node_id else None,
        reports_to=str(new_user.reports_to) if new_user.reports_to else None,
        is_active=new_user.is_active,
        is_superadmin=new_user.is_superadmin,
    )


@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    data: UserUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    result = await db.execute(
        select(User).where(User.id == uuid.UUID(user_id))
    )
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if data.full_name is not None:
        target.full_name = data.full_name
    if data.org_node_id is not None:
        target.org_node_id = uuid.UUID(data.org_node_id)
    if data.reports_to is not None:
        target.reports_to = uuid.UUID(data.reports_to)
    if data.is_active is not None:
        target.is_active = data.is_active
    if data.is_superadmin is not None:
        target.is_superadmin = data.is_superadmin

    await db.commit()
    await db.refresh(target)
    return UserResponse(
        id=str(target.id),
        email=target.email,
        full_name=target.full_name,
        org_node_id=str(target.org_node_id) if target.org_node_id else None,
        reports_to=str(target.reports_to) if target.reports_to else None,
        is_active=target.is_active,
        is_superadmin=target.is_superadmin,
    )


# ---------------------------------------------------------------------------
# User detail + role / org-access management
# ---------------------------------------------------------------------------


@router.get("/users/{user_id}")
async def get_user_detail(
    user_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    """Return user with assigned roles and org access — backs /admin/users/[id]."""
    from app.core.models.role import Role as _Role, UserRole as _UserRole
    target = (await db.execute(
        select(User).where(User.id == uuid.UUID(user_id))
    )).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    role_rows = (await db.execute(
        select(_Role.id, _Role.name)
        .join(_UserRole, _UserRole.role_id == _Role.id)
        .where(_UserRole.user_id == target.id)
        .order_by(_Role.name)
    )).all()

    access_rows = (await db.execute(
        select(UserOrgAccess.org_node_id, OrgNode.name, UserOrgAccess.is_default)
        .join(OrgNode, OrgNode.id == UserOrgAccess.org_node_id)
        .where(UserOrgAccess.user_id == target.id)
        .order_by(OrgNode.name)
    )).all()

    return {
        "id": str(target.id),
        "email": target.email,
        "full_name": target.full_name,
        "phone": target.phone,
        "title": target.title,
        "is_active": target.is_active,
        "is_superadmin": target.is_superadmin,
        "created_at": target.created_at.isoformat() if target.created_at else None,
        "roles": [{"id": str(rid), "name": rname} for rid, rname in role_rows],
        "org_access": [
            {
                "org_node_id": str(oid),
                "org_node_name": oname,
                "is_default": bool(is_def),
            }
            for oid, oname, is_def in access_rows
        ],
    }


@router.post("/users/{user_id}/roles", status_code=status.HTTP_201_CREATED)
async def assign_role_to_user(
    user_id: str,
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    """Grant a role to a user. Idempotent."""
    from app.core.models.role import Role as _Role, UserRole as _UserRole
    role_id = body.get("role_id")
    if not role_id:
        raise HTTPException(status_code=400, detail="role_id is required")

    uid = uuid.UUID(user_id)
    rid = uuid.UUID(role_id)

    # Validate user + role exist
    target = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    role = (await db.execute(select(_Role).where(_Role.id == rid))).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    # Idempotent: skip if already granted
    existing = (await db.execute(
        select(_UserRole).where(_UserRole.user_id == uid, _UserRole.role_id == rid)
    )).scalar_one_or_none()
    if existing:
        return {"granted": False, "message": "Role already assigned"}

    db.add(_UserRole(id=uuid.uuid4(), user_id=uid, role_id=rid))
    await db.commit()
    return {"granted": True, "user_id": str(uid), "role_id": str(rid)}


@router.delete("/users/{user_id}/roles/{role_id}")
async def revoke_role_from_user(
    user_id: str,
    role_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    from app.core.models.role import UserRole as _UserRole
    uid = uuid.UUID(user_id)
    rid = uuid.UUID(role_id)
    existing = (await db.execute(
        select(_UserRole).where(_UserRole.user_id == uid, _UserRole.role_id == rid)
    )).scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Role assignment not found")
    await db.delete(existing)
    await db.commit()
    return {"revoked": True}


@router.post("/users/{user_id}/org-access", status_code=status.HTTP_201_CREATED)
async def grant_org_access(
    user_id: str,
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    """Grant a user access to an org node (company / BU). Idempotent."""
    org_node_id = body.get("org_node_id")
    if not org_node_id:
        raise HTTPException(status_code=400, detail="org_node_id is required")

    uid = uuid.UUID(user_id)
    oid = uuid.UUID(org_node_id)

    target = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    org = (await db.execute(select(OrgNode).where(OrgNode.id == oid))).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="Org node not found")

    existing = (await db.execute(
        select(UserOrgAccess).where(
            UserOrgAccess.user_id == uid, UserOrgAccess.org_node_id == oid
        )
    )).scalar_one_or_none()
    if existing:
        return {"granted": False, "message": "Org access already granted"}

    db.add(UserOrgAccess(id=uuid.uuid4(), user_id=uid, org_node_id=oid, is_default=False))
    await db.commit()
    return {"granted": True}


@router.delete("/users/{user_id}/org-access/{org_node_id}")
async def revoke_org_access(
    user_id: str,
    org_node_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    uid = uuid.UUID(user_id)
    oid = uuid.UUID(org_node_id)
    existing = (await db.execute(
        select(UserOrgAccess).where(
            UserOrgAccess.user_id == uid, UserOrgAccess.org_node_id == oid
        )
    )).scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Org access not found")
    await db.delete(existing)
    await db.commit()
    return {"revoked": True}


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


@router.get("/notifications")
async def list_notifications(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    notifications = await get_notifications(db, user.id)
    count = await get_unread_count(db, user.id)
    return {
        "unread_count": count,
        "notifications": [
            {
                "id": str(n.id),
                "title": n.title,
                "body": n.body,
                "module": n.module,
                "entity_type": n.entity_type,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in notifications
        ],
    }


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await mark_as_read(db, uuid.UUID(notification_id), user.id)
    return {"status": "ok"}


@router.post("/notifications/read-all")
async def read_all_notifications(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await mark_all_as_read(db, user.id)
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Tally Mappings
# ---------------------------------------------------------------------------


@router.get("/tally-mappings", response_model=list[TallyMappingResponse])
async def list_tally_mappings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    mappings = await get_all_mappings(db)
    return [
        TallyMappingResponse(
            id=str(m.id),
            org_node_id=str(m.org_node_id),
            tally_company_name=m.tally_company_name,
            tally_bridge_url=m.tally_bridge_url,
            is_active=m.is_active,
        )
        for m in mappings
    ]


@router.post("/tally-mappings", response_model=TallyMappingResponse)
async def create_tally_mapping(
    data: TallyMappingCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "create")),
):
    mapping = await map_company_to_tally(
        db,
        uuid.UUID(data.org_node_id),
        data.tally_company_name,
        data.tally_bridge_url,
        user.id,
    )
    return TallyMappingResponse(
        id=str(mapping.id),
        org_node_id=str(mapping.org_node_id),
        tally_company_name=mapping.tally_company_name,
        tally_bridge_url=mapping.tally_bridge_url,
        is_active=mapping.is_active,
    )


# ---------------------------------------------------------------------------
# Integration Status
# ---------------------------------------------------------------------------


@router.get(
    "/integration-status",
    response_model=list[IntegrationStatusResponse],
)
async def list_integration_statuses(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    result = await db.execute(
        select(ModuleIntegrationStatus).order_by(
            ModuleIntegrationStatus.module,
            ModuleIntegrationStatus.integration,
        )
    )
    rows = result.scalars().all()
    return [
        IntegrationStatusResponse(
            id=str(r.id),
            module=r.module,
            integration=r.integration,
            status=r.status,
            notes=r.notes,
        )
        for r in rows
    ]


@router.put(
    "/integration-status/{status_id}",
    response_model=IntegrationStatusResponse,
)
async def update_integration_status(
    status_id: str,
    data: IntegrationStatusUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    result = await db.execute(
        select(ModuleIntegrationStatus).where(
            ModuleIntegrationStatus.id == uuid.UUID(status_id)
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(
            status_code=404, detail="Integration status not found"
        )

    row.status = data.status
    if data.notes is not None:
        row.notes = data.notes
    row.updated_by = user.id

    await db.commit()
    await db.refresh(row)
    return IntegrationStatusResponse(
        id=str(row.id),
        module=row.module,
        integration=row.integration,
        status=row.status,
        notes=row.notes,
    )


# ---------------------------------------------------------------------------
# Error Logs
# ---------------------------------------------------------------------------


@router.get("/errors", response_model=list[ErrorLogResponse])
async def list_errors(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    resolved: bool | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    stmt = select(ErrorLog).order_by(ErrorLog.created_at.desc())
    if resolved is not None:
        stmt = stmt.where(ErrorLog.is_resolved == resolved)
    stmt = stmt.limit(limit).offset(offset)

    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        ErrorLogResponse(
            id=str(e.id),
            module=e.module,
            endpoint=e.endpoint,
            method=e.method,
            error_type=e.error_type,
            error_message=e.error_message,
            traceback=e.traceback,
            user_id=str(e.user_id) if e.user_id else None,
            company_id=str(e.company_id) if e.company_id else None,
            is_resolved=e.is_resolved,
            resolved_by=str(e.resolved_by) if e.resolved_by else None,
            resolved_at=e.resolved_at.isoformat() if e.resolved_at else None,
            resolution_notes=e.resolution_notes,
            created_at=e.created_at.isoformat(),
        )
        for e in rows
    ]


@router.put("/errors/{error_id}/resolve", response_model=ErrorLogResponse)
async def resolve_error(
    error_id: str,
    data: ErrorLogResolve,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    result = await db.execute(
        select(ErrorLog).where(ErrorLog.id == uuid.UUID(error_id))
    )
    error = result.scalar_one_or_none()
    if not error:
        raise HTTPException(status_code=404, detail="Error log not found")

    error.is_resolved = True
    error.resolved_by = user.id
    error.resolved_at = datetime.now(timezone.utc)
    error.resolution_notes = data.resolution_notes

    await db.commit()
    await db.refresh(error)
    return ErrorLogResponse(
        id=str(error.id),
        module=error.module,
        endpoint=error.endpoint,
        method=error.method,
        error_type=error.error_type,
        error_message=error.error_message,
        traceback=error.traceback,
        user_id=str(error.user_id) if error.user_id else None,
        company_id=str(error.company_id) if error.company_id else None,
        is_resolved=error.is_resolved,
        resolved_by=str(error.resolved_by) if error.resolved_by else None,
        resolved_at=error.resolved_at.isoformat() if error.resolved_at else None,
        resolution_notes=error.resolution_notes,
        created_at=error.created_at.isoformat(),
    )


# ====================================================================
# Phase 4 additions below.  Appended after Phase 0's endpoints.
# Phase 0 endpoints above: /org-nodes, /users, /notifications, /tally-mappings,
# /integration-status, /errors
# ====================================================================

from app.modules.admin import services as admin_services
from app.modules.admin.bulk_upload import parse_and_validate, get_csv_template
from app.modules.admin.models import (
    AdmBulkUploadLog, AdmNotice, AdmTask, AdmTaskChecklist, AdmTaskTimeLog,
)


# ---------------------------------------------------------------------------
# Master Entity CRUD (generic for all 9+ master types)
# ---------------------------------------------------------------------------


@router.get("/masters/{entity_type}", response_model=list[MasterEntityResponse])
async def list_masters(
    entity_type: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    return await admin_services.list_master_entities(db, entity_type, user.current_company_id)


@router.post("/masters/{entity_type}", response_model=MasterEntityResponse, status_code=status.HTTP_201_CREATED)
async def create_master(
    entity_type: str,
    data: MasterEntityCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    entity = await admin_services.create_master_entity(
        db, entity_type, data.name, data.code, user.current_company_id, user.id,
    )
    await db.commit()
    await db.refresh(entity)
    return entity


# ---------------------------------------------------------------------------
# Bulk Upload
# ---------------------------------------------------------------------------


@router.get("/bulk-upload/template/{entity_type}")
async def download_template(entity_type: str, user: User = Depends(get_current_user), _: None = Depends(has_permission("admin", "view"))):
    return PlainTextResponse(get_csv_template(entity_type), media_type="text/csv")


@router.post("/bulk-upload/validate", response_model=BulkUploadValidateResponse)
async def validate_upload(
    entity_type: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    content = (await file.read()).decode("utf-8")
    result = await parse_and_validate(content, entity_type, db, user.current_company_id)

    log = AdmBulkUploadLog(
        entity_type=entity_type,
        file_name=file.filename,
        file_path=f"/uploads/bulk/{file.filename}",
        total_rows=result["total_rows"],
        valid_rows=result["valid_rows"],
        error_rows=result["error_rows"],
        validation_result={"errors": result["errors"]},
        status="validated",
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    return BulkUploadValidateResponse(
        upload_id=log.id,
        entity_type=entity_type,
        total_rows=result["total_rows"],
        valid_rows=result["valid_rows"],
        error_rows=result["error_rows"],
        errors=result["errors"],
    )


# ---------------------------------------------------------------------------
# Task Management
# ---------------------------------------------------------------------------


@router.get("/tasks", response_model=list[TaskResponse])
async def list_tasks_endpoint(
    assigned_to: Optional[UUID] = None,
    task_status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    return await admin_services.list_tasks(db, user.current_company_id, assigned_to, task_status)


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    data: TaskCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    task = AdmTask(
        title=data.title,
        description=data.description,
        category=data.category,
        priority=data.priority,
        assigned_to=data.assigned_to,
        assigned_by=user.id,
        estimated_hours=data.estimated_hours,
        start_date=data.start_date,
        end_date=data.end_date,
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return task


@router.put("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    data: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "edit")),
):
    task = await db.get(AdmTask, task_id)
    if not task or task.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="Task not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "manager_remark":
            task.manager_remark = value
            task.remark_by = user.id
            task.remark_date = datetime.now(timezone.utc)
        else:
            setattr(task, field, value)
    task.updated_by = user.id
    if data.status == "completed":
        task.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(task)
    return task


# ---------------------------------------------------------------------------
# Notice Board
# ---------------------------------------------------------------------------


@router.get("/notices", response_model=list[NoticeResponse])
async def list_notices(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    return await admin_services.list_notices(db, user.current_company_id)


@router.post("/notices", response_model=NoticeResponse, status_code=status.HTTP_201_CREATED)
async def create_notice(
    data: NoticeCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    notice = AdmNotice(
        title=data.title,
        body=data.body,
        category=data.category,
        is_pinned=data.is_pinned,
        publish_date=data.publish_date,
        expiry_date=data.expiry_date,
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(notice)
    await db.commit()
    await db.refresh(notice)
    return notice


# ====================================================================
# Additional endpoints: roles, permissions, approval chains,
# transporters, audit log
# ====================================================================

from fastapi import Body  # noqa: E402

from app.core.models.approval import ApprovalChainConfig, ApprovalStep  # noqa: E402
from app.core.models.audit import AuditLog  # noqa: E402
from app.core.models.role import Permission, Role, RolePermission  # noqa: E402
from app.core.models.transporter import Transporter, TransporterBranch  # noqa: E402


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------


@router.get("/roles")
async def list_roles(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    result = await db.execute(
        select(
            Role,
            func.count(RolePermission.id).label("permission_count"),
        )
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .group_by(Role.id)
        .order_by(Role.name)
    )
    rows = result.all()
    return [
        {
            "id": str(role.id),
            "name": role.name,
            "description": role.description,
            "company_id": str(role.company_id) if role.company_id else None,
            "permission_count": int(permission_count or 0),
        }
        for role, permission_count in rows
    ]


@router.post("/roles", status_code=status.HTTP_201_CREATED)
async def create_role(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    name = data.get("name")
    if not name:
        raise HTTPException(status_code=400, detail="name is required")

    company_id = data.get("company_id") or (
        str(user.current_company_id) if user.current_company_id else None
    )
    if not company_id:
        raise HTTPException(status_code=400, detail="company_id is required")

    role = Role(
        id=uuid.uuid4(),
        name=name,
        description=data.get("description"),
        company_id=uuid.UUID(company_id),
    )
    db.add(role)
    await db.flush()

    permission_ids = data.get("permission_ids") or []
    for pid in permission_ids:
        db.add(
            RolePermission(
                id=uuid.uuid4(),
                role_id=role.id,
                permission_id=uuid.UUID(pid),
            )
        )

    await db.commit()
    await db.refresh(role)
    return {
        "id": str(role.id),
        "name": role.name,
        "description": role.description,
        "company_id": str(role.company_id) if role.company_id else None,
        "permission_count": len(permission_ids),
    }


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------


@router.get("/permissions")
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    result = await db.execute(
        select(Permission).order_by(
            Permission.module, Permission.action, Permission.scope.nulls_first()
        )
    )
    perms = result.scalars().all()
    return [
        {
            "id": str(p.id),
            "module": p.module,
            "action": p.action,
            "scope": p.scope,
        }
        for p in perms
    ]


# ---------------------------------------------------------------------------
# Approval Chains
# ---------------------------------------------------------------------------


@router.get("/approval-chains")
async def list_approval_chains(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    from sqlalchemy.orm import selectinload
    result = await db.execute(
        select(ApprovalChainConfig)
        .options(selectinload(ApprovalChainConfig.steps))
        .order_by(ApprovalChainConfig.entity_type, ApprovalChainConfig.name)
    )
    chains = result.scalars().all()

    # Resolve company names
    company_ids = {c.company_id for c in chains if c.company_id}
    company_names = {}
    if company_ids:
        from app.core.models.org import OrgNode
        org_result = await db.execute(
            select(OrgNode.id, OrgNode.name).where(OrgNode.id.in_(company_ids))
        )
        company_names = {row[0]: row[1] for row in org_result.fetchall()}

    # Resolve approver names
    approver_ids = set()
    for c in chains:
        for s in c.steps:
            if s.approver_id:
                approver_ids.add(s.approver_id)
    approver_names = {}
    if approver_ids:
        user_result = await db.execute(
            select(User.id, User.full_name).where(User.id.in_(approver_ids))
        )
        approver_names = {row[0]: row[1] for row in user_result.fetchall()}

    return [
        {
            "id": str(c.id),
            "company_id": str(c.company_id) if c.company_id else None,
            "company_name": company_names.get(c.company_id, ""),
            "entity_type": c.entity_type,
            "name": c.name,
            "is_active": c.is_active,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "steps_count": len(c.steps),
            "steps": [
                {
                    "id": str(s.id),
                    "step_order": s.step_order,
                    "approver_type": s.approver_type,
                    "approver_id": str(s.approver_id) if s.approver_id else None,
                    "approver_name": approver_names.get(s.approver_id, ""),
                    "can_skip": s.can_skip,
                }
                for s in sorted(c.steps, key=lambda x: x.step_order)
            ],
        }
        for c in chains
    ]


@router.post("/approval-chains", status_code=status.HTTP_201_CREATED)
async def create_approval_chain(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    name = data.get("name")
    entity_type = data.get("entity_type")
    if not name or not entity_type:
        raise HTTPException(
            status_code=400, detail="name and entity_type are required"
        )

    company_id = data.get("company_id") or (
        str(user.current_company_id) if user.current_company_id else None
    )
    if not company_id:
        raise HTTPException(status_code=400, detail="company_id is required")

    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=uuid.UUID(company_id),
        entity_type=entity_type,
        name=name,
        is_active=data.get("is_active", True),
    )
    db.add(chain)
    await db.flush()

    steps = data.get("steps") or []
    for idx, step_data in enumerate(steps, start=1):
        db.add(
            ApprovalStep(
                id=uuid.uuid4(),
                chain_id=chain.id,
                step_order=step_data.get("step_order", idx),
                approver_type=step_data.get("approver_type", "specific_user"),
                approver_id=uuid.UUID(step_data["approver_id"])
                if step_data.get("approver_id")
                else None,
                can_skip=step_data.get("can_skip", False),
                timeout_hours=step_data.get("timeout_hours"),
            )
        )

    await db.commit()
    await db.refresh(chain)
    return {
        "id": str(chain.id),
        "company_id": str(chain.company_id) if chain.company_id else None,
        "entity_type": chain.entity_type,
        "name": chain.name,
        "is_active": chain.is_active,
        "step_count": len(steps),
    }


# ---------------------------------------------------------------------------
# Holidays
# ---------------------------------------------------------------------------


@router.get("/holidays")
async def list_holidays(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    from app.core.models.base import Base
    result = await db.execute(text(
        "SELECT id, name, holiday_date, is_optional, org_node_id, created_at FROM hr_holiday ORDER BY holiday_date DESC"
    ))
    return [
        {
            "id": str(row[0]),
            "name": row[1],
            "holiday_date": row[2].isoformat() if row[2] else None,
            "is_optional": row[3],
            "created_at": row[4].isoformat() if hasattr(row[4], 'isoformat') else str(row[4]) if row[4] else None,
        }
        for row in result.fetchall()
    ]


@router.post("/holidays", status_code=status.HTTP_201_CREATED)
async def create_holiday(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    from datetime import date as _date
    holiday_date = data.get("holiday_date")
    if isinstance(holiday_date, str):
        holiday_date = _date.fromisoformat(holiday_date)

    holiday_id = uuid.uuid4()
    await db.execute(text("""
        INSERT INTO hr_holiday (id, name, holiday_date, is_optional, org_node_id, created_by)
        VALUES (:id, :name, :hd, :opt, :org, :u)
    """), {
        "id": str(holiday_id),
        "name": data.get("name", "Holiday"),
        "hd": holiday_date,
        "opt": data.get("is_optional", False),
        "org": str(user.current_company_id) if user.current_company_id else None,
        "u": str(user.id),
    })
    await db.commit()
    return {"id": str(holiday_id), "name": data.get("name")}


# ---------------------------------------------------------------------------
# Transporters
# ---------------------------------------------------------------------------


@router.get("/transporters")
async def list_transporters(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    result = await db.execute(
        select(Transporter)
        .where(Transporter.is_active == True)  # noqa: E712
        .order_by(Transporter.name)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "org_node_id": str(i.org_node_id) if i.org_node_id else None,
            "name": i.name,
            "contact_person": i.contact_person,
            "phone": i.phone,
            "email": i.email,
            "city": i.city,
            "state": i.state,
            "gst_no": i.gst_no,
            "is_active": i.is_active,
        }
        for i in items
    ]


@router.post("/transporters", status_code=status.HTTP_201_CREATED)
async def create_transporter(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "create")),
):
    name = data.get("name")
    if not name:
        raise HTTPException(status_code=400, detail="name is required")

    org_node_id = data.get("org_node_id") or (
        str(user.current_company_id) if user.current_company_id else None
    )
    if not org_node_id:
        raise HTTPException(status_code=400, detail="org_node_id is required")

    transporter = Transporter(
        id=uuid.uuid4(),
        org_node_id=uuid.UUID(org_node_id),
        name=name,
        contact_person=data.get("contact_person"),
        phone=data.get("phone"),
        email=data.get("email"),
        address=data.get("address"),
        city=data.get("city"),
        state=data.get("state"),
        gst_no=data.get("gst_no"),
        pan_no=data.get("pan_no"),
        contract_details=data.get("contract_details"),
        vehicle_types=data.get("vehicle_types"),
        is_active=data.get("is_active", True),
        created_by=user.id,
    )
    db.add(transporter)
    await db.commit()
    await db.refresh(transporter)
    return {
        "id": str(transporter.id),
        "org_node_id": str(transporter.org_node_id),
        "name": transporter.name,
        "contact_person": transporter.contact_person,
        "phone": transporter.phone,
        "email": transporter.email,
        "city": transporter.city,
        "state": transporter.state,
        "gst_no": transporter.gst_no,
        "is_active": transporter.is_active,
    }


# ---------------------------------------------------------------------------
# Audit Log
# ---------------------------------------------------------------------------


@router.get("/audit-log")
async def list_audit_log(
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0, ge=0),
    module: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(has_permission("admin", "view")),
):
    stmt = select(AuditLog).order_by(AuditLog.timestamp.desc())
    if module:
        stmt = stmt.where(AuditLog.module == module)
    stmt = stmt.limit(limit).offset(offset)

    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "user_id": str(r.user_id) if r.user_id else None,
            "company_id": str(r.company_id) if r.company_id else None,
            "module": r.module,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": str(r.entity_id) if r.entity_id else None,
            "old_values": r.old_values,
            "new_values": r.new_values,
            "ip_address": r.ip_address,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]
