"""账户模型：角色（含权限集合）+ 用户。

简化自 design.md §8.1 的 users/roles/role_permissions：
- 一人一角色（平台中每位同事即一个角色入口）。
- 角色直接持有 permissions（JSON 字符串数组），权限串格式 `{module}:{resource}:{action}`。
后续如需多角色/权限表，可平滑扩展为 user_roles / role_permissions 关联表。
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.base import Base, TimestampMixin


class Role(Base, TimestampMixin):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # 权限字符串数组，例如 ["steven:tenders:write", "ai:jobs:create"]
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)

    users: Mapped[list["User"]] = relationship(back_populates="role")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    full_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    hashed_password: Mapped[str] = mapped_column(Text)
    role_id: Mapped[int | None] = mapped_column(ForeignKey("roles.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    role: Mapped["Role | None"] = relationship(back_populates="users")
