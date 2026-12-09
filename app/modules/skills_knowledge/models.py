"""技能知识库块：`app/ai/skills/<包>/references/*.md` 的切成块与文件级版本。

与 `note_chunks` 的差异：技能知识是平台静态内容，没有用户归属、没有软删、没有运行时写入；
向量列由迁移脚本添加，ORM 不映射，保证 SQLite 单测建表不受 pgvector 影响。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class SkillKnowledgeFile(Base):
    """技能知识库文件级版本：文件内容 hash 不变就不重建块、不重算向量。"""

    __tablename__ = "skill_knowledge_files"
    __table_args__ = (
        UniqueConstraint("skill_key", "source", name="uq_skill_knowledge_files_skill_source"),
        {"comment": "技能知识库文件索引（文件级版本与块数）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    skill_key: Mapped[str] = mapped_column(String(48), nullable=False, comment="技能键，对应 agent_skills.skill_key")
    source: Mapped[str] = mapped_column(String(120), nullable=False, comment="技能包内相对路径，如 references/three-split.md")
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, comment="文件内容 sha256，用于判断是否需要重建")
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", comment="文件字符数")
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", comment="切块数量")
    embedding_model: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="当前向量所用的模型别名")
    indexed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="最近索引时间")


class SkillChunk(Base):
    """技能知识块：按 Markdown 标题/段落切分，供技能知识检索与块级续读。"""

    __tablename__ = "skill_chunks"
    __table_args__ = (
        UniqueConstraint("skill_key", "source", "ordinal", name="uq_skill_chunks_skill_source_ordinal"),
        Index("ix_skill_chunks_skill_source_ordinal", "skill_key", "source", "ordinal"),
        Index("ix_skill_chunks_skill_hash", "skill_key", "text_hash"),
        {"comment": "技能知识块（Markdown 切块，pgvector 向量列由迁移添加）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    skill_key: Mapped[str] = mapped_column(
        String(48), nullable=False, comment="技能键，对应 agent_skills.skill_key（不加 FK：平台技能键跨 scope 复用）",
    )
    source: Mapped[str] = mapped_column(String(120), nullable=False, comment="技能包内相对路径，如 references/three-split.md")
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False, comment="所属文件内容 sha256")
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, comment="文件内块序号，从 0 开始")
    heading_path: Mapped[str] = mapped_column(
        String(400), nullable=False, default="", server_default="", comment="所属标题路径，如“三分化/推拉腿”",
    )
    start_offset: Mapped[int] = mapped_column(Integer, nullable=False, comment="块在文件中的起始字符下标（左闭）")
    end_offset: Mapped[int] = mapped_column(Integer, nullable=False, comment="块在文件中的结束字符下标（右开）")
    text: Mapped[str] = mapped_column(Text, nullable=False, comment="块文本，等于源文件[start_offset:end_offset]")
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False, comment="块文本 sha256，用于去重与向量复用")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
