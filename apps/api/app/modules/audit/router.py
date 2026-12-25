"""审计日志查询路由（design.md §9.3：导出/删除/确认 AI 结果必须写审计）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.pagination import pagination_params
from app.common.schemas import Pagination, ok_list
from app.core.config import settings
from app.core.db.session import get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user
from app.modules.accounts.models import User
from app.modules.audit.schemas import AuditLogRead
from app.modules.audit.service import list_audit

router = APIRouter(prefix=f"{settings.API_V1_PREFIX}/audit", tags=["audit"])


@router.get("/logs", response_model=dict)
def get_logs(
    module: str | None = None,
    pg: Pagination = Depends(pagination_params),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("audit:read")),
) -> dict:
    items, total = list_audit(db, module=module, page=pg.page, page_size=pg.page_size)
    return ok_list(
        [AuditLogRead.model_validate(i).model_dump() for i in items],
        Pagination(page=pg.page, page_size=pg.page_size, total=total),
    )
