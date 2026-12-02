"""随记单表：便签（sticky）与笔记（note）共用一张表，靠 note_type 区分。

- sticky：正文直接铺在 `/notes` 页面，可就地编辑，过长默认收起；标题可空。
- note：长文，页面分页列表只展示标题 / 摘要 / 更新时间，正文进弹窗阅读与编辑。
- sort：整数权重，越小越靠前；为空表示未排序（按 updated_at 倒序兜底）。
- deleted_at：软删除时间，用户删除只置位，分页、AI 取数与排序重排都必须过滤 `deleted_at IS NULL`。

正文统一存 Markdown（编辑器产出 HTML，序列化后入库），渲染在页面侧完成。
"""
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

# ---------- 类型（模块专属枚举） ----------
NOTE_TYPE_STICKY = "sticky"
NOTE_TYPE_NOTE = "note"
NOTE_TYPES = (NOTE_TYPE_STICKY, NOTE_TYPE_NOTE)
NOTE_TYPE_LABELS = {NOTE_TYPE_STICKY: "便签", NOTE_TYPE_NOTE: "笔记"}

# ---------- 便签底色（马卡龙浅色系；note 不使用） ----------
NOTE_COLOR_PAPER = "paper"
NOTE_COLORS = (NOTE_COLOR_PAPER, "butter", "mint", "sky", "blossom", "lilac", "peach")
NOTE_COLOR_LABELS = {
    NOTE_COLOR_PAPER: "纸白",
    "butter": "奶油黄",
    "mint": "薄荷绿",
    "sky": "雾霾蓝",
    "blossom": "樱粉",
    "lilac": "香芋紫",
    "peach": "蜜桃橙",
}

TITLE_MAX_LEN = 120
SUMMARY_MAX_LEN = 255
COLOR_MAX_LEN = 16


class Note(Base):
    """随记（便签 / 笔记），软删除。"""

    __tablename__ = "notes"
    __table_args__ = (
        CheckConstraint("note_type IN ('sticky', 'note')", name="ck_notes_type"),
        CheckConstraint(
            "color IN ('paper', 'butter', 'mint', 'sky', 'blossom', 'lilac', 'peach')",
            name="ck_notes_color",
        ),
        Index("ix_notes_user_type_deleted", "user_id", "note_type", "deleted_at"),
        Index("ix_notes_user_type_sort", "user_id", "note_type", "sort"),
        {"comment": "随记（便签 sticky / 笔记 note，软删除）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        comment="用户 FK，删除账号时级联删除",
    )
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LEN), nullable=False, default="", server_default="",
                                       comment="标题；便签可空，笔记必填")
    note_type: Mapped[str] = mapped_column(String(8), nullable=False, default=NOTE_TYPE_STICKY,
                                           server_default=NOTE_TYPE_STICKY,
                                           comment="类型：sticky 便签 / note 笔记")
    summary: Mapped[str | None] = mapped_column(String(SUMMARY_MAX_LEN), nullable=True,
                                                comment="摘要（用户手填，可空）")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="",
                                         comment="正文，Markdown 源码")
    color: Mapped[str] = mapped_column(String(COLOR_MAX_LEN), nullable=False, default=NOTE_COLOR_PAPER,
                                       server_default=NOTE_COLOR_PAPER,
                                       comment="便签底色：paper/butter/mint/sky/blossom/lilac/peach；笔记不使用")
    sort: Mapped[int | None] = mapped_column(Integer, nullable=True,
                                             comment="排序权重，越小越靠前；空=未排序，按更新时间倒序")
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false",
                                         comment="置顶：便签单独放顶部一栏，笔记排在列表最前并加标识")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True,
                                                         comment="软删除时间；非空即视为已删除")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间（ORM onupdate 自动刷新）"
    )
