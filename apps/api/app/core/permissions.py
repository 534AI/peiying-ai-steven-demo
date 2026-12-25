"""权限依赖。

权限格式（design.md §9.2）：`{module}:{resource}:{action}`
例如 `steven:tenders:write`、`ai:jobs:create`。

require_permission(perm) 返回 FastAPI 依赖：
- 先解析当前用户（get_current_user，无 token → 401）
- 再校验用户所属角色的权限集合是否包含 perm
- 不包含 → 403（与 design.md §9.3「后端必须再次校验权限」一致）
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.core.security import get_current_user
from app.modules.accounts.models import User


def _user_permissions(user: User) -> list[str]:
    if user.role is None:
        return []
    return list(user.role.permissions or [])


def has_permission(user: User, permission: str) -> bool:
    return permission in _user_permissions(user)


def require_permission(permission: str):
    def checker(user: Annotated[User, Depends(get_current_user)]) -> User:
        if not has_permission(user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"缺少权限：{permission}",
            )
        return user

    return checker
