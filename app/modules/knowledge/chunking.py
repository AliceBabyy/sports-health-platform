"""内置知识库的 Markdown 处理：规范化 + 复用技能知识库的切块口径。

只接受 Markdown（.md / .markdown）：切块直接复用 ``app/modules/skills_knowledge/chunking.py``
的 ``split_source``，保证标题路径、偏移、表格带表头、围栏代码整块等契约与技能知识库一致。
"""
from __future__ import annotations

import hashlib

from app.core.exceptions import AppError
from app.modules.skills_knowledge.chunking import split_source

MAX_DOC_CHARS = 200_000
MAX_UPLOAD_BYTES = 512 * 1024
ALLOWED_SUFFIXES = (".md", ".markdown")


def normalise_markdown(text: str) -> str:
    """去 BOM、统一换行并裁掉首尾空白；入库原文、偏移与切片都基于这一份文本。"""
    value = (text or "").replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    return value.strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_markdown(text: str, *, field: str = "content") -> str:
    """规范化并校验 Markdown 正文；空内容或超长直接抛业务异常。"""
    value = normalise_markdown(text)
    if not value:
        raise AppError(400, "Markdown 内容不能为空")
    if len(value) > MAX_DOC_CHARS:
        raise AppError(400, f"单篇文档最多 {MAX_DOC_CHARS} 字符，请拆分后上传")
    return value


def decode_markdown_bytes(raw: bytes) -> str:
    """上传的 .md 文件按 UTF-8（含 BOM）解码，失败再尝试 GB18030。"""
    if len(raw) > MAX_UPLOAD_BYTES:
        raise AppError(400, f"文件不能超过 {MAX_UPLOAD_BYTES // 1024} KB")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AppError(400, "文件编码无法识别，请另存为 UTF-8 的 Markdown 文件")


def split_document(text: str):
    """把一篇 Markdown 切成知识块，复用技能知识库同一套切块实现。"""
    return split_source(text)