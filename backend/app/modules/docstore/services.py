"""
Document Store business logic.
Ported from TandemX Store.  Key change: local filesystem instead of Google Drive.
"""
import os
import shutil
from pathlib import Path
from uuid import UUID

from app.core.config import settings


UPLOAD_BASE = Path(getattr(settings, "UPLOAD_DIR", "/app/uploads")) / "documents"


def get_storage_path(org_node_id: UUID, file_id: UUID, filename: str) -> str:
    """Build local filesystem path for a file."""
    dir_path = UPLOAD_BASE / str(org_node_id) / str(file_id)
    dir_path.mkdir(parents=True, exist_ok=True)
    return str(dir_path / filename)


async def save_file(content: bytes, storage_path: str) -> None:
    """Write file content to local filesystem."""
    path = Path(storage_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


async def read_file(storage_path: str) -> bytes:
    """Read file content from local filesystem."""
    return Path(storage_path).read_bytes()


async def delete_file(storage_path: str) -> None:
    """Remove file from local filesystem."""
    path = Path(storage_path)
    if path.exists():
        path.unlink()
