"""饮食模块文本规范化与拼音工具。"""
from __future__ import annotations

import re
import unicodedata

from pypinyin import lazy_pinyin

_WS_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]")


def normalize_text(text: str | None) -> str:
    """NFKC 归一（全角转半角）、转小写、去掉全部空白。"""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", str(text)).lower()
    return _WS_RE.sub("", normalized).strip()


def escape_like(keyword: str) -> str:
    """转义 LIKE 通配符，避免用户输入 % / _ 被当作通配符。"""
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def build_pinyin_aliases(name: str) -> tuple[str, str]:
    """由食物名生成（全拼, 拼音首字母），均为小写字母数字。

    整串交给 pypinyin 以启用词组注音（如 番茄 → fan qie，而非逐字默认读音），
    lazy_pinyin 对中文字符逐字返回一个音节，非中文字符原样返回。
    """
    if not name:
        return "", ""
    full_parts: list[str] = []
    initials_parts: list[str] = []
    for token in lazy_pinyin(name):
        cleaned = _NON_ALNUM_RE.sub("", str(token).lower())
        if not cleaned:
            continue
        full_parts.append(cleaned)
        initials_parts.append(cleaned[0])
    return "".join(full_parts)[:255], "".join(initials_parts)[:64]