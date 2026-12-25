"""pytest 配置：测试前切到 SQLite，避免依赖 Docker/Postgres。

注意：必须在 import app 之前设置 DATABASE_URL，否则 settings 已固化为默认值。
"""
import os
import uuid

# 每次测试会话用独立 SQLite 文件名，避免依赖删除文件（沙箱禁止 unlink）。
os.environ["DATABASE_URL"] = f"sqlite:///./test_steven_{uuid.uuid4().hex}.db"
os.environ["JWT_SECRET"] = "test-secret-for-ci"
os.environ["UPLOAD_DIR"] = "./test_uploads"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(autouse=True, scope="session")
def _noop():
    yield


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def steven_token(client):
    resp = client.post(
        "/api/v1/auth/login", json={"username": "steven", "password": "steven123"}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def viewer_token(client):
    resp = client.post(
        "/api/v1/auth/login", json={"username": "viewer", "password": "viewer123"}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
