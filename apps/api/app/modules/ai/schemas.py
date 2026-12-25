"""AI 作业（ai_jobs）查询与状态相关 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AIJobCreate(BaseModel):
    """创建 AI 任务：业务模块只传 job_type / module / 输入，不关心底层模型。"""

    job_type: str
    module: str
    input_payload: dict[str, Any] | None = None
    source_file_id: str | None = None


class AIJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_type: str
    module: str
    status: str
    input_payload: dict | None = None
    output_payload: dict | None = None
    source_file_id: str | None = None
    created_by: str
    created_at: datetime
