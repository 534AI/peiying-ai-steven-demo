"""标书版本导出：Word(docx) + PDF（reportlab，含中文 STSong 字体）。

英文版 docx 会把 AI 中英一致性校对的「批注(comments)」直接写进 Word，
用 Word 打开即可看到注解；PDF 仅用于纸质打印，不含批注。
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from docx import Document

from app.modules.steven.models import Supplier, Tender, TenderVersion

try:
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    _CN = "STSong-Light"
except Exception:  # pragma: no cover
    _CN = "Helvetica"

# OOXML 命名空间
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_COMMENTS_RELTYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
_COMMENTS_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"
for _p, _u in [
    ("w", _W),
    ("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"),
    ("mc", "http://schemas.openxmlformats.org/markup-compatibility/2006"),
    ("wp", "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingml"),
    ("a", "http://schemas.openxmlformats.org/drawingml/2006/main"),
    ("pic", "http://schemas.openxmlformats.org/drawingml/2006/picture"),
]:
    ET.register_namespace(_p, _u)


def _split_paras(text: str) -> list[str]:
    return [p for p in (text or "").split("\n") if p.strip()]


def _comments_from_review(review: dict | None) -> list[dict]:
    """把校对报告转成 Word 批注列表：{anchor: 中文术语(用于定位段落), text: 批注正文}。"""
    if not review:
        return []
    issues = review.get("issues") or []
    out = []
    for it in issues:
        if not isinstance(it, dict):
            continue
        zh = it.get("zh") or ""
        found = it.get("found") or ""
        suggest = it.get("suggest") or ""
        text = f"【中英校对批注】术语「{zh}」：当前译法「{found}」，建议「{suggest}」"
        out.append({"anchor": zh, "text": text})
    return out


def _inject_comments(docx_bytes: bytes, comments: list[dict]) -> bytes:
    """向 docx 字节流注入 Word 批注（comments.xml + 文档引用）。zip 级操作，稳定可靠。"""
    if not comments:
        return docx_bytes
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes), "r")
    data = {n: zin.read(n) for n in zin.namelist()}
    zin.close()

    doc_xml = ET.fromstring(data["word/document.xml"])
    p_elems = [el for el in doc_xml.iter(f"{{{_W}}}p")]

    comments_root = ET.Element(f"{{{_W}}}comments")
    for i, c in enumerate(comments):
        cid = str(i)
        ce = ET.SubElement(comments_root, f"{{{_W}}}comment")
        ce.set(f"{{{_W}}}id", cid)
        ce.set(f"{{{_W}}}author", "AI 校对")
        ce.set(f"{{{_W}}}date", "")
        cp = ET.SubElement(ce, f"{{{_W}}}p")
        cr = ET.SubElement(cp, f"{{{_W}}}r")
        crt = ET.SubElement(cr, f"{{{_W}}}t")
        crt.text = c.get("text", "")

        # 定位段落：优先含 anchor 术语的段，否则第一段
        target = None
        anchor = c.get("anchor", "")
        if anchor:
            for p in p_elems:
                txt = "".join((t.text or "") for t in p.iter(f"{{{_W}}}t"))
                if anchor in txt:
                    target = p
                    break
        if target is None:
            target = p_elems[0] if p_elems else None
        if target is None:
            continue
        crs = ET.Element(f"{{{_W}}}commentRangeStart")
        crs.set(f"{{{_W}}}id", cid)
        target.insert(0, crs)
        cre = ET.Element(f"{{{_W}}}commentRangeEnd")
        cre.set(f"{{{_W}}}id", cid)
        ref_r = ET.Element(f"{{{_W}}}r")
        ref_c = ET.SubElement(ref_r, f"{{{_W}}}commentReference")
        ref_c.set(f"{{{_W}}}id", cid)
        target.append(cre)
        target.append(ref_r)

    comments_bytes = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        + ET.tostring(comments_root, encoding="unicode")
    ).encode("utf-8")
    data["word/comments.xml"] = comments_bytes

    # 关系：document.xml.rels
    rels_xml = ET.fromstring(data["word/_rels/document.xml.rels"])
    maxn = 0
    for rel in rels_xml:
        m = re.match(r"rId(\d+)", rel.get("Id", ""))
        if m:
            maxn = max(maxn, int(m.group(1)))
    new_id = f"rId{maxn + 1}"
    new_rel = ET.SubElement(rels_xml, f"{{{_REL}}}Relationship")
    new_rel.set("Id", new_id)
    new_rel.set("Type", _COMMENTS_RELTYPE)
    new_rel.set("Target", "comments.xml")
    data["word/_rels/document.xml.rels"] = ET.tostring(rels_xml, encoding="unicode").encode("utf-8")

    # 内容类型
    ct_xml = ET.fromstring(data["[Content_Types].xml"])
    has = any(
        o.get("PartName") == "/word/comments.xml"
        for o in ct_xml
        if o.tag.endswith("Override")
    )
    if not has:
        ov = ET.SubElement(ct_xml, f"{{{_CT}}}Override")
        ov.set("PartName", "/word/comments.xml")
        ov.set("ContentType", _COMMENTS_CT)
        data["[Content_Types].xml"] = ET.tostring(ct_xml, encoding="unicode").encode("utf-8")

    data["word/document.xml"] = ET.tostring(doc_xml, encoding="unicode").encode("utf-8")

    out = io.BytesIO()
    zout = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)
    for n, b in data.items():
        if isinstance(b, str):
            b = b.encode("utf-8")
        zout.writestr(n, b)
    zout.close()
    return out.getvalue()


def build_docx(
    tender: Tender,
    supplier: Supplier,
    version: TenderVersion,
    language: str = "zh",
    draft: dict | None = None,
) -> bytes:
    """生成单语言 Word 文档（用 Word 打开）。language=zh 出中文版，en 出英文版。
    draft 为英文草稿字典（含 text/review），用于多份英文与批注。
    """
    doc = Document()
    doc.add_heading(tender.title, level=0)
    # 標書正文為學校發出的通用招標文件，不體現具體供應商名稱
    review = None
    if language == "en":
        text = (draft or {}).get("text") or version.en_version
        review = (draft or {}).get("review") or version.review_report
        if text:
            doc.add_heading("English Version", level=1)
            for p in _split_paras(text):
                doc.add_paragraph(p)
    else:
        if version.zh_draft:
            doc.add_heading("中文招標標書", level=1)
            for p in _split_paras(version.zh_draft):
                doc.add_paragraph(p)

    buf = io.BytesIO()
    doc.save(buf)
    out = buf.getvalue()
    if language == "en":
        comments = _comments_from_review(review)
        if comments:
            out = _inject_comments(out, comments)
    return out


def build_pdf(tender: Tender, supplier: Supplier, version: TenderVersion, language: str = "zh") -> bytes:
    """生成单语言 PDF。language=zh 出中文版，en 出英文版。"""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    styles["Title"].fontName = _CN
    styles["Heading1"].fontName = _CN
    styles["Normal"].fontName = _CN

    flow = [Paragraph(escape(tender.title), styles["Title"])]
    # 標書正文為學校發出的通用招標文件，不體現具體供應商名稱
    flow.append(Spacer(1, 12))
    if language == "en":
        if version.en_version:
            flow.append(Paragraph("English Version", styles["Heading1"]))
            for p in _split_paras(version.en_version):
                flow.append(Paragraph(escape(p), styles["Normal"]))
    else:
        if version.zh_draft:
            flow.append(Paragraph("中文招標標書", styles["Heading1"]))
            for p in _split_paras(version.zh_draft):
                flow.append(Paragraph(escape(p), styles["Normal" if False else "Normal"]))
    doc.build(flow)
    return buf.getvalue()


def _mailing_rows(pairs: list) -> list:
    """从 (version, supplier) 列表生成邮寄核对行（供应商+地址+联系人）。"""
    rows = []
    for version, supplier in pairs:
        if not supplier:
            continue
        rows.append({
            "name": supplier.name,
            "address": getattr(supplier, "address", "") or "",
            "contact": getattr(supplier, "contact", "") or "",
        })
    return rows


def build_mailing_checklist_pdf(tender: Tender, rows: list, copies_per_supplier: int) -> bytes:
    """生成《邮寄核对清单》PDF：列供应商/地址/联系人/份数/是否已寄(☐)。"""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    styles["Title"].fontName = _CN
    styles["Heading1"].fontName = _CN
    styles["Normal"].fontName = _CN

    flow = [Paragraph(escape(f"郵寄核對清單 — {tender.title}"), styles["Title"])]
    flow.append(Spacer(1, 6))
    flow.append(Paragraph(
        escape(f"共 {len(rows)} 家供應商，每家 {copies_per_supplier} 份；寄出後在「是否已寄」欄打勾。"),
        styles["Normal"],
    ))
    flow.append(Spacer(1, 10))
    for i, r in enumerate(rows, 1):
        line = f"{i}. 【{escape(r['name'])}】　地址：{escape(r['address'] or '—')}　聯絡人：{escape(r['contact'] or '—')}　份數：{copies_per_supplier}　是否已寄：☐"
        flow.append(Paragraph(line, styles["Normal"]))
        flow.append(Spacer(1, 4))
    if not rows:
        flow.append(Paragraph("（無關聯供應商，無需郵寄）", styles["Normal"]))
    doc.build(flow)
    return buf.getvalue()


def build_mailing_checklist_csv(tender: Tender, rows: list, copies_per_supplier: int) -> bytes:
    """生成《邮寄核对清单》CSV（含 BOM，Excel 直接打开中文正常）。"""
    import csv

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["序号", "供应商", "地址", "联系人", "份数", "是否已寄"])
    for i, r in enumerate(rows, 1):
        w.writerow([i, r["name"], r["address"] or "", r["contact"] or "", copies_per_supplier, ""])
    if not rows:
        w.writerow(["", "（無關聯供應商）", "", "", "", ""])
    return ("\ufeff" + buf.getvalue()).encode("utf-8-sig")


def build_zip(tender: Tender, pairs: list, formats: list, language: str = "", include_checklist: bool = False) -> bytes:
    """批量导出：按语言把每个供应商版本的 docx/pdf 打包为一个 zip。
    language="" 时中英文各出一版；"zh"/"en" 时仅该语言。
    include_checklist=True 时随包生成《邮寄核对清单》PDF+CSV。
    """
    langs = ["zh", "en"] if language not in ("zh", "en") else [language]
    file_kinds = [f for f in formats if f in ("docx", "pdf")]
    copies = len(langs) * len(file_kinds) if file_kinds else 0
    rows = _mailing_rows(pairs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for version, supplier in pairs:
            if not supplier:
                continue
            safe = f"{tender.title}_{supplier.name}".replace("/", "_").replace("\\", "_")
            for lg in langs:
                suffix = "ZH" if lg == "zh" else "EN"
                if "docx" in formats:
                    z.writestr(f"{safe}_{suffix}.docx", build_docx(tender, supplier, version, lg))
                if "pdf" in formats:
                    z.writestr(f"{safe}_{suffix}.pdf", build_pdf(tender, supplier, version, lg))
        if include_checklist:
            z.writestr("郵寄核對清單.pdf", build_mailing_checklist_pdf(tender, rows, copies))
            z.writestr("郵寄核對清單.csv", build_mailing_checklist_csv(tender, rows, copies))
    return buf.getvalue()


def build_selected_zip(tender: Tender, items: list, formats: list, include_checklist: bool = False) -> bytes:
    """按前端勾选导出：items=[{version, supplier, language, draft}]；formats=['docx','pdf']。
    include_checklist=True 时随包生成《邮寄核对清单》PDF+CSV。
    """
    file_kinds = [f for f in formats if f in ("docx", "pdf")]
    pairs = [(it["version"], it["supplier"]) for it in items]
    rows = _mailing_rows(pairs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for it in items:
            version: TenderVersion = it["version"]
            supplier: Supplier = it["supplier"]
            language: str = it["language"]
            draft = it.get("draft")
            if not supplier:
                continue
            safe = f"{tender.title}_{supplier.name}".replace("/", "_").replace("\\", "_")
            if language == "zh":
                suffix = "ZH"
            else:
                did = (draft or {}).get("id")
                suffix = f"EN{did}" if did is not None else "EN"
            if "docx" in formats:
                z.writestr(f"{safe}_{suffix}.docx", build_docx(tender, supplier, version, language, draft))
            if "pdf" in formats:
                z.writestr(f"{safe}_{suffix}.pdf", build_pdf(tender, supplier, version, language))
        if include_checklist:
            copies = len(file_kinds) if file_kinds else 0
            z.writestr("郵寄核對清單.pdf", build_mailing_checklist_pdf(tender, rows, copies))
            z.writestr("郵寄核對清單.csv", build_mailing_checklist_csv(tender, rows, copies))
    return buf.getvalue()
