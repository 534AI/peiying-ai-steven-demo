"""SQLAlchemy 声明基类。

所有 ORM 模型继承 `Base`。保持 dialect 无关（PostgreSQL / SQLite 均可），
以便生产用 Postgres、本地测试用 SQLite。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    """所有业务表建议包含的必备字段（design.md §8.3）。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class OwnedMixin:
    """审计溯源字段（design.md §8.3）：记录创建/最后修改人。

    值为 users.id，可空（系统种子数据无对应用户）。
    """

    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
