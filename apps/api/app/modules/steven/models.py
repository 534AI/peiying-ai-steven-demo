"""Steven 子系统——招标标书领域模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.base import Base, OwnedMixin, TimestampMixin

# 标书状态机（整体）
TENDER_STATUS = ["draft", "in_review", "approved", "rejected", "published"]
# 各语言版本状态：中文 draft→generated→in_review→approved；英文 draft→translated→in_review→approved
VERSION_LANG_STATUS = ["draft", "generated", "translated", "in_review", "approved"]


class SchoolProfile(Base, OwnedMixin):
    """学校信息——默认「地点」来源。"""

    __tablename__ = "school_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="香港培英中學")
    address: Mapped[str] = mapped_column(String(400), default="香港")
    contact: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class TenderTemplate(Base, TimestampMixin, OwnedMixin):
    """范本库——可上传范本文件，带 category/tags 便于后续自动匹配。"""

    __tablename__ = "tender_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), default="其他")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"), nullable=True)
    # 调用时自动生成的 Word 版本（PDF 上传时转换得到；docx 上传时等同于 file_id）
    word_file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    # 范本骨架/结构文本；生成草稿时作为 LLM 的模板参考
    content: Mapped[str] = mapped_column(Text, default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)  # 通用兜底范本
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    owner = relationship("User", foreign_keys=[owner_id])


class Supplier(Base, TimestampMixin, OwnedMixin):
    """供应商——支持 Excel 批量导入，标书输入时从中多选。"""

    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    contact: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(80), default="")
    address: Mapped[str] = mapped_column(String(400), default="")  # 邮寄地址（批量导出核对清单用）
    remark: Mapped[str] = mapped_column(Text, default="")


class Tender(Base, TimestampMixin, OwnedMixin):
    """招标标书主记录。"""

    __tablename__ = "tenders"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(80), default="其他")
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("tender_templates.id"), nullable=True
    )
    location: Mapped[str] = mapped_column(String(400), default="")
    tender_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    budget: Mapped[str] = mapped_column(String(80), default="")
    spec: Mapped[str] = mapped_column(Text, default="")  # 采购内容/规格
    status: Mapped[str] = mapped_column(String(20), default="draft")

    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    template = relationship("TenderTemplate", foreign_keys=[template_id])


class TenderSupplier(Base):
    """标书—供应商关联（选中的供应商，用于批量生成版本）。"""

    __tablename__ = "tender_suppliers"
    __table_args__ = (UniqueConstraint("tender_id", "supplier_id"),)

    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id"), primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), primary_key=True)


class TenderVersion(Base, TimestampMixin, OwnedMixin):
    """某标书针对某供应商的生成版本：中文草稿 / 英文版 / 校对报告。

    中英文各自独立追踪状态——提交审核与审批都按语言进行。
    """

    __tablename__ = "tender_versions"
    __table_args__ = (UniqueConstraint("tender_id", "supplier_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    zh_draft: Mapped[str] = mapped_column(Text, default="")
    # 当前激活的英文草稿文本（冗余，便于直接导出）；完整历史见 en_drafts
    en_version: Mapped[str] = mapped_column(Text, default="")
    # 多份英文草稿列表：[{"id":int,"text":str,"created_at":str,"review":dict,"is_active":bool}]
    en_drafts: Mapped[list] = mapped_column(JSON, default=lambda: [])
    # 当前激活英文草稿的校对报告（冗余）；完整数据见 en_drafts[].review
    review_report: Mapped[dict] = mapped_column(JSON, default=dict)
    # 各语言独立状态机：draft → generated/translated → in_review → approved
    zh_status: Mapped[str] = mapped_column(String(20), default="draft")
    en_status: Mapped[str] = mapped_column(String(20), default="draft")


# 异步任务状态机（design.md §10.1：AI 任务须有 pending→running→succeeded/failed 状态 + 前端轮询）
TASK_STATUS = ["pending", "running", "succeeded", "failed"]


class StevenTask(Base, TimestampMixin, OwnedMixin):
    """Steven 子系统异步任务（AI 生成/翻译/校对）。

    生成/翻译/校对可能耗时，按 §10.1 落为异步任务：
    - 前端提交即返回 task_id；
    - 后端 BackgroundTasks 执行并在状态机中推进；
    - 前端轮询 GET /steven/tasks/{task_id} 获取进度与结果。
    """

    __tablename__ = "steven_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id"))
    job_type: Mapped[str] = mapped_column(String(40))  # generate_draft/translate/review/...
    status: Mapped[str] = mapped_column(String(20), default="pending")
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 0-100
    # 任务入参（如 language / vid / mode / draft_id），便于重试与审计
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    # 任务结果摘要（如生成的版本数），失败时为 None
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")


# 采购需求状态机（与标书状态统一对应，design.md §4 / §8.3）
REQUEST_STATUS = ["pending", "in_review", "completed", "rejected"]


class ProcurementRequest(Base, TimestampMixin, OwnedMixin):
    """采购需求登记（校长/上级通知入口，方案 A）。

    状态与关联标书状态统一联动：
    - 标书 draft / 尚未做 → pending（待完成）
    - 标书 in_review → in_review（待审核）
    - 标书 approved / published → completed（已完成）
    - 标书 rejected → rejected（已驳回）
    """

    __tablename__ = "procurement_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))  # 事项摘要
    source: Mapped[str] = mapped_column(String(40), default="手动录入")  # 校长通知/上级通知/手动录入
    source_detail: Mapped[str] = mapped_column(Text, default="")  # 通知原文/编号
    requested_by: Mapped[str] = mapped_column(String(200), default="")  # 通知人/来源
    notify_date: Mapped[str] = mapped_column(String(40), default="")  # 通知日期
    budget_estimate: Mapped[str] = mapped_column(String(80), default="")
    urgency: Mapped[str] = mapped_column(String(20), default="普通")  # 普通/紧急
    spec: Mapped[str] = mapped_column(Text, default="")  # 采购内容/规格
    category: Mapped[str] = mapped_column(String(80), default="")  # 自由文本分类（同范本）
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")

    tender = relationship("Tender", foreign_keys=[tender_id])


# ================= MVP-3 消耗品库存 =================

# 库存流水类型：check=盘点(直接写现存数) / in=入库(+) / out=领用(-)
STOCK_RECORD_TYPES = ["check", "in", "out"]


class StockItem(Base, TimestampMixin, OwnedMixin):
    """消耗品物品档案：现存量 + 预警阈值 + 月耗（估）。"""

    __tablename__ = "steven_stock_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), default="")  # 清洁用品/文具/…自由文本
    unit: Mapped[str] = mapped_column(String(40), default="件")
    current_qty: Mapped[int] = mapped_column(Integer, default=0)
    threshold: Mapped[int] = mapped_column(Integer, default=0)  # 低于等于此值预警
    monthly_usage: Mapped[int] = mapped_column(Integer, default=0)  # 月耗初始值（冷启动手填，有流水后自动实算）
    note: Mapped[str] = mapped_column(Text, default="")


class StockRecord(Base, TimestampMixin, OwnedMixin):
    """出入库/盘点流水：每笔留痕，消耗速率由此计算。"""

    __tablename__ = "steven_stock_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("steven_stock_items.id"))
    record_type: Mapped[str] = mapped_column(String(20))  # check/in/out
    qty: Mapped[int] = mapped_column(Integer, default=0)  # 用户输入数（盘点=盘后现存；出入库=变动量）
    delta: Mapped[int] = mapped_column(Integer, default=0)  # 实际应用到现存量的变化（含盘点差额）
    note: Mapped[str] = mapped_column(Text, default="")


# ================= MVP-2 采购比价 =================

# 采购单状态机：draft(询价/录报价/比价) → in_review → approved/rejected → ordered → received
PURCHASE_STATUS = ["draft", "in_review", "approved", "rejected", "ordered", "received"]


class PurchaseOrder(Base, TimestampMixin, OwnedMixin):
    """采购单：品项清单 + 询价函 + 比价推荐 + 审批 + 下单收货。"""

    __tablename__ = "steven_purchases"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    # 品项清单：[{"name":str,"spec":str,"qty":int,"unit":str}]
    items_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    inquiry_letter: Mapped[str] = mapped_column(Text, default="")  # AI 生成的询价函（复制发出）
    # AI 比价推荐：{"recommend_quote_id":int,"reason":str,"summary":str}
    recommend_json: Mapped[dict] = mapped_column(JSON, default=dict)
    selected_quote_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 下单选定的报价
    note: Mapped[str] = mapped_column(Text, default="")


class PurchaseQuote(Base, TimestampMixin, OwnedMixin):
    """供应商报价：一单多报价，历史报价自然沉淀可追溯。"""

    __tablename__ = "steven_purchase_quotes"

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("steven_purchases.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    total_price: Mapped[str] = mapped_column(String(80), default="")
    delivery_days: Mapped[str] = mapped_column(String(80), default="")  # 供货周期
    # 分项报价（可选）：[{"name":str,"price":str}]
    items_json: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str] = mapped_column(Text, default="")
    entry_mode: Mapped[str] = mapped_column(String(20), default="manual")  # manual/ai（AI 提取后人工确认）
    raw_text: Mapped[str] = mapped_column(Text, default="")  # 原始报价文本（AI 提取时留底）
