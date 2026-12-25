"""审计日志模型（design.md §8.1 audit_logs，§2.3「AI 结果必须可复核」）。

所有敏感/关键动作（生成、确认、审批、导出、上传）都写入此处，
便于追溯。actor 存操作人用户名，detail 存结构化上下文。
"""
from __future__ import annotations

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TimestampMixin


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(100), index=True)  # 操作人用户名
    action: Mapped[str] = mapped_column(String(100), index=True)  # 动作，如 create/approve/export
    target: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 对象，如 tender:12
    module: Mapped[str] = mapped_column(String(50), index=True)  # 模块，如 steven/ai/files
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 结构化上下文
