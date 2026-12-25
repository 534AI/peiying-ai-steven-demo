"""AI 任务服务：通用 Mock LLM + 任务创建/查询。

设计要点（满足 Phase A「通用化」原则）：
- run_mock_llm 与具体业务无关，只认「输入字典 → 结构化输出」。
- 业务模块（Phase B 标书）传入自己的 prompt/template/variables 即可复用，
  无需改动本文件，从而避免 MVP 调整触发底座返工。
- 接入真实 LLM 时，只需把 run_mock_llm 换成调用 /api/steven/llm 代理
  （或内部 LLM 客户端），输出格式保持 design.md §10.3 不变。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.modules.ai.models import AIJob
from app.modules.ai.schemas import AIJobCreate


def run_mock_llm(job_type: str, input_payload: dict[str, Any] | None) -> dict:
    """通用 Mock：返回 design.md §10.3 结构化结果。

    支持两种输入：
      - {"prompt": "...", "variables": {...}}
      - {"template": "你好 {name}", "variables": {"name": "Steven"}}
    都不提供时返回 low 置信度并提示补充。
    """
    payload = input_payload or {}
    variables: dict = payload.get("variables", {}) or {}
    raw_text: str = payload.get("prompt") or payload.get("instruction") or ""

    if "template" in payload and isinstance(variables, dict):
        try:
            raw_text = str(payload["template"]).format(**variables)
        except Exception:
            raw_text = str(payload.get("template", ""))

    warnings: list[str] = []
    if not raw_text:
        warnings.append("（演示）未提供可生成的文本，请补充 prompt/template。")
    warnings.append("（演示）当前为 Mock 模型，未接入真实 LLM；接入后返回真实结构化结果。")

    confidence = "medium" if (raw_text and variables) else ("low" if not raw_text else "medium")
    return {
        "fields": variables,
        "confidence": confidence,
        "warnings": warnings,
        "raw_text": raw_text,
    }


def create_ai_job(db: Session, data: AIJobCreate, username: str) -> AIJob:
    job = AIJob(
        job_type=data.job_type,
        module=data.module,
        status="pending",
        input_payload=data.input_payload,
        source_file_id=data.source_file_id,
        created_by=username,
    )
    db.add(job)
    db.flush()
    # Mock：同步执行（生产应派发到异步 worker，见 design.md §3.3）
    try:
        job.output_payload = run_mock_llm(job.job_type, job.input_payload)
        job.status = "succeeded"
    except Exception as exc:  # noqa: BLE001
        job.status = "failed"
        job.output_payload = {"error": str(exc)}
    db.flush()
    return job


def get_ai_job(db: Session, job_id: int) -> AIJob | None:
    return db.query(AIJob).filter(AIJob.id == job_id).first()


def list_ai_jobs(db: Session, module: str | None = None, page: int = 1, page_size: int = 20):
    query = db.query(AIJob)
    if module:
        query = query.filter(AIJob.module == module)
    total = query.count()
    items = (
        query.order_by(AIJob.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    )
    return items, total
