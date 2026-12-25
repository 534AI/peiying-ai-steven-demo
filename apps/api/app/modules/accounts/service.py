"""账户服务：认证 + 种子数据。

种子账号（仅演示/开发用，生产请改密码或走真实目录）：
  - steven / steven123  （角色 steven，含标书/AI/文件/审计等权限）
  - viewer / viewer123  （角色 viewer，仅 audit:read，用于验证 403）

注意：密码哈希在 seed 时一次性生成。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.modules.accounts.models import Role, User

# Steven 角色默认权限（含 Phase B 标书模块所需权限，提前埋好，避免返工）
STEVEN_PERMISSIONS = [
    "steven:tenders:read",
    "steven:tenders:write",
    "steven:tenders:approve",
    "steven:tenders:export",
    "steven:templates:read",
    "steven:templates:write",
    "ai:jobs:create",
    "files:upload",
    "audit:read",
]


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    user = db.query(User).filter(User.username == username).first()
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.query(User).filter(User.username == username).first()


def _ensure_role(db: Session, name: str, permissions: list[str], description: str) -> Role:
    role = db.query(Role).filter(Role.name == name).first()
    if role is None:
        role = Role(name=name, permissions=permissions, description=description)
        db.add(role)
        db.flush()
    else:
        # 同步最新权限集合（种子升级时生效）
        role.permissions = permissions
        role.description = description
    return role


def _ensure_user(db: Session, username: str, password: str, role: Role, full_name: str) -> User:
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        user = User(
            username=username,
            hashed_password=hash_password(password),
            role_id=role.id,
            full_name=full_name,
            is_active=True,
        )
        db.add(user)
    else:
        user.role_id = role.id
        user.full_name = full_name
        user.is_active = True
    return user


def seed_data(db: Session) -> None:
    """幂等种子：首次启动建表后调用。"""
    steven_role = _ensure_role(
        db, "steven", STEVEN_PERMISSIONS, "Steven 子系统：标书/报价/模板/AI/文件/审计"
    )
    viewer_role = _ensure_role(db, "viewer", ["audit:read"], "只读访客（用于权限校验演示）")

    _ensure_user(db, "steven", "steven123", steven_role, "Steven（行政文员）")
    _ensure_user(db, "viewer", "viewer123", viewer_role, "只读访客")

    db.commit()
