"""文件上传与范本库相关 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    original_filename: str
    content_type: str | None = None
    size: int = 0
    storage_path: str
    module: str
    uploaded_by: str
    source_ref: str | None = None
    created_at: datetime
