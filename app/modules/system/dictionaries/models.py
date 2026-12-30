"""系统通用业务字典：字典类型与字典项。

约定：
- 字典类型由代码注册表声明，管理员只维护字典项；
- 业务表保存稳定 `code`，展示名称来自字典项 `label`，改名不需要刷业务表；
- 树形字典用 `parent_id=0` 表示根节点，子项 `parent_id` 指向父项 id；
- 系统初始项 `locked=True`：可改名称/排序/启停，不可删除、不可改编码。
"""
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

JsonType = JSON().with_variant(JSONB(astext_type=Text()), "postgresql")


class DictType(Base):
    __tablename__ = "dict_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    hierarchical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DictItem(Base):
    __tablename__ = "dict_items"
    __table_args__ = (
        UniqueConstraint("type_id", "parent_id", "code", name="uq_dict_items_type_parent_code"),
        Index("ix_dict_items_type_parent_sort", "type_id", "parent_id", "sort_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type_id: Mapped[int] = mapped_column(
        ForeignKey("dict_types.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extra: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )