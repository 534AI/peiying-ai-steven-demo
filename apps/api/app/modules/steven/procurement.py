"""Steven 子系统——MVP-2 采购比价 + MVP-3 消耗品库存。

设计原则：简单直白。
- 库存：物品档案 + 出入库/盘点流水 → 自动算月耗与建议补货量 → 低库存一键生成采购单。
- 采购：品项清单 → AI 询价函(复制发出) → 录报价(手动/AI 提取后人工确认) → 比价+AI 推荐 → 审批 → 下单 → 收货。
- 合规：统一包络 ok()/ok_list()、require_permission、导出/删除/AI 结果写审计（design §7/§9）。
"""
from __future__ import annotations

import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.common.schemas import ok, ok_list
from app.core.db.session import get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user
from app.modules.accounts.models import User
from app.modules.ai.llm_service import call_llm
from app.modules.steven import prompts
from app.modules.steven.models import (
    PURCHASE_STATUS,
    PurchaseOrder,
    PurchaseQuote,
    SchoolProfile,
    StockItem,
    StockRecord,
    Supplier,
)
from app.modules.steven.schemas import (
    PurchaseCreate,
    PurchaseRead,
    PurchaseStatusAction,
    PurchaseUpdate,
    QuoteCreate,
    QuoteExtractRequest,
    QuoteRead,
    StockItemCreate,
    StockItemRead,
    StockItemUpdate,
    StockRecordCreate,
    StockRecordRead,
    StockToPurchaseRequest,
)
from app.modules.steven.service import _audit, _parse_json

router = APIRouter(prefix="/api/v1/steven", tags=["steven-procurement"])

READ = require_permission("steven:tenders:read")
WRITE = require_permission("steven:tenders:write")
APPROVE = require_permission("steven:tenders:approve")


# ======================================================================
# MVP-3 消耗品库存
# ======================================================================

def _usage_est(db: Session, item: StockItem) -> int:
    """月耗估算：近 30 天流水中的消耗合计（负 delta 取正累加）；无流水时用手填初始值。"""
    since = datetime.now() - timedelta(days=30)
    records = (
        db.query(StockRecord)
        .filter(StockRecord.item_id == item.id, StockRecord.created_at >= since)
        .all()
    )
    consumed = sum(-r.delta for r in records if r.delta < 0)
    return consumed if consumed > 0 else (item.monthly_usage or 0)


def _stock_read(db: Session, item: StockItem) -> dict:
    d = StockItemRead.model_validate(item).model_dump()
    usage = _usage_est(db, item)
    d["usage_est"] = usage
    d["is_low"] = item.current_qty <= item.threshold
    # 建议补货 = 月耗 + 安全库存(阈值) - 现存；仅低库存时给建议
    d["suggest_qty"] = max(0, usage + item.threshold - item.current_qty) if d["is_low"] else 0
    return d


@router.get("/stock-items")
def list_stock_items(db: Session = Depends(get_db), _=Depends(READ)):
    items = db.query(StockItem).order_by(StockItem.category, StockItem.id).all()
    return ok_list([_stock_read(db, i) for i in items])


@router.post("/stock-items")
def create_stock_item(
    payload: StockItemCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    item = StockItem(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    # 初始数量落一笔盘点流水，保证可追溯
    if item.current_qty:
        db.add(StockRecord(item_id=item.id, record_type="check", qty=item.current_qty,
                           delta=item.current_qty, note="建档初始数量", created_by=user.id, updated_by=user.id))
        db.commit()
    return ok(data=_stock_read(db, item))


@router.patch("/stock-items/{item_id}")
def update_stock_item(
    item_id: int,
    payload: StockItemUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    item = db.get(StockItem, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(item, k, v)
    item.updated_by = user.id
    db.commit()
    db.refresh(item)
    return ok(data=_stock_read(db, item))


@router.delete("/stock-items/{item_id}")
def delete_stock_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    item = db.get(StockItem, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    db.query(StockRecord).filter_by(item_id=item.id).delete(synchronize_session=False)
    _audit(db, user, "stock.item_delete", tender_id=0, detail={"item_id": item.id, "name": item.name})
    db.delete(item)
    db.commit()
    return ok(data={"deleted": True})


@router.post("/stock-items/{item_id}/records")
def add_stock_record(
    item_id: int,
    payload: StockRecordCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """记一笔：check 盘点(qty=盘后现存) / in 入库(+qty) / out 领用(-qty)。自动更新现存量。"""
    item = db.get(StockItem, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    if payload.record_type not in ("check", "in", "out"):
        raise HTTPException(400, "record_type 须为 check/in/out")
    if payload.qty < 0:
        raise HTTPException(400, "数量不能为负数")
    if payload.record_type == "check":
        delta = payload.qty - item.current_qty
        item.current_qty = payload.qty
    elif payload.record_type == "in":
        delta = payload.qty
        item.current_qty += payload.qty
    else:  # out
        if payload.qty > item.current_qty:
            raise HTTPException(400, f"领用数({payload.qty})超过现存量({item.current_qty})")
        delta = -payload.qty
        item.current_qty -= payload.qty
    rec = StockRecord(item_id=item.id, record_type=payload.record_type, qty=payload.qty,
                      delta=delta, note=payload.note, created_by=user.id, updated_by=user.id)
    item.updated_by = user.id
    db.add(rec)
    db.commit()
    db.refresh(item)
    return ok(data=_stock_read(db, item))


@router.get("/stock-items/{item_id}/records")
def list_stock_records(item_id: int, db: Session = Depends(get_db), _=Depends(READ)):
    records = (
        db.query(StockRecord)
        .filter_by(item_id=item_id)
        .order_by(StockRecord.id.desc())
        .limit(50)
        .all()
    )
    return ok_list([StockRecordRead.model_validate(r).model_dump() for r in records])


@router.post("/stock/create-purchase")
def stock_to_purchase(
    payload: StockToPurchaseRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """勾选低库存物品一键生成采购单（模块联动：库存 → 采购比价）。"""
    if not payload.item_ids:
        raise HTTPException(400, "请先勾选需要补货的物品")
    items = db.query(StockItem).filter(StockItem.id.in_(payload.item_ids)).all()
    if not items:
        raise HTTPException(404, "所选物品不存在")
    order_items = []
    for i in items:
        d = _stock_read(db, i)
        order_items.append({
            "name": i.name,
            "spec": i.note or "",
            "qty": d["suggest_qty"] or max(1, i.threshold or 1),
            "unit": i.unit or "件",
        })
    title = payload.title.strip() or f"消耗品补货 {datetime.now().strftime('%Y-%m-%d')}"
    po = PurchaseOrder(title=title, items_json=order_items, status="draft",
                       note="由库存模块补货清单生成", created_by=user.id, updated_by=user.id)
    db.add(po)
    db.commit()
    db.refresh(po)
    _audit(db, user, "stock.create_purchase", tender_id=0,
           detail={"purchase_id": po.id, "items": len(order_items)})
    db.commit()
    return ok(data=PurchaseRead.model_validate(po).model_dump())


@router.post("/stock/export")
def export_stock(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """导出库存表（含月耗与补货建议）Excel。§9.3 导出写审计。"""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "库存表"
    ws.append(["名称", "类别", "单位", "现存量", "预警阈值", "月耗(估)", "建议补货量", "状态", "备注"])
    items = db.query(StockItem).order_by(StockItem.category, StockItem.id).all()
    for i in items:
        d = _stock_read(db, i)
        ws.append([i.name, i.category, i.unit, i.current_qty, i.threshold,
                   d["usage_est"], d["suggest_qty"], "需补货" if d["is_low"] else "正常", i.note])
    buf = io.BytesIO()
    wb.save(buf)
    _audit(db, user, "stock.export", tender_id=0, detail={"items": len(items)})
    db.commit()
    from urllib.parse import quote

    fname = f"库存表_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
    )


# ======================================================================
# MVP-2 采购比价
# ======================================================================

def _items_text(items: list) -> str:
    lines = []
    for i, it in enumerate(items or [], 1):
        spec = f"（{it.get('spec')}）" if it.get("spec") else ""
        lines.append(f"{i}. {it.get('name','')}{spec} × {it.get('qty',1)}{it.get('unit','件')}")
    return "\n".join(lines) or "（无品项）"


def _quote_read(db: Session, q: PurchaseQuote) -> dict:
    d = QuoteRead.model_validate(q).model_dump()
    sup = db.get(Supplier, q.supplier_id)
    d["supplier_name"] = sup.name if sup else f"供应商#{q.supplier_id}"
    return d


def _require_status(po: PurchaseOrder, allowed: tuple[str, ...], hint: str) -> None:
    if po.status not in allowed:
        raise HTTPException(400, f"当前状态（{po.status}）{hint}")


@router.get("/purchases")
def list_purchases(db: Session = Depends(get_db), _=Depends(READ)):
    items = db.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).all()
    data = []
    for po in items:
        d = PurchaseRead.model_validate(po).model_dump()
        d["quote_count"] = db.query(PurchaseQuote).filter_by(purchase_id=po.id).count()
        data.append(d)
    return ok_list(data)


@router.post("/purchases")
def create_purchase(
    payload: PurchaseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    if not payload.title.strip():
        raise HTTPException(400, "请填写采购标题")
    po = PurchaseOrder(
        title=payload.title.strip(),
        items_json=[i.model_dump() for i in payload.items],
        note=payload.note,
        status="draft",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(po)
    db.commit()
    db.refresh(po)
    _audit(db, user, "purchase.create", tender_id=0, detail={"purchase_id": po.id, "title": po.title})
    db.commit()
    return ok(data=PurchaseRead.model_validate(po).model_dump())


@router.get("/purchases/{pid}")
def get_purchase(pid: int, db: Session = Depends(get_db), _=Depends(READ)):
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    d = PurchaseRead.model_validate(po).model_dump()
    quotes = db.query(PurchaseQuote).filter_by(purchase_id=pid).order_by(PurchaseQuote.id).all()
    d["quotes"] = [_quote_read(db, q) for q in quotes]
    return ok(data=d)


@router.patch("/purchases/{pid}")
def update_purchase(
    pid: int,
    payload: PurchaseUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    if payload.title is not None or payload.items is not None:
        _require_status(po, ("draft", "rejected"), "不可修改基本信息")
    if payload.title is not None:
        po.title = payload.title
    if payload.items is not None:
        po.items_json = [i.model_dump() for i in payload.items]
    if payload.note is not None:
        po.note = payload.note
    if payload.selected_quote_id is not None:
        q = db.get(PurchaseQuote, payload.selected_quote_id)
        if not q or q.purchase_id != pid:
            raise HTTPException(400, "选定的报价不存在")
        po.selected_quote_id = payload.selected_quote_id
    po.updated_by = user.id
    db.commit()
    db.refresh(po)
    return ok(data=PurchaseRead.model_validate(po).model_dump())


@router.delete("/purchases/{pid}")
def delete_purchase(
    pid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    _require_status(po, ("draft", "rejected"), "不可删除（仅草稿/已驳回可删）")
    db.query(PurchaseQuote).filter_by(purchase_id=pid).delete(synchronize_session=False)
    _audit(db, user, "purchase.delete", tender_id=0, detail={"purchase_id": pid, "title": po.title})
    db.delete(po)
    db.commit()
    return ok(data={"deleted": True})


@router.post("/purchases/{pid}/inquiry-letter")
def gen_inquiry_letter(
    pid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """AI 生成询价函（存到采购单，前端一键复制后微信/电邮发出）。"""
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    if not po.items_json:
        raise HTTPException(400, "请先填写采购品项清单")
    sp = db.query(SchoolProfile).first()
    school = sp.name if sp else "香港培英中學"
    msgs = prompts.build_inquiry_messages(school, po.title, _items_text(po.items_json))
    letter = call_llm(msgs, "purchase.inquiry_letter", "steven", db, user.username)
    po.inquiry_letter = letter
    po.updated_by = user.id
    _audit(db, user, "purchase.inquiry_letter", tender_id=0, detail={"purchase_id": pid})
    db.commit()
    db.refresh(po)
    return ok(data=PurchaseRead.model_validate(po).model_dump())


@router.post("/purchases/{pid}/extract-quote")
def extract_quote(
    pid: int,
    payload: QuoteExtractRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """AI 从粘贴的报价原文提取结构化字段——只返回结果供人工核对，不直接入库（§2.3 可复核）。"""
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    if not payload.raw_text.strip():
        raise HTTPException(400, "请粘贴供应商报价原文")
    msgs = prompts.build_quote_extract_messages(payload.raw_text, _items_text(po.items_json))
    raw = call_llm(msgs, "purchase.quote_extract", "steven", db, user.username)
    parsed = _parse_json(raw)
    _audit(db, user, "purchase.quote_extract", tender_id=0, detail={"purchase_id": pid})
    db.commit()
    return ok(data={"extracted": parsed, "raw_text": payload.raw_text})


@router.post("/purchases/{pid}/quotes")
def add_quote(
    pid: int,
    payload: QuoteCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    _require_status(po, ("draft", "rejected"), "不可再录入报价")
    sup = db.get(Supplier, payload.supplier_id)
    if not sup:
        raise HTTPException(400, "供应商不存在，请先在供应商库添加")
    q = PurchaseQuote(
        purchase_id=pid,
        supplier_id=payload.supplier_id,
        total_price=payload.total_price,
        delivery_days=payload.delivery_days,
        items_json=payload.items,
        note=payload.note,
        entry_mode=payload.entry_mode,
        raw_text=payload.raw_text,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(q)
    po.updated_by = user.id
    db.commit()
    db.refresh(q)
    _audit(db, user, "purchase.quote_add", tender_id=0,
           detail={"purchase_id": pid, "quote_id": q.id, "supplier": sup.name, "entry_mode": payload.entry_mode})
    db.commit()
    return ok(data=_quote_read(db, q))


@router.delete("/purchases/{pid}/quotes/{qid}")
def delete_quote(
    pid: int,
    qid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    po = db.get(PurchaseOrder, pid)
    q = db.get(PurchaseQuote, qid)
    if not po or not q or q.purchase_id != pid:
        raise HTTPException(404, "报价不存在")
    _require_status(po, ("draft", "rejected"), "不可删除报价")
    if po.selected_quote_id == qid:
        po.selected_quote_id = None
    _audit(db, user, "purchase.quote_delete", tender_id=0, detail={"purchase_id": pid, "quote_id": qid})
    db.delete(q)
    db.commit()
    return ok(data={"deleted": True})


@router.post("/purchases/{pid}/recommend")
def recommend(
    pid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """AI 比价推荐（需至少 2 家报价），结果存 recommend_json 供审批参考。"""
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    quotes = db.query(PurchaseQuote).filter_by(purchase_id=pid).all()
    if len(quotes) < 2:
        raise HTTPException(400, "至少需要 2 家供应商报价才能比价")
    qlines = []
    for q in quotes:
        sup = db.get(Supplier, q.supplier_id)
        qlines.append(
            f"報價#{q.id} 供應商：{sup.name if sup else q.supplier_id}；總價：{q.total_price or '未報'}；"
            f"供貨周期：{q.delivery_days or '未報'}；備註：{q.note or '無'}"
        )
    msgs = prompts.build_compare_messages(_items_text(po.items_json), "\n".join(qlines))
    raw = call_llm(msgs, "purchase.recommend", "steven", db, user.username)
    po.recommend_json = _parse_json(raw)
    po.updated_by = user.id
    _audit(db, user, "purchase.recommend", tender_id=0, detail={"purchase_id": pid, "quotes": len(quotes)})
    db.commit()
    db.refresh(po)
    return ok(data=PurchaseRead.model_validate(po).model_dump())


# 状态机：draft/rejected --submit--> in_review --approve/reject--> approved/rejected
#         approved --order(选定报价)--> ordered --receive--> received
_PURCHASE_TRANSITIONS: dict[str, dict[str, str]] = {
    "draft": {"submit": "in_review"},
    "rejected": {"submit": "in_review"},
    "in_review": {"approve": "approved", "reject": "rejected"},
    "approved": {"order": "ordered"},
    "ordered": {"receive": "received"},
}


@router.post("/purchases/{pid}/status")
def change_status(
    pid: int,
    payload: PurchaseStatusAction,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    allowed = _PURCHASE_TRANSITIONS.get(po.status, {})
    if payload.action not in allowed:
        raise HTTPException(400, f"当前状态（{po.status}）不允许操作 {payload.action}")
    if payload.action == "submit":
        n = db.query(PurchaseQuote).filter_by(purchase_id=pid).count()
        if n < 2:
            raise HTTPException(400, "提交审批前需录入至少 2 家供应商报价（比价要求）")
    if payload.action == "order":
        qid = payload.quote_id or po.selected_quote_id
        q = db.get(PurchaseQuote, qid) if qid else None
        if not q or q.purchase_id != pid:
            raise HTTPException(400, "请先选定中标报价（选择一家供应商）再下单")
        po.selected_quote_id = qid
    po.status = allowed[payload.action]
    po.updated_by = user.id
    _audit(db, user, f"purchase.{payload.action}", tender_id=0,
           detail={"purchase_id": pid, "to": po.status, "quote_id": po.selected_quote_id})
    db.commit()
    db.refresh(po)
    return ok(data=PurchaseRead.model_validate(po).model_dump())


@router.post("/purchases/{pid}/export")
def export_purchase(
    pid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(WRITE),
):
    """导出标准比价 Excel（品项清单 + 各家报价对比 + AI 推荐），供打印/存档。§9.3 写审计。"""
    import openpyxl
    from openpyxl.styles import Font

    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "采购单不存在")
    quotes = db.query(PurchaseQuote).filter_by(purchase_id=pid).order_by(PurchaseQuote.id).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "比价表"
    bold = Font(bold=True)

    ws.append([f"采购比价表：{po.title}"])
    ws["A1"].font = bold
    ws.append([f"状态：{po.status}    导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}"])
    ws.append([])
    ws.append(["一、采购品项"])
    ws.append(["品名", "规格", "数量", "单位"])
    for it in po.items_json or []:
        ws.append([it.get("name", ""), it.get("spec", ""), it.get("qty", ""), it.get("unit", "")])
    ws.append([])
    ws.append(["二、供应商报价对比"])
    ws.append(["报价#", "供应商", "总价", "供货周期", "录入方式", "备注", "是否选定"])
    for q in quotes:
        sup = db.get(Supplier, q.supplier_id)
        ws.append([
            q.id, sup.name if sup else q.supplier_id, q.total_price, q.delivery_days,
            "AI提取(已人工确认)" if q.entry_mode == "ai" else "手动录入",
            q.note, "√" if po.selected_quote_id == q.id else "",
        ])
    rec = po.recommend_json or {}
    if rec:
        ws.append([])
        ws.append(["三、AI 推荐（供参考，最终以审批为准）"])
        ws.append([f"推荐报价#: {rec.get('recommend_quote_id', '')}  理由: {rec.get('reason', '')}"])
        ws.append([f"摘要: {rec.get('summary', '')}"])

    buf = io.BytesIO()
    wb.save(buf)
    _audit(db, user, "purchase.export", tender_id=0, detail={"purchase_id": pid, "quotes": len(quotes)})
    db.commit()
    from urllib.parse import quote

    fname = f"{po.title}_比价表.xlsx"
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
    )


@router.get("/suppliers/{supplier_id}/quotes")
def supplier_quote_history(supplier_id: int, db: Session = Depends(get_db), _=Depends(READ)):
    """某供应商历史报价（痛点④：历史报价可追溯）。"""
    quotes = (
        db.query(PurchaseQuote)
        .filter_by(supplier_id=supplier_id)
        .order_by(PurchaseQuote.id.desc())
        .limit(50)
        .all()
    )
    data = []
    for q in quotes:
        d = _quote_read(db, q)
        po = db.get(PurchaseOrder, q.purchase_id)
        d["purchase_title"] = po.title if po else ""
        data.append(d)
    return ok_list(data)
