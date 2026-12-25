"""分页参数解析（design.md §7.5 表格/列表规范）。"""
from __future__ import annotations

from fastapi import Query

from app.common.schemas import Pagination


def pagination_params(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(20, ge=1, le=200, description="每页条数"),
) -> Pagination:
    return Pagination(page=page, page_size=page_size)
