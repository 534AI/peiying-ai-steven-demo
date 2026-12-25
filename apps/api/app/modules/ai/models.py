"""AI/OCR 任务模型（design.md §10.1 统一任务模型）。

任务状态：pending / running / succeeded / failed / needs_review / confirmed。
output_payload 统一为结构化 JSON（design.md §10.3）：
  {"fields": {}, "confidence": "medium", "warnings": [], "raw_text": ""}

注意：本模块只提供「通用」任务骨架与 Mock 实现；具体业务提示词（如标书生成）
放在各业务模块（Phase B 的 steven）的 prompts/ 目录，调用本服务时传入即可。
"""
from __future__ import annotations

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TimestampMixin


class AIJob(Base, TimestampMixin):
    __tablename__ = "ai_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(100), index=True)  # 如 tender.generate_draft
    module: Mapped[str] = mapped_column(String(50), index=True)  # 如 steven
    input_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)  # 输入去重，缓存命中
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    input_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    output_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_file_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))  # 发起人用户名
