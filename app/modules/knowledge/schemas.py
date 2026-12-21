"""内置知识库 API 入参模型（Pydantic 严格校验，拒绝多余字段）。"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KnowledgeBaseCreateIn(_Strict):
    kb_key: str = Field(min_length=1, max_length=48)
    name: str = Field(min_length=1, max_length=48)
    description: str = Field(default="", max_length=200)
    category: str = Field(default="custom", max_length=24)
    status: str = Field(default="active", max_length=16)
    sort_order: int = Field(default=0, ge=-9999, le=9999)


class KnowledgeBaseUpdateIn(_Strict):
    name: str | None = Field(default=None, min_length=1, max_length=48)
    description: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=24)
    status: str | None = Field(default=None, max_length=16)
    sort_order: int | None = Field(default=None, ge=-9999, le=9999)


class DocumentCreateIn(_Strict):
    title: str = Field(min_length=1, max_length=120)
    source: str = Field(default="", max_length=160)
    content: str = Field(min_length=1)


class DocumentUpdateIn(_Strict):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    source: str | None = Field(default=None, max_length=160)
    content: str | None = None


class SearchTestIn(_Strict):
    query: str = Field(min_length=1, max_length=500)
    document_id: int | None = None
    limit: int | None = Field(default=None, ge=1, le=20)