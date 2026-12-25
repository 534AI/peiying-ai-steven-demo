"""文件上传服务（供各模块复用）。"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.accounts.models import User
from app.modules.files.models import File

_ALLOWED_EXT = {
    ".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx",
    ".xls", ".xlsx", ".txt", ".csv", ".zip",
}


def _resolve_dest(subdir: str | None, stored_name: str) -> Path:
    """解析落盘路径：subdir 为相对 uploads 的子目录（如 template_sources / template_word）。"""
    base = settings.upload_path
    if subdir:
        base = base / subdir
    base.mkdir(parents=True, exist_ok=True)
    return base / stored_name


def save_upload(db: Session, file: UploadFile, user: User, module: str = "steven", subdir: str | None = None) -> int:
    ext = Path(file.filename or "").suffix.lower()
    if ext and ext not in _ALLOWED_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"不支持的文件类型：{ext}"
        )
    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest = _resolve_dest(subdir, stored_name)
    content = file.file.read()
    dest.write_bytes(content)
    record = File(
        filename=stored_name,
        original_filename=file.filename or stored_name,
        content_type=file.content_type,
        size=len(content),
        storage_path=str(dest),
        module=module,
        uploaded_by=user.username,
    )
    db.add(record)
    db.flush()
    db.commit()
    return record.id


def save_bytes(
    db: Session,
    data: bytes,
    filename: str,
    user: User,
    module: str = "steven",
    content_type: str | None = None,
    subdir: str | None = None,
) -> int:
    """把内存中的字节（如转换后的 docx）直接落盘并建 File 记录。"""
    ext = Path(filename).suffix.lower()
    if ext and ext not in _ALLOWED_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"不支持的文件类型：{ext}"
        )
    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest = _resolve_dest(subdir, stored_name)
    dest.write_bytes(data)
    record = File(
        filename=stored_name,
        original_filename=filename,
        content_type=content_type,
        size=len(data),
        storage_path=str(dest),
        module=module,
        uploaded_by=user.username,
    )
    db.add(record)
    db.flush()
    db.commit()
    return record.id
