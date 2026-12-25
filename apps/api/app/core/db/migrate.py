"""轻量启动期 schema 迁移（design.md 项目当前未引入 Alembic）。

作用：在 `Base.metadata.create_all` 之前，为**已存在**的表补齐缺失列
（例如给既有 SQLite 库追加 created_by/updated_by）。

- 仅做 ALTER TABLE ... ADD COLUMN（新增列均允许为空，安全幂等）。
- 不删除列、不改类型，避免破坏既有数据。
- SQLite 与 PostgreSQL 均适用（列类型用 dialect 编译）。
"""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.core.db.base import Base


def migrate_schema(engine: Engine) -> None:
    """为已存在的表补齐 Base.metadata 中声明但库里缺失的列。"""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    for table_name, table in Base.metadata.tables.items():
        if table_name not in existing_tables:
            continue  # 新表交给 create_all 处理
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        for col in table.columns:
            if col.name in existing_cols:
                continue
            col_type = col.type.compile(dialect=engine.dialect)
            ddl = f'ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type}'
            with engine.begin() as conn:
                conn.execute(text(ddl))
