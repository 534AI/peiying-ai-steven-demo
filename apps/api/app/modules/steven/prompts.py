"""MVP-1 各场景 LLM 提示词与 messages 构造。

三段职责：
1. 生成中文招标标书草稿（依据所选范本结构 + 关键信息）
2. 中文 → 英文翻译（术语对齐内置词典）
3. 中英一致性校对（以内置术语库为真理译文）
"""
from __future__ import annotations

from typing import List

SYSTEM_DRAFT = """你是一名專業的招標文書起草助手，服務於香港中小學（培英中學）校務處。
請根據用戶提供的「範本結構」與「關鍵信息」起草一份正式的中文招標標書草稿（Word 可直接編輯的範本格式）。
要求：
- 使用香港特別行政區公營機構的正式書面語體（繁體中文）。
- 結構完整：標題、招標背景與目的、項目內容/規格、地點與時間、預算、投標資格、提交方式與截止時間、評標辦法、合同條款要點、履約要求。
- 僅依據提供的信息填寫，缺失項以「（待填）」標註，不得虛構數據。
- 標書正文為學校（招標方）發出的通用招標文件，不得出現任何具體供應商、承辦商名稱，也不得使用「供應商」等指向特定投標企業的稱謂；投標方僅以通用稱謂（如「投標者」「承辦商」）在資格條款中泛指。
- 輸出純文本草稿，不要使用 markdown 代碼塊。"""

SYSTEM_TRANSLATE = """你是一名專業的法律/招標文書英譯助手。請將用戶提供的中文招標標書草稿翻譯為正式英文（Invitation to Tender）。
要求：
- 使用國際招標通用英文語體（英式拼寫為宜）。
- 術語須與附帶的「中英術語對照表」一致，優先採用表中推薦英文。
- 僅翻譯，不增刪內容；保留「（待填）」等占位。
- 輸出純文本，不要使用 markdown 代碼塊。"""

SYSTEM_REVIEW = """你是一名嚴謹的招標文書審校助手。請核對用戶提供的「中文草稿」與「英文譯本」的用詞一致性。
要求：
- 逐條參照附帶的「中英術語對照表」，檢查英文是否採用了推薦譯法；
- 列出不一致或可疑之處（給出中文術語、英文譯本中的寫法、建議改法）；
- 若無重大問題，說明整體一致。
- 以 JSON 輸出：{"consistent": true/false, "issues": [{"zh": "...", "found": "...", "suggest": "..."}], "summary": "..."}"""


def build_glossary_text(terms: List[dict]) -> str:
    lines = []
    for t in terms:
        line = f"{t['zh']} = {t['en']}"
        if t.get("abbr"):
            line += f" ({t['abbr']})"
        lines.append(line)
    return "\n".join(lines)


def build_draft_messages(template_content: str, key_info: str, glossary_terms: List[dict]) -> List[dict]:
    user = (
        f"【範本結構】\n{template_content or '（無範本，按通用結構）'}\n\n"
        f"【關鍵信息】\n{key_info}\n\n"
        f"【參考中英術語對照表】\n{build_glossary_text(glossary_terms)}"
    )
    return [{"role": "system", "content": SYSTEM_DRAFT}, {"role": "user", "content": user}]


def build_translate_messages(zh_draft: str, glossary_terms: List[dict]) -> List[dict]:
    user = (
        f"【中英術語對照表】\n{build_glossary_text(glossary_terms)}\n\n"
        f"【中文草稿】\n{zh_draft}"
    )
    return [{"role": "system", "content": SYSTEM_TRANSLATE}, {"role": "user", "content": user}]


# ================= MVP-2 采购比价 =================

SYSTEM_INQUIRY = """你是香港中小學校務處的採購助理。請根據「採購品項清單」起草一封正式的中文詢價函（繁體中文），供學校透過微信/電郵發給供應商。
要求：
- 開頭稱謂用「敬啟者」，落款為學校名稱與日期占位「（日期）」。
- 列明品項名稱、規格、數量，請對方回覆：單價、總價、供貨周期、報價有效期。
- 語氣正式簡潔，不虛構學校聯絡資料，未知處以「（待填）」標註。
- 輸出純文本，不要 markdown。"""

SYSTEM_QUOTE_EXTRACT = """你是報價提取助手。用戶會貼上供應商回覆的原始報價文字（微信/電郵口語化文本），請提取結構化字段。
要求：
- 只提取文本中明確出現的信息，不得虛構；缺失字段留空字符串。
- 以 JSON 輸出：{"total_price": "總價(含幣別)", "delivery_days": "供貨周期", "items": [{"name": "品名", "price": "單價"}], "note": "其他備註(如報價有效期)"}"""

SYSTEM_COMPARE = """你是比價推薦助手。根據「採購品項清單」與「各供應商報價」，給出推薦意見。
要求：
- 綜合價格、供貨周期與備註，推薦一家供應商並說明理由；如信息不足請如實說明。
- 以 JSON 輸出：{"recommend_quote_id": 報價id(數字), "reason": "推薦理由", "summary": "整體比較摘要"}"""


def build_inquiry_messages(school_name: str, title: str, items_text: str) -> List[dict]:
    user = f"學校：{school_name}\n採購事項：{title}\n【採購品項清單】\n{items_text}"
    return [{"role": "system", "content": SYSTEM_INQUIRY}, {"role": "user", "content": user}]


def build_quote_extract_messages(raw_text: str, items_text: str) -> List[dict]:
    user = f"【本次採購品項（供對齊品名）】\n{items_text}\n\n【供應商原始報價文本】\n{raw_text}"
    return [{"role": "system", "content": SYSTEM_QUOTE_EXTRACT}, {"role": "user", "content": user}]


def build_compare_messages(items_text: str, quotes_text: str) -> List[dict]:
    user = f"【採購品項清單】\n{items_text}\n\n【各供應商報價】\n{quotes_text}"
    return [{"role": "system", "content": SYSTEM_COMPARE}, {"role": "user", "content": user}]


def build_review_messages(zh_draft: str, en_version: str, glossary_terms: List[dict]) -> List[dict]:
    user = (
        f"【中英術語對照表】\n{build_glossary_text(glossary_terms)}\n\n"
        f"【中文草稿】\n{zh_draft}\n\n"
        f"【英文譯本】\n{en_version}"
    )
    return [{"role": "system", "content": SYSTEM_REVIEW}, {"role": "user", "content": user}]
