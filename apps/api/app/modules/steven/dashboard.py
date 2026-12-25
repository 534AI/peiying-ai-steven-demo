"""Steven 子系统 —— 工作台看板聚合接口（design.md §10 概览/指标）。"""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from fastapi import APIRouter, Depends

from app.common.schemas import ok
from app.core.db.session import get_db
from app.core.permissions import require_permission
from app.modules.steven.models import (
    ProcurementRequest,
    PurchaseOrder,
    PurchaseQuote,
    StockItem,
    Supplier,
    Tender,
    TenderTemplate,
)

router = APIRouter(prefix="/api/v1/steven/dashboard", tags=["steven-dashboard"])


def _by_status(db: Session, model, status_col):
    rows = (
        db.query(status_col, func.count(model.id))
        .group_by(status_col)
        .all()
    )
    return {str(s): c for s, c in rows}


@router.get("/summary")
def dashboard_summary(
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    # 计数
    tenders_total = db.query(func.count(Tender.id)).scalar() or 0
    suppliers_total = db.query(func.count(Supplier.id)).scalar() or 0
    templates_total = db.query(func.count(TenderTemplate.id)).scalar() or 0
    stock_total = db.query(func.count(StockItem.id)).scalar() or 0
    purchases_total = db.query(func.count(PurchaseOrder.id)).scalar() or 0
    requests_total = db.query(func.count(ProcurementRequest.id)).scalar() or 0

    # 状态分布
    tenders_by_status = _by_status(db, Tender, Tender.status)
    purchases_by_status = _by_status(db, PurchaseOrder, PurchaseOrder.status)
    requests_by_status = _by_status(db, ProcurementRequest, ProcurementRequest.status)

    # 库存预警（低库存）：复用 suggest_qty = 月耗 + 阈值 - 现存
    low_rows = (
        db.query(StockItem)
        .filter(StockItem.current_qty <= StockItem.threshold)
        .order_by(
            (StockItem.threshold - StockItem.current_qty).desc(),
            StockItem.name,
        )
        .limit(8)
        .all()
    )
    low_stock = [
        {
            "id": it.id,
            "name": it.name,
            "category": it.category,
            "unit": it.unit,
            "current_qty": it.current_qty,
            "threshold": it.threshold,
            "monthly_usage": it.monthly_usage,
            "suggest_qty": max(
                it.monthly_usage + it.threshold - it.current_qty, 0
            ),
        }
        for it in low_rows
    ]
    stock_low = len(low_stock)

    # 采购报价总数（辅助指标）
    quotes_total = db.query(func.count(PurchaseQuote.id)).scalar() or 0

    # 最近标书（按更新时间倒序取 5）
    recent = (
        db.query(Tender)
        .order_by(Tender.updated_at.desc())
        .limit(5)
        .all()
    )
    recent_tenders = [
        {
            "id": t.id,
            "title": t.title,
            "status": t.status,
            "category": t.category,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }
        for t in recent
    ]

    return ok(
        data={
            "counts": {
                "tenders": tenders_total,
                "suppliers": suppliers_total,
                "templates": templates_total,
                "stock_items": stock_total,
                "stock_low": stock_low,
                "purchases": purchases_total,
                "quotes": quotes_total,
                "requests": requests_total,
            },
            "tenders_by_status": tenders_by_status,
            "purchases_by_status": purchases_by_status,
            "requests_by_status": requests_by_status,
            "low_stock": low_stock,
            "recent_tenders": recent_tenders,
        }
    )
