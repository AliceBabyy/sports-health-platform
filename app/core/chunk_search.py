"""知识块检索公共纯函数：查询分词、常见词过滤、关键词打分与文本裁剪。

技能知识库（app/modules/skills_knowledge/search.py）和内置知识库
（app/modules/knowledge/search.py）共用同一套关键词口径，避免两处漂移。
"""
from __future__ import annotations

import re

_STOPWORDS = (
    "怎么", "如何", "怎样", "什么", "哪些", "多少", "为什么", "是否", "一下",
    "介绍", "讲讲", "说说", "请问", "可以", "需要", "应该", "还有",
)
_SPLIT_RE = re.compile(r"[\s，。！？；：、,.!?;:()（）\[\]【】\"'“”‘’]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_MAX_TERMS = 16


def clip_text(text: str, remain: int) -> str:
    """按段落/句子边界截断，避免半句话进上下文。"""
    if len(text) <= remain:
        return text
    cut = text[:remain]
    floor = max(40, int(remain * 0.6))
    for separator in ("\n\n", "\n", "。", "；", "！", "？"):
        position = cut.rfind(separator)
        if position >= floor:
            return cut[:position + len(separator)].rstrip()
    return cut.rstrip()


def query_terms(query: str) -> list[str]:
    """把查询拆成关键词项：去问句词后按标点/空格切；中文长串补 2 字滑窗。"""
    text = (query or "").strip().lower()
    for word in _STOPWORDS:
        text = text.replace(word, " ")
    terms: list[str] = []
    for token in _SPLIT_RE.split(text):
        token = token.strip()
        if not token:
            continue
        if _CJK_RE.search(token):
            if len(token) <= 4:
                terms.append(token)
            else:
                terms.extend(token[i:i + 2] for i in range(len(token) - 1))
        elif len(token) >= 2:
            terms.append(token)
    seen: set[str] = set()
    ordered: list[str] = []
    for term in terms:
        if term in seen:
            continue
        seen.add(term)
        ordered.append(term)
        if len(ordered) >= _MAX_TERMS:
            break
    return ordered


def keyword_hits(chunks: list[dict], terms: list[str]) -> list[tuple[int, dict]]:
    """标题路径命中权重 3、正文命中权重 1；按得分降序、来源与序号升序。"""
    hits: list[tuple[int, dict]] = []
    for chunk in chunks:
        heading = (chunk.get("heading_path") or "").lower()
        text = (chunk.get("text") or "").lower()
        score = 0
        for term in terms:
            if term in heading:
                score += 3
            elif term in text:
                score += 1
        if score:
            hits.append((score, chunk))
    hits.sort(key=lambda item: (
        -item[0], item[1].get("source") or "", item[1].get("ordinal") or 0,
    ))
    return hits


def informative_terms(chunks: list[dict], terms: list[str]) -> list[str]:
    """过滤“几乎每块都有”的常见词，避免中文滑窗词项把无关块顶上来。"""
    total = len(chunks)
    if total == 0:
        return []
    ceiling = max(3, int(total * 0.35))
    kept: list[str] = []
    for term in terms:
        hits = sum(
            1 for chunk in chunks
            if term in (chunk.get("heading_path") or "").lower()
            or term in (chunk.get("text") or "").lower()
        )
        if 0 < hits <= ceiling:
            kept.append(term)
    return kept