# -*- coding: utf-8 -*-
"""三模块端到端验证（urllib，无第三方依赖）。
覆盖：采购需求状态联动 / 范本双文件夹 / 邮寄核对清单随包。
"""
import io
import json
import os
import urllib.request
import urllib.error
import zipfile

BASE = "http://127.0.0.1:8100/api/v1"
API = os.path.join(os.path.dirname(__file__), "apps", "api")

results = []


def check(name, cond, detail=""):
    results.append((name, cond, detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" :: {detail}" if detail else ""))


def req(method, path, token=None, body=None, is_json=True, raw=False, files=None):
    url = BASE + path
    data = None
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if files is not None:
        boundary = "----veriboundary"
        buf = io.BytesIO()
        for fk, fv in files.get("fields", {}).items():
            buf.write(f"--{boundary}\r\n".encode())
            buf.write(f'Content-Disposition: form-data; name="{fk}"\r\n\r\n'.encode())
            buf.write(str(fv).encode() + b"\r\n")
        for fk, (fn, fb, ct) in files.get("files", {}).items():
            buf.write(f"--{boundary}\r\n".encode())
            buf.write(f'Content-Disposition: form-data; name="{fk}"; filename="{fn}"\r\n'.encode())
            buf.write(f"Content-Type: {ct}\r\n\r\n".encode())
            buf.write(fb + b"\r\n")
        buf.write(f"--{boundary}--\r\n".encode())
        data = buf.getvalue()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        if is_json:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        else:
            data = body
    r = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        resp = urllib.request.urlopen(r)
        b = resp.read()
        if raw:
            return resp.status, b
        return resp.status, json.loads(b.decode() or "{}")
    except urllib.error.HTTPError as e:
        b = e.read().decode()
        try:
            j = json.loads(b)
        except Exception:
            j = {"detail": b}
        return e.code, j


def main():
    # 1) 登录
    st, login = req("POST", "/auth/login", body={"username": "steven", "password": "steven123"})
    check("登录成功", st == 200 and "access_token" in login, f"status={st}")
    token = login.get("access_token")

    # 2) 采购需求状态联动（完成路径）
    st, created = req("POST", "/steven/requests", token, body={"title": "E2E-完成路径需求"})
    check("创建需求", st == 200 and created.get("data", {}).get("status") == "pending",
          f"status={created.get('data', {}).get('status')}")
    rid = created["data"]["id"]

    st, ct = req("POST", f"/steven/requests/{rid}/create-tender", token)
    check("从需求生成标书", st == 200 and ct.get("data", {}).get("id"), f"tender_id={ct.get('data', {}).get('id')}")
    tid = ct["data"]["id"]
    # 关联供应商并生成中文草稿（标书需有版本才能提交审核）
    st, sup = req("POST", "/steven/suppliers", token, body={
        "name": f"E2E-供应商-{rid}", "contact": "李", "category": "清潔", "address": "地址X", "remark": ""})
    req("PATCH", f"/steven/tenders/{tid}", token, body={"supplier_ids": [sup["data"]["id"]]})
    req("POST", f"/steven/tenders/{tid}/generate", token)  # 生成中文草稿
    st, r1 = req("GET", f"/steven/requests/{rid}", token)
    check("生成标书后需求仍 pending", r1.get("data", {}).get("status") == "pending" and r1["data"]["tender_id"] == tid,
          f"status={r1.get('data', {}).get('status')}, tender_id={r1['data'].get('tender_id')}")

    st, _ = req("POST", f"/steven/tenders/{tid}/submit", token, body={"language": "zh"})
    st, r2 = req("GET", f"/steven/requests/{rid}", token)
    check("提交审核后需求 in_review", r2.get("data", {}).get("status") == "in_review",
          f"status={r2.get('data', {}).get('status')}")

    # 中英双语流程：翻译→提交英文→审批中英 → 标书 approved → 需求 completed
    req("POST", f"/steven/tenders/{tid}/translate", token)
    req("POST", f"/steven/tenders/{tid}/submit", token, body={"language": "en"})
    req("POST", f"/steven/tenders/{tid}/approve", token, body={"language": "zh"})
    req("POST", f"/steven/tenders/{tid}/approve", token, body={"language": "en"})
    st, r3 = req("GET", f"/steven/requests/{rid}", token)
    check("审批后需求 completed", r3.get("data", {}).get("status") == "completed",
          f"status={r3.get('data', {}).get('status')}")

    # 2b) 采购需求状态联动（驳回路径）
    st, c2 = req("POST", "/steven/requests", token, body={"title": "E2E-驳回路径需求"})
    rid2 = c2["data"]["id"]
    st, ct2 = req("POST", f"/steven/requests/{rid2}/create-tender", token)
    tid2 = ct2["data"]["id"]
    st, sup2 = req("POST", "/steven/suppliers", token, body={
        "name": f"E2E-供应商-{rid2}", "contact": "王", "category": "清潔", "address": "地址Y", "remark": ""})
    req("PATCH", f"/steven/tenders/{tid2}", token, body={"supplier_ids": [sup2["data"]["id"]]})
    req("POST", f"/steven/tenders/{tid2}/generate", token)  # 生成中文草稿
    req("POST", f"/steven/tenders/{tid2}/submit", token, body={"language": "zh"})
    st, _ = req("POST", f"/steven/tenders/{tid2}/status", token, body={"action": "reject"})
    st, r4 = req("GET", f"/steven/requests/{rid2}", token)
    check("驳回后需求 rejected", r4.get("data", {}).get("status") == "rejected",
          f"status={r4.get('data', {}).get('status')}")

    # 3) 范本双文件夹上传（txt -> 提取正文 + 转 Word）
    txt = "培英中學 清潔服務招標 技術規格與評分標準".encode("utf-8")
    st, up = req("POST", "/steven/templates", token, files={
        "fields": {"name": "E2E-范本-txt", "category": "清潔服務", "description": "", "content": "", "tags": "[]"},
        "files": {"file": ("spec.txt", txt, "text/plain")},
    })
    d = up.get("data", {})
    check("范本上传返回 file_id 与 word_file_id",
          st == 200 and d.get("file_id") and d.get("word_file_id"),
          f"file_id={d.get('file_id')}, word_file_id={d.get('word_file_id')}")
    src_dir = os.path.join(API, "uploads", "template_sources")
    word_dir = os.path.join(API, "uploads", "template_word")
    check("双文件夹目录存在", os.path.isdir(src_dir) and os.path.isdir(word_dir), f"{src_dir} / {word_dir}")
    if d.get("word_file_id"):
        # 确认 template_word 下确有对应文件
        wf = os.path.join(word_dir, os.listdir(word_dir)[0]) if os.path.isdir(word_dir) else ""
        check("template_word 含转换后的 Word 文件", os.path.isdir(word_dir) and len(os.listdir(word_dir)) > 0,
              f"files={os.listdir(word_dir)[:3]}")

    # 4) 邮寄核对清单随包（供应商 + 版本）
    st, sup = req("POST", "/steven/suppliers", token, body={
        "name": "E2E-测试供应商", "contact": "张三", "category": "清潔", "address": "香港九龍培正道1號", "remark": ""
    })
    sid = sup.get("data", {}).get("id")
    st, t3 = req("POST", "/steven/tenders", token, body={
        "title": "E2E-邮寄清单标书", "category": "清潔服務", "supplier_ids": [sid], "spec": "清潔"
    })
    tid3 = t3["data"]["id"]
    req("POST", f"/steven/tenders/{tid3}/generate", token)  # mock 生成版本
    st, blob = req("POST", f"/steven/tenders/{tid3}/export", token,
                   body={"formats": ["docx", "pdf"], "language": "zh", "include_checklist": True}, raw=True)
    check("标书导出返回 ZIP", st == 200 and blob[:2] == b"PK", f"status={st}, bytes={len(blob)}")
    names = []
    if blob[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            names = z.namelist()
    check("ZIP 内含 郵寄核對清單.pdf", any("郵寄核對清單.pdf" in n for n in names), f"names={names}")
    check("ZIP 内含 郵寄核對清單.csv", any("郵寄核對清單.csv" in n for n in names), f"names={names}")
    # 抽取 CSV 检查含地址
    if any("郵寄核對清單.csv" in n for n in names):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            csv_name = [n for n in names if "郵寄核對清單.csv" in n][0]
            csv_text = z.read(csv_name).decode("utf-8-sig")
        check("清单 CSV 含供应商地址", "香港九龍培正道1號" in csv_text, f"csv_head={csv_text[:120]!r}")

    print("\n==== 汇总 ====")
    passed = sum(1 for _, c, _ in results if c)
    print(f"{passed}/{len(results)} 通过")
    if passed != len(results):
        print("存在失败项，请检查上方 FAIL。")


if __name__ == "__main__":
    main()
