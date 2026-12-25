"""审计日志写入与查询。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog


def write_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    module: str,
    target: str | None = None,
    detail: dict | None = None,
) -> AuditLog:
    log = AuditLog(
        actor=actor,
        action=action,
        module=module,
        target=target,
        detail=detail,
    )
    db.add(log)
    db.flush()
    return log


def list_audit(
    db: Session,
    *,
    module: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    query = db.query(AuditLog)
    if module:
        query = query.filter(AuditLog.module == module)
    total = query.count()
    items = (
        query.order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return items, total
