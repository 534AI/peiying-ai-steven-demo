"""统一返回/错误格式（design.md §7.2）。

成功：  {"data": {...}, "meta": {"request_id": "req_xxx"}}
列表：  {"data": [...], "pagination": {"page":1,"page_size":20,"total":100}}
错误：  {"error": {"code": "...", "message": "...", "details": {}}, "meta": {"request_id": "req_xxx"}}
"""
from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = {}


def new_request_id() -> str:
    return "req_" + uuid.uuid4().hex[:16]


class RequestMeta(BaseModel):
    request_id: str


class Pagination(BaseModel):
    page: int = 1
    page_size: int = 20
    total: int = 0


def ok(data: Any = None, request_id: str | None = None) -> dict:
    return {"data": data, "meta": RequestMeta(request_id=request_id or new_request_id()).model_dump()}


def ok_list(items: list[Any], pagination: Pagination | None = None, request_id: str | None = None) -> dict:
    payload: dict[str, Any] = {"data": items}
    if pagination is not None:
        payload["pagination"] = pagination.model_dump()
    payload["meta"] = RequestMeta(request_id=request_id or new_request_id()).model_dump()
    return payload
