"""Steven 异步任务（design.md §10.1：AI 任务须有 status 状态机 + 前端轮询）。

提交即返回 task_id，后端以 BackgroundTasks 执行（不阻塞请求），
前端用 GET /steven/tasks/{task_id} 轮询进度与结果。

状态机：pending → running → succeeded / failed。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db.session import SessionLocal, get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user
from app.common.schemas import ok, ok_list
from app.modules.accounts.models import User
from app.modules.steven import service
from app.modules.steven.models import (
    StevenTask,
    Tender,
    TenderVersion,
    TASK_STATUS,
)

router = APIRouter(prefix="/api/v1/steven", tags=["steven-tasks"])


class TaskCreate(BaseModel):
    job_type: str  # generate_draft | translate | review | translate_version | review_version
    payload: dict = {}


class TaskRead(BaseModel):
    id: int
    tender_id: int
    job_type: str
    status: str
    progress: int
    payload_json: dict
    result_json: dict | None
    error: str
    created_at: Any = None

    model_config = {"from_attributes": True}


def _run_task(task_id: int) -> None:
    """后台执行任务并推进状态机（独立会话，避免与请求会话交叉）。"""
    db: Session = SessionLocal()
    try:
        task = db.get(StevenTask, task_id)
        if not task:
            return
        task.status = "running"
        task.progress = 10
        db.commit()

        tender = db.get(Tender, task.tender_id)
        user = db.get(User, task.created_by) if task.created_by else None
        try:
            jt = task.job_type
            p = task.payload_json or {}
            if jt == "generate_draft":
                versions = service.generate_draft(db, tender, user)
                task.result_json = {"versions": len(versions)}
            elif jt == "translate":
                versions = service.translate_versions(db, tender, user)
                task.result_json = {"versions": len(versions)}
            elif jt == "review":
                versions = service.review_versions(db, tender, user)
                task.result_json = {"versions": len(versions)}
            elif jt == "translate_version":
                v = db.get(TenderVersion, p.get("vid"))
                out = service.translate_version(
                    db, v, user, mode=p.get("mode", "new"), draft_id=p.get("draft_id")
                )
                task.result_json = {"vid": out.id}
            elif jt == "review_version":
                v = db.get(TenderVersion, p.get("vid"))
                out = service.review_version(db, v, user)
                task.result_json = {"vid": out.id}
            else:
                raise ValueError(f"未知 job_type: {jt}")
            task.status = "succeeded"
            task.progress = 100
        except Exception as e:  # noqa: BLE001
            task.status = "failed"
            task.error = str(e)[:2000]
            task.progress = 100
        db.commit()
    finally:
        db.close()


@router.post("/tenders/{tender_id}/tasks")
def create_task(
    tender_id: int,
    payload: TaskCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """提交一个异步 AI 任务（生成/翻译/校对），立即返回 task_id 供轮询。"""
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    if payload.job_type not in (
        "generate_draft", "translate", "review", "translate_version", "review_version"
    ):
        from fastapi import HTTPException

        raise HTTPException(400, "不支持的 job_type")
    task = StevenTask(
        tender_id=tender_id,
        job_type=payload.job_type,
        status="pending",
        progress=0,
        payload_json=payload.payload,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    background.add_task(_run_task, task.id)
    return ok(data=TaskRead.model_validate(task).model_dump())


@router.get("/tenders/{tender_id}/tasks")
def list_tasks(
    tender_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    items = (
        db.query(StevenTask)
        .filter_by(tender_id=tender_id)
        .order_by(StevenTask.id.desc())
        .all()
    )
    return ok_list([TaskRead.model_validate(t).model_dump() for t in items])


@router.get("/tasks/{task_id}")
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    """轮询任务状态/进度/结果。前端据此推进而不阻塞请求。"""
    t = db.get(StevenTask, task_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "任务不存在")
    return ok(data=TaskRead.model_validate(t).model_dump())
