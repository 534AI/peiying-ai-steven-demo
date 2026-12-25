#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MVP-2 采购比价 + MVP-3 消耗品库存 端到端验证脚本。

覆盖：
  - 库存：建档→月耗/补货建议计算→出入库流水→低库存生成采购单→导出 Excel
  - 采购：建档→AI 询价函→AI 提取报价→录入报价(≥2)→AI 比价推荐→状态机审批→下单→收货→导出 Excel→供应商历史
  - 合规：统一包络 {data,meta}、require_permission、导出/删除/AI 结果写审计(§9.3)
测试结束后通过直连 DB 清理自身创建的数据，保证 dev.db 干净。
"""
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime

# 让 cleanup() 能直接 import app（脚本位于项目根目录）
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "apps", "api"))

BASE = "http://127.0.0.1:8100/api/v1"
results = []  # (ok, msg)


def expect(cond, msg):
    results.append((bool(cond), msg))
    print(("  ✅ " if cond else "  ❌ ") + msg)


def call(method, path, body=None, token=None, raw=False):
    url = BASE + path
    data = None
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            if raw:
                return r.status, r.read()
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode("utf-8"))
        except Exception:
            payload = {}
        return e.code, payload


def main():
    print("=" * 60)
    print("登录 (steven/steven123)")
    st, login = call("POST", "/auth/login", {"username": "steven", "password": "steven123"})
    expect(st == 200 and login.get("access_token"), f"登录成功 (status={st})")
    token = login.get("access_token", "")
    if not token:
        print("无法继续：无 token"); sys.exit(1)

    created = {"stock": [], "purchases": []}

    # ---------------- MVP-3 库存 ----------------
    print("\n[库存] 建档（低库存 + 正常）")
    st, r = call("POST", "/steven/stock-items", {
        "name": "洗手液", "category": "清洁用品", "unit": "瓶",
        "current_qty": 3, "threshold": 10, "monthly_usage": 20,
        "note": "入口处洗手液",
    }, token)
    expect(st == 200 and r.get("data", {}).get("is_low") is True,
           f"低库存物品建档 is_low=True (status={st})")
    itemA = r.get("data", {}).get("id")
    created["stock"].append(itemA)
    # 建议补货量 = 月耗20 + 阈值10 - 现存3 = 27
    expect(r.get("data", {}).get("suggest_qty") == 27,
           f"建议补货量=27 实际={r.get('data',{}).get('suggest_qty')}")

    st, r = call("POST", "/steven/stock-items", {
        "name": "打印纸", "category": "文具", "unit": "箱",
        "current_qty": 50, "threshold": 10, "monthly_usage": 20,
    }, token)
    expect(st == 200 and r.get("data", {}).get("is_low") is False,
           f"正常物品建档 is_low=False (status={st})")
    itemB = r.get("data", {}).get("id")
    created["stock"].append(itemB)

    print("\n[库存] 出入库流水（领用2 → 盘点8）")
    st, r = call("POST", f"/steven/stock-items/{itemA}/records",
                 {"record_type": "out", "qty": 2, "note": "领用"}, token)
    expect(st == 200 and r.get("data", {}).get("current_qty") == 1,
           f"领用2后现存=1 实际={r.get('data',{}).get('current_qty')}")
    st, r = call("POST", f"/steven/stock-items/{itemA}/records",
                 {"record_type": "check", "qty": 8, "note": "月末盘点"}, token)
    expect(st == 200 and r.get("data", {}).get("current_qty") == 8,
           f"盘点8后现存=8 实际={r.get('data',{}).get('current_qty')}")
    # 纪录流水（验证可追溯）
    st, r = call("GET", f"/steven/stock-items/{itemA}/records", token=token)
    expect(st == 200 and len(r.get("data", [])) >= 3,
           f"流水可追溯 条数={len(r.get('data', []))} (含建档初始流水)")

    print("\n[库存] 低库存一键生成采购单")
    st, r = call("POST", "/steven/stock/create-purchase",
                 {"item_ids": [itemA], "title": "清洁用品补货测试"}, token)
    expect(st == 200 and r.get("data", {}).get("id"),
           f"由低库存生成采购单 (status={st})")
    po_from_stock = r.get("data", {}).get("id")
    created["purchases"].append(po_from_stock)
    expect(isinstance(r.get("data", {}).get("items_json"), list) and len(r["data"]["items_json"]) >= 1,
           f"采购单含品项 数量={len(r['data']['items_json'])}")

    print("\n[库存] 导出 Excel")
    st, blob = call("POST", "/steven/stock/export", token=token, raw=True)
    expect(st == 200 and blob[:4] == b"PK\x03\x04",
           f"库存导出为 xlsx (status={st}, bytes={len(blob)})")

    # ---------------- MVP-2 采购比价 ----------------
    # 不硬编码供应商 ID：从现有供应商库取一个，空库则建一个测试供应商
    st, sr = call("GET", "/steven/suppliers", token=token)
    rows = (sr.get("data") or []) if st == 200 and isinstance(sr, dict) else []
    if rows:
        supplier_id = rows[0]["id"]
    else:
        st, sr = call("POST", "/steven/suppliers",
                      {"name": "MVP23-测试供应商", "category": "测试"}, token)
        expect(st == 200 and sr.get("data", {}).get("id"),
               f"建档测试供应商 (status={st})")
        supplier_id = sr["data"]["id"]
        created.setdefault("suppliers", []).append(supplier_id)

    print("\n[采购] 建档")
    st, r = call("POST", "/steven/purchases", {
        "title": "办公设备采购测试",
        "items": [{"name": "笔记本电脑", "spec": "i7/16G", "qty": 2, "unit": "台"},
                  {"name": "显示器", "spec": "27寸", "qty": 4, "unit": "台"}],
        "note": "比价测试",
    }, token)
    expect(st == 200 and r.get("data", {}).get("status") == "draft",
           f"采购单建档 status=draft (status={st})")
    pid = r.get("data", {}).get("id")
    created["purchases"].append(pid)

    print("\n[采购] AI 询价函（复制发出）")
    st, r = call("POST", f"/steven/purchases/{pid}/inquiry-letter", token=token)
    letter = r.get("data", {}).get("inquiry_letter", "")
    expect(st == 200 and letter and "詢價" in letter,
           f"询价函生成 长度={len(letter)} (status={st})")

    print("\n[采购] AI 提取报价（仅返回供人工核对）")
    st, r = call("POST", f"/steven/purchases/{pid}/extract-quote",
                 {"raw_text": "报价#1 总价 HK$10000 周期7天"}, token)
    ext = (r.get("data", {}) or {}).get("extracted", {})
    expect(st == 200 and ext.get("total_price"),
           f"报价提取返回结构化字段 total_price={ext.get('total_price')} (status={st})")

    print("\n[采购] 录入 2 家报价（供应商 id=14 复用，测试用）")
    st, r = call("POST", f"/steven/purchases/{pid}/quotes", {
        "supplier_id": supplier_id, "total_price": "HK$10000", "delivery_days": "7天",
        "items": [{"name": "笔记本电脑", "price": 4500}],
        "note": "报价A", "entry_mode": "manual",
    }, token)
    expect(st == 200 and r.get("data", {}).get("id"), f"报价A录入 (status={st})")
    q1 = r.get("data", {}).get("id")
    st, r = call("POST", f"/steven/purchases/{pid}/quotes", {
        "supplier_id": supplier_id, "total_price": "HK$9200", "delivery_days": "9天",
        "items": [{"name": "笔记本电脑", "price": 4200}],
        "note": "报价B", "entry_mode": "ai",
    }, token)
    expect(st == 200 and r.get("data", {}).get("id"), f"报价B录入 (status={st})")
    q2 = r.get("data", {}).get("id")

    print("\n[采购] AI 比价推荐")
    st, r = call("POST", f"/steven/purchases/{pid}/recommend", token=token)
    rec = r.get("data", {}).get("recommend_json", {})
    expect(st == 200 and rec.get("recommend_quote_id") in (q1, q2),
           f"AI 推荐报价#={rec.get('recommend_quote_id')} (status={st})")

    print("\n[采购] 状态机：submit → in_review → approve → order → ordered → receive → received")
    st, r = call("POST", f"/steven/purchases/{pid}/status", {"action": "submit"}, token)
    expect(st == 200 and r.get("data", {}).get("status") == "in_review",
           f"submit→in_review (status={st})")
    st, r = call("POST", f"/steven/purchases/{pid}/status", {"action": "approve"}, token)
    expect(st == 200 and r.get("data", {}).get("status") == "approved",
           f"approve→approved (status={st})")
    st, r = call("POST", f"/steven/purchases/{pid}/status",
                 {"action": "order", "quote_id": q2}, token)
    expect(st == 200 and r.get("data", {}).get("status") == "ordered"
           and r.get("data", {}).get("selected_quote_id") == q2,
           f"order→ordered 选定报价={r.get('data',{}).get('selected_quote_id')} (status={st})")
    st, r = call("POST", f"/steven/purchases/{pid}/status", {"action": "receive"}, token)
    expect(st == 200 and r.get("data", {}).get("status") == "received",
           f"receive→received (status={st})")

    print("\n[采购] 导出比价 Excel")
    st, blob = call("POST", f"/steven/purchases/{pid}/export", token=token, raw=True)
    expect(st == 200 and blob[:4] == b"PK\x03\x04",
           f"比价表导出为 xlsx (status={st}, bytes={len(blob)})")

    print("\n[采购] 供应商历史报价")
    st, r = call("GET", f"/steven/suppliers/{supplier_id}/quotes", token=token)
    expect(st == 200 and len(r.get("data", [])) >= 2,
           f"供应商14历史报价条数={len(r.get('data', []))} (status={st})")

    print("\n[采购] 草稿删除（状态守卫验证）")
    st, r = call("POST", "/steven/purchases", {
        "title": "待删除草稿", "items": [{"name": "测试", "qty": 1, "unit": "个"}]}, token)
    del_pid = r.get("data", {}).get("id")
    created["purchases"].append(del_pid)
    st, r = call("DELETE", f"/steven/purchases/{del_pid}", token=token)
    expect(st == 200 and r.get("data", {}).get("deleted") is True,
           f"草稿采购单可删除 (status={st})")
    created["purchases"].remove(del_pid)

    # 状态守卫：received 不可删除
    st, r = call("DELETE", f"/steven/purchases/{pid}", token=token)
    expect(st in (400, 403), f"已收货采购单不可删除 守卫生效 (status={st})")

    # ---------------- 合规自查：审计 ----------------
    print("\n[合规] 审计日志（导出/删除/AI 结果应被记录）")
    st, r = call("GET", "/audit/logs?page_size=200", token=token)
    if st == 200:
        actions = [a.get("action") for a in r.get("data", [])]
        expect(any("stock.export" in a for a in actions), "审计含 stock.export")
        expect(any("purchase.export" in a for a in actions), "审计含 purchase.export")
        expect(any("purchase.quote_extract" in a for a in actions), "审计含 purchase.quote_extract")
        expect(any("stock.create_purchase" in a for a in actions), "审计含 stock.create_purchase")
        expect(any("purchase.delete" in a for a in actions), "审计含 purchase.delete")
    else:
        expect(False, f"审计日志接口返回 {st}（可能无 audit:read 权限，需人工确认）")

    # 统一包络检查
    st, r = call("GET", "/steven/stock-items", token=token)
    expect("data" in r and "meta" in r, "列表响应含统一包络 {data, meta}")

    # ---------------- 清理测试数据 ----------------
    print("\n[清理] 直连 DB 删除测试数据（保持 dev.db 干净）")
    cleanup(created)

    print("\n" + "=" * 60)
    passed = sum(1 for ok, _ in results if ok)
    total = len(results)
    print(f"结果：{passed}/{total} 通过")
    if passed == total:
        print("🎉 全部通过")
    else:
        print("⚠️ 存在失败项，请检查上方 ❌")
    sys.exit(0 if passed == total else 1)


def cleanup(created):
    try:
        import app.main  # 触发全部模型注册（含 User 关系）
        from app.core.db.session import SessionLocal
        from app.modules.steven.models import (
            StockItem, StockRecord, PurchaseOrder, PurchaseQuote,
        )
        db = SessionLocal()
        for pid in created.get("purchases", []):
            db.query(PurchaseQuote).filter_by(purchase_id=pid).delete(
                synchronize_session=False)
            db.query(PurchaseOrder).filter_by(id=pid).delete(
                synchronize_session=False)
        for iid in created.get("stock", []):
            db.query(StockRecord).filter_by(item_id=iid).delete(
                synchronize_session=False)
            db.query(StockItem).filter_by(id=iid).delete(
                synchronize_session=False)
        for sid in created.get("suppliers", []):
            from app.modules.steven.models import Supplier
            s = db.get(Supplier, sid)
            if s:
                db.delete(s)
        db.commit()
        db.close()
        print(f"  已删除测试采购单 {created.get('purchases')} 与库存 {created.get('stock')}")
    except Exception as e:
        print(f"  ⚠️ 清理失败（手动处理）：{e}")


if __name__ == "__main__":
    main()
