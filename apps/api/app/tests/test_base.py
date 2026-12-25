"""Phase A 底座验收测试：认证、统一格式、AI 任务、文件、权限、审计。"""
from __future__ import annotations


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_login_ok(client):
    r = client.post("/api/v1/auth/login", json={"username": "steven", "password": "steven123"})
    assert r.status_code == 200
    body = r.json()
    assert "access_token" in body and body["token_type"] == "bearer"


def test_login_bad_password(client):
    r = client.post("/api/v1/auth/login", json={"username": "steven", "password": "wrong"})
    assert r.status_code == 401


def test_me_no_token(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_me_with_token(client, steven_token):
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {steven_token}"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["username"] == "steven"
    assert "ai:jobs:create" in data["role"]["permissions"]


def test_ai_job_unauth(client):
    r = client.post(
        "/api/v1/ai/jobs",
        json={"job_type": "tender.generate_draft", "module": "steven", "input_payload": {}},
    )
    assert r.status_code == 401


def _create_draft_job(client, token):
    body = {
        "job_type": "tender.generate_draft",
        "module": "steven",
        "input_payload": {
            "template": "致{name}：关于{item}的报价单草稿。",
            "variables": {"name": "俊傑花園管理處", "item": "清潔服務"},
        },
    }
    r = client.post(
        "/api/v1/ai/jobs", json=body, headers={"Authorization": f"Bearer {token}"}
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_ai_job_create_and_structure(client, steven_token):
    data = _create_draft_job(client, steven_token)
    assert data["status"] == "succeeded"
    out = data["output_payload"]
    assert set(out.keys()) == {"fields", "confidence", "warnings", "raw_text"}
    assert "俊傑花園管理處" in out["raw_text"]
    assert out["confidence"] in {"low", "medium", "high"}


def test_ai_job_permission_denied(client, viewer_token):
    r = client.post(
        "/api/v1/ai/jobs",
        json={"job_type": "tender.generate_draft", "module": "steven", "input_payload": {}},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert r.status_code == 403


def test_ai_job_get(client, steven_token):
    created = _create_draft_job(client, steven_token)
    r = client.get(
        f"/api/v1/ai/jobs/{created['id']}", headers={"Authorization": f"Bearer {steven_token}"}
    )
    assert r.status_code == 200
    assert r.json()["data"]["id"] == created["id"]


def test_files_upload(client, steven_token):
    r = client.post(
        "/api/v1/files/upload",
        files={"file": ("test.txt", b"hello steven", "text/plain")},
        data={"module": "steven"},
        headers={"Authorization": f"Bearer {steven_token}"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["module"] == "steven"
    assert data["size"] == len(b"hello steven")


def test_audit_logs_recorded(client, steven_token):
    r = client.get(
        "/api/v1/audit/logs", headers={"Authorization": f"Bearer {steven_token}"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["pagination"]["total"] > 0
    actions = {log["action"] for log in body["data"]}
    assert "ai_job.create" in actions
    assert "upload" in actions
