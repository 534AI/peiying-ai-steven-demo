"""Steven 子系统业务逻辑（MVP-1 招标标书生成）。"""
from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime
from typing import List

from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.modules.ai.llm_service import call_llm
from app.modules.audit.service import write_audit
from app.modules.steven.glossary import term_map
from app.modules.steven.models import (
    ProcurementRequest,
    SchoolProfile,
    Supplier,
    Tender,
    TenderSupplier,
    TenderTemplate,
    TenderVersion,
)
from app.modules.steven import prompts


def _col(idx: dict, names: List[str], default: int) -> int:
    for n in names:
        if n in idx:
            return idx[n]
    return default


def seed_defaults(db: Session) -> None:
    if db.query(SchoolProfile).count() == 0:
        db.add(SchoolProfile(name="香港培英中學", address="香港", contact=""))
        db.commit()
    # 注意：默认 AI 范本不再自动创建，范本库仅保留用户实际上传的范本
    # （含 PDF/Word 上传时自动转出的 Word 版本）。新增范本请走上传接口。


def _tpl(kind: str) -> str:
    return (
        f"【{kind}招標標書範本】\n"
        "一、標題\n二、招標背景與目的\n三、項目內容與規格\n四、地點與時間\n"
        "五、預算\n六、投標資格\n七、提交方式與截止時間\n八、評標辦法\n"
        "九、合同條款要點\n十、履約要求"
    )


def _doc_to_text_via_soffice(path: str) -> str:
    """Best-effort 提取 .doc 文本：用 LibreOffice 转 docx 后读取；无 LibreOffice 则返回空。"""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return ""
    try:
        import tempfile

        from docx import Document

        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "conv.docx")
            subprocess.run(
                [soffice, "--headless", "--convert-to", "docx", "--outdir", td, path],
                check=True, capture_output=True, timeout=120,
            )
            if os.path.exists(out):
                doc = Document(out)
                return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    except Exception:
        return ""
    return ""


def extract_template_text(path: str, ext: str) -> str:
    """从上传的范本文件提取纯文本（pdf/docx/doc/txt），供 LLM 生成草稿参考。
    调用时自动统一为 Word：pdf/docx 直读，txt 直接读，旧版 .doc 尝试 LibreOffice 转换。
    """
    ext = (ext or "").lower()
    try:
        if ext == ".docx":
            from docx import Document

            doc = Document(path)
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(path)
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        if ext == ".doc":
            return _doc_to_text_via_soffice(path)
        if ext in (".txt", ".csv"):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
    except Exception:
        return ""
    return ""


def build_docx_bytes(text: str) -> bytes:
    """把提取的文本重建为 docx 字节（调用时自动弄成 Word）。"""
    from docx import Document
    import io

    doc = Document()
    for line in (text or "").splitlines():
        if line.strip():
            doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def convert_to_docx_bytes(path: str, ext: str) -> bytes | None:
    """返回统一 Word 版本字节（双文件夹 template_word 用）；无法转换时返回 None。
    - docx：直接复制字节
    - pdf/txt：重建 docx
    - 旧版 .doc：LibreOffice 转 docx（环境无 LibreOffice 时返回 None）
    """
    ext = (ext or "").lower()
    try:
        if ext == ".docx":
            with open(path, "rb") as f:
                return f.read()
        if ext == ".pdf":
            text = extract_template_text(path, ext)
            return build_docx_bytes(text) if text else None
        if ext == ".txt":
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            return build_docx_bytes(text)
        if ext == ".doc":
            soffice = shutil.which("soffice") or shutil.which("libreoffice")
            if soffice:
                import tempfile

                with tempfile.TemporaryDirectory() as td:
                    out = os.path.join(td, "conv.docx")
                    subprocess.run(
                        [soffice, "--headless", "--convert-to", "docx", "--outdir", td, path],
                        check=True, capture_output=True, timeout=120,
                    )
                    if os.path.exists(out):
                        with open(out, "rb") as f:
                            return f.read()
    except Exception:
        return None
    return None


def import_suppliers_from_excel(db: Session, path: str) -> int:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return 0
    header = [str(c).strip() if c is not None else "" for c in rows[0]]
    idx = {h: i for i, h in enumerate(header)}
    name_i = _col(idx, ["名稱", "名称", "name"], 0)
    contact_i = _col(idx, ["聯絡人", "联系人", "contact"], 1)
    cat_i = _col(idx, ["類別", "类别", "category"], 2)
    remark_i = _col(idx, ["備註", "备注", "remark"], 3)
    addr_i = _col(idx, ["地址", "address"], 4)
    created = 0
    for r in rows[1:]:
        if not r or r[name_i] in (None, ""):
            continue
        db.add(
            Supplier(
                name=str(r[name_i]).strip(),
                contact=str(r[contact_i] or ""),
                category=str(r[cat_i] or ""),
                remark=str(r[remark_i] or ""),
                address=str(r[addr_i] or ""),
            )
        )
        created += 1
    db.commit()
    return created


def _selected_suppliers(db: Session, tender_id: int) -> List[Supplier]:
    return (
        db.query(Supplier)
        .join(TenderSupplier, TenderSupplier.supplier_id == Supplier.id)
        .filter(TenderSupplier.tender_id == tender_id)
        .all()
    )


def _audit(db: Session, user, action: str, tender_id: int, detail: dict | None = None) -> None:
    write_audit(
        db,
        actor=user.username,
        action=action,
        module="steven",
        target=f"tender:{tender_id}",
        detail=detail or {"tender_id": tender_id},
    )


def generate_draft(db: Session, tender: Tender, user) -> List[TenderVersion]:
    suppliers = _selected_suppliers(db, tender.id)
    if not suppliers:
        raise HTTPException(400, "請先為該標書選擇至少一個供應商")
    template = db.get(TenderTemplate, tender.template_id) if tender.template_id else None
    tpl_content = template.content if template else ""
    key_info = (
        f"標題：{tender.title}\n類別：{tender.category}\n地點：{tender.location}\n"
        f"時間：{tender.tender_time}\n預算：{tender.budget}\n採購內容/規格：{tender.spec}"
    )
    glossary_terms = term_map(key_info + tpl_content)
    messages = prompts.build_draft_messages(tpl_content, key_info, glossary_terms)
    draft_text = call_llm(messages, "tender.generate_draft", "steven", db, user.username)
    versions: List[TenderVersion] = []
    for sup in suppliers:
        ver = (
            db.query(TenderVersion)
            .filter_by(tender_id=tender.id, supplier_id=sup.id)
            .first()
        )
        if ver is None:
            ver = TenderVersion(tender_id=tender.id, supplier_id=sup.id,
                                created_by=user.id, updated_by=user.id)
            db.add(ver)
        ver.zh_draft = draft_text
        ver.zh_status = "generated"
        ver.updated_by = user.id
        versions.append(ver)
    tender.updated_by = user.id
    db.commit()
    for v in versions:
        db.refresh(v)
    _audit(db, user, "tender.generate_draft", tender.id)
    return versions


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ensure_drafts(version: TenderVersion) -> list:
    if not version.en_drafts:
        version.en_drafts = []
    return version.en_drafts


def _next_draft_id(drafts: list) -> int:
    return (max((d.get("id", 0) for d in drafts), default=0)) + 1


def _active_draft(version: TenderVersion):
    drafts = version.en_drafts or []
    for d in drafts:
        if d.get("is_active"):
            return d
    return drafts[0] if drafts else None


def _translate_text(db: Session, zh_draft: str, spec: str, user) -> str:
    glossary_terms = term_map(spec)
    msgs = prompts.build_translate_messages(zh_draft, glossary_terms)
    return call_llm(msgs, "tender.translate", "steven", db, user.username)


def _review_text(db: Session, zh: str, en: str, spec: str, user) -> dict:
    glossary_terms = term_map(spec)
    msgs = prompts.build_review_messages(zh, en, glossary_terms)
    raw = call_llm(msgs, "tender.review", "steven", db, user.username)
    return _parse_json(raw)


def translate_versions(db: Session, tender: Tender, user) -> List[TenderVersion]:
    """标书级：把所有供应商版本的中文一次性译为英文（各版本各自存一份英文草稿）。"""
    versions = db.query(TenderVersion).filter_by(tender_id=tender.id).all()
    if not versions or not versions[0].zh_draft:
        raise HTTPException(400, "請先生成中文草稿")
    en = _translate_text(db, versions[0].zh_draft, tender.spec, user)
    for v in versions:
        drafts = _ensure_drafts(v)
        for d in drafts:
            d["is_active"] = False
        drafts.append(
            {"id": _next_draft_id(drafts), "text": en, "created_at": _now(), "review": {}, "is_active": True}
        )
        v.en_version = en
        v.en_status = "translated"
        v.updated_by = user.id
        flag_modified(v, "en_drafts")
    tender.updated_by = user.id
    db.commit()
    _audit(db, user, "tender.translate", tender.id)
    return versions


def review_versions(db: Session, tender: Tender, user) -> List[TenderVersion]:
    """标书级：对所有版本做中英一致性校对，结果写入各自激活英文草稿的 review。"""
    versions = db.query(TenderVersion).filter_by(tender_id=tender.id).all()
    if not versions or not versions[0].zh_draft or not versions[0].en_version:
        raise HTTPException(400, "請先完成中文生成與英文翻譯")
    report = _review_text(db, versions[0].zh_draft, versions[0].en_version, tender.spec, user)
    for v in versions:
        v.review_report = report  # 跨语言一致性校对，不影响各语言状态
        drafts = _ensure_drafts(v)
        active = _active_draft(v)
        if active is not None:
            active["review"] = report
        v.updated_by = user.id
        flag_modified(v, "en_drafts")
    tender.updated_by = user.id
    db.commit()
    _audit(db, user, "tender.review", tender.id)
    return versions


# ---------------- 单版本（草稿列表行级）操作 ----------------

def translate_version(db: Session, version: TenderVersion, user, mode: str = "new", draft_id: int | None = None, auto_review: bool = True) -> TenderVersion:
    """为单个版本生成/覆盖英文草稿，并自动做中英一致性校对（AI 批注写入英文草稿，供 Word 备注）。

    - mode="new"：新建一份英文草稿（并存多份）；
    - mode="overwrite"：覆盖指定 draft_id 的英文草稿（draft_id 缺省取激活份）；
    - auto_review=True（默认）：翻译后自动校对，把 AI 批注写入英文草稿，用户下载 Word 时以备注呈现。
    """
    if not version.zh_draft:
        raise HTTPException(400, "請先生成中文草稿")
    tender = db.get(Tender, version.tender_id)
    spec = tender.spec if tender else ""
    en = _translate_text(db, version.zh_draft, spec, user)

    # 自动中英一致性校对：结果写入英文草稿 review（供 Word 批注）
    report = None
    if auto_review:
        report = _review_text(db, version.zh_draft, en, spec, user)
        version.review_report = report

    drafts = _ensure_drafts(version)
    target_draft = None
    review_blob = report if report is not None else {}

    if mode == "overwrite":
        tgt = None
        if draft_id is not None:
            tgt = next((d for d in drafts if d.get("id") == draft_id), None)
        else:
            tgt = _active_draft(version)
        if tgt is not None:
            for d in drafts:
                d["is_active"] = False
            tgt["text"] = en
            tgt["review"] = review_blob
            tgt["is_active"] = True
            target_draft = tgt
        else:
            # 无既有草稿可覆盖时退化为新建
            for d in drafts:
                d["is_active"] = False
            nd = {"id": _next_draft_id(drafts), "text": en, "created_at": _now(), "review": review_blob, "is_active": True}
            drafts.append(nd)
            target_draft = nd
    else:
        for d in drafts:
            d["is_active"] = False
        nd = {"id": _next_draft_id(drafts), "text": en, "created_at": _now(), "review": review_blob, "is_active": True}
        drafts.append(nd)
        target_draft = nd

    version.en_version = en
    version.en_status = "translated"
    version.updated_by = user.id
    flag_modified(version, "en_drafts")
    _audit(
        db, user, "tender.translate_version", version.tender_id,
        detail={"mode": mode, "auto_review": auto_review, "draft_id": (target_draft or {}).get("id")},
    )
    db.commit()
    db.refresh(version)
    return version


def delete_draft(db: Session, version: TenderVersion, user, language: str, draft_id: int | None = None) -> TenderVersion:
    """删除某语言草稿（§9.3 删除需写审计）。
    - language="zh"：清空中文草稿，状态回 draft；
    - language="en"：删除指定 draft_id 的英文草稿（缺省删激活份），其余保持并存。
    """
    if language == "zh":
        version.zh_draft = ""
        version.zh_status = "draft"
    else:
        drafts = version.en_drafts or []
        if draft_id is not None:
            drafts = [d for d in drafts if d.get("id") != draft_id]
        else:
            tgt = _active_draft(version)
            if tgt is not None:
                drafts = [d for d in drafts if d.get("id") != tgt.get("id")]
        version.en_drafts = drafts
        # 删后确保仍有一份激活份
        if drafts and not any(d.get("is_active") for d in drafts):
            drafts[0]["is_active"] = True
        if drafts:
            act = _active_draft(version)
            version.en_version = act.get("text", "") if act else ""
            version.en_status = "translated"
        else:
            version.en_version = ""
            version.en_status = "draft"
        flag_modified(version, "en_drafts")
    version.updated_by = user.id
    _audit(
        db, user, "tender.delete_draft", version.tender_id,
        detail={"language": language, "draft_id": draft_id},
    )
    db.commit()
    db.refresh(version)
    return version


def review_version(db: Session, version: TenderVersion, user) -> TenderVersion:
    """为单个版本做中英一致性校对，结果写入其激活英文草稿的 review（供 Word 批注）。"""
    if not version.zh_draft or not version.en_version:
        raise HTTPException(400, "請先完成中文生成與英文翻譯")
    tender = db.get(Tender, version.tender_id)
    spec = tender.spec if tender else ""
    report = _review_text(db, version.zh_draft, version.en_version, spec, user)
    version.review_report = report
    drafts = _ensure_drafts(version)
    active = _active_draft(version)
    if active is not None:
        active["review"] = report
    version.updated_by = user.id
    flag_modified(version, "en_drafts")
    db.commit()
    db.refresh(version)
    _audit(db, user, "tender.review_version", version.tender_id)
    return version


def set_active_draft(db: Session, version: TenderVersion, user, draft_id: int) -> TenderVersion:
    """将指定英文草稿设为当前（激活）份，并同步 en_version 以便兼容导出。"""
    drafts = _ensure_drafts(version)
    tgt = next((d for d in drafts if d.get("id") == draft_id), None)
    if tgt is None:
        raise HTTPException(400, "指定的英文草稿不存在")
    for d in drafts:
        d["is_active"] = (d.get("id") == draft_id)
    version.en_version = tgt.get("text", version.en_version)
    version.en_status = "translated"
    version.updated_by = user.id
    flag_modified(version, "en_drafts")
    db.commit()
    db.refresh(version)
    _audit(db, user, "tender.set_active_draft", version.tender_id)
    return version


def update_draft(db: Session, version: TenderVersion, user, language: str, draft_id: int | None, content: str) -> TenderVersion:
    """保存某语言草稿文本。language=zh 改中文；en 改指定英文草稿（缺省取激活份）。"""
    if language == "zh":
        version.zh_draft = content
        if version.zh_status == "draft":
            version.zh_status = "generated"
    else:
        drafts = _ensure_drafts(version)
        tgt = None
        if draft_id is not None:
            tgt = next((d for d in drafts if d.get("id") == draft_id), None)
        if tgt is None:
            tgt = _active_draft(version)
        if tgt is None:
            raise HTTPException(400, "尚無英文草稿，請先生成英文版")
        tgt["text"] = content
        version.en_version = content
        version.en_status = "translated"
        flag_modified(version, "en_drafts")
    version.updated_by = user.id
    db.commit()
    db.refresh(version)
    _audit(db, user, "tender.update_draft", version.tender_id)
    return version


def _parse_json(text: str) -> dict:
    import json
    import re

    try:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        return json.loads(m.group(0)) if m else {"summary": text}
    except Exception:
        return {"summary": text}


def _recompute_tender_status(db: Session, tender: Tender) -> None:
    """依各版本中英文状态汇总标书整体状态。"""
    versions = db.query(TenderVersion).filter_by(tender_id=tender.id).all()
    if not versions:
        return
    zh = [v.zh_status for v in versions]
    en = [v.en_status for v in versions]
    zh_appr = all(s == "approved" for s in zh)
    en_appr = all(s == "approved" for s in en)
    if zh_appr and en_appr:
        tender.status = "approved"
    elif any(s == "in_review" for s in zh + en) or zh_appr != en_appr:
        tender.status = "in_review"
    else:
        tender.status = "draft"


def submit_review(db: Session, tender: Tender, user, language: str) -> None:
    """按语言提交审核：中文选 zh，英文选 en。"""
    if language not in ("zh", "en"):
        raise HTTPException(400, "language 須為 zh 或 en")
    versions = db.query(TenderVersion).filter_by(tender_id=tender.id).all()
    if language == "zh":
        if not versions:
            raise HTTPException(400, "尚無版本")
        for v in versions:
            if v.zh_status != "generated":
                raise HTTPException(400, "中文尚未生成，無法提交審核")
            v.zh_status = "in_review"
    else:
        if not versions:
            raise HTTPException(400, "尚無版本")
        for v in versions:
            if v.en_status != "translated":
                raise HTTPException(400, "英文尚未翻譯，無法提交審核")
            v.en_status = "in_review"
    _recompute_tender_status(db, tender)
    tender.updated_by = user.id
    db.commit()
    _audit(db, user, f"tender.submit.{language}", tender.id)
    sync_request_status(db, tender)  # 提交审核后回写需求状态（→ in_review/待審核）


def approve_tender(db: Session, tender: Tender, user, language: str) -> None:
    """按语言审批。"""
    if language not in ("zh", "en"):
        raise HTTPException(400, "language 須為 zh 或 en")
    versions = db.query(TenderVersion).filter_by(tender_id=tender.id).all()
    if language == "zh":
        if not versions or not all(v.zh_status == "in_review" for v in versions):
            raise HTTPException(400, "中文尚未全部提交審核，無法審批")
        for v in versions:
            v.zh_status = "approved"
    else:
        if not versions or not all(v.en_status == "in_review" for v in versions):
            raise HTTPException(400, "英文尚未全部提交審核，無法審批")
        for v in versions:
            v.en_status = "approved"
    _recompute_tender_status(db, tender)
    tender.updated_by = user.id
    db.commit()
    _audit(db, user, f"tender.approve.{language}", tender.id)
    sync_request_status(db, tender)


def publish_tender(db: Session, tender: Tender, user) -> None:
    versions = db.query(TenderVersion).filter_by(tender_id=tender.id).all()
    if not versions or not all(
        v.zh_status == "approved" and v.en_status == "approved" for v in versions
    ):
        raise HTTPException(400, "中文與英文均需審批通過，方可發布")
    tender.status = "published"
    tender.updated_by = user.id
    db.commit()
    _audit(db, user, "tender.publish", tender.id)
    sync_request_status(db, tender)


# ---------------- 标书整体状态/编辑/删除（临时测试控制） ----------------
_ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    "draft": {"submit": "in_review"},
    "in_review": {"approve": "approved", "reject": "rejected"},
    "rejected": {"submit": "in_review"},
}


def change_tender_status(db: Session, tender: Tender, user, action: str) -> Tender:
    """临时状态按钮：draft -> submit -> in_review；in_review -> approve/reject。"""
    allowed = _ALLOWED_TRANSITIONS.get(tender.status, {})
    if action not in allowed:
        raise HTTPException(400, f"當前狀態 {tender.status} 不允許操作 {action}")
    tender.status = allowed[action]
    tender.updated_by = user.id
    _audit(db, user, f"tender.status.{action}", tender.id, detail={"to": tender.status})
    db.commit()
    db.refresh(tender)
    sync_request_status(db, tender)
    return tender


def update_tender(db: Session, tender: Tender, user, payload) -> Tender:
    """仅在 draft 状态可修改标书基本信息与供应商。"""
    if tender.status != "draft":
        raise HTTPException(400, "僅草稿狀態標書可修改")
    if payload.title is not None:
        tender.title = payload.title
    if payload.category is not None:
        tender.category = payload.category
    if payload.template_id is not None:
        tender.template_id = payload.template_id
    if payload.location is not None:
        tender.location = payload.location
    if payload.tender_time is not None:
        tender.tender_time = payload.tender_time
    if payload.budget is not None:
        tender.budget = payload.budget
    if payload.spec is not None:
        tender.spec = payload.spec
    if payload.supplier_ids is not None:
        db.query(TenderSupplier).filter_by(tender_id=tender.id).delete(synchronize_session=False)
        for sid in payload.supplier_ids:
            db.add(TenderSupplier(tender_id=tender.id, supplier_id=sid))
    tender.updated_by = user.id
    _audit(db, user, "tender.update", tender.id)
    db.commit()
    db.refresh(tender)
    return tender


def delete_template(db: Session, tpl: TenderTemplate, user) -> None:
    """刪除范本記錄（僅刪除庫記錄與審計，不上游級聯）。"""
    _audit(
        db, user, "template.delete", tpl.id,
        detail={"name": tpl.name, "category": tpl.category},
    )
    db.delete(tpl)
    db.commit()


def delete_tender(db: Session, tender: Tender, user) -> None:
    """draft 或 rejected 狀態可刪除標書；級聯刪除版本與供應商關聯。"""
    if tender.status not in ("draft", "rejected"):
        raise HTTPException(400, "僅草稿或已駁回狀態的標書可刪除")
    _audit(
        db, user, "tender.delete", tender.id,
        detail={"title": tender.title},
    )
    db.query(TenderVersion).filter_by(tender_id=tender.id).delete(synchronize_session=False)
    db.query(TenderSupplier).filter_by(tender_id=tender.id).delete(synchronize_session=False)
    db.delete(tender)
    db.commit()


# ---------------- 采购需求登记（校长/上级通知入口，方案 A）----------------
# 需求状态与标书状态统一对应
_TENDER_TO_REQUEST_STATUS = {
    "draft": "pending",
    "in_review": "in_review",
    "approved": "completed",
    "published": "completed",
    "rejected": "rejected",
}


def sync_request_status(db: Session, tender: Tender) -> None:
    """标书状态变化后，回写关联采购需求的状态（统一语义）。"""
    if tender.id is None:
        return
    req = db.query(ProcurementRequest).filter_by(tender_id=tender.id).first()
    if not req:
        return
    new_status = _TENDER_TO_REQUEST_STATUS.get(tender.status, "pending")
    if req.status != new_status:
        req.status = new_status
        req.updated_by = tender.updated_by
        db.commit()


def create_request(db: Session, payload, user) -> ProcurementRequest:
    """手动登记采购需求（校长/上级通知或手动录入）。"""
    req = ProcurementRequest(
        title=payload.title,
        source=payload.source or "手动录入",
        source_detail=payload.source_detail or "",
        requested_by=payload.requested_by or "",
        notify_date=payload.notify_date or "",
        budget_estimate=payload.budget_estimate or "",
        urgency=payload.urgency or "普通",
        spec=payload.spec or "",
        category=payload.category or "",
        status="pending",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    _audit(db, user, "request.create", tender_id=0, detail={"request_id": req.id, "title": req.title, "source": req.source})
    return req


def list_requests(db: Session) -> List[ProcurementRequest]:
    return db.query(ProcurementRequest).order_by(ProcurementRequest.id.desc()).all()


def get_request(db: Session, request_id: int) -> ProcurementRequest | None:
    return db.get(ProcurementRequest, request_id)


def update_request(db: Session, req: ProcurementRequest, payload, user) -> ProcurementRequest:
    for f in ("title", "source", "source_detail", "requested_by", "notify_date",
              "budget_estimate", "urgency", "spec", "category", "tender_id", "status"):
        val = getattr(payload, f, None)
        if val is not None:
            setattr(req, f, val)
    req.updated_by = user.id
    db.commit()
    db.refresh(req)
    _audit(db, user, "request.update", tender_id=0, detail={"request_id": req.id})
    return req


def delete_request(db: Session, req: ProcurementRequest, user) -> None:
    _audit(db, user, "request.delete", tender_id=0, detail={"request_id": req.id, "title": req.title})
    db.delete(req)
    db.commit()


def create_tender_from_request(db: Session, req: ProcurementRequest, user) -> Tender:
    """从采购需求一键生成标书，自动带入关键信息并关联需求（状态联动为 pending/待完成）。"""
    t = Tender(
        title=req.title,
        category=req.category,
        location="",
        tender_time=datetime.now(),
        budget=req.budget_estimate,
        spec=req.spec,
        status="draft",
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    # 关联需求并回写状态
    req.tender_id = t.id
    req.status = "pending"
    req.updated_by = user.id
    db.commit()
    _audit(db, user, "request.create_tender", tender_id=t.id, detail={"request_id": req.id, "tender_id": t.id})
    return t
