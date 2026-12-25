"""Steven 模块 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SchoolProfileRead(ORMModel):
    id: int
    name: str
    address: str
    contact: str
    created_by: int | None = None
    updated_by: int | None = None


class SchoolProfileUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    contact: Optional[str] = None


class TenderTemplateCreate(BaseModel):
    name: str
    category: str = ""  # 自由文本分类（去掉"其他"枚举）
    tags: list[str] = []
    description: str = ""
    content: str = ""


class TenderTemplateRead(ORMModel):
    id: int
    name: str
    category: str
    tags: list[str] = []
    description: str = ""
    content: str = ""
    file_id: int | None = None
    word_file_id: int | None = None
    is_default: bool = False
    created_by: int | None = None
    updated_by: int | None = None


class SupplierCreate(BaseModel):
    name: str
    contact: str = ""
    category: str = ""
    address: str = ""
    remark: str = ""


class SupplierRead(ORMModel):
    id: int
    name: str
    contact: str | None = None
    category: str | None = None
    address: str | None = None
    remark: str | None = None
    created_by: int | None = None
    updated_by: int | None = None

    @field_validator("contact", "category", "address", "remark", mode="before")
    @classmethod
    def _blank_if_none(cls, v):
        return v if v is not None else ""


class ProcurementRequestCreate(BaseModel):
    title: str
    source: str = "手动录入"  # 校长通知/上级通知/手动录入
    source_detail: str = ""
    requested_by: str = ""
    notify_date: str = ""
    budget_estimate: str = ""
    urgency: str = "普通"  # 普通/紧急
    spec: str = ""
    category: str = ""


class ProcurementRequestUpdate(BaseModel):
    title: str | None = None
    source: str | None = None
    source_detail: str | None = None
    requested_by: str | None = None
    notify_date: str | None = None
    budget_estimate: str | None = None
    urgency: str | None = None
    spec: str | None = None
    category: str | None = None
    tender_id: int | None = None
    status: str | None = None


class ProcurementRequestRead(ORMModel):
    id: int
    title: str
    source: str = "手动录入"
    source_detail: str = ""
    requested_by: str = ""
    notify_date: str = ""
    budget_estimate: str = ""
    urgency: str = "普通"
    spec: str = ""
    category: str = ""
    tender_id: int | None = None
    status: str = "pending"
    created_at: Any = None
    created_by: int | None = None
    updated_by: int | None = None


class TenderCreate(BaseModel):
    title: str
    category: str = "其他"
    template_id: Optional[int] = None
    location: str = ""
    tender_time: Optional[datetime] = None
    budget: str = ""
    spec: str = ""
    supplier_ids: list[int] = []


class TenderUpdate(BaseModel):
    title: str | None = None
    category: str | None = None
    template_id: Optional[int] = None
    location: str | None = None
    tender_time: Optional[datetime] = None
    budget: str | None = None
    spec: str | None = None
    supplier_ids: list[int] | None = None


class TenderStatusAction(BaseModel):
    action: str  # submit | approve | reject


class TenderRead(ORMModel):
    id: int
    title: str
    category: str
    template_id: Optional[int] = None
    location: str
    tender_time: Any = None
    budget: str
    spec: str
    status: str
    supplier_ids: list[int] = []
    created_at: Any = None
    created_by: int | None = None
    updated_by: int | None = None


class TenderVersionRead(ORMModel):
    id: int
    tender_id: int
    supplier_id: int
    supplier_name: str = ""
    zh_draft: str
    en_version: str
    # 多份英文草稿：[{"id":int,"text":str,"created_at":str,"review":dict,"is_active":bool}]
    en_drafts: list = []

    @field_validator("en_drafts", mode="before")
    @classmethod
    def _en_drafts_default(cls, v):
        return v if isinstance(v, list) else []

    review_report: dict = {}
    zh_status: str = "draft"
    en_status: str = "draft"
    updated_at: Any = None
    created_by: int | None = None
    updated_by: int | None = None


class DraftUpdate(BaseModel):
    """保存某语言的草稿文本。language=zh 改中文；en 改指定英文草稿（draft_id 缺省取激活份）。"""
    language: str  # "zh" | "en"
    draft_id: int | None = None
    content: str = ""


class ExportItem(BaseModel):
    """批量导出选中项：某个供应商版本的某语言草稿。"""
    vid: int
    language: str  # "zh" | "en"
    draft_id: int | None = None  # 仅 en 需要


class ExportSelectedRequest(BaseModel):
    items: list[ExportItem] = []
    formats: list[str] = ["docx", "pdf"]  # "docx" / "pdf" / 两者
    include_checklist: bool = True  # 随包生成《邮寄核对清单》PDF+CSV


class ExportRequest(BaseModel):
    formats: list[str] = ["docx", "pdf"]
    language: str = ""  # "zh" | "en" | ""(两者都导出)
    include_checklist: bool = True  # 随包生成《邮寄核对清单》PDF+CSV


class LanguageRequest(BaseModel):
    language: str  # "zh" | "en"：提交审核 / 审批时指定语言


class MessageResponse(BaseModel):
    message: str


# ================= MVP-3 消耗品库存 =================


class StockItemCreate(BaseModel):
    name: str
    category: str = ""
    unit: str = "件"
    current_qty: int = 0
    threshold: int = 0
    monthly_usage: int = 0
    note: str = ""


class StockItemUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    unit: str | None = None
    threshold: int | None = None
    monthly_usage: int | None = None
    note: str | None = None


class StockItemRead(ORMModel):
    id: int
    name: str
    category: str | None = None
    unit: str | None = None
    current_qty: int = 0
    threshold: int = 0
    monthly_usage: int = 0
    note: str | None = None
    created_by: int | None = None
    updated_by: int | None = None
    # 计算字段（service 填充）
    usage_est: int = 0  # 月耗估算（有流水实算，否则用手填初始值）
    suggest_qty: int = 0  # 建议补货量
    is_low: bool = False  # 低库存预警

    @field_validator("category", "unit", "note", mode="before")
    @classmethod
    def _blank_if_none(cls, v):
        return v if v is not None else ""


class StockRecordCreate(BaseModel):
    record_type: str  # check(盘点)/in(入库)/out(领用)
    qty: int
    note: str = ""


class StockRecordRead(ORMModel):
    id: int
    item_id: int
    record_type: str
    qty: int
    delta: int
    note: str | None = None
    created_at: Any = None
    created_by: int | None = None

    @field_validator("note", mode="before")
    @classmethod
    def _blank_if_none(cls, v):
        return v if v is not None else ""


class StockToPurchaseRequest(BaseModel):
    item_ids: list[int] = []
    title: str = ""


# ================= MVP-2 采购比价 =================


class PurchaseItem(BaseModel):
    name: str
    spec: str = ""
    qty: int = 1
    unit: str = "件"


class PurchaseCreate(BaseModel):
    title: str
    items: list[PurchaseItem] = []
    note: str = ""


class PurchaseUpdate(BaseModel):
    title: str | None = None
    items: list[PurchaseItem] | None = None
    note: str | None = None
    selected_quote_id: int | None = None


class PurchaseRead(ORMModel):
    id: int
    title: str
    items_json: list = []
    status: str = "draft"
    inquiry_letter: str | None = None
    recommend_json: dict = {}
    selected_quote_id: int | None = None
    note: str | None = None
    created_at: Any = None
    created_by: int | None = None
    updated_by: int | None = None

    @field_validator("inquiry_letter", "note", mode="before")
    @classmethod
    def _blank_if_none(cls, v):
        return v if v is not None else ""

    @field_validator("items_json", mode="before")
    @classmethod
    def _list_default(cls, v):
        return v if isinstance(v, list) else []

    @field_validator("recommend_json", mode="before")
    @classmethod
    def _dict_default(cls, v):
        return v if isinstance(v, dict) else {}


class QuoteCreate(BaseModel):
    supplier_id: int
    total_price: str = ""
    delivery_days: str = ""
    items: list[dict] = []  # [{"name":..,"price":..}]
    note: str = ""
    entry_mode: str = "manual"  # manual / ai（AI 提取后人工确认入库）
    raw_text: str = ""


class QuoteRead(ORMModel):
    id: int
    purchase_id: int
    supplier_id: int
    supplier_name: str = ""  # router 填充
    total_price: str | None = None
    delivery_days: str | None = None
    items_json: list = []
    note: str | None = None
    entry_mode: str = "manual"
    raw_text: str | None = None
    created_at: Any = None

    @field_validator("total_price", "delivery_days", "note", "raw_text", mode="before")
    @classmethod
    def _blank_if_none(cls, v):
        return v if v is not None else ""

    @field_validator("items_json", mode="before")
    @classmethod
    def _list_default(cls, v):
        return v if isinstance(v, list) else []


class QuoteExtractRequest(BaseModel):
    raw_text: str


class PurchaseStatusAction(BaseModel):
    action: str  # submit | approve | reject | order | receive
    quote_id: int | None = None  # order 时指定选定报价
