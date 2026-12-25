"""招标/采购领域中英术语词典加载与校对辅助。

来源：FIDIC 2017 红/黄皮书 + 世界银行 Procurement Regs + 招标投标法官方英译。
作为 AI 校对中英文用词一致性的「真理译文库」。
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_GLOSSARY_PATH = os.path.join(os.path.dirname(__file__), "glossary.json")


@lru_cache(maxsize=1)
def _load() -> dict:
    with open(_GLOSSARY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_terms() -> list[dict]:
    return _load().get("terms", [])


@lru_cache(maxsize=1)
def _zh_index() -> dict[str, dict]:
    return {t["zh"]: t for t in get_terms()}


def lookup(zh: str) -> dict | None:
    return _zh_index().get(zh)


def extract_terms(text: str) -> list[dict]:
    """从文本中抽取命中的中文术语（按词出现判断）。"""
    idx = _zh_index()
    found = []
    for zh, term in idx.items():
        if zh and zh in text:
            found.append(term)
    # 长词优先，避免短词覆盖
    found.sort(key=lambda t: len(t["zh"]), reverse=True)
    return found


def term_map(text: str) -> list[dict]:
    """返回 {zh, en, abbr} 列表，供生成术语映射表。"""
    return [
        {"zh": t["zh"], "en": t["en"], "abbr": t.get("abbr", "")}
        for t in extract_terms(text)
    ]
