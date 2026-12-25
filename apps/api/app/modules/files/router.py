"""文件上传路由。

- 需要登录且具备 `files:upload` 权限（Steven 角色已含）。
- 文件存到 settings.upload_path，元数据入库，并写审计日志。
- 文件名加 uuid 前缀避免冲突；扩展名白名单简单校验。
"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File as FastAPIFile, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.common.schemas import ok
from app.core.config import settings
from app.core.db.session import get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user
from app.modules.accounts.models import User
from app.modules.audit.service import write_audit
from app.modules.files.models import File
from app.modules.files.schemas import FileRead

router = APIRouter(prefix=f"{settings.API_V1_PREFIX}/files", tags=["files"])

_ALLOWED_EXT = {
    ".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx",
    ".xls", ".xlsx", ".txt", ".csv", ".zip",
}


@router.post("/upload", response_model=dict)
def upload_file(
    file: UploadFile = FastAPIFile(...),
    module: str = Form("steven"),
    source_ref: str | None = Form(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("files:upload")),
    current_user: User = Depends(get_current_user),
) -> dict:
    ext = Path(file.filename or "").suffix.lower()
    if ext and ext not in _ALLOWED_EXT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"不支持的文件类型：{ext}")

    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest = settings.upload_path / stored_name
    content = file.file.read()
    dest.write_bytes(content)

    record = File(
        filename=stored_name,
        original_filename=file.filename or stored_name,
        content_type=file.content_type,
        size=len(content),
        storage_path=str(dest),
        module=module,
        uploaded_by=current_user.username,
        source_ref=source_ref,
    )
    db.add(record)
    db.flush()
    write_audit(
        db,
        actor=current_user.username,
        action="upload",
        module="files",
        target=f"file:{record.id}",
        detail={"original_filename": record.original_filename, "size": record.size},
    )
    db.commit()
    return ok(data=FileRead.model_validate(record).model_dump(), request_id=None)
