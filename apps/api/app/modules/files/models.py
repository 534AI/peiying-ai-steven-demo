"""上传文件元数据（design.md §8.1 files）。

文件本体存本地/对象存储，这里只存元数据与路径，便于审计与关联。
"""
from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TimestampMixin


class File(Base, TimestampMixin):
    __tablename__ = "files"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))  # 存储文件名（含 uuid 前缀，避免冲突）
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    size: Mapped[int] = mapped_column(Integer, default=0)
    storage_path: Mapped[str] = mapped_column(String(512))  # 相对/绝对存储路径
    module: Mapped[str] = mapped_column(String(50), index=True)  # 来源模块，如 steven/ai
    uploaded_by: Mapped[str] = mapped_column(String(100))  # 上传人用户名
    source_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 关联业务对象
