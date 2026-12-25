"""AI 任务路由：创建（执行 Mock）/ 查询。

- 创建需要 `ai:jobs:create` 权限（Steven 角色已含）。
- 创建后同步运行 Mock 并回写结构化结果，同时写审计日志。
- 查询需要登录。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.common.pagination import pagination_params
from app.common.schemas import Pagination, ok, ok_list
from app.core.config import settings
from app.core.db.session import get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user
from app.modules.accounts.models import User
from app.modules.ai.schemas import AIJobCreate, AIJobRead
from app.modules.ai.service import create_ai_job, get_ai_job, list_ai_jobs
from app.modules.audit.service import write_audit

router = APIRouter(prefix=f"{settings.API_V1_PREFIX}/ai", tags=["ai"])


@router.post("/jobs", response_model=dict)
def create_job(
    body: AIJobCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ai:jobs:create")),
    current_user: User = Depends(get_current_user),
) -> dict:
    job = create_ai_job(db, body, current_user.username)
    write_audit(
        db,
        actor=current_user.username,
        action="ai_job.create",
        module=job.module,
        target=f"ai_job:{job.id}",
        detail={"job_type": job.job_type, "status": job.status},
    )
    db.commit()
    return ok(data=AIJobRead.model_validate(job).model_dump())


@router.get("/jobs", response_model=dict)
def list_jobs(
    module: str | None = None,
    pg: Pagination = Depends(pagination_params),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    items, total = list_ai_jobs(db, module=module, page=pg.page, page_size=pg.page_size)
    return ok_list(
        [AIJobRead.model_validate(i).model_dump() for i in items],
        Pagination(page=pg.page, page_size=pg.page_size, total=total),
    )


@router.get("/jobs/{job_id}", response_model=dict)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    job = get_ai_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return ok(data=AIJobRead.model_validate(job).model_dump())
