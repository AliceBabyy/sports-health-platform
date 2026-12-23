"""健身动作库：官方动作（全局一份，管理员维护）与用户自定义动作，以及用户的启用/收藏状态。

口径：
- `training_library.owner_user_id IS NULL` 表示官方动作（`source='official'`），全员可见，
  只有管理员可在 `/system/training-library` 增删改查与维护图片；
- `owner_user_id = 用户 id` 表示该用户的自定义动作，仅本人可见、可编辑、可删除；
- 每个用户对动作的启用/收藏状态存在 `training_library_user_state`，没有行按默认
  `enabled=True, favorited=False` 处理；
- `images` 为有序图片 key 数组（`exercises/<32 位十六进制>.webp`，对应公共媒体 `/media/...`）。
"""
from datetime import datetime

from sqlalchemy import (
    JSON,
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
from sqlalchemy.dialects.postgresql import JSONB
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
SOURCES = ("official", "user", "ai")

NAME_MAX_LEN = 100
ALIAS_MAX_LEN = 160
TARGET_MUSCLES_MAX_LEN = 255
EQUIPMENT_MAX_LEN = 160
TEXT_MAX_LEN = 5000
MAX_IMAGES = 6


class TrainingLibraryItem(Base):
    """健身动作库条目：官方动作（owner_user_id 为空）或用户自定义动作。"""

    __tablename__ = "training_library"
    __table_args__ = (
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
        Index(
            "uq_training_library_official_name",
            "name",
            unique=True,
            postgresql_where=text("owner_user_id IS NULL"),
            sqlite_where=text("owner_user_id IS NULL"),
        ),
        Index(
            "uq_training_library_owner_name",
            "owner_user_id",
            "name",
            unique=True,
            postgresql_where=text("owner_user_id IS NOT NULL"),
            sqlite_where=text("owner_user_id IS NOT NULL"),
        ),
        Index("ix_training_library_owner_part", "owner_user_id", "body_part"),
        {"comment": "健身动作库（owner_user_id 为空=官方动作，非空=用户自定义动作）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    owner_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        comment="归属用户 FK；NULL=官方动作（全员可见，管理员维护），非空=用户自定义动作",
    )
    name: Mapped[str] = mapped_column(
        String(NAME_MAX_LEN), nullable=False, comment="动作名称（官方动作内唯一 / 同一用户自定义动作内唯一）"
    )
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
    images: Mapped[list] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=list,
        server_default=text("'[]'"),
        comment="动作图片有序 key 数组（最多 6 张，形如 exercises/<32位hex>.webp，对应 /media/<key>）",
    )
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="user", server_default="user",
        comment="来源：official 官方动作 / user 页面新建 / ai 助手新建",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间（ORM onupdate 自动刷新）"
    )


class TrainingLibraryUserState(Base):
    """用户对单个动作的个人状态：是否启用、是否收藏（无记录按默认启用、未收藏）。"""

    __tablename__ = "training_library_user_state"
    __table_args__ = (
        UniqueConstraint("user_id", "item_id", name="uq_training_library_user_state"),
        Index("ix_training_library_user_state_item", "item_id"),
        {"comment": "健身动作库用户状态（启用 / 收藏），无记录按 enabled=true、favorited=false 处理"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="用户 FK，删除账号时级联删除",
    )
    item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("training_library.id", ondelete="CASCADE"),
        nullable=False,
        comment="动作 FK（官方或自定义动作），删除动作时级联删除",
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true"), comment="是否启用；默认启用"
    )
    favorited: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false"), comment="是否收藏；默认未收藏"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间（ORM onupdate 自动刷新）"
    )