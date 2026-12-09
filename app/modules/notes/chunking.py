"""随记切块入口：实现已提升到 `app.core.markdown_chunks`，随记与技能知识库共用。"""
from app.core.markdown_chunks import (  # noqa: F401
    HARD_MAX_CHARS,
    MAX_CHARS,
    MIN_CHARS,
    ChunkPiece,
    outline,
    split_chunks,
    text_hash,
)

__all__ = ["ChunkPiece", "HARD_MAX_CHARS", "MAX_CHARS", "MIN_CHARS", "outline", "split_chunks", "text_hash"]
