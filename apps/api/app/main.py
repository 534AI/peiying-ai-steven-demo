"""FastAPI 应用入口。

- CORS（前端开发地址）。
- 统一异常处理器（design.md §7.2 错误信封）。
- 挂载各模块路由（auth / audit / files / ai）。
- 启动时建表 + 种子数据（Steven / viewer 账号与角色）。
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.common.errors import register_exception_handlers
from app.core.config import settings
from app.core.db.base import Base
from app.core.db.migrate import migrate_schema
from app.core.db.session import SessionLocal, engine
from app.modules.accounts.router import router as accounts_router
from app.modules.accounts.service import seed_data
from app.modules.audit.router import router as audit_router
from app.modules.ai.router import router as ai_router
from app.modules.files.router import router as files_router
from app.modules.steven.procurement import router as steven_procurement_router
from app.modules.steven.router import router as steven_router
from app.modules.steven.tasks import router as steven_tasks_router
from app.modules.steven.dashboard import router as steven_dashboard_router

# 确保模型注册到 Base.metadata（create_all 需要）
from app.modules import accounts, ai, audit, files, steven  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate_schema(engine)  # 为既有表补齐缺失列（幂等）
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_data(db)
        from app.modules.steven import service as steven_service

        steven_service.seed_defaults(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(accounts_router)
app.include_router(audit_router)
app.include_router(files_router)
app.include_router(ai_router)
app.include_router(steven_router)
app.include_router(steven_procurement_router)
app.include_router(steven_tasks_router)
app.include_router(steven_dashboard_router)


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok"}
