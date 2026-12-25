"""LLM 统一服务：MockLLM（默认，零成本）+ RealLLM（TokenHub OpenAI 兼容）。

- 默认 MockLLM 跑通全流程，「省点用」；env `LLM_MODE=real` 切真实模型。
- 真实调用：POST settings.LLM_BASE_URL，Authorization: Bearer <sk>，model=settings.LLM_MODEL。
- call_llm() 带缓存：按输入 hash 查 ai_jobs，命中直接返回，避免重复消耗配额。
"""
from __future__ import annotations

import hashlib
import json

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings


class LLMBackend:
    def generate(self, messages: list[dict], temperature: float = 1.0, max_tokens: int = 4000) -> str:
        raise NotImplementedError


def _hash_key(messages: list[dict], mode: str) -> str:
    raw = json.dumps({"m": messages, "mode": mode}, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class MockLLM(LLMBackend):
    """基于模板的确定性生成，不消耗任何 LLM 配额。"""

    def generate(self, messages: list[dict], temperature: float = 1.0, max_tokens: int = 4000) -> str:
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        user = next((m["content"] for m in messages if m["role"] == "user"), "")
        s = system.lower()
        u = user.lower()
        # 采购比价三场景（关键词唯一，须在通用分支之前判断）
        if "詢價函" in system:
            return self._mock_inquiry(user)
        if "報價提取" in system:
            return self._mock_quote_extract()
        if "比價推薦" in system:
            return self._mock_compare(user)
        # 校对 / 一致性审查（用明确关键词，避免「校務處/學校」等被误判）
        if any(k in system for k in ("校对", "審校", "校對", "審核")) or "consistency" in s or "review" in s or "review" in u:
            return self._mock_review(user)
        # 翻译（同时兼容简体「翻译」与繁体「翻譯」）
        if "翻译" in system or "翻譯" in system or "translate" in s or "translate" in u:
            return self._mock_translate(user)
        # 默认：生成中文草稿
        return self._mock_draft(user)

    @staticmethod
    def _mock_draft(user: str) -> str:
        return (
            "【中文招標標書範本】\n\n"
            "一、標題\n（待填：請輸入標書完整標題）\n\n"
            "二、招標背景與目的\n（待填：說明本次採購/服務/工程的背景、目的及急需性）\n\n"
            "三、項目內容與規格\n（待填：列明採購項目名稱、型號、數量、技術規格及質量要求）\n\n"
            "四、地點與時間\n（待填：項目實施地點、服務期限、交付時間表）\n\n"
            "五、預算\n（待填：核准預算金額及幣別）\n\n"
            "六、投標資格\n（待填：投標者須具備的資格、經驗、牌照及證明文件）\n\n"
            "七、提交方式與截止時間\n（待填：投標文件份數、遞交方式、地址及截止時間）\n\n"
            "八、評標辦法\n（待填：評審準則、權重及扣分機制）\n\n"
            "九、合同條款要點\n（待填：付款條件、保固期、違約責任及爭議解決）\n\n"
            "十、履約要求\n（待填：履約保證、驗收標準及後續服務要求）\n\n"
            "【備註】當前為 Mock 模式，未調用真實 LLM。設置 LLM_MODE=real 後，"
            "將由 TokenHub(kimi-k2.7-code) 依據關鍵信息生成正式中文草稿。"
        )

    @staticmethod
    def _mock_translate(user: str) -> str:
        return (
            "【Invitation to Tender Template】\n\n"
            "1. Title\n(To be filled: full title of the tender)\n\n"
            "2. Background and Objectives\n(To be filled: background, purpose and urgency)\n\n"
            "3. Scope and Specifications\n(To be filled: items, models, quantities, technical specs and quality requirements)\n\n"
            "4. Location and Schedule\n(To be filled: project location, service period and delivery timetable)\n\n"
            "5. Budget\n(To be filled: approved budget amount and currency)\n\n"
            "6. Eligibility of Tenderers\n(To be filled: qualifications, experience, licences and supporting documents)\n\n"
            "7. Submission Method and Deadline\n(To be filled: number of copies, submission method, address and deadline)\n\n"
            "8. Evaluation Method\n(To be filled: evaluation criteria, weighting and penalty mechanism)\n\n"
            "9. Key Contract Terms\n(To be filled: payment terms, warranty period, liability and dispute resolution)\n\n"
            "10. Performance Requirements\n(To be filled: performance bond, acceptance criteria and after-sales service)\n\n"
            "[Note] Current Mock mode; set LLM_MODE=real for production translation by TokenHub."
        )

    @staticmethod
    def _mock_inquiry(user: str) -> str:
        return (
            "敬啟者：\n\n"
            "本校現就下列物品/服務進行採購詢價，敬請 貴公司提供報價：\n\n"
            "（品項清單見附）\n\n"
            "請於回覆中列明：各品項單價、總價、供貨周期及報價有效期。\n"
            "如有任何查詢，歡迎與本校聯絡（待填）。\n\n"
            "此致\n（學校名稱）\n（日期）\n\n"
            "【備註】當前為 Mock 模式，未調用真實 LLM。設置 LLM_MODE=real 後由 TokenHub 依品項清單生成正式詢價函。"
        )

    @staticmethod
    def _mock_quote_extract() -> str:
        return json.dumps(
            {
                "total_price": "HK$10,000",
                "delivery_days": "7天",
                "items": [{"name": "示例品項", "price": "HK$100"}],
                "note": "Mock 模式示例提取結果，設置 LLM_MODE=real 後由真實 LLM 提取。",
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _mock_compare(user: str) -> str:
        # 尽力从文本中找到第一个「報價#<id>」作为推荐对象，保证 mock 流程可闭环
        import re

        m = re.search(r"報價#(\d+)", user)
        qid = int(m.group(1)) if m else 0
        return json.dumps(
            {
                "recommend_quote_id": qid,
                "reason": "Mock 模式：默认推薦第一家（未調用真實 LLM）。",
                "summary": "設置 LLM_MODE=real 後由 TokenHub 綜合價格/周期/備註給出真實推薦。",
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _mock_review(user: str) -> str:
        return json.dumps(
            {
                "consistent": False,
                "summary": "Mock 校对：发现 2 处术语不一致（未调用真实 LLM）。设置 LLM_MODE=real 后由 TokenHub 执行中英一致性校对（参照内置术语库）。",
                "issues": [
                    {
                        "zh": "投標資格",
                        "found": "Bidder Qualification",
                        "suggest": "建議統一為 'Eligibility of Tenderers'",
                    },
                    {
                        "zh": "（待填）",
                        "found": "（待填）",
                        "suggest": "請補充具體內容後再譯，避免占位符流入英文版",
                    },
                ],
            },
            ensure_ascii=False,
        )


class RealLLM(LLMBackend):
    """TokenHub OpenAI 兼容 chat completions，Bearer sk 鉴权。"""

    def generate(self, messages: list[dict], temperature: float = 1.0, max_tokens: int = 4000) -> str:
        if not settings.LLM_API_KEY:
            raise RuntimeError("LLM_API_KEY 未配置（sk-...），无法调用真实 LLM")
        resp = httpx.post(
            settings.LLM_BASE_URL,
            headers={
                "Authorization": f"Bearer {settings.LLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.LLM_MODEL,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            },
            timeout=120,
            trust_env=False,
        )
        resp.raise_for_status()
        data = resp.json()
        # 推理模型可能把 max_tokens 全用在 reasoning 上，content 返回 None
        return data["choices"][0]["message"].get("content") or ""


def get_llm() -> LLMBackend:
    if settings.LLM_MODE == "real":
        return RealLLM()
    return MockLLM()


def call_llm(
    messages: list[dict],
    job_type: str,
    module: str,
    db: Session,
    created_by: str,
    temperature: float = 1.0,
    max_tokens: int = 4000,
) -> str:
    """带缓存的 LLM 调用：真实模式下输入相同则复用 ai_jobs 结果以省配额；
    Mock 模式下不缓存（零成本且确定性，避免缓存串味导致返回错误类型的输出）。"""
    from app.modules.ai.models import AIJob

    text = get_llm().generate(messages, temperature, max_tokens)

    if settings.LLM_MODE == "real":
        key = _hash_key(messages, settings.LLM_MODE)
        existing = (
            db.query(AIJob)
            .filter(AIJob.input_hash == key, AIJob.status == "succeeded")
            .first()
        )
        if existing and existing.output_payload:
            return existing.output_payload.get("raw_text", "")
        job = AIJob(
            job_type=job_type,
            module=module,
            input_hash=key,
            status="succeeded",
            created_by=created_by,
            input_payload={"messages": messages},
            output_payload={"fields": {}, "confidence": "high", "warnings": [], "raw_text": text},
        )
        db.add(job)
        db.commit()
        db.refresh(job)
    return text
