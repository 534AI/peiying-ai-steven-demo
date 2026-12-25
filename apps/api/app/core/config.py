"""应用配置（pydantic-settings）。

环境变量优先级高于 .env 文件，便于测试时用环境变量覆盖
（例如 pytest 设置 DATABASE_URL=sqlite:///./test.db）。
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# apps/api/app/core/config.py -> apps/api
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    PROJECT_NAME: str = "培英 AI 行政平台 - Steven 子系统"
    API_V1_PREFIX: str = "/api/v1"

    # 数据库：默认 PostgreSQL（docker-compose）。本地无 Docker 可临时改 SQLite。
    DATABASE_URL: str = "postgresql+psycopg2://steven:steven@localhost:5432/steven_db"

    JWT_SECRET: str = "change-me-in-production-please-use-a-long-random-string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    UPLOAD_DIR: str = "./uploads"

    # ---------------- LLM（TokenHub，OpenAI 兼容）----------------
    # LLM_MODE: mock（默认，零成本）| real（接 TokenHub）
    LLM_MODE: str = "mock"
    LLM_BASE_URL: str = "https://tokenhub.tencentmaas.com/v1/chat/completions"
    LLM_API_KEY: str = ""  # sk-...（Bearer token，仅后端使用）
    # TokenHub 实测可用模型（Temperature 固定 1.0）
    LLM_MODEL: str = "kimi-k2.8-preview"

    # 逗号分隔的前端来源
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3100,http://127.0.0.1:3100"

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
