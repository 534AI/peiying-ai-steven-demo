# -*- coding: utf-8 -*-
"""注入一批真实感的示例数据，让各模块打开即有内容可看（演示/验收用）。

特点：
  - 全部演示数据以「演示-」前缀命名，便于识别与清理。
  - 幂等：重复运行会先清掉旧的「演示-」数据再重建，不会越塞越多。
  - 不触碰既有真实数据（如范本#1、供应商 hzw、需求#1/标书#18）。

运行：
  python seed_demo.py        # 写入 apps/api/dev.db
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_DIR = ROOT / "apps" / "api"
DB_PATH = API_DIR / "dev.db"

# 必须在 import app 之前设定 DATABASE_URL（settings 在导入时读取）。
# 用强制赋值以覆盖 apps/api/.env 中的 Postgres 连接串。
os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["UPLOAD_DIR"] = str(API_DIR / "uploads")

sys.path.insert(0, str(API_DIR))

from app.core.db.session import SessionLocal  # noqa: E402
from app.modules.accounts.models import User  # noqa: E402
from app.modules.files.models import File  # noqa: E402  (确保 files 表已注册，范本 word_file_id 外键依赖)
from app.modules.steven.models import (  # noqa: E402
    ProcurementRequest,
    PurchaseOrder,
    PurchaseQuote,
    StockItem,
    StockRecord,
    Supplier,
    Tender,
    TenderSupplier,
    TenderTemplate,
    TenderVersion,
)


def steven_uid(db):
    u = db.query(User).filter_by(username="steven").first()
    return u.id if u else 1


def cleanup_demo(db):
    """删掉所有「演示-」前缀的数据（级联清子表）。"""
    demo_sup = db.query(Supplier).filter(Supplier.name.like("演示-%")).all()
    demo_tpl = db.query(TenderTemplate).filter(TenderTemplate.name.like("演示-%")).all()
    sup_ids = [s.id for s in demo_sup]
    ten = db.query(Tender).filter(Tender.title.like("演示-%")).all()
    ten_ids = [t.id for t in ten]
    if ten_ids:
        db.query(TenderSupplier).filter(TenderSupplier.tender_id.in_(ten_ids)).delete(
            synchronize_session=False
        )
        db.query(TenderVersion).filter(TenderVersion.tender_id.in_(ten_ids)).delete(
            synchronize_session=False
        )
        db.query(Tender).filter(Tender.id.in_(ten_ids)).delete(synchronize_session=False)
    pur = db.query(PurchaseOrder).filter(PurchaseOrder.title.like("演示-%")).all()
    pur_ids = [p.id for p in pur]
    if pur_ids:
        db.query(PurchaseQuote).filter(PurchaseQuote.purchase_id.in_(pur_ids)).delete(
            synchronize_session=False
        )
        db.query(PurchaseOrder).filter(PurchaseOrder.id.in_(pur_ids)).delete(
            synchronize_session=False
        )
    db.query(ProcurementRequest).filter(
        ProcurementRequest.title.like("演示-%")
    ).delete(synchronize_session=False)
    stk = db.query(StockItem).filter(StockItem.name.like("演示-%")).all()
    stk_ids = [s.id for s in stk]
    if stk_ids:
        db.query(StockRecord).filter(StockRecord.item_id.in_(stk_ids)).delete(
            synchronize_session=False
        )
        db.query(StockItem).filter(StockItem.id.in_(stk_ids)).delete(
            synchronize_session=False
        )
    for s in demo_sup:
        db.delete(s)
    for t in demo_tpl:
        db.delete(t)
    db.commit()


def seed(db, uid):
    # ---------------- 供应商 ----------------
    suppliers = [
        Supplier(name="演示-明德清潔服務有限公司", contact="李潔", category="清潔服務",
                 address="香港九龍九龍塘培正道1號", remark="持牌清潔承辦商"),
        Supplier(name="演示-佳潔環保科技有限公司", contact="陳生", category="清潔用品",
                 address="香港新界荃灣楊屋道18號", remark="環保清潔用品供應"),
        Supplier(name="演示-宏圖資訊設備有限公司", contact="黃經理", category="資訊設備",
                 address="香港銅鑼灣告士打道88號", remark="電腦及網絡設備"),
        Supplier(name="演示-聯興文具批發", contact="周小姐", category="文具",
                 address="香港上環永吉街12號", remark="文具批發"),
        Supplier(name="演示-安康辦公傢俬", contact="林先生", category="辦公傢俬",
                 address="香港觀塘鴻圖道33號", remark="辦公室傢俬定製"),
        Supplier(name="演示-迅達影印租賃", contact="何生", category="影印租賃",
                 address="香港旺角彌敦道700號", remark="影印機租賃維護"),
    ]
    for s in suppliers:
        s.created_by = uid
        s.updated_by = uid
        db.add(s)
    db.flush()
    sid = {s.name: s.id for s in suppliers}

    # ---------------- 范本库 ----------------
    templates = [
        TenderTemplate(name="演示-校園清潔服務招標範本", category="清潔服務",
                       description="適用於校園清潔/消毒外判招標",
                       content="一、服務範圍：校園各區清潔、垃圾清運、防疫消毒。\n二、評分標準：技術方案40%、價格35%、過往履歷25%。",
                       is_default=False),
        TenderTemplate(name="演示-辦公設備採購招標範本", category="貨物採購",
                       description="電腦/顯示器等辦公設備採購",
                       content="一、貨品規格：筆記本電腦 i7/16G、27寸顯示器。\n二、交貨期：中標後14個工作日內。"),
        TenderTemplate(name="演示-資訊系統維護服務範本", category="服務採購",
                       description="校內資訊系統年度維保",
                       content="一、維保範圍：伺服器、網絡、校務系統。\n二、響應時限：緊急2小時、一般1個工作日。"),
    ]
    for t in templates:
        t.created_by = uid
        t.updated_by = uid
        db.add(t)
    db.flush()
    tid_tpl = {t.name: t.id for t in templates}

    # ---------------- 标书（含供应商 + 版本）----------------
    def add_tender(title, category, tpl_name, status, sup_names, budget, spec,
                   zh_status, en_status):
        t = Tender(title=title, category=category, template_id=tid_tpl.get(tpl_name),
                   location="香港九龍培正道1號", budget=budget, spec=spec, status=status)
        t.created_by = uid
        t.updated_by = uid
        db.add(t)
        db.flush()
        # 选供应商
        for sn in sup_names:
            db.add(TenderSupplier(tender_id=t.id, supplier_id=sid[sn]))
        # 每个供应商一份版本
        zh_text = (f"{title}\n\n本標書依據學校需求編製。服務/供應範圍見技術規格，"
                   f"評分標準為技術方案、價格及過往履歷。投標者須具相關牌照與經驗。")
        en_text = (f"{title}\n\nThis tender is prepared per school requirements. "
                   f"Scope and evaluation criteria (technical proposal, price, track record) "
                   f"are set out in the specifications. Bidders must hold relevant licenses.")
        for sn in sup_names:
            v = TenderVersion(
                tender_id=t.id, supplier_id=sid[sn],
                zh_draft=zh_text, en_version=en_text,
                en_drafts=[], review_report={},
                zh_status=zh_status, en_status=en_status,
            )
            v.created_by = uid
            v.updated_by = uid
            db.add(v)
        return t

    t1 = add_tender("演示-2026 校園清潔服務招標", "服務採購", "演示-校園清潔服務招標範本",
                    "approved", ["演示-明德清潔服務有限公司", "演示-佳潔環保科技有限公司"],
                    "HKD 480,000", "全校範圍清潔及防疫消毒外判，合約期12個月。",
                    "generated", "approved")
    t2 = add_tender("演示-課室空調維護服務招標", "服務採購", None,
                    "in_review", ["演示-宏圖資訊設備有限公司"],
                    "HKD 150,000", "課室及辦公室空調定期保養與緊急維修。",
                    "generated", "translated")
    t3 = add_tender("演示-圖書館翻新工程招標", "工程採購", None,
                    "draft", ["演示-安康辦公傢俬"],
                    "HKD 260,000", "圖書館書架更新與閱讀區翻新。",
                    "draft", "draft")
    t4 = add_tender("演示-校車租賃服務招標", "服務採購", None,
                    "published", ["演示-明德清潔服務有限公司"],
                    "HKD 320,000", "上下學校車租賃，含司機與保險。",
                    "approved", "approved")

    # ---------------- 采购需求（含与标书联动）----------------
    reqs = [
        ProcurementRequest(title="演示-校長通知：更換全校 LED 照明", source="校長通知",
                           source_detail="校長室通告 2026-03-01", requested_by="校長室",
                           notify_date="2026-03-01", budget_estimate="HKD 200,000",
                           urgency="普通", spec="全校課室 LED 照明更換工程。",
                           category="工程採購", tender_id=t1.id, status="completed"),
        ProcurementRequest(title="演示-上級通知：防疫物資儲備", source="上級通知",
                           source_detail="教育局通告 EDBC/2026/045", requested_by="教育局",
                           notify_date="2026-03-10", budget_estimate="HKD 60,000",
                           urgency="緊急", spec="消毒濕巾、口罩等防疫物資季度儲備。",
                           category="清潔用品", tender_id=None, status="in_review"),
        ProcurementRequest(title="演示-手動錄入：圖書館新增書架", source="手動錄入",
                           source_detail="", requested_by="圖書館主任",
                           notify_date="2026-03-15", budget_estimate="HKD 40,000",
                           urgency="普通", spec="圖書館木製書架20組。",
                           category="工程採購", tender_id=None, status="pending"),
        ProcurementRequest(title="演示-校長通知：操場設施維修", source="校長通知",
                           source_detail="校長室通告 2026-02-20", requested_by="校長室",
                           notify_date="2026-02-20", budget_estimate="HKD 90,000",
                           urgency="普通", spec="操場欄杆與跑道維修。",
                           category="工程採購", tender_id=None, status="rejected"),
    ]
    for r in reqs:
        r.created_by = uid
        r.updated_by = uid
        db.add(r)

    # ---------------- 消耗品库存 ----------------
    stock_defs = [
        ("演示-洗手液", "清潔用品", "瓶", 3, 10, 20, "入口處洗手液"),
        ("演示-打印紙 A4", "文具", "箱", 50, 10, 20, "影印室"),
        ("演示-垃圾袋", "清潔用品", "紮", 20, 30, 40, "各樓層"),
        ("演示-白板筆", "文具", "支", 5, 15, 25, "教室"),
        ("演示-消毒濕巾", "清潔用品", "包", 8, 12, 30, "防疫儲備"),
        ("演示-訂書機", "文具", "個", 12, 5, 3, "辦公室"),
        ("演示-飲水機濾芯", "設備", "個", 2, 4, 6, "茶水間"),
        ("演示-文具組合包", "文具", "套", 30, 10, 15, "開學季"),
    ]
    stock_ids = {}
    for name, cat, unit, cur, thr, mon, note in stock_defs:
        it = StockItem(name=name, category=cat, unit=unit, current_qty=cur,
                       threshold=thr, monthly_usage=mon, note=note)
        it.created_by = uid
        it.updated_by = uid
        db.add(it)
        db.flush()
        stock_ids[name] = it.id
    # 给「演示-洗手液」加两笔流水（领用/补货），展示可追溯
    db.add(StockRecord(item_id=stock_ids["演示-洗手液"], record_type="out",
                       qty=2, delta=-2, note="領用"))
    db.add(StockRecord(item_id=stock_ids["演示-洗手液"], record_type="in",
                       qty=5, delta=5, note="補貨"))

    # ---------------- 采购比价 ----------------
    p1 = PurchaseOrder(title="演示-辦公電腦採購", status="in_review",
                       items_json=[{"name": "筆記本電腦", "spec": "i7/16G", "qty": 10, "unit": "台"},
                                   {"name": "顯示器", "spec": "27寸", "qty": 12, "unit": "台"}],
                       note="教職員電腦汰換")
    p1.created_by = uid; p1.updated_by = uid
    db.add(p1); db.flush()
    db.add(PurchaseQuote(purchase_id=p1.id, supplier_id=sid["演示-宏圖資訊設備有限公司"],
                         total_price="HK$86,000", delivery_days="7天",
                         items_json=[{"name": "筆記本電腦", "price": "4200"}], note="報價A", entry_mode="manual"))
    db.add(PurchaseQuote(purchase_id=p1.id, supplier_id=sid["演示-聯興文具批發"],
                         total_price="HK$82,000", delivery_days="9天",
                         items_json=[{"name": "筆記本電腦", "price": "4000"}], note="報價B", entry_mode="manual"))
    p1.recommend_json = {"recommend_quote_id": 2, "reason": "價格較低且交期可接受", "summary": "建議選報價B"}

    p2 = PurchaseOrder(title="演示-清潔用品季度補貨", status="approved",
                       items_json=[{"name": "消毒濕巾", "spec": "80抽", "qty": 50, "unit": "包"},
                                   {"name": "垃圾袋", "spec": "大號", "qty": 100, "unit": "紮"}],
                       note="季度清潔耗材")
    p2.created_by = uid; p2.updated_by = uid
    db.add(p2); db.flush()
    q2 = PurchaseQuote(purchase_id=p2.id, supplier_id=sid["演示-佳潔環保科技有限公司"],
                       total_price="HK$12,000", delivery_days="5天",
                       items_json=[{"name": "消毒濕巾", "price": "180"}], note="報價", entry_mode="manual")
    db.add(q2); db.flush()
    p2.selected_quote_id = q2.id

    p3 = PurchaseOrder(title="演示-體育器材採購", status="received",
                       items_json=[{"name": "籃球", "spec": "標準7號", "qty": 20, "unit": "個"}],
                       note="體育課器材")
    p3.created_by = uid; p3.updated_by = uid
    db.add(p3); db.flush()
    q3a = PurchaseQuote(purchase_id=p3.id, supplier_id=sid["演示-聯興文具批發"],
                        total_price="HK$6,000", delivery_days="4天",
                        items_json=[{"name": "籃球", "price": "280"}], note="報價A", entry_mode="manual")
    db.add(q3a); db.flush()
    db.add(PurchaseQuote(purchase_id=p3.id, supplier_id=sid["演示-明德清潔服務有限公司"],
                         total_price="HK$6,500", delivery_days="6天",
                         items_json=[{"name": "籃球", "price": "300"}], note="報價B", entry_mode="manual"))
    p3.selected_quote_id = q3a.id

    db.commit()
    return t1, t2, t3, t4


def main():
    if not DB_PATH.exists():
        print(f"找不到資料庫 {DB_PATH}，請先啟動一次後端以建表。")
        sys.exit(1)
    db = SessionLocal()
    try:
        uid = steven_uid(db)
        cleanup_demo(db)
        seed(db, uid)
        # 汇总
        n_t = db.query(Tender).filter(Tender.title.like("演示-%")).count()
        n_s = db.query(Supplier).filter(Supplier.name.like("演示-%")).count()
        n_p = db.query(PurchaseOrder).filter(PurchaseOrder.title.like("演示-%")).count()
        n_r = db.query(ProcurementRequest).filter(ProcurementRequest.title.like("演示-%")).count()
        n_k = db.query(StockItem).filter(StockItem.name.like("演示-%")).count()
        n_tpl = db.query(TenderTemplate).filter(TenderTemplate.name.like("演示-%")).count()
        print("示例数据写入完成：")
        print(f"  范本 {n_tpl} · 供應商 {n_s} · 標書 {n_t} · 庫存 {n_k} · 採購 {n_p} · 需求 {n_r}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
