"""MVP-1 招标标书生成全链路测试（mock LLM，SQLite）。"""
from __future__ import annotations

import zipfile


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_school_profile_default(client, steven_token):
    r = client.get("/api/v1/steven/school-profile", headers=_h(steven_token))
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["name"] == "香港培英中學"
    # 更新地点
    r = client.put(
        "/api/v1/steven/school-profile",
        json={"address": "香港九龍培英道1號"},
        headers=_h(steven_token),
    )
    assert r.status_code == 200
    assert r.json()["data"]["address"] == "香港九龍培英道1號"


def _ensure_template(client, token: str) -> int:
    """范本库不再自动预置默认范本；测试自行通过上传接口建一个。"""
    items = client.get("/api/v1/steven/templates", headers=_h(token)).json()["data"]
    if items:
        return items[0]["id"]
    r = client.post(
        "/api/v1/steven/templates",
        data={"name": "測試招標範本", "category": "服務採購", "content": "一、標題\n二、項目內容"},
        headers=_h(token),
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]["id"]


def test_templates_seeded(client, steven_token):
    # 当前行为：范本库仅保留用户上传的范本，初始为空；上传后应可查询
    before = client.get("/api/v1/steven/templates", headers=_h(steven_token))
    assert before.status_code == 200
    assert isinstance(before.json()["data"], list)
    tid = _ensure_template(client, steven_token)
    after = client.get("/api/v1/steven/templates", headers=_h(steven_token))
    assert any(t["id"] == tid for t in after.json()["data"])


def test_suppliers_crud_and_import(client, steven_token):
    # 手动创建
    r = client.post(
        "/api/v1/steven/suppliers",
        json={"name": "俊傑清潔公司", "contact": "1234", "category": "清潔"},
        headers=_h(steven_token),
    )
    assert r.status_code == 200
    sid = r.json()["data"]["id"]
    # 列表
    r = client.get("/api/v1/steven/suppliers", headers=_h(steven_token))
    assert r.status_code == 200
    assert r.json()["pagination"]["total"] >= 1


def test_tender_full_flow(client, steven_token):
    # 建供应商
    s1 = client.post(
        "/api/v1/steven/suppliers",
        json={"name": "甲供應商", "category": "清潔"},
        headers=_h(steven_token),
    ).json()["data"]["id"]
    s2 = client.post(
        "/api/v1/steven/suppliers",
        json={"name": "乙供應商", "category": "清潔"},
        headers=_h(steven_token),
    ).json()["data"]["id"]
    # 取一个范本（必要时先上传）
    tpl_id = _ensure_template(client, steven_token)
    # 建标书（地点默认取学校）
    r = client.post(
        "/api/v1/steven/tenders",
        json={
            "title": "校園清潔服務招標",
            "category": "服務採購",
            "template_id": tpl_id,
            "spec": "全校清潔及垃圾清運",
            "budget": "HKD 120,000",
            "supplier_ids": [s1, s2],
        },
        headers=_h(steven_token),
    )
    assert r.status_code == 200, r.text
    tid = r.json()["data"]["id"]
    assert r.json()["data"]["location"]  # 默认地点已填

    # 生成中文草稿
    r = client.post(f"/api/v1/steven/tenders/{tid}/generate", headers=_h(steven_token))
    assert r.status_code == 200
    versions = r.json()["data"]
    assert len(versions) == 2
    assert versions[0]["zh_draft"]

    # 翻译
    r = client.post(f"/api/v1/steven/tenders/{tid}/translate", headers=_h(steven_token))
    assert r.status_code == 200
    assert r.json()["data"][0]["en_version"]

    # 校对
    r = client.post(f"/api/v1/steven/tenders/{tid}/review", headers=_h(steven_token))
    assert r.status_code == 200
    assert r.json()["data"][0]["review_report"]

    # 审批流：中文与英文分别提交审核并审批
    client.post(f"/api/v1/steven/tenders/{tid}/submit", json={"language": "zh"}, headers=_h(steven_token))
    client.post(f"/api/v1/steven/tenders/{tid}/approve", json={"language": "zh"}, headers=_h(steven_token))
    client.post(f"/api/v1/steven/tenders/{tid}/submit", json={"language": "en"}, headers=_h(steven_token))
    client.post(f"/api/v1/steven/tenders/{tid}/approve", json={"language": "en"}, headers=_h(steven_token))
    st = client.get(f"/api/v1/steven/tenders/{tid}", headers=_h(steven_token)).json()["data"]["status"]
    assert st == "approved"

    # 批量导出 zip
    r = client.post(
        f"/api/v1/steven/tenders/{tid}/export",
        json={"formats": ["docx", "pdf"]},
        headers=_h(steven_token),
    )
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(__import__("io").BytesIO(r.content))
    names = z.namelist()
    assert any(n.endswith(".docx") for n in names)
    assert any(n.endswith(".pdf") for n in names)


def test_viewer_forbidden(client, viewer_token):
    r = client.get("/api/v1/steven/templates", headers=_h(viewer_token))
    assert r.status_code == 403
