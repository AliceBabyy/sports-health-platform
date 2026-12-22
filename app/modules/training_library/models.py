"""健身动作库：用户可自行增删改查与启停的动作库表。

每个用户拥有一份独立动作库；注册 / 首次建号时从 `seed_data.INITIAL_EXERCISES`
复制初始动作作为种子，后续页面、API 与 AI 工具均只读写当前用户自己的行。
`enabled=False` 的动作仍保留在库中，但 AI 查询默认只返回启用项，页面可随时重新启用。
"""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

CATEGORIES = ("力量", "有氧", "拉伸与灵活性")
BODY_PARTS = ("胸", "背", "肩", "手臂", "下肢", "臀部", "核心", "全身", "颈部")
MOVEMENT_PATTERNS = (
    "水平推",
    "垂直推",
    "水平拉",
    "垂直拉",
    "膝主导",
    "髋主导",
    "单关节",
    "核心",
    "全身",
    "拉伸",
    "活动度",
    "放松",
)
SOURCES = ("user", "initial", "ai")

NAME_MAX_LEN = 100
ALIAS_MAX_LEN = 160
TARGET_MUSCLES_MAX_LEN = 255
EQUIPMENT_MAX_LEN = 160
TEXT_MAX_LEN = 5000


class TrainingLibraryItem(Base):
    """健身动作库条目（按用户隔离）。"""

    __tablename__ = "training_library"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_training_library_user_name"),
        CheckConstraint(
            "category IN ('力量', '有氧', '拉伸与灵活性')",
            name="ck_training_library_category",
        ),
        CheckConstraint(
            "body_part IN ('胸', '背', '肩', '手臂', '下肢', '臀部', '核心', '全身', '颈部')",
            name="ck_training_library_body_part",
        ),
        CheckConstraint(
            "movement_pattern IN ('', '水平推', '垂直推', '水平拉', '垂直拉', "
            "'膝主导', '髋主导', '单关节', '核心', '全身', '拉伸', '活动度', '放松')",
            name="ck_training_library_movement_pattern",
        ),
        Index("ix_training_library_user_part", "user_id", "body_part"),
        Index("ix_training_library_user_enabled", "user_id", "enabled"),
        {"comment": "健身动作库（用户自维护，注册时从初始动作库复制）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="归属用户 FK，删除账号时级联删除",
    )
    name: Mapped[str] = mapped_column(String(NAME_MAX_LEN), nullable=False, comment="动作名称（同一用户内唯一）")
    alias: Mapped[str] = mapped_column(
        String(ALIAS_MAX_LEN), nullable=False, default="", server_default="", comment="别名 / 英文名，可空"
    )
    category: Mapped[str] = mapped_column(
        String(16), nullable=False, default="力量", server_default="力量",
        comment="分类：力量 / 有氧 / 拉伸与灵活性",
    )
    body_part: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="主要部位：胸/背/肩/手臂/下肢/臀部/核心/全身/颈部"
    )
    movement_pattern: Mapped[str] = mapped_column(
        String(16), nullable=False, default="", server_default="",
        comment="动作模式：水平推/垂直推/水平拉/垂直拉/膝主导/髋主导/单关节/核心/全身/拉伸/活动度/放松，可空",
    )
    target_muscles: Mapped[str] = mapped_column(
        String(TARGET_MUSCLES_MAX_LEN), nullable=False, default="", server_default="", comment="目标肌群"
    )
    equipment: Mapped[str] = mapped_column(
        String(EQUIPMENT_MAX_LEN), nullable=False, default="", server_default="", comment="所需器械"
    )
    steps: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="", comment="动作步骤")
    cues: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="", comment="关键要点")
    common_mistakes: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default="", comment="常见错误"
    )
    alternatives: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default="", comment="替代方案"
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="", comment="备注 / 适用场景")
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true"), comment="是否启用；默认启用"
    )
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="user", server_default="user",
        comment="来源：initial 初始动作库 / user 页面新建 / ai 助手新建",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间（ORM onupdate 自动刷新）"
    )