"""内置知识库表：知识库、文档（Markdown 原文）、切块。

``embedding`` 向量列只在 PostgreSQL 迁移里原生 SQL 定义（pgvector），ORM 不映射，
与 ``skill_chunks`` 的约定保持一致；文本检索与向量补位走原生 SQL。
"""
from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id = Column(Integer, primary_key=True)
    kb_key = Column(String(48), nullable=False, unique=True, index=True)
    name = Column(String(48), nullable=False)
    description = Column(String(200), nullable=False, default="")
    category = Column(String(24), nullable=False, default="custom", index=True)
    status = Column(String(16), nullable=False, default="active")
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)

    documents = relationship(
        "KnowledgeDocument",
        back_populates="knowledge_base",
        passive_deletes=True,
    )


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        Index("ix_knowledge_documents_kb_id", "kb_id"),
        UniqueConstraint("kb_id", "title", name="uq_knowledge_documents_kb_title"),
    )

    id = Column(Integer, primary_key=True)
    kb_id = Column(
        Integer,
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    )
    title = Column(String(120), nullable=False)
    source = Column(String(160), nullable=False, default="")
    content = Column(Text, nullable=False, default="")
    content_hash = Column(String(64), nullable=False, default="")
    char_count = Column(Integer, nullable=False, default=0)
    chunk_count = Column(Integer, nullable=False, default=0)
    embedding_model = Column(String(80), nullable=True)
    indexed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)

    knowledge_base = relationship("KnowledgeBase", back_populates="documents")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="uq_knowledge_chunks_document_ordinal"),
        Index("ix_knowledge_chunks_kb_doc_ordinal", "kb_id", "document_id", "ordinal"),
        Index("ix_knowledge_chunks_kb_text_hash", "kb_id", "text_hash"),
    )

    id = Column(Integer, primary_key=True)
    kb_id = Column(
        Integer,
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id = Column(
        Integer,
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    ordinal = Column(Integer, nullable=False)
    heading_path = Column(String(400), nullable=False, default="")
    start_offset = Column(Integer, nullable=False, default=0)
    end_offset = Column(Integer, nullable=False, default=0)
    text = Column(Text, nullable=False)
    text_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)