# ARECHS Phase 0: Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the foundation that all 12 ARECHS modules plug into: Docker deployment, PostgreSQL database, authentication, RBAC, org hierarchy, approval engine, notifications, Tally Bridge, and the frontend shell with admin pages.

**Architecture:** Modular monolith. Single FastAPI backend with `core/` for shared infrastructure and `modules/` for business modules. Single Next.js 14 frontend. PostgreSQL database. Tally Bridge as a separate FastAPI service. All containerized with Docker Compose on Windows Server 2022 (27.107.115.66).

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (async), Alembic, PostgreSQL 16, Next.js 14 (App Router), TypeScript, TailwindCSS, shadcn/ui, Docker Compose, JWT (PyJWT), bcrypt (passlib)

**Spec:** `docs/superpowers/specs/2026-04-08-arechs-unified-erp-design.md`

---

## File Map

### Backend

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                          # FastAPI app, CORS, router mounting
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                    # Settings from environment
│   │   ├── database.py                  # Async PostgreSQL engine + session
│   │   ├── security.py                  # JWT encode/decode, password hashing
│   │   ├── dependencies.py              # get_current_user, has_permission, get_db
│   │   ├── tally_client.py              # HTTP client for Tally Bridge
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                  # SQLAlchemy declarative base + mixins
│   │   │   ├── org.py                   # OrgNode
│   │   │   ├── user.py                  # User, UserOrgAccess
│   │   │   ├── role.py                  # Role, Permission, RolePermission, UserRole
│   │   │   ├── approval.py             # ApprovalChainConfig, ApprovalStep, ApprovalInstance, ApprovalAction
│   │   │   ├── notification.py          # Notification
│   │   │   ├── audit.py                # AuditLog
│   │   │   ├── tally.py                # TallyCompanyMap
│   │   │   ├── integration_status.py   # ModuleIntegrationStatus
│   │   │   └── geo.py                  # Country, State, District, City
│   │   └── services/
│   │       ├── __init__.py
│   │       ├── auth_service.py          # Login, refresh, switch-company logic
│   │       ├── org_service.py           # Org tree CRUD + recursive queries
│   │       ├── user_service.py          # User CRUD + hierarchy queries
│   │       ├── role_service.py          # Role/permission CRUD
│   │       ├── approval_service.py      # Approval engine: submit, approve, reject
│   │       ├── notification_service.py  # Create + send notifications (in-app + email)
│   │       └── tally_service.py         # Tally company mapping + sync
│   │
│   └── modules/
│       └── admin/
│           ├── __init__.py
│           ├── router.py                # /api/admin/* endpoints
│           └── schemas.py               # Pydantic schemas for admin API
│
├── alembic/
│   ├── env.py
│   └── versions/                        # Migration files
├── alembic.ini
├── tests/
│   ├── conftest.py                      # Test fixtures: test DB, test client, test user
│   ├── test_auth.py
│   ├── test_org.py
│   ├── test_rbac.py
│   ├── test_approval.py
│   ├── test_notification.py
│   ├── test_tally_mapping.py
│   └── test_admin_api.py
├── requirements.txt
├── Dockerfile
└── seed.py                              # Initial data seeding script
```

### Tally Bridge

```
tally-bridge/                            # Already built - just containerize
├── main.py
├── tally_client.py
├── config.py
├── requirements.txt
└── Dockerfile
```

### Frontend

```
frontend/
├── app/
│   ├── layout.tsx                       # Root layout
│   ├── (auth)/
│   │   └── login/page.tsx               # Login page
│   ├── (app)/
│   │   ├── layout.tsx                   # App shell: sidebar + header
│   │   ├── dashboard/page.tsx           # Landing dashboard
│   │   └── admin/
│   │       ├── org-tree/page.tsx        # Visual org tree editor
│   │       ├── users/page.tsx           # User management
│   │       ├── roles/page.tsx           # Role + permission management
│   │       ├── approvals/page.tsx       # Approval chain config
│   │       ├── tally-mapping/page.tsx   # Tally company mapping
│   │       ├── integration/page.tsx     # Module integration status
│   │       └── audit-log/page.tsx       # Audit log viewer
│   └── globals.css
├── components/
│   ├── ui/                              # shadcn/ui components (auto-generated)
│   ├── shared/
│   │   ├── DataTable.tsx                # Reusable server-paginated table
│   │   ├── EntityForm.tsx               # Schema-driven form builder
│   │   └── ApprovalTimeline.tsx         # Approval status + action component
│   ├── layout/
│   │   ├── Sidebar.tsx                  # Permission-aware sidebar navigation
│   │   ├── Header.tsx                   # Company switcher + notifications + search
│   │   ├── NotificationBell.tsx         # Bell icon with unread count + dropdown
│   │   ├── CompanySwitcher.tsx          # Company selection dropdown
│   │   ├── ModuleSearch.tsx             # Ctrl+K module search
│   │   └── IntegrationBanner.tsx        # Red exclamation for pending integrations
│   └── auth/
│       └── AuthProvider.tsx             # JWT context, refresh logic, company context
├── lib/
│   ├── api.ts                           # Fetch wrapper with auth headers
│   ├── auth.ts                          # Token storage, refresh, company switching
│   └── types.ts                         # Shared TypeScript types
├── middleware.ts                         # Auth redirect middleware
├── next.config.js
├── tailwind.config.ts
├── package.json
├── tsconfig.json
└── Dockerfile
```

### Root

```
docker-compose.yml
deploy.sh
backup.sh
.env.example
.gitignore
CLAUDE.md
```

---

## Task 1: Project Scaffold + Docker Compose

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`
- Create: `.gitignore`
- Create: `CLAUDE.md`
- Create: `deploy.sh`
- Create: `backup.sh`
- Create: `backend/requirements.txt`
- Create: `backend/Dockerfile`
- Create: `backend/app/__init__.py`
- Create: `backend/app/main.py`
- Create: `tally-bridge/Dockerfile`
- Create: `frontend/package.json`
- Create: `frontend/Dockerfile`

- [ ] **Step 1: Create project root files**

```yaml
# docker-compose.yml
version: "3.8"

services:
  postgres:
    image: postgres:16
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${DB_NAME:-arechs}
      POSTGRES_USER: ${DB_USER:-arechs}
      POSTGRES_PASSWORD: ${DB_PASSWORD:?DB_PASSWORD required}
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${DB_USER:-arechs}"]
      interval: 5s
      timeout: 5s
      retries: 5

  backend:
    build: ./backend
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    environment:
      DATABASE_URL: postgresql+asyncpg://${DB_USER:-arechs}:${DB_PASSWORD}@postgres:5432/${DB_NAME:-arechs}
      TALLY_BRIDGE_URL: http://tally-bridge:9090
      JWT_SECRET: ${JWT_SECRET:?JWT_SECRET required}
      JWT_ACCESS_EXPIRE_MINUTES: ${JWT_ACCESS_EXPIRE_MINUTES:-30}
      JWT_REFRESH_EXPIRE_DAYS: ${JWT_REFRESH_EXPIRE_DAYS:-7}
      SMTP_HOST: ${SMTP_HOST:-localhost}
      SMTP_PORT: ${SMTP_PORT:-25}
      SMTP_USER: ${SMTP_USER:-}
      SMTP_PASSWORD: ${SMTP_PASSWORD:-}
      SMTP_FROM: ${SMTP_FROM:-noreply@rmc.in}
      OLD_ERP_HOST: ${OLD_ERP_HOST:-203.115.112.61}
      OLD_ERP_PORT: ${OLD_ERP_PORT:-1433}
      OLD_ERP_DB: ${OLD_ERP_DB:-RMCPL}
      OLD_ERP_USER: ${OLD_ERP_USER:-sa}
      OLD_ERP_PASSWORD: ${OLD_ERP_PASSWORD:-}
      NEW_ERP_HOST: ${NEW_ERP_HOST:-27.107.115.66}
      NEW_ERP_DB: ${NEW_ERP_DB:-scpl}
    volumes:
      - uploads:/app/uploads
    ports:
      - "8000:8000"

  frontend:
    build: ./frontend
    restart: unless-stopped
    depends_on:
      - backend
    environment:
      NEXT_PUBLIC_API_URL: ${API_URL:-http://localhost:8000}
    ports:
      - "3000:3000"

  tally-bridge:
    build: ./tally-bridge
    restart: unless-stopped
    environment:
      TALLY_HOST: ${TALLY_HOST:-203.115.112.60}
      TALLY_PORT: ${TALLY_PORT:-19097}
      DEFAULT_COMPANY: ${TALLY_DEFAULT_COMPANY:-RMCPL}
    ports:
      - "9090:9090"

volumes:
  pgdata:
  uploads:
```

```env
# .env.example
DB_NAME=arechs
DB_USER=arechs
DB_PASSWORD=change_me
JWT_SECRET=change_me_to_random_64_chars
JWT_ACCESS_EXPIRE_MINUTES=30
JWT_REFRESH_EXPIRE_DAYS=7
SMTP_HOST=localhost
SMTP_PORT=25
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=noreply@rmc.in
TALLY_HOST=203.115.112.60
TALLY_PORT=19097
TALLY_DEFAULT_COMPANY=RMCPL
OLD_ERP_HOST=203.115.112.61
OLD_ERP_PORT=1433
OLD_ERP_DB=RMCPL
OLD_ERP_USER=sa
OLD_ERP_PASSWORD=change_me
NEW_ERP_HOST=27.107.115.66
NEW_ERP_DB=scpl
API_URL=http://localhost:8000
```

```gitignore
# .gitignore
__pycache__/
*.pyc
.env
*.db
node_modules/
.next/
dist/
.venv/
uploads/
backups/
```

```markdown
# CLAUDE.md
# ARECHS - Unified ERP

## Quick Start
```bash
cp .env.example .env  # edit with real values
docker compose up -d
docker compose exec backend alembic upgrade head
docker compose exec backend python seed.py
```

## Stack
- Backend: FastAPI + SQLAlchemy 2.0 (async) + Alembic
- Frontend: Next.js 14 (App Router) + TypeScript + TailwindCSS + shadcn/ui
- Database: PostgreSQL 16
- Tally: Bridge API (separate service, read-only Phase 1)

## Module Structure
Each module in `backend/app/modules/<name>/` has:
- `api.py` - public interface for other modules (import this)
- `router.py` - HTTP endpoints mounted at `/api/<name>/`
- `models.py` - SQLAlchemy models (table prefix: `<name>_`)
- `schemas.py` - Pydantic request/response schemas
- `services.py` - business logic

NEVER import another module's models directly. Use its `api.py`.

## Tests
```bash
docker compose exec backend pytest -v
```

## Deploy
```bash
./deploy.sh
```
```

```bash
#!/bin/bash
# deploy.sh
set -e
cd "$(dirname "$0")"
echo "Pulling latest code..."
git pull origin main
echo "Building containers..."
docker compose build
echo "Starting services..."
docker compose up -d --remove-orphans
echo "Running migrations..."
docker compose exec backend alembic upgrade head
echo "Deploy complete."
```

```bash
#!/bin/bash
# backup.sh
set -e
TIMESTAMP=$(date +%Y%m%d_%H%M)
BACKUP_DIR="/backups"
mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/files"
echo "Backing up database..."
docker compose exec -T postgres pg_dump -U arechs arechs > "$BACKUP_DIR/db/arechs_${TIMESTAMP}.sql"
echo "Backing up uploads..."
docker compose cp backend:/app/uploads - | gzip > "$BACKUP_DIR/files/uploads_${TIMESTAMP}.tar.gz"
echo "Cleaning old backups (>30 days)..."
find "$BACKUP_DIR/db" -name "arechs_*.sql" -mtime +30 -delete
find "$BACKUP_DIR/files" -name "uploads_*.tar.gz" -mtime +30 -delete
echo "Backup complete: $TIMESTAMP"
```

- [ ] **Step 2: Create backend scaffold**

```txt
# backend/requirements.txt
fastapi==0.115.0
uvicorn[standard]==0.30.0
sqlalchemy[asyncio]==2.0.35
asyncpg==0.30.0
alembic==1.14.1
psycopg2-binary==2.9.10
pydantic[email]==2.10.0
pydantic-settings==2.7.0
passlib[bcrypt]==1.7.4
python-jose[cryptography]==3.3.0
httpx==0.28.0
python-multipart==0.0.18
aiosmtplib==3.0.2
pyodbc==5.2.0
pytest==8.3.4
pytest-asyncio==0.25.0
httpx==0.28.0
```

```dockerfile
# backend/Dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    unixodbc-dev gcc g++ curl gnupg2 && \
    curl https://packages.microsoft.com/keys/microsoft.asc | apt-key add - && \
    curl https://packages.microsoft.com/config/debian/12/prod.list > /etc/apt/sources.list.d/mssql-release.list && \
    apt-get update && ACCEPT_EULA=Y apt-get install -y msodbcsql18 && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```python
# backend/app/__init__.py
```

```python
# backend/app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="ARECHS", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "arechs-backend"}
```

- [ ] **Step 3: Create tally-bridge Dockerfile**

The tally-bridge code already exists at `/Users/shaurya/Desktop/Plutos/Varun Work/tally-bridge/`. Copy it into the repo and add a Dockerfile.

```dockerfile
# tally-bridge/Dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9090"]
```

Run: Copy tally-bridge source files:
```bash
cp /Users/shaurya/Desktop/Plutos/Varun\ Work/tally-bridge/main.py tally-bridge/
cp /Users/shaurya/Desktop/Plutos/Varun\ Work/tally-bridge/tally_client.py tally-bridge/
cp /Users/shaurya/Desktop/Plutos/Varun\ Work/tally-bridge/config.py tally-bridge/
cp /Users/shaurya/Desktop/Plutos/Varun\ Work/tally-bridge/requirements.txt tally-bridge/
```

- [ ] **Step 4: Create minimal frontend scaffold**

```json
// frontend/package.json
{
  "name": "arechs-frontend",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start"
  },
  "dependencies": {
    "next": "14.2.20",
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@types/node": "^22.0.0",
    "@types/react": "^18.3.0",
    "typescript": "^5.6.0",
    "tailwindcss": "^3.4.0",
    "postcss": "^8.4.0",
    "autoprefixer": "^10.4.0"
  }
}
```

```dockerfile
# frontend/Dockerfile
FROM node:20-slim

WORKDIR /app

COPY package.json ./
RUN npm install

COPY . .
RUN npm run build

CMD ["npm", "start"]
```

- [ ] **Step 5: Verify Docker Compose starts**

Run: `docker compose up -d --build`
Expected: All 4 services start. `docker compose ps` shows all healthy.

Run: `curl http://localhost:8000/health`
Expected: `{"status":"ok","service":"arechs-backend"}`

Run: `curl http://localhost:9090/health`
Expected: Tally Bridge health response (may fail if Tally server not reachable from dev machine - that's OK)

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat: project scaffold with Docker Compose, backend, frontend, tally-bridge"
```

---

## Task 2: Database + Alembic + Core Models

**Files:**
- Create: `backend/app/core/__init__.py`
- Create: `backend/app/core/config.py`
- Create: `backend/app/core/database.py`
- Create: `backend/app/core/models/__init__.py`
- Create: `backend/app/core/models/base.py`
- Create: `backend/app/core/models/org.py`
- Create: `backend/app/core/models/user.py`
- Create: `backend/app/core/models/role.py`
- Create: `backend/app/core/models/approval.py`
- Create: `backend/app/core/models/notification.py`
- Create: `backend/app/core/models/audit.py`
- Create: `backend/app/core/models/tally.py`
- Create: `backend/app/core/models/integration_status.py`
- Create: `backend/app/core/models/geo.py`
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`

- [ ] **Step 1: Create config**

```python
# backend/app/core/__init__.py
```

```python
# backend/app/core/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://arechs:arechs@localhost:5432/arechs"
    JWT_SECRET: str = "dev-secret-change-in-production"
    JWT_ACCESS_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_EXPIRE_DAYS: int = 7
    JWT_ALGORITHM: str = "HS256"

    TALLY_BRIDGE_URL: str = "http://localhost:9090"

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 25
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@rmc.in"

    OLD_ERP_HOST: str = "203.115.112.61"
    OLD_ERP_PORT: int = 1433
    OLD_ERP_DB: str = "RMCPL"
    OLD_ERP_USER: str = "sa"
    OLD_ERP_PASSWORD: str = ""

    NEW_ERP_HOST: str = "27.107.115.66"
    NEW_ERP_DB: str = "scpl"

    class Config:
        env_file = ".env"


settings = Settings()
```

- [ ] **Step 2: Create database connection**

```python
# backend/app/core/database.py
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()
```

- [ ] **Step 3: Create base model with mixins**

```python
# backend/app/core/models/__init__.py
from app.core.models.base import Base
from app.core.models.org import OrgNode
from app.core.models.user import User, UserOrgAccess
from app.core.models.role import Role, Permission, RolePermission, UserRole
from app.core.models.approval import (
    ApprovalChainConfig,
    ApprovalStep,
    ApprovalInstance,
    ApprovalAction,
)
from app.core.models.notification import Notification
from app.core.models.audit import AuditLog
from app.core.models.tally import TallyCompanyMap
from app.core.models.integration_status import ModuleIntegrationStatus
from app.core.models.geo import Country, State, District, City

__all__ = [
    "Base",
    "OrgNode",
    "User",
    "UserOrgAccess",
    "Role",
    "Permission",
    "RolePermission",
    "UserRole",
    "ApprovalChainConfig",
    "ApprovalStep",
    "ApprovalInstance",
    "ApprovalAction",
    "Notification",
    "AuditLog",
    "TallyCompanyMap",
    "ModuleIntegrationStatus",
    "Country",
    "State",
    "District",
    "City",
]
```

```python
# backend/app/core/models/base.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )


class UUIDMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
```

- [ ] **Step 4: Create org model**

```python
# backend/app/core/models/org.py
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class OrgNode(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "org_node"

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    node_type: Mapped[str] = mapped_column(String(50))  # company, business_unit, etc.
    name: Mapped[str] = mapped_column(String(255))
    code: Mapped[str | None] = mapped_column(String(50), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    parent = relationship("OrgNode", remote_side="OrgNode.id", back_populates="children")
    children = relationship("OrgNode", back_populates="parent", order_by="OrgNode.sort_order")
```

- [ ] **Step 5: Create user model**

```python
# backend/app/core/models/user.py
import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class User(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    org_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    reports_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False)

    org_node = relationship("OrgNode")
    manager = relationship("User", remote_side="User.id")
    org_access = relationship("UserOrgAccess", back_populates="user")
    roles = relationship("UserRole", back_populates="user")


class UserOrgAccess(Base, UUIDMixin):
    __tablename__ = "user_org_access"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

    user = relationship("User", back_populates="org_access")
    org_node = relationship("OrgNode")
```

- [ ] **Step 6: Create role + permission models**

```python
# backend/app/core/models/role.py
import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class Permission(Base, UUIDMixin):
    __tablename__ = "permission"

    module: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))  # view, create, edit, delete, approve, export


class Role(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "role"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    permissions = relationship("RolePermission", back_populates="role")


class RolePermission(Base, UUIDMixin):
    __tablename__ = "role_permission"

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("role.id"), index=True
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("permission.id")
    )
    role = relationship("Role", back_populates="permissions")
    permission = relationship("Permission")


class UserRole(Base, UUIDMixin):
    __tablename__ = "user_role"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("role.id")
    )
    user = relationship("User", back_populates="roles")
    role = relationship("Role")
```

- [ ] **Step 7: Create approval, notification, audit, tally, integration, geo models**

```python
# backend/app/core/models/approval.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class ApprovalChainConfig(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "approval_chain_config"

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    entity_type: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    steps = relationship("ApprovalStep", back_populates="chain", order_by="ApprovalStep.step_order")


class ApprovalStep(Base, UUIDMixin):
    __tablename__ = "approval_step"

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_chain_config.id")
    )
    step_order: Mapped[int] = mapped_column(Integer)
    approver_type: Mapped[str] = mapped_column(String(50))  # specific_user, reports_to, role, org_node_head
    approver_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    can_skip: Mapped[bool] = mapped_column(Boolean, default=False)
    timeout_hours: Mapped[int | None] = mapped_column(Integer)
    chain = relationship("ApprovalChainConfig", back_populates="steps")


class ApprovalInstance(Base, UUIDMixin):
    __tablename__ = "approval_instance"

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_chain_config.id")
    )
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(50), default="pending")  # pending, approved, rejected, escalated
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actions = relationship("ApprovalAction", back_populates="instance", order_by="ApprovalAction.acted_at")


class ApprovalAction(Base, UUIDMixin):
    __tablename__ = "approval_action"

    instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_instance.id")
    )
    step_order: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(50))  # approved, rejected, escalated, skipped
    acted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    remarks: Mapped[str | None] = mapped_column(Text)
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    instance = relationship("ApprovalInstance", back_populates="actions")
```

```python
# backend/app/core/models/notification.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, UUIDMixin


class Notification(Base, UUIDMixin):
    __tablename__ = "notification"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str | None] = mapped_column(Text)
    module: Mapped[str | None] = mapped_column(String(50))
    entity_type: Mapped[str | None] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str] = mapped_column(String(20), default="both")  # in_app, email, both
    email_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

```python
# backend/app/core/models/audit.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, UUIDMixin


class AuditLog(Base, UUIDMixin):
    __tablename__ = "audit_log"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    module: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    old_values: Mapped[dict | None] = mapped_column(JSONB)
    new_values: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
```

```python
# backend/app/core/models/tally.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, UUIDMixin


class TallyCompanyMap(Base, UUIDMixin):
    __tablename__ = "tally_company_map"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), unique=True
    )
    tally_company_name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mapped_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    mapped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    org_node = relationship("OrgNode")
```

```python
# backend/app/core/models/integration_status.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, UUIDMixin


class ModuleIntegrationStatus(Base, UUIDMixin):
    __tablename__ = "module_integration_status"

    module: Mapped[str] = mapped_column(String(50))
    integration: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # connected, pending, not_applicable
    notes: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

```python
# backend/app/core/models/geo.py
import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, UUIDMixin


class Country(Base, UUIDMixin):
    __tablename__ = "country"
    name: Mapped[str] = mapped_column(String(100), unique=True)
    code: Mapped[str | None] = mapped_column(String(3))


class State(Base, UUIDMixin):
    __tablename__ = "state"
    name: Mapped[str] = mapped_column(String(100))
    country_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("country.id")
    )


class District(Base, UUIDMixin):
    __tablename__ = "district"
    name: Mapped[str] = mapped_column(String(100))
    state_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("state.id")
    )


class City(Base, UUIDMixin):
    __tablename__ = "city"
    name: Mapped[str] = mapped_column(String(100))
    district_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("district.id")
    )
```

- [ ] **Step 8: Set up Alembic**

```ini
# backend/alembic.ini
[alembic]
script_location = alembic
sqlalchemy.url = postgresql://arechs:arechs@localhost:5432/arechs

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

```python
# backend/alembic/env.py
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import settings
from app.core.models import Base  # noqa: F401 - registers all models

config = context.config
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("+asyncpg", ""))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations():
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online():
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 9: Generate and run initial migration**

Run:
```bash
cd backend
alembic revision --autogenerate -m "initial schema: org, user, role, approval, notification, audit, tally, geo"
alembic upgrade head
```

Expected: Migration file created in `backend/alembic/versions/`. All tables created in PostgreSQL.

- [ ] **Step 10: Commit**

```bash
git add -A
git commit -m "feat: core database models and Alembic migrations

Models: OrgNode, User, UserOrgAccess, Role, Permission, RolePermission,
UserRole, ApprovalChainConfig, ApprovalStep, ApprovalInstance, ApprovalAction,
Notification, AuditLog, TallyCompanyMap, ModuleIntegrationStatus, Country,
State, District, City"
```

---

## Task 3: Authentication Service

**Files:**
- Create: `backend/app/core/security.py`
- Create: `backend/app/core/services/__init__.py`
- Create: `backend/app/core/services/auth_service.py`
- Create: `backend/app/core/dependencies.py`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_auth.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write auth tests**

```python
# backend/tests/conftest.py
import asyncio
import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.models import Base, OrgNode, User
from app.core.database import get_db
from app.core.security import hash_password
from app.main import app

TEST_DB_URL = "postgresql+asyncpg://arechs:arechs@localhost:5432/arechs_test"

engine = create_async_engine(TEST_DB_URL)
test_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def override_get_db():
    async with test_session() as session:
        try:
            yield session
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


@pytest_asyncio.fixture
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with test_session() as session:
        yield session


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def test_company(db: AsyncSession) -> OrgNode:
    company = OrgNode(
        id=uuid.uuid4(),
        node_type="company",
        name="Test Company",
        code="TEST",
        is_active=True,
    )
    db.add(company)
    await db.commit()
    await db.refresh(company)
    return company


@pytest_asyncio.fixture
async def test_user(db: AsyncSession, test_company: OrgNode) -> User:
    from app.core.models import UserOrgAccess

    user = User(
        id=uuid.uuid4(),
        email="test@rmc.in",
        password_hash=hash_password("testpass123"),
        full_name="Test User",
        org_node_id=test_company.id,
        is_active=True,
        is_superadmin=True,
    )
    db.add(user)
    await db.flush()

    access = UserOrgAccess(
        user_id=user.id,
        org_node_id=test_company.id,
        is_default=True,
    )
    db.add(access)
    await db.commit()
    await db.refresh(user)
    return user
```

```python
# backend/tests/test_auth.py
import pytest
from httpx import AsyncClient

from app.core.models import User


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient, test_user: User):
    response = await client.post(
        "/api/auth/login",
        json={"email": "test@rmc.in", "password": "testpass123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["email"] == "test@rmc.in"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient, test_user: User):
    response = await client.post(
        "/api/auth/login",
        json={"email": "test@rmc.in", "password": "wrongpass"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(client: AsyncClient):
    response = await client.post(
        "/api/auth/login",
        json={"email": "nobody@rmc.in", "password": "test"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_me_endpoint(client: AsyncClient, test_user: User):
    login = await client.post(
        "/api/auth/login",
        json={"email": "test@rmc.in", "password": "testpass123"},
    )
    token = login.json()["access_token"]

    response = await client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["email"] == "test@rmc.in"


@pytest.mark.asyncio
async def test_me_no_token(client: AsyncClient):
    response = await client.get("/api/auth/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient, test_user: User):
    login = await client.post(
        "/api/auth/login",
        json={"email": "test@rmc.in", "password": "testpass123"},
    )
    refresh = login.json()["refresh_token"]

    response = await client.post(
        "/api/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_auth.py -v`
Expected: FAIL - modules not yet implemented

- [ ] **Step 3: Implement security utilities**

```python
# backend/app/core/security.py
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_ACCESS_EXPIRE_MINUTES)
    to_encode = {**data, "exp": expire, "type": "access"}
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(data: dict) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS)
    to_encode = {**data, "exp": expire, "type": "refresh"}
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None
```

- [ ] **Step 4: Implement auth service**

```python
# backend/app/core/services/__init__.py
```

```python
# backend/app/core/services/auth_service.py
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.user import User, UserOrgAccess
from app.core.security import create_access_token, create_refresh_token, decode_token, verify_password


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    result = await db.execute(
        select(User)
        .where(User.email == email, User.is_active == True)
        .options(selectinload(User.org_access))
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        return None
    return user


async def login(db: AsyncSession, email: str, password: str) -> dict | None:
    user = await authenticate_user(db, email, password)
    if not user:
        return None

    default_access = next(
        (a for a in user.org_access if a.is_default),
        user.org_access[0] if user.org_access else None,
    )
    company_id = str(default_access.org_node_id) if default_access else None

    token_data = {"sub": str(user.id), "company_id": company_id}
    return {
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "company_id": company_id,
            "is_superadmin": user.is_superadmin,
        },
    }


async def refresh_access_token(db: AsyncSession, refresh_token: str) -> dict | None:
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        return None

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        return None

    token_data = {"sub": str(user.id), "company_id": payload.get("company_id")}
    return {"access_token": create_access_token(token_data)}


async def switch_company(db: AsyncSession, user_id: uuid.UUID, target_company_id: uuid.UUID) -> dict | None:
    result = await db.execute(
        select(UserOrgAccess).where(
            UserOrgAccess.user_id == user_id,
            UserOrgAccess.org_node_id == target_company_id,
        )
    )
    if not result.scalar_one_or_none():
        return None

    token_data = {"sub": str(user_id), "company_id": str(target_company_id)}
    return {"access_token": create_access_token(token_data)}
```

- [ ] **Step 5: Implement dependencies**

```python
# backend/app/core/dependencies.py
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.models.role import Permission, RolePermission, UserRole
from app.core.models.user import User
from app.core.security import decode_token

bearer_scheme = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user_id = payload.get("sub")
    result = await db.execute(
        select(User)
        .where(User.id == uuid.UUID(user_id), User.is_active == True)
        .options(selectinload(User.org_access))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    user.current_company_id = uuid.UUID(payload["company_id"]) if payload.get("company_id") else None
    return user


def has_permission(module: str, action: str):
    async def checker(
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if user.is_superadmin:
            return user

        result = await db.execute(
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(
                UserRole.user_id == user.id,
                Permission.module == module,
                Permission.action == action,
            )
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return checker
```

- [ ] **Step 6: Add auth routes to main.py**

```python
# backend/app/main.py
import uuid

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.models.user import User
from app.core.services.auth_service import login, refresh_access_token, switch_company

app = FastAPI(title="ARECHS", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "arechs-backend"}


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class SwitchCompanyRequest(BaseModel):
    company_id: str


@app.post("/api/auth/login")
async def auth_login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await login(db, req.email, req.password)
    if not result:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return result


@app.post("/api/auth/refresh")
async def auth_refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    result = await refresh_access_token(db, req.refresh_token)
    if not result:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    return result


@app.post("/api/auth/switch-company")
async def auth_switch_company(
    req: SwitchCompanyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await switch_company(db, user.id, uuid.UUID(req.company_id))
    if not result:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to this company")
    return result


@app.get("/api/auth/me")
async def auth_me(user: User = Depends(get_current_user)):
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_superadmin": user.is_superadmin,
        "company_id": str(user.current_company_id) if hasattr(user, "current_company_id") and user.current_company_id else None,
        "companies": [
            {"org_node_id": str(a.org_node_id), "is_default": a.is_default}
            for a in user.org_access
        ],
    }
```

- [ ] **Step 7: Run tests**

Run: `cd backend && pytest tests/test_auth.py -v`
Expected: All 6 tests PASS

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat: JWT authentication with login, refresh, switch-company, RBAC dependencies"
```

---

## Task 4: Org Tree + User Hierarchy Services

**Files:**
- Create: `backend/app/core/services/org_service.py`
- Create: `backend/app/core/services/user_service.py`
- Create: `backend/tests/test_org.py`
- Create: `backend/tests/test_rbac.py`

- [ ] **Step 1: Write org tree + hierarchy tests**

```python
# backend/tests/test_org.py
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User, UserOrgAccess
from app.core.security import hash_password
from app.core.services.org_service import get_org_subtree, get_accessible_org_nodes
from app.core.services.user_service import get_visible_user_ids


@pytest.mark.asyncio
async def test_org_subtree(db: AsyncSession, test_company: OrgNode):
    bu = OrgNode(
        id=uuid.uuid4(),
        parent_id=test_company.id,
        node_type="business_unit",
        name="Paper & Pulp",
        code="PP",
    )
    db.add(bu)
    await db.commit()

    subtree = await get_org_subtree(db, test_company.id)
    ids = [n.id for n in subtree]
    assert test_company.id in ids
    assert bu.id in ids


@pytest.mark.asyncio
async def test_hierarchy_visibility(db: AsyncSession, test_company: OrgNode):
    manager = User(
        id=uuid.uuid4(),
        email="manager@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Manager",
        org_node_id=test_company.id,
        is_active=True,
    )
    subordinate = User(
        id=uuid.uuid4(),
        email="sub@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Subordinate",
        org_node_id=test_company.id,
        reports_to=manager.id,
        is_active=True,
    )
    db.add_all([manager, subordinate])
    await db.commit()

    visible = await get_visible_user_ids(db, manager.id)
    assert manager.id in visible
    assert subordinate.id in visible

    visible_sub = await get_visible_user_ids(db, subordinate.id)
    assert subordinate.id in visible_sub
    assert manager.id not in visible_sub
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_org.py -v`
Expected: FAIL - services not yet implemented

- [ ] **Step 3: Implement org service**

```python
# backend/app/core/services/org_service.py
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.org import OrgNode


async def get_org_subtree(db: AsyncSession, root_id: uuid.UUID) -> list[OrgNode]:
    query = text("""
        WITH RECURSIVE subtree AS (
            SELECT id, parent_id, node_type, name, code, is_active, sort_order
            FROM org_node WHERE id = :root_id
            UNION ALL
            SELECT o.id, o.parent_id, o.node_type, o.name, o.code, o.is_active, o.sort_order
            FROM org_node o JOIN subtree s ON o.parent_id = s.id
        )
        SELECT id FROM subtree WHERE is_active = true
    """)
    result = await db.execute(query, {"root_id": root_id})
    node_ids = [row[0] for row in result.fetchall()]

    from sqlalchemy import select
    nodes = await db.execute(
        select(OrgNode).where(OrgNode.id.in_(node_ids)).order_by(OrgNode.sort_order)
    )
    return list(nodes.scalars().all())


async def get_org_subtree_ids(db: AsyncSession, root_id: uuid.UUID) -> list[uuid.UUID]:
    query = text("""
        WITH RECURSIVE subtree AS (
            SELECT id FROM org_node WHERE id = :root_id AND is_active = true
            UNION ALL
            SELECT o.id FROM org_node o JOIN subtree s ON o.parent_id = s.id WHERE o.is_active = true
        )
        SELECT id FROM subtree
    """)
    result = await db.execute(query, {"root_id": root_id})
    return [row[0] for row in result.fetchall()]


async def get_accessible_org_nodes(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Get all org node IDs a user can access (their org node subtree + explicit grants)."""
    from app.core.models.user import User, UserOrgAccess
    from sqlalchemy import select

    user_result = await db.execute(select(User.org_node_id).where(User.id == user_id))
    user_org_node_id = user_result.scalar_one_or_none()

    all_ids: set[uuid.UUID] = set()

    if user_org_node_id:
        subtree_ids = await get_org_subtree_ids(db, user_org_node_id)
        all_ids.update(subtree_ids)

    grants = await db.execute(
        select(UserOrgAccess.org_node_id).where(UserOrgAccess.user_id == user_id)
    )
    for row in grants.fetchall():
        grant_subtree = await get_org_subtree_ids(db, row[0])
        all_ids.update(grant_subtree)

    return list(all_ids)
```

- [ ] **Step 4: Implement user service**

```python
# backend/app/core/services/user_service.py
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def get_visible_user_ids(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Get all user IDs visible to this user (self + entire reports_to subtree)."""
    query = text("""
        WITH RECURSIVE subtree AS (
            SELECT id FROM "user" WHERE id = :user_id
            UNION ALL
            SELECT u.id FROM "user" u JOIN subtree s ON u.reports_to = s.id
            WHERE u.is_active = true
        )
        SELECT id FROM subtree
    """)
    result = await db.execute(query, {"user_id": user_id})
    return [row[0] for row in result.fetchall()]
```

- [ ] **Step 5: Run tests**

Run: `cd backend && pytest tests/test_org.py -v`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat: org tree recursive queries and user hierarchy visibility"
```

---

## Task 5: Approval Engine Service

**Files:**
- Create: `backend/app/core/services/approval_service.py`
- Create: `backend/tests/test_approval.py`

- [ ] **Step 1: Write approval engine tests**

```python
# backend/tests/test_approval.py
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.core.models.approval import ApprovalChainConfig, ApprovalStep, ApprovalInstance
from app.core.security import hash_password
from app.core.services.approval_service import submit_for_approval, take_action


@pytest.mark.asyncio
async def test_submit_for_approval(db: AsyncSession, test_company: OrgNode, test_user: User):
    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="dispatch_advice",
        name="DA Approval",
        is_active=True,
    )
    step = ApprovalStep(
        id=uuid.uuid4(),
        chain_id=chain.id,
        step_order=1,
        approver_type="specific_user",
        approver_id=test_user.id,
    )
    db.add_all([chain, step])
    await db.commit()

    instance = await submit_for_approval(
        db,
        company_id=test_company.id,
        entity_type="dispatch_advice",
        entity_id=uuid.uuid4(),
        submitted_by=test_user.id,
    )
    assert instance is not None
    assert instance.status == "pending"
    assert instance.current_step == 1


@pytest.mark.asyncio
async def test_approve_advances_step(db: AsyncSession, test_company: OrgNode, test_user: User):
    approver2 = User(
        id=uuid.uuid4(),
        email="approver2@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Approver 2",
        org_node_id=test_company.id,
        is_active=True,
    )
    db.add(approver2)
    await db.flush()

    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="leave_request",
        name="Leave Approval",
        is_active=True,
    )
    step1 = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=1,
        approver_type="specific_user", approver_id=test_user.id,
    )
    step2 = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=2,
        approver_type="specific_user", approver_id=approver2.id,
    )
    db.add_all([chain, step1, step2])
    await db.commit()

    entity_id = uuid.uuid4()
    instance = await submit_for_approval(
        db, test_company.id, "leave_request", entity_id, test_user.id
    )

    updated = await take_action(db, instance.id, test_user.id, "approved", "Looks good")
    assert updated.current_step == 2
    assert updated.status == "pending"

    final = await take_action(db, instance.id, approver2.id, "approved", "Final OK")
    assert final.status == "approved"


@pytest.mark.asyncio
async def test_reject_stops_chain(db: AsyncSession, test_company: OrgNode, test_user: User):
    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="indent",
        name="Indent Approval",
        is_active=True,
    )
    step = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=1,
        approver_type="specific_user", approver_id=test_user.id,
    )
    db.add_all([chain, step])
    await db.commit()

    instance = await submit_for_approval(
        db, test_company.id, "indent", uuid.uuid4(), test_user.id
    )

    result = await take_action(db, instance.id, test_user.id, "rejected", "Not approved")
    assert result.status == "rejected"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_approval.py -v`
Expected: FAIL

- [ ] **Step 3: Implement approval service**

```python
# backend/app/core/services/approval_service.py
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.approval import (
    ApprovalAction,
    ApprovalChainConfig,
    ApprovalInstance,
    ApprovalStep,
)


async def submit_for_approval(
    db: AsyncSession,
    company_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    submitted_by: uuid.UUID,
) -> ApprovalInstance | None:
    result = await db.execute(
        select(ApprovalChainConfig)
        .where(
            ApprovalChainConfig.company_id == company_id,
            ApprovalChainConfig.entity_type == entity_type,
            ApprovalChainConfig.is_active == True,
        )
        .options(selectinload(ApprovalChainConfig.steps))
    )
    chain = result.scalar_one_or_none()
    if not chain or not chain.steps:
        return None

    instance = ApprovalInstance(
        id=uuid.uuid4(),
        chain_id=chain.id,
        entity_type=entity_type,
        entity_id=entity_id,
        current_step=1,
        status="pending",
        submitted_by=submitted_by,
    )
    db.add(instance)
    await db.commit()
    await db.refresh(instance)
    return instance


async def take_action(
    db: AsyncSession,
    instance_id: uuid.UUID,
    acted_by: uuid.UUID,
    action: str,
    remarks: str | None = None,
) -> ApprovalInstance:
    result = await db.execute(
        select(ApprovalInstance)
        .where(ApprovalInstance.id == instance_id)
        .options(selectinload(ApprovalInstance.actions))
    )
    instance = result.scalar_one()

    chain_result = await db.execute(
        select(ApprovalChainConfig)
        .where(ApprovalChainConfig.id == instance.chain_id)
        .options(selectinload(ApprovalChainConfig.steps))
    )
    chain = chain_result.scalar_one()
    max_step = max(s.step_order for s in chain.steps)

    approval_action = ApprovalAction(
        id=uuid.uuid4(),
        instance_id=instance.id,
        step_order=instance.current_step,
        action=action,
        acted_by=acted_by,
        remarks=remarks,
    )
    db.add(approval_action)

    if action == "rejected":
        instance.status = "rejected"
    elif action == "approved":
        if instance.current_step >= max_step:
            instance.status = "approved"
        else:
            instance.current_step += 1
    elif action == "escalated":
        instance.status = "escalated"

    await db.commit()
    await db.refresh(instance)
    return instance
```

- [ ] **Step 4: Run tests**

Run: `cd backend && pytest tests/test_approval.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: approval engine with submit, approve, reject, multi-step chain support"
```

---

## Task 6: Notification Service

**Files:**
- Create: `backend/app/core/services/notification_service.py`
- Create: `backend/tests/test_notification.py`

- [ ] **Step 1: Write notification tests**

```python
# backend/tests/test_notification.py
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import User
from app.core.models.notification import Notification
from app.core.services.notification_service import (
    create_notification,
    get_unread_count,
    mark_as_read,
)


@pytest.mark.asyncio
async def test_create_notification(db: AsyncSession, test_user: User):
    notif = await create_notification(
        db,
        user_id=test_user.id,
        title="DA needs approval",
        body="Dispatch Advice #123 is pending your approval",
        module="operations",
        entity_type="dispatch_advice",
        entity_id=uuid.uuid4(),
        channel="both",
    )
    assert notif.id is not None
    assert notif.is_read is False


@pytest.mark.asyncio
async def test_unread_count(db: AsyncSession, test_user: User):
    for i in range(3):
        await create_notification(db, user_id=test_user.id, title=f"Notif {i}")
    count = await get_unread_count(db, test_user.id)
    assert count == 3


@pytest.mark.asyncio
async def test_mark_as_read(db: AsyncSession, test_user: User):
    notif = await create_notification(db, user_id=test_user.id, title="Test")
    await mark_as_read(db, notif.id, test_user.id)

    result = await db.execute(select(Notification).where(Notification.id == notif.id))
    updated = result.scalar_one()
    assert updated.is_read is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_notification.py -v`
Expected: FAIL

- [ ] **Step 3: Implement notification service**

```python
# backend/app/core/services/notification_service.py
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.notification import Notification


async def create_notification(
    db: AsyncSession,
    user_id: uuid.UUID,
    title: str,
    body: str | None = None,
    module: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    channel: str = "both",
) -> Notification:
    notif = Notification(
        id=uuid.uuid4(),
        user_id=user_id,
        title=title,
        body=body,
        module=module,
        entity_type=entity_type,
        entity_id=entity_id,
        channel=channel,
    )
    db.add(notif)
    await db.commit()
    await db.refresh(notif)
    return notif


async def get_unread_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user_id, Notification.is_read == False)
    )
    return result.scalar_one()


async def get_notifications(
    db: AsyncSession, user_id: uuid.UUID, limit: int = 20, offset: int = 0
) -> list[Notification]:
    result = await db.execute(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def mark_as_read(db: AsyncSession, notification_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user_id)
        .values(is_read=True)
    )
    await db.commit()


async def mark_all_as_read(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read == False)
        .values(is_read=True)
    )
    await db.commit()
```

- [ ] **Step 4: Run tests**

Run: `cd backend && pytest tests/test_notification.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: notification service with create, unread count, mark read"
```

---

## Task 7: Tally Client + Company Mapping

**Files:**
- Create: `backend/app/core/tally_client.py`
- Create: `backend/app/core/services/tally_service.py`
- Create: `backend/tests/test_tally_mapping.py`

- [ ] **Step 1: Write tally mapping tests**

```python
# backend/tests/test_tally_mapping.py
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.core.services.tally_service import map_company_to_tally, get_tally_company_name


@pytest.mark.asyncio
async def test_map_company_to_tally(db: AsyncSession, test_company: OrgNode, test_user: User):
    mapping = await map_company_to_tally(
        db,
        org_node_id=test_company.id,
        tally_company_name="Rishabh Metals and Chemicals Pvt Ltd",
        mapped_by=test_user.id,
    )
    assert mapping.tally_company_name == "Rishabh Metals and Chemicals Pvt Ltd"


@pytest.mark.asyncio
async def test_get_tally_company_name(db: AsyncSession, test_company: OrgNode, test_user: User):
    await map_company_to_tally(
        db, test_company.id, "Test Tally Company", test_user.id
    )
    name = await get_tally_company_name(db, test_company.id)
    assert name == "Test Tally Company"


@pytest.mark.asyncio
async def test_get_tally_company_name_unmapped(db: AsyncSession, test_company: OrgNode):
    name = await get_tally_company_name(db, test_company.id)
    assert name is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_tally_mapping.py -v`
Expected: FAIL

- [ ] **Step 3: Implement tally client + service**

```python
# backend/app/core/tally_client.py
import httpx

from app.core.config import settings


class TallyBridgeClient:
    def __init__(self):
        self.base_url = settings.TALLY_BRIDGE_URL

    async def health(self) -> dict:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/health", timeout=5.0)
            return resp.json()

    async def get_dashboard(self, company: str | None = None) -> dict:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/dashboard", params=params, timeout=10.0)
            return resp.json()

    async def get_customers(self, company: str | None = None) -> list:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/customers", params=params, timeout=10.0)
            return resp.json()

    async def get_vendors(self, company: str | None = None) -> list:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/vendors", params=params, timeout=10.0)
            return resp.json()

    async def get_stock(self, company: str | None = None) -> list:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/stock", params=params, timeout=10.0)
            return resp.json()

    async def get_outstanding_receivables(self, company: str | None = None) -> list:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/outstanding/receivables", params=params, timeout=10.0)
            return resp.json()

    async def get_outstanding_payables(self, company: str | None = None) -> list:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/outstanding/payables", params=params, timeout=10.0)
            return resp.json()

    async def get_trial_balance(self, company: str | None = None) -> list:
        params = {"company": company} if company else {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/trial-balance", params=params, timeout=10.0)
            return resp.json()


tally_client = TallyBridgeClient()
```

```python
# backend/app/core/services/tally_service.py
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.tally import TallyCompanyMap


async def map_company_to_tally(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    tally_company_name: str,
    mapped_by: uuid.UUID,
) -> TallyCompanyMap:
    result = await db.execute(
        select(TallyCompanyMap).where(TallyCompanyMap.org_node_id == org_node_id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.tally_company_name = tally_company_name
        existing.mapped_by = mapped_by
    else:
        existing = TallyCompanyMap(
            id=uuid.uuid4(),
            org_node_id=org_node_id,
            tally_company_name=tally_company_name,
            mapped_by=mapped_by,
            is_active=True,
        )
        db.add(existing)

    await db.commit()
    await db.refresh(existing)
    return existing


async def get_tally_company_name(db: AsyncSession, org_node_id: uuid.UUID) -> str | None:
    result = await db.execute(
        select(TallyCompanyMap.tally_company_name).where(
            TallyCompanyMap.org_node_id == org_node_id,
            TallyCompanyMap.is_active == True,
        )
    )
    return result.scalar_one_or_none()


async def get_all_mappings(db: AsyncSession) -> list[TallyCompanyMap]:
    result = await db.execute(
        select(TallyCompanyMap).order_by(TallyCompanyMap.mapped_at.desc())
    )
    return list(result.scalars().all())
```

- [ ] **Step 4: Run tests**

Run: `cd backend && pytest tests/test_tally_mapping.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: Tally Bridge client and admin-configurable company mapping"
```

---

## Task 8: Admin API Router

**Files:**
- Create: `backend/app/modules/__init__.py`
- Create: `backend/app/modules/admin/__init__.py`
- Create: `backend/app/modules/admin/schemas.py`
- Create: `backend/app/modules/admin/router.py`
- Create: `backend/tests/test_admin_api.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write admin API tests**

```python
# backend/tests/test_admin_api.py
import pytest
from httpx import AsyncClient

from app.core.models import User


async def get_auth_headers(client: AsyncClient, test_user: User) -> dict:
    resp = await client.post(
        "/api/auth/login",
        json={"email": "test@rmc.in", "password": "testpass123"},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_create_org_node(client: AsyncClient, test_user: User, test_company):
    headers = await get_auth_headers(client, test_user)
    resp = await client.post(
        "/api/admin/org-nodes",
        json={
            "parent_id": str(test_company.id),
            "node_type": "business_unit",
            "name": "Paper & Pulp",
            "code": "PP",
        },
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.json()["name"] == "Paper & Pulp"


@pytest.mark.asyncio
async def test_list_org_tree(client: AsyncClient, test_user: User, test_company):
    headers = await get_auth_headers(client, test_user)
    resp = await client.get("/api/admin/org-nodes", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


@pytest.mark.asyncio
async def test_create_user(client: AsyncClient, test_user: User, test_company):
    headers = await get_auth_headers(client, test_user)
    resp = await client.post(
        "/api/admin/users",
        json={
            "email": "newuser@rmc.in",
            "password": "newpass123",
            "full_name": "New User",
            "org_node_id": str(test_company.id),
        },
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.json()["email"] == "newuser@rmc.in"


@pytest.mark.asyncio
async def test_list_users(client: AsyncClient, test_user: User):
    headers = await get_auth_headers(client, test_user)
    resp = await client.get("/api/admin/users", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


@pytest.mark.asyncio
async def test_get_notifications(client: AsyncClient, test_user: User):
    headers = await get_auth_headers(client, test_user)
    resp = await client.get("/api/admin/notifications", headers=headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_unauthorized_without_token(client: AsyncClient):
    resp = await client.get("/api/admin/users")
    assert resp.status_code == 403 or resp.status_code == 401
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_admin_api.py -v`
Expected: FAIL

- [ ] **Step 3: Implement admin schemas**

```python
# backend/app/modules/__init__.py
```

```python
# backend/app/modules/admin/__init__.py
```

```python
# backend/app/modules/admin/schemas.py
import uuid

from pydantic import BaseModel, EmailStr


class OrgNodeCreate(BaseModel):
    parent_id: str | None = None
    node_type: str
    name: str
    code: str | None = None
    sort_order: int = 0


class OrgNodeResponse(BaseModel):
    id: str
    parent_id: str | None
    node_type: str
    name: str
    code: str | None
    is_active: bool
    sort_order: int


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    org_node_id: str | None = None
    reports_to: str | None = None
    is_superadmin: bool = False


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    org_node_id: str | None
    reports_to: str | None
    is_active: bool
    is_superadmin: bool


class NotificationResponse(BaseModel):
    id: str
    title: str
    body: str | None
    module: str | None
    entity_type: str | None
    is_read: bool
    created_at: str


class TallyMappingCreate(BaseModel):
    org_node_id: str
    tally_company_name: str
```

- [ ] **Step 4: Implement admin router**

```python
# backend/app/modules/admin/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.models.notification import Notification
from app.core.models.org import OrgNode
from app.core.models.user import User, UserOrgAccess
from app.core.security import hash_password
from app.core.services.notification_service import get_notifications, get_unread_count, mark_as_read, mark_all_as_read
from app.core.services.tally_service import get_all_mappings, map_company_to_tally
from app.modules.admin.schemas import (
    NotificationResponse,
    OrgNodeCreate,
    OrgNodeResponse,
    TallyMappingCreate,
    UserCreate,
    UserResponse,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/org-nodes", response_model=list[OrgNodeResponse])
async def list_org_nodes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(OrgNode).where(OrgNode.is_active == True).order_by(OrgNode.sort_order))
    nodes = result.scalars().all()
    return [
        OrgNodeResponse(
            id=str(n.id), parent_id=str(n.parent_id) if n.parent_id else None,
            node_type=n.node_type, name=n.name, code=n.code,
            is_active=n.is_active, sort_order=n.sort_order,
        )
        for n in nodes
    ]


@router.post("/org-nodes", response_model=OrgNodeResponse, status_code=status.HTTP_201_CREATED)
async def create_org_node(
    data: OrgNodeCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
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
        id=str(node.id), parent_id=str(node.parent_id) if node.parent_id else None,
        node_type=node.node_type, name=node.name, code=node.code,
        is_active=node.is_active, sort_order=node.sort_order,
    )


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.is_active == True).order_by(User.full_name))
    users = result.scalars().all()
    return [
        UserResponse(
            id=str(u.id), email=u.email, full_name=u.full_name,
            org_node_id=str(u.org_node_id) if u.org_node_id else None,
            reports_to=str(u.reports_to) if u.reports_to else None,
            is_active=u.is_active, is_superadmin=u.is_superadmin,
        )
        for u in users
    ]


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already exists")

    new_user = User(
        id=uuid.uuid4(),
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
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
        id=str(new_user.id), email=new_user.email, full_name=new_user.full_name,
        org_node_id=str(new_user.org_node_id) if new_user.org_node_id else None,
        reports_to=str(new_user.reports_to) if new_user.reports_to else None,
        is_active=new_user.is_active, is_superadmin=new_user.is_superadmin,
    )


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
                "id": str(n.id), "title": n.title, "body": n.body,
                "module": n.module, "entity_type": n.entity_type,
                "is_read": n.is_read, "created_at": n.created_at.isoformat(),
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


@router.get("/tally-mappings")
async def list_tally_mappings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mappings = await get_all_mappings(db)
    return [
        {
            "id": str(m.id),
            "org_node_id": str(m.org_node_id),
            "tally_company_name": m.tally_company_name,
            "is_active": m.is_active,
        }
        for m in mappings
    ]


@router.post("/tally-mappings")
async def create_tally_mapping(
    data: TallyMappingCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mapping = await map_company_to_tally(
        db, uuid.UUID(data.org_node_id), data.tally_company_name, user.id
    )
    return {
        "id": str(mapping.id),
        "org_node_id": str(mapping.org_node_id),
        "tally_company_name": mapping.tally_company_name,
    }
```

- [ ] **Step 5: Mount admin router in main.py**

Add to `backend/app/main.py` after the existing imports:

```python
from app.modules.admin.router import router as admin_router

# After the existing route definitions, add:
app.include_router(admin_router)
```

- [ ] **Step 6: Run tests**

Run: `cd backend && pytest tests/test_admin_api.py -v`
Expected: All 6 tests PASS

- [ ] **Step 7: Run full test suite**

Run: `cd backend && pytest -v`
Expected: All tests from test_auth, test_org, test_approval, test_notification, test_tally_mapping, test_admin_api PASS

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat: admin API with org tree CRUD, user management, notifications, tally mapping"
```

---

## Task 9: Data Seeding Script

**Files:**
- Create: `backend/seed.py`

- [ ] **Step 1: Write seed script**

```python
# backend/seed.py
"""
Seed initial data for ARECHS.
Run: python seed.py
"""
import asyncio
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session, engine
from app.core.models import Base, OrgNode, User, UserOrgAccess, Permission
from app.core.models.integration_status import ModuleIntegrationStatus
from app.core.security import hash_password


MODULES = [
    "operations", "production", "procurement", "trade", "quality",
    "inventory", "sales", "outreach", "hr", "finance",
    "reporting", "admin", "docstore",
]

ACTIONS = ["view", "create", "edit", "delete", "approve", "export"]


async def seed():
    async with async_session() as db:
        # Check if already seeded
        result = await db.execute(select(OrgNode).limit(1))
        if result.scalar_one_or_none():
            print("Database already seeded. Skipping.")
            return

        print("Seeding ARECHS database...")

        # Companies
        rmcpl = OrgNode(id=uuid.uuid4(), node_type="company", name="Rishabh Metals & Chemicals Pvt Ltd", code="RMCPL")
        scpl = OrgNode(id=uuid.uuid4(), node_type="company", name="Siddharth Carbochem Products Ltd", code="SCPL")
        rrepl = OrgNode(id=uuid.uuid4(), node_type="company", name="RREPL", code="RREPL")
        cetl = OrgNode(id=uuid.uuid4(), node_type="company", name="CETL", code="CETL")
        db.add_all([rmcpl, scpl, rrepl, cetl])
        await db.flush()

        # RMCPL Business Units
        rmcpl_bus = [
            OrgNode(id=uuid.uuid4(), parent_id=rmcpl.id, node_type="business_unit", name="Paper & Pulp", code="RMCPL-PP", sort_order=1),
            OrgNode(id=uuid.uuid4(), parent_id=rmcpl.id, node_type="business_unit", name="Environment & Process Industry Chemicals", code="RMCPL-EPIC", sort_order=2),
            OrgNode(id=uuid.uuid4(), parent_id=rmcpl.id, node_type="business_unit", name="Textiles", code="RMCPL-TEX", sort_order=3),
            OrgNode(id=uuid.uuid4(), parent_id=rmcpl.id, node_type="business_unit", name="Instrumentation", code="RMCPL-INST", sort_order=4),
        ]
        db.add_all(rmcpl_bus)

        # SCPL Business Units
        scpl_bus = [
            OrgNode(id=uuid.uuid4(), parent_id=scpl.id, node_type="business_unit", name="Pharma", code="SCPL-PHARMA", sort_order=1),
            OrgNode(id=uuid.uuid4(), parent_id=scpl.id, node_type="business_unit", name="F&F", code="SCPL-FF", sort_order=2),
            OrgNode(id=uuid.uuid4(), parent_id=scpl.id, node_type="business_unit", name="H&PC", code="SCPL-HPC", sort_order=3),
        ]
        db.add_all(scpl_bus)

        # Permissions (all module/action combinations)
        permissions = []
        for module in MODULES:
            for action in ACTIONS:
                p = Permission(id=uuid.uuid4(), module=module, action=action)
                permissions.append(p)
        db.add_all(permissions)

        # Super admin user
        admin = User(
            id=uuid.uuid4(),
            email="admin@rmc.in",
            password_hash=hash_password("admin123"),
            full_name="System Admin",
            org_node_id=rmcpl.id,
            is_active=True,
            is_superadmin=True,
        )
        db.add(admin)
        await db.flush()

        # Admin access to all companies
        for company in [rmcpl, scpl, rrepl, cetl]:
            db.add(UserOrgAccess(
                user_id=admin.id,
                org_node_id=company.id,
                is_default=(company == rmcpl),
            ))

        # Module integration statuses (all pending)
        integrations = [
            ("operations", "tally_write_sync"),
            ("operations", "transport_gps"),
            ("production", "tally_write_sync"),
            ("procurement", "tally_write_sync"),
            ("quality", "lab_instruments"),
            ("inventory", "tally_stock_sync"),
            ("sales", "apollo_enrichment"),
            ("outreach", "gmail_oauth"),
            ("outreach", "apollo_api"),
            ("hr", "biometric_devices"),
            ("hr", "tally_salary_sync"),
            ("finance", "tally_read"),
            ("reporting", "tally_dashboard"),
        ]
        for module, integration in integrations:
            db.add(ModuleIntegrationStatus(
                id=uuid.uuid4(),
                module=module,
                integration=integration,
                status="pending",
            ))

        await db.commit()
        print(f"Seeded: 4 companies, {len(rmcpl_bus)} RMCPL BUs, {len(scpl_bus)} SCPL BUs")
        print(f"Seeded: {len(permissions)} permissions ({len(MODULES)} modules x {len(ACTIONS)} actions)")
        print(f"Seeded: 1 admin user (admin@rmc.in / admin123)")
        print(f"Seeded: {len(integrations)} integration status entries (all pending)")
        print("Done.")


if __name__ == "__main__":
    asyncio.run(seed())
```

- [ ] **Step 2: Run seed script**

Run: `cd backend && python seed.py`
Expected: Output shows seeded data counts. No errors.

- [ ] **Step 3: Verify via API**

Run: `curl -s http://localhost:8000/api/auth/login -H "Content-Type: application/json" -d '{"email":"admin@rmc.in","password":"admin123"}' | python -m json.tool`
Expected: Returns access_token, refresh_token, user object with company_id.

- [ ] **Step 4: Commit**

```bash
git add backend/seed.py
git commit -m "feat: seed script with 4 companies, BUs, permissions, admin user, integration statuses"
```

---

## Task 10: Frontend Shell

This task sets up the Next.js frontend with login, app shell (sidebar, header, company switcher, notification bell), and admin pages. Due to the size of the frontend, this task focuses on the core infrastructure. Individual admin page implementations (org tree editor, role management, etc.) will be refined during Phase 1 when real data flows through the system.

**Files:**
- Create: `frontend/app/layout.tsx`
- Create: `frontend/app/globals.css`
- Create: `frontend/app/(auth)/login/page.tsx`
- Create: `frontend/app/(app)/layout.tsx`
- Create: `frontend/app/(app)/dashboard/page.tsx`
- Create: `frontend/app/(app)/admin/users/page.tsx`
- Create: `frontend/app/(app)/admin/org-tree/page.tsx`
- Create: `frontend/components/auth/AuthProvider.tsx`
- Create: `frontend/components/layout/Sidebar.tsx`
- Create: `frontend/components/layout/Header.tsx`
- Create: `frontend/lib/api.ts`
- Create: `frontend/lib/auth.ts`
- Create: `frontend/lib/types.ts`
- Create: `frontend/middleware.ts`
- Create: `frontend/next.config.js`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/tsconfig.json`

**Note:** This task contains many files. The implementation should follow the standard Next.js 14 App Router patterns. Full code for each file is provided below but for brevity the shared shadcn/ui components are installed via CLI (`npx shadcn-ui@latest init` then `npx shadcn-ui@latest add button input card table dropdown-menu dialog`).

- [ ] **Step 1: Initialize Next.js with TailwindCSS and shadcn/ui**

Run:
```bash
cd frontend
npm install
npx tailwindcss init -p
```

Create `frontend/tailwind.config.ts`:
```typescript
import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {},
  },
  plugins: [],
};
export default config;
```

Create `frontend/tsconfig.json`:
```json
{
  "compilerOptions": {
    "target": "es5",
    "lib": ["dom", "dom.iterable", "esnext"],
    "allowJs": true,
    "skipLibCheck": true,
    "strict": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "preserve",
    "incremental": true,
    "plugins": [{"name": "next"}],
    "paths": {"@/*": ["./*"]}
  },
  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx"],
  "exclude": ["node_modules"]
}
```

Create `frontend/next.config.js`:
```javascript
/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
};
module.exports = nextConfig;
```

- [ ] **Step 2: Create auth library and API client**

```typescript
// frontend/lib/types.ts
export interface User {
  id: string;
  email: string;
  full_name: string;
  company_id: string | null;
  is_superadmin: boolean;
  companies: { org_node_id: string; is_default: boolean }[];
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  user: User;
}

export interface OrgNode {
  id: string;
  parent_id: string | null;
  node_type: string;
  name: string;
  code: string | null;
  is_active: boolean;
  sort_order: number;
}

export interface Notification {
  id: string;
  title: string;
  body: string | null;
  module: string | null;
  entity_type: string | null;
  is_read: boolean;
  created_at: string;
}
```

```typescript
// frontend/lib/auth.ts
const TOKEN_KEY = "arechs_access_token";
const REFRESH_KEY = "arechs_refresh_token";

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}

export function setTokens(access: string, refresh: string) {
  localStorage.setItem(TOKEN_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearTokens() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
}
```

```typescript
// frontend/lib/api.ts
import { getAccessToken, getRefreshToken, setTokens, clearTokens } from "./auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function fetchWithAuth(path: string, options: RequestInit = {}): Promise<Response> {
  const token = getAccessToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let resp = await fetch(`${API_URL}${path}`, { ...options, headers });

  if (resp.status === 401) {
    const refreshToken = getRefreshToken();
    if (refreshToken) {
      const refreshResp = await fetch(`${API_URL}/api/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (refreshResp.ok) {
        const data = await refreshResp.json();
        setTokens(data.access_token, refreshToken);
        headers["Authorization"] = `Bearer ${data.access_token}`;
        resp = await fetch(`${API_URL}${path}`, { ...options, headers });
      } else {
        clearTokens();
        window.location.href = "/login";
      }
    }
  }

  return resp;
}

export const api = {
  get: (path: string) => fetchWithAuth(path),
  post: (path: string, body: unknown) =>
    fetchWithAuth(path, { method: "POST", body: JSON.stringify(body) }),
  put: (path: string, body: unknown) =>
    fetchWithAuth(path, { method: "PUT", body: JSON.stringify(body) }),
  delete: (path: string) => fetchWithAuth(path, { method: "DELETE" }),
};
```

- [ ] **Step 3: Create auth provider and login page**

```tsx
// frontend/components/auth/AuthProvider.tsx
"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { User } from "@/lib/types";
import { getAccessToken, clearTokens } from "@/lib/auth";
import { api } from "@/lib/api";

interface AuthContextType {
  user: User | null;
  loading: boolean;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  logout: () => {},
  refreshUser: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  async function refreshUser() {
    const token = getAccessToken();
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const resp = await api.get("/api/auth/me");
      if (resp.ok) {
        setUser(await resp.json());
      } else {
        clearTokens();
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refreshUser();
  }, []);

  function logout() {
    clearTokens();
    setUser(null);
    window.location.href = "/login";
  }

  return (
    <AuthContext.Provider value={{ user, loading, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
```

```tsx
// frontend/app/layout.tsx
import "./globals.css";
import { AuthProvider } from "@/components/auth/AuthProvider";

export const metadata = { title: "ARECHS" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
```

```css
/* frontend/app/globals.css */
@tailwind base;
@tailwind components;
@tailwind utilities;
```

```tsx
// frontend/app/(auth)/login/page.tsx
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { setTokens } from "@/lib/auth";
import { useAuth } from "@/components/auth/AuthProvider";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const { refreshUser } = useAuth();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const resp = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/auth/login`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        }
      );

      if (!resp.ok) {
        setError("Invalid email or password");
        return;
      }

      const data = await resp.json();
      setTokens(data.access_token, data.refresh_token);
      await refreshUser();
      router.push("/dashboard");
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="w-full max-w-md bg-white rounded-lg shadow p-8">
        <h1 className="text-2xl font-bold mb-6 text-center">ARECHS</h1>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium mb-1">Email</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full border rounded px-3 py-2"
              required
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full border rounded px-3 py-2"
              required
            />
          </div>
          {error && <p className="text-red-600 text-sm">{error}</p>}
          <button
            type="submit"
            disabled={loading}
            className="w-full bg-teal-600 text-white py-2 rounded hover:bg-teal-700 disabled:opacity-50"
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Create app shell layout with sidebar and header**

```tsx
// frontend/components/layout/Sidebar.tsx
"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_ITEMS = [
  { label: "Dashboard", href: "/dashboard", module: null },
  { label: "Operations", href: "/operations", module: "operations" },
  { label: "Production", href: "/production", module: "production" },
  { label: "Procurement", href: "/procurement", module: "procurement" },
  { label: "Trade", href: "/trade", module: "trade" },
  { label: "Quality", href: "/quality", module: "quality" },
  { label: "Inventory", href: "/inventory", module: "inventory" },
  { label: "Sales & CRM", href: "/sales", module: "sales" },
  { label: "Outreach", href: "/outreach", module: "outreach" },
  { label: "HR & Payroll", href: "/hr", module: "hr" },
  { label: "Finance", href: "/finance", module: "finance" },
  { label: "Reports", href: "/reporting", module: "reporting" },
  { label: "Admin", href: "/admin/users", module: "admin" },
  { label: "Documents", href: "/documents", module: "docstore" },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-56 bg-gray-900 text-gray-300 min-h-screen p-4">
      <div className="text-white font-bold text-xl mb-8">ARECHS</div>
      <nav className="space-y-1">
        {NAV_ITEMS.map((item) => {
          const active = pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`block px-3 py-2 rounded text-sm ${
                active ? "bg-teal-700 text-white" : "hover:bg-gray-800"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
```

```tsx
// frontend/components/layout/Header.tsx
"use client";

import { useAuth } from "@/components/auth/AuthProvider";

export function Header() {
  const { user, logout } = useAuth();

  return (
    <header className="h-14 bg-white border-b flex items-center justify-between px-6">
      <div className="flex items-center gap-4">
        <span className="text-sm font-medium text-gray-600">
          {user?.company_id ? "Company: " : ""}
        </span>
        <kbd className="hidden sm:inline-flex text-xs bg-gray-100 px-2 py-1 rounded border">
          Ctrl+K to search
        </kbd>
      </div>
      <div className="flex items-center gap-4">
        <span className="text-sm text-gray-700">{user?.full_name}</span>
        <button
          onClick={logout}
          className="text-sm text-gray-500 hover:text-gray-700"
        >
          Logout
        </button>
      </div>
    </header>
  );
}
```

```tsx
// frontend/app/(app)/layout.tsx
"use client";

import { useAuth } from "@/components/auth/AuthProvider";
import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) {
      router.push("/login");
    }
  }, [user, loading, router]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-gray-500">Loading...</p>
      </div>
    );
  }

  if (!user) return null;

  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <div className="flex-1 flex flex-col">
        <Header />
        <main className="flex-1 p-6 bg-gray-50">{children}</main>
      </div>
    </div>
  );
}
```

```tsx
// frontend/app/(app)/dashboard/page.tsx
"use client";

import { useAuth } from "@/components/auth/AuthProvider";

export default function DashboardPage() {
  const { user } = useAuth();

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Dashboard</h1>
      <p className="text-gray-600">Welcome, {user?.full_name}.</p>
      <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white p-6 rounded-lg shadow">
          <h3 className="text-sm font-medium text-gray-500">Modules</h3>
          <p className="text-2xl font-bold mt-1">13</p>
          <p className="text-xs text-orange-500 mt-1">Integration pending</p>
        </div>
        <div className="bg-white p-6 rounded-lg shadow">
          <h3 className="text-sm font-medium text-gray-500">Tally Status</h3>
          <p className="text-2xl font-bold mt-1">Read-only</p>
          <p className="text-xs text-gray-400 mt-1">Phase 1</p>
        </div>
        <div className="bg-white p-6 rounded-lg shadow">
          <h3 className="text-sm font-medium text-gray-500">Old Systems</h3>
          <p className="text-2xl font-bold mt-1">Running</p>
          <p className="text-xs text-gray-400 mt-1">Parallel operation</p>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Create basic admin pages**

```tsx
// frontend/app/(app)/admin/users/page.tsx
"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

interface UserRow {
  id: string;
  email: string;
  full_name: string;
  org_node_id: string | null;
  is_active: boolean;
  is_superadmin: boolean;
}

export default function UsersPage() {
  const [users, setUsers] = useState<UserRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/api/admin/users").then(async (resp) => {
      if (resp.ok) setUsers(await resp.json());
      setLoading(false);
    });
  }, []);

  if (loading) return <p>Loading users...</p>;

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h1 className="text-2xl font-bold">Users</h1>
      </div>
      <div className="bg-white rounded-lg shadow overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Email</th>
              <th className="text-left px-4 py-3">Admin</th>
              <th className="text-left px-4 py-3">Active</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-t">
                <td className="px-4 py-3">{u.full_name}</td>
                <td className="px-4 py-3">{u.email}</td>
                <td className="px-4 py-3">{u.is_superadmin ? "Yes" : "No"}</td>
                <td className="px-4 py-3">{u.is_active ? "Active" : "Inactive"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

```tsx
// frontend/app/(app)/admin/org-tree/page.tsx
"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { OrgNode } from "@/lib/types";

function buildTree(nodes: OrgNode[]): (OrgNode & { children: OrgNode[] })[] {
  const map = new Map<string | null, OrgNode[]>();
  for (const node of nodes) {
    const parentId = node.parent_id;
    if (!map.has(parentId)) map.set(parentId, []);
    map.get(parentId)!.push(node);
  }

  function getChildren(parentId: string | null): (OrgNode & { children: OrgNode[] })[] {
    return (map.get(parentId) || []).map((node) => ({
      ...node,
      children: getChildren(node.id),
    }));
  }

  return getChildren(null);
}

function TreeNode({ node, depth }: { node: OrgNode & { children: OrgNode[] }; depth: number }) {
  return (
    <div style={{ marginLeft: depth * 24 }}>
      <div className="flex items-center gap-2 py-1">
        <span className="text-xs bg-teal-100 text-teal-700 px-2 py-0.5 rounded">
          {node.node_type}
        </span>
        <span className="font-medium">{node.name}</span>
        {node.code && <span className="text-gray-400 text-sm">({node.code})</span>}
      </div>
      {node.children.map((child) => (
        <TreeNode key={child.id} node={child as OrgNode & { children: OrgNode[] }} depth={depth + 1} />
      ))}
    </div>
  );
}

export default function OrgTreePage() {
  const [nodes, setNodes] = useState<OrgNode[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/api/admin/org-nodes").then(async (resp) => {
      if (resp.ok) setNodes(await resp.json());
      setLoading(false);
    });
  }, []);

  if (loading) return <p>Loading org tree...</p>;

  const tree = buildTree(nodes);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Organization Tree</h1>
      <div className="bg-white rounded-lg shadow p-6">
        {tree.map((node) => (
          <TreeNode key={node.id} node={node} depth={0} />
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 6: Create middleware for auth redirect**

```typescript
// frontend/middleware.ts
import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  // Client-side auth check handles redirects via AuthProvider
  // This middleware just ensures the (app) routes exist
  return NextResponse.next();
}

export const config = {
  matcher: ["/(app)/:path*"],
};
```

- [ ] **Step 7: Verify frontend builds and runs**

Run: `cd frontend && npm run build && npm run dev`
Expected: Next.js starts on port 3000. Login page renders at http://localhost:3000/login.

- [ ] **Step 8: End-to-end test**

1. Start everything: `docker compose up -d`
2. Run migrations: `docker compose exec backend alembic upgrade head`
3. Seed data: `docker compose exec backend python seed.py`
4. Open http://localhost:3000/login
5. Login with admin@rmc.in / admin123
6. Should redirect to /dashboard
7. Click "Admin" in sidebar > "Users" shows admin user
8. Click "Organization Tree" shows RMCPL, SCPL, RREPL, CETL with BUs

- [ ] **Step 9: Commit**

```bash
git add -A
git commit -m "feat: Next.js frontend shell with login, sidebar, dashboard, admin pages (users, org tree)"
```

---

## Phase 0 Complete

After all 10 tasks, ARECHS has:

- [x] Docker Compose with 4 services (PostgreSQL, Backend, Frontend, Tally Bridge)
- [x] 19 database tables covering org, auth, approval, notification, audit, tally, geo
- [x] JWT authentication with login, refresh, company switching
- [x] RBAC with dynamic permissions (module + action)
- [x] Recursive org tree (unlimited depth, dynamic BU structure)
- [x] Recursive people hierarchy (reports_to visibility)
- [x] Multi-company data isolation (org_node_id on all queries)
- [x] Approval engine (configurable chains, multi-step, approve/reject)
- [x] Notification system (in-app + email ready)
- [x] Tally Bridge deployed with company mapping
- [x] Module integration status tracking
- [x] Frontend: login, app shell, sidebar, dashboard, admin (users, org tree)
- [x] Seeded: 4 companies, 7 BUs, 78 permissions, 1 admin user
- [x] Git, deploy.sh, backup.sh, CLAUDE.md

**Next:** Plan 1 (Core Ops) builds Modules 1-3: Operations & Dispatch, Production & Manufacturing, Procurement & Supply Chain.
