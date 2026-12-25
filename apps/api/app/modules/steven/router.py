"""Steven 子系统 API 路由（MVP-1 招标标书生成）。"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session

from app.common.pagination import pagination_params
from app.common.schemas import Pagination, ok, ok_list
from app.core.db.session import get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user
from app.modules.accounts.models import User
from app.modules.steven import service
from app.modules.steven.export import build_docx, build_pdf, build_selected_zip, build_zip
from app.modules.steven.models import SchoolProfile, Supplier, Tender, TenderSupplier, TenderTemplate, TenderVersion
from app.modules.steven.schemas import (
    DraftUpdate,
    ExportItem,
    ExportRequest,
    ExportSelectedRequest,
    LanguageRequest,
    ProcurementRequestCreate,
    ProcurementRequestRead,
    ProcurementRequestUpdate,
    SchoolProfileRead,
    SchoolProfileUpdate,
    SupplierCreate,
    SupplierRead,
    TenderCreate,
    TenderRead,
    TenderStatusAction,
    TenderUpdate,
    TenderTemplateCreate,
    TenderTemplateRead,
    TenderVersionRead,
)

router = APIRouter(prefix="/api/v1/steven", tags=["steven"])


# ---------------- 学校信息（默认地点来源）----------------
@router.get("/school-profile")
def get_school(db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    sp = db.query(SchoolProfile).first()
    if not sp:
        service.seed_defaults(db)
        sp = db.query(SchoolProfile).first()
    return ok(data=SchoolProfileRead.model_validate(sp).model_dump())


@router.put("/school-profile")
def update_school(
    payload: SchoolProfileUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:write")),
):
    sp = db.query(SchoolProfile).first()
    if not sp:
        sp = SchoolProfile()
        db.add(sp)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(sp, k, v)
    db.commit()
    db.refresh(sp)
    return ok(data=SchoolProfileRead.model_validate(sp).model_dump())


# ---------------- 范本库 ----------------
@router.get("/templates")
def list_templates(db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    items = db.query(TenderTemplate).order_by(TenderTemplate.is_default, TenderTemplate.id).all()
    return ok_list([TenderTemplateRead.model_validate(t).model_dump() for t in items])


@router.post("/templates")
def create_template(
    name: str = File(...),
    category: str = "",
    tags: str = "[]",
    description: str = "",
    content: str = "",
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    import json
    from pathlib import Path as _Path

    from app.modules.audit.service import write_audit
    from app.modules.files.models import File
    from app.modules.files.service import save_bytes, save_upload
    from app.modules.steven import service as steven_svc

    file_id = None
    word_file_id = None
    if file and file.filename:
        # 双文件夹：源文件存 template_sources，统一 Word 版本存 template_word
        file_id = save_upload(db, file, user, subdir="template_sources")
        ext = _Path(file.filename).suffix.lower()
        # 提取范本正文文本（供 LLM 生成草稿时参考）
        frec = db.get(File, file_id)
        text = steven_svc.extract_template_text(frec.storage_path, ext)
        if text:
            content = content or text
        # 调用时自动弄成 Word：docx 复制、pdf/txt/doc 转换，存入 template_word 文件夹
        docx_bytes = steven_svc.convert_to_docx_bytes(frec.storage_path, ext)
        if docx_bytes:
            word_file_id = save_bytes(
                db,
                docx_bytes,
                f"{_Path(file.filename).stem}.docx",
                user,
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                subdir="template_word",
            )
    try:
        tag_list = json.loads(tags) if isinstance(tags, str) else tags
    except Exception:
        tag_list = []
    tpl = TenderTemplate(
        name=name,
        category=category,
        tags=tag_list,
        description=description,
        content=content,
        file_id=file_id,
        word_file_id=word_file_id,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    # §9.3 范本上传写审计
    write_audit(
        db, actor=user.username, action="template.create", module="steven",
        target=f"template:{tpl.id}", detail={"name": name, "category": category, "has_file": file_id is not None},
    )
    db.commit()
    return ok(data=TenderTemplateRead.model_validate(tpl).model_dump())


@router.get("/templates/{tpl_id}")
def get_template(tpl_id: int, db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    tpl = db.get(TenderTemplate, tpl_id)
    if not tpl:
        from fastapi import HTTPException

        raise HTTPException(404, "範本不存在")
    return ok(data=TenderTemplateRead.model_validate(tpl).model_dump())


@router.delete("/templates/{tpl_id}")
def delete_template(
    tpl_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    tpl = db.get(TenderTemplate, tpl_id)
    if not tpl:
        from fastapi import HTTPException

        raise HTTPException(404, "範本不存在")
    service.delete_template(db, tpl, user)
    return ok(data={"deleted": True})


# ---------------- 供应商 ----------------
@router.get("/suppliers")
def list_suppliers(
    page=Depends(pagination_params),
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    q = db.query(Supplier)
    total = q.count()
    items = q.offset((page.page - 1) * page.page_size).limit(page.page_size).all()
    return ok_list(
        [SupplierRead.model_validate(s).model_dump() for s in items],
        pagination=Pagination(page=page.page, page_size=page.page_size, total=total),
    )


@router.post("/suppliers")
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    s = Supplier(**payload.model_dump())
    s.created_by = user.id
    s.updated_by = user.id
    db.add(s)
    db.commit()
    db.refresh(s)
    return ok(data=SupplierRead.model_validate(s).model_dump())


@router.post("/suppliers/import")
async def import_suppliers(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:write")),
):
    import os
    import tempfile

    suffix = os.path.splitext(file.filename or "x.xlsx")[1] or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tf:
        tf.write(await file.read())
        tmp_path = tf.name
    try:
        created = service.import_suppliers_from_excel(db, tmp_path)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    return ok(data={"created": created})


@router.delete("/suppliers/{supplier_id}")
def delete_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """删除供应商。若已被标书引用（tender_suppliers / tender_versions），则拒绝删除（§9.3 写审计）。"""
    s = db.get(Supplier, supplier_id)
    if not s:
        from fastapi import HTTPException

        raise HTTPException(404, "供应商不存在")

    # 检查引用
    linked = db.query(TenderSupplier).filter(TenderSupplier.supplier_id == supplier_id).first()
    versioned = db.query(TenderVersion).filter(TenderVersion.supplier_id == supplier_id).first()
    if linked or versioned:
        from fastapi import HTTPException

        raise HTTPException(400, "该供应商已被标书引用，无法删除；请先从相关标书中移除。")

    db.delete(s)
    service._audit(
        db, user, "supplier.delete", tender_id=None,
        detail={"supplier_id": supplier_id, "name": s.name},
    )
    db.commit()
    return ok(data={"deleted": True})


# ---------------- 标书 ----------------
@router.get("/tenders")
def list_tenders(
    page=Depends(pagination_params),
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    q = db.query(Tender).order_by(Tender.id.desc())
    total = q.count()
    items = q.offset((page.page - 1) * page.page_size).limit(page.page_size).all()
    data = []
    for t in items:
        d = TenderRead.model_validate(t).model_dump()
        d["supplier_ids"] = [s.supplier_id for s in db.query(TenderSupplier).filter_by(tender_id=t.id).all()]
        data.append(d)
    return ok_list(data, pagination=Pagination(page=page.page, page_size=page.page_size, total=total))


@router.post("/tenders")
def create_tender(
    payload: TenderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    t = Tender(
        title=payload.title,
        category=payload.category,
        template_id=payload.template_id,
        location=payload.location,
        tender_time=payload.tender_time,
        budget=payload.budget,
        spec=payload.spec,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    for sid in payload.supplier_ids:
        db.add(TenderSupplier(tender_id=t.id, supplier_id=sid))
    if not t.location:
        # 默认地点取学校信息（前端未手填时）
        sp = db.query(SchoolProfile).first()
        if sp:
            t.location = sp.address
    db.commit()
    return ok(data=TenderRead.model_validate(t).model_dump())


@router.get("/tenders/{tender_id}")
def get_tender(tender_id: int, db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    d = TenderRead.model_validate(t).model_dump()
    d["supplier_ids"] = [s.supplier_id for s in db.query(TenderSupplier).filter_by(tender_id=t.id).all()]
    return ok(data=d)


@router.patch("/tenders/{tender_id}")
def update_tender(
    tender_id: int,
    payload: TenderUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    updated = service.update_tender(db, t, user, payload)
    d = TenderRead.model_validate(updated).model_dump()
    d["supplier_ids"] = [s.supplier_id for s in db.query(TenderSupplier).filter_by(tender_id=updated.id).all()]
    return ok(data=d)


@router.delete("/tenders/{tender_id}")
def delete_tender(
    tender_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    service.delete_tender(db, t, user)
    return ok(data={"deleted": True})


@router.post("/tenders/{tender_id}/status")
def change_tender_status(
    tender_id: int,
    payload: TenderStatusAction,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    updated = service.change_tender_status(db, t, user, payload.action)
    d = TenderRead.model_validate(updated).model_dump()
    d["supplier_ids"] = [s.supplier_id for s in db.query(TenderSupplier).filter_by(tender_id=updated.id).all()]
    return ok(data=d)


@router.post("/tenders/{tender_id}/generate")
def generate(tender_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), _=Depends(require_permission("steven:tenders:write"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    versions = service.generate_draft(db, t, user)
    return ok(data=[TenderVersionRead.model_validate(v).model_dump() for v in versions])


@router.post("/tenders/{tender_id}/translate")
def translate(tender_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), _=Depends(require_permission("steven:tenders:write"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    versions = service.translate_versions(db, t, user)
    return ok(data=[TenderVersionRead.model_validate(v).model_dump() for v in versions])


@router.post("/tenders/{tender_id}/review")
def review(tender_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), _=Depends(require_permission("steven:tenders:write"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    versions = service.review_versions(db, t, user)
    return ok(data=[TenderVersionRead.model_validate(v).model_dump() for v in versions])


# ---------------- 单版本（草稿列表行级）操作 ----------------

@router.post("/versions/{vid}/translate")
def translate_one(
    vid: int,
    mode: str = "new",
    draft_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """为单个版本生成/覆盖英文草稿。
    mode=new：新建一份英文草稿（并存多份）；mode=overwrite：覆盖指定 draft_id（缺省激活份）。
    """
    v = db.get(TenderVersion, vid)
    if not v:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    v = service.translate_version(db, v, user, mode=mode, draft_id=draft_id)
    return ok(data=TenderVersionRead.model_validate(v).model_dump())


@router.post("/versions/{vid}/review")
def review_one(
    vid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """为单个版本做中英一致性校对（结果写入其英文草稿，供 Word 批注）。"""
    v = db.get(TenderVersion, vid)
    if not v:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    v = service.review_version(db, v, user)
    return ok(data=TenderVersionRead.model_validate(v).model_dump())


@router.post("/versions/{vid}/activate")
def activate(
    vid: int,
    draft_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """将指定英文草稿设为当前（激活）。"""
    v = db.get(TenderVersion, vid)
    if not v:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    v = service.set_active_draft(db, v, user, draft_id)
    return ok(data=TenderVersionRead.model_validate(v).model_dump())


@router.put("/versions/{vid}")
def update_one(
    vid: int,
    payload: DraftUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """保存某语言草稿文本（中文或指定英文草稿）。"""
    v = db.get(TenderVersion, vid)
    if not v:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    v = service.update_draft(db, v, user, payload.language, payload.draft_id, payload.content)
    return ok(data=TenderVersionRead.model_validate(v).model_dump())


@router.get("/tenders/{tender_id}/versions/{vid}")
def get_version(tender_id: int, vid: int, db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    """读取单个版本（草稿编辑页用）。修复编辑页 404。"""
    v = db.get(TenderVersion, vid)
    if not v or v.tender_id != tender_id:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    sup = db.get(Supplier, v.supplier_id)
    r = TenderVersionRead.model_validate(v).model_dump()
    r["supplier_name"] = sup.name if sup else ""
    return ok(data=r)


@router.delete("/versions/{vid}")
def delete_one(
    vid: int,
    language: str = "zh",
    draft_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """删除某语言草稿（§9.3 删除需写审计）。language=zh 清空中文；en 删除指定 draft_id。"""
    v = db.get(TenderVersion, vid)
    if not v:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    v = service.delete_draft(db, v, user, language, draft_id)
    return ok(data=TenderVersionRead.model_validate(v).model_dump())


@router.post("/tenders/{tender_id}/export-selected")
def export_selected(
    tender_id: int,
    payload: ExportSelectedRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """按前端勾选批量导出：items=[{vid, language, draft_id?}]，formats=['docx'|'pdf']。
    随时可导出（供上级纸质/书面审核），不限制审批状态。
    """
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    items = []
    for it in payload.items:
        v = db.get(TenderVersion, it.vid)
        if not v or v.tender_id != tender_id:
            continue
        sup = db.get(Supplier, v.supplier_id)
        draft = None
        if it.language == "en":
            drafts = v.en_drafts or []
            if it.draft_id is not None:
                draft = next((d for d in drafts if d.get("id") == it.draft_id), None)
            if draft is None:
                draft = next((d for d in drafts if d.get("is_active")), drafts[0] if drafts else None)
        items.append({"version": v, "supplier": sup, "language": it.language, "draft": draft})
    data = build_selected_zip(t, items, payload.formats, payload.include_checklist)
    service._audit(
        db, user, "tender.export_selected", tender_id,
        detail={"tender_id": tender_id, "selected": len(items), "formats": payload.formats, "checklist": payload.include_checklist},
    )
    db.commit()
    from urllib.parse import quote

    fname = f"{t.title}_選中標書.zip"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
    )


@router.post("/tenders/{tender_id}/submit")
def submit(tender_id: int, payload: LanguageRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user), _=Depends(require_permission("steven:tenders:write"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    service.submit_review(db, t, user, payload.language)
    return ok(data={"status": t.status, "language": payload.language})


@router.post("/tenders/{tender_id}/approve")
def approve(tender_id: int, payload: LanguageRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user), _=Depends(require_permission("steven:tenders:approve"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    service.approve_tender(db, t, user, payload.language)
    return ok(data={"status": t.status, "language": payload.language})


@router.post("/tenders/{tender_id}/publish")
def publish(tender_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), _=Depends(require_permission("steven:tenders:write"))):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    service.publish_tender(db, t, user)
    return ok(data={"status": t.status})


@router.get("/tenders/{tender_id}/versions")
def list_versions(tender_id: int, db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    versions = db.query(TenderVersion).filter_by(tender_id=tender_id).all()
    data = []
    for v in versions:
        sup = db.get(Supplier, v.supplier_id)
        r = TenderVersionRead.model_validate(v).model_dump()
        r["supplier_name"] = sup.name if sup else ""
        data.append(r)
    return ok_list(data)


@router.post("/tenders/{tender_id}/export")
def export_tender(
    tender_id: int,
    payload: ExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    t = db.get(Tender, tender_id)
    if not t:
        from fastapi import HTTPException

        raise HTTPException(404, "標書不存在")
    # 随时可导出（供上级纸质/书面审核），不限制审批状态
    versions = db.query(TenderVersion).filter_by(tender_id=tender_id).all()
    pairs = [(v, db.get(Supplier, v.supplier_id)) for v in versions if v.supplier_id]
    data = build_zip(t, pairs, payload.formats, payload.language, payload.include_checklist)
    service._audit(
        db, user, "tender.export", tender_id,
        detail={"tender_id": tender_id, "language": payload.language, "formats": payload.formats, "checklist": payload.include_checklist},
    )
    db.commit()
    from urllib.parse import quote

    lang_tag = {"zh": "中文", "en": "英文"}.get(payload.language, "中英文")
    fname = f"{t.title}_{lang_tag}標書.zip"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
    )


@router.get("/tenders/{tender_id}/versions/{vid}/docx")
def download_version_docx(
    tender_id: int,
    vid: int,
    language: str = "zh",
    draft_id: int | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    """下载某供应商版本的单语言 Word 文档（中文或英文），点开即用 Word 编辑。
    英文版可指定 draft_id 取对应英文草稿（含 AI 校对批注）。
    """
    v = db.get(TenderVersion, vid)
    if not v or v.tender_id != tender_id:
        from fastapi import HTTPException

        raise HTTPException(404, "版本不存在")
    t = db.get(Tender, tender_id)
    sup = db.get(Supplier, v.supplier_id)
    if language not in ("zh", "en"):
        language = "zh"
    draft = None
    if language == "en":
        drafts = v.en_drafts or []
        if draft_id is not None:
            draft = next((d for d in drafts if d.get("id") == draft_id), None)
        if draft is None:
            draft = next((d for d in drafts if d.get("is_active")), drafts[0] if drafts else None)
    data = build_docx(t, sup, v, language, draft)
    from urllib.parse import quote

    lang_tag = "英文" if language == "en" else "中文"
    did = (draft or {}).get("id")
    suffix = f"_{did}" if (language == "en" and did is not None) else ""
    fname = f"{t.title}_{sup.name if sup else vid}_{lang_tag}{suffix}.docx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
    )


# ---------------- 采购需求登记（校长/上级通知入口，方案 A）----------------
@router.get("/requests")
def list_requests(db: Session = Depends(get_db), _=Depends(require_permission("steven:tenders:read"))):
    items = service.list_requests(db)
    return ok_list([ProcurementRequestRead.model_validate(r).model_dump() for r in items])


@router.post("/requests")
def create_request(
    payload: ProcurementRequestCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    req = service.create_request(db, payload, user)
    return ok(data=ProcurementRequestRead.model_validate(req).model_dump())


@router.get("/requests/{request_id}")
def get_request(
    request_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_permission("steven:tenders:read")),
):
    req = service.get_request(db, request_id)
    if not req:
        from fastapi import HTTPException

        raise HTTPException(404, "採購需求不存在")
    return ok(data=ProcurementRequestRead.model_validate(req).model_dump())


@router.patch("/requests/{request_id}")
def update_request(
    request_id: int,
    payload: ProcurementRequestUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    req = service.get_request(db, request_id)
    if not req:
        from fastapi import HTTPException

        raise HTTPException(404, "採購需求不存在")
    updated = service.update_request(db, req, payload, user)
    return ok(data=ProcurementRequestRead.model_validate(updated).model_dump())


@router.delete("/requests/{request_id}")
def delete_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    req = service.get_request(db, request_id)
    if not req:
        from fastapi import HTTPException

        raise HTTPException(404, "採購需求不存在")
    service.delete_request(db, req, user)
    return ok(data={"deleted": True})


@router.post("/requests/{request_id}/create-tender")
def create_tender_from_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _=Depends(require_permission("steven:tenders:write")),
):
    """从采购需求一键生成标书，自动带入关键信息并关联需求（状态联动为待完成）。"""
    req = service.get_request(db, request_id)
    if not req:
        from fastapi import HTTPException

        raise HTTPException(404, "採購需求不存在")
    if req.tender_id:
        from fastapi import HTTPException

        raise HTTPException(400, "該需求已關聯標書，請直接打開標書")
    t = service.create_tender_from_request(db, req, user)
    return ok(data=TenderRead.model_validate(t).model_dump())
