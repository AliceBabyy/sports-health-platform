"""状态记录五表：食欲 / 肌肉疼痛 / 炎症 / 情绪 / 恢复（按天记录，每类每天一行）。

本模块不是运动模块，不套用 SportRecordMixin（无计划态、起止时间、心率、热量等字段）；
统一字段：id / user_id / date / 评分 / remark（可空）/ created_at / updated_at。
评分按记录项区分：
- 食欲：`level`（五档食欲状态键，可空，单选），不再使用星级；
- 肌肉疼痛 / 炎症 / 恢复：`star`（0~5，可空；0=明确最低分，null=未评）；
- 情绪：`state`（四象限多选字典键数组，可空），不再使用星级。
"""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

# ---------- 记录类型（模块专属枚举） ----------
TYPE_APPETITE = "appetite"
TYPE_MYALGIA = "myalgia"
TYPE_INFLAMMATION = "inflammation"
TYPE_MOOD = "mood"
TYPE_RECOVERY = "recovery"

STATE_TYPES = (TYPE_APPETITE, TYPE_MYALGIA, TYPE_INFLAMMATION, TYPE_MOOD, TYPE_RECOVERY)
STATE_TYPE_LABELS = {
    TYPE_APPETITE: "食欲",
    TYPE_MYALGIA: "肌肉疼痛",
    TYPE_INFLAMMATION: "炎症",
    TYPE_MOOD: "情绪",
    TYPE_RECOVERY: "恢复",
}

# ---------- 情绪状态字典（四象限，多选） ----------
# 键是落库值（JSON 数组元素），上线后不得改名；标签与提示只用于展示。
MOOD_STATES = {
    "positive_high": "积极高唤醒",
    "positive_low": "积极低唤醒",
    "negative_high": "消极高唤醒",
    "negative_low": "消极低唤醒",
}
MOOD_STATE_KEYS = tuple(MOOD_STATES)
MOOD_STATE_HINTS = {
    "positive_high": "兴奋、愉悦",
    "positive_low": "放松、冷静",
    "negative_high": "焦虑、易怒、敏感",
    "negative_low": "无聊、疲惫、低落",
}
# 消极象限：消费方判断「情绪偏低」只认这两项，不按键名顺序猜。
NEGATIVE_MOOD_STATES = ("negative_high", "negative_low")


def mood_state_text(key: str) -> str:
    """单个情绪状态的中文全文：积极高唤醒（兴奋、愉悦）。"""
    return f"{MOOD_STATES[key]}（{MOOD_STATE_HINTS[key]}）"


# ---------- 食欲五档（单选） ----------
# 键是落库值，上线后不得改名；中文标签只用于展示。
APPETITE_LEVELS = {
    "none": "无食欲",
    "low": "食欲冷淡",
    "normal": "食欲正常",
    "slightly_high": "食欲略高",
    "high": "食欲亢奋",
}
APPETITE_LEVEL_KEYS = tuple(APPETITE_LEVELS)


class _StateRecordMixin:
    """各状态记录表共用字段（模块内私有；与运动记录契约无关）。"""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
        comment="用户 FK，删除账号时级联删除",
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, comment="记录日期（同类一天一行）")
    remark: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="描述")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间（ORM onupdate 自动刷新）"
    )


class _StarStateMixin(_StateRecordMixin):
    """星级类记录项（肌肉疼痛 / 炎症 / 恢复）追加 star。"""

    star: Mapped[int | None] = mapped_column(SmallInteger, nullable=True, comment="星级 0~5，可空；0=最低分，null=未评")


class AppetiteRecord(_StateRecordMixin, Base):
    """食欲记录（user + date 唯一）：level 为五档单选键，可空，不使用星级。"""

    __tablename__ = "state_appetite_record"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_state_appetite_user_date"),
        Index("ix_state_appetite_record_user_date_id", "user_id", "date", "id"),
        {"comment": "食欲状态记录（按天，每类每天一行；五档单选）"},
    )
    level: Mapped[str | None] = mapped_column(
        String(16), nullable=True,
        comment="食欲等级：none 无食欲 / low 食欲冷淡 / normal 食欲正常 / slightly_high 食欲略高 / high 食欲亢奋，可空",
    )


class MyalgiaRecord(_StarStateMixin, Base):
    """肌肉疼痛记录（user + date 唯一）。"""

    __tablename__ = "state_myalgia_record"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_state_myalgia_user_date"),
        Index("ix_state_myalgia_record_user_date_id", "user_id", "date", "id"),
        {"comment": "肌肉疼痛状态记录（按天，每类每天一行）"},
    )


class InflammationRecord(_StarStateMixin, Base):
    """炎症记录（user + date 唯一）。"""

    __tablename__ = "state_inflammation_record"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_state_inflammation_user_date"),
        Index("ix_state_inflammation_record_user_date_id", "user_id", "date", "id"),
        {"comment": "炎症状态记录（按天，每类每天一行）"},
    )


class MoodRecord(_StateRecordMixin, Base):
    """情绪记录（user + date 唯一）：state 为四象限多选键数组，可空。"""

    __tablename__ = "state_mood_record"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_state_mood_user_date"),
        Index("ix_state_mood_record_user_date_id", "user_id", "date", "id"),
        {"comment": "情绪状态记录（按天，每类每天一行；四象限多选）"},
    )
    state: Mapped[list | None] = mapped_column(
        JSON, nullable=True,
        comment="情绪状态多选：positive_high / positive_low / negative_high / negative_low 键数组，可空",
    )


class RecoveryRecord(_StarStateMixin, Base):
    """恢复记录（user + date 唯一）。"""

    __tablename__ = "state_recovery_record"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_state_recovery_user_date"),
        Index("ix_state_recovery_record_user_date_id", "user_id", "date", "id"),
        {"comment": "恢复状态记录（按天，每类每天一行）"},
    )


class StateQuickView(Base):
    """快捷记录入口查看记录（2026-12-26）：当天未填且未点开过时在入口显示提示。

    仅记录「点开快捷弹窗」这一动作，不存放业务填写内容；是否已有当天记录仍以五张状态记录表为准。
    """

    __tablename__ = "state_quick_view"
    __table_args__ = (
        UniqueConstraint("user_id", "type", "date", name="uq_state_quick_view_user_type_date"),
        Index("ix_state_quick_view_user_date", "user_id", "date"),
        {"comment": "状态快捷记录入口查看记录（点开即视为已查看，不再提示当天未记录）"},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
        comment="用户 FK，删除账号时级联删除",
    )
    type: Mapped[str] = mapped_column(
        String(16), nullable=False,
        comment="快捷记录类型：appetite 食欲 / mood 心情 / myalgia 肌肉疼痛",
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, comment="查看日期（按天，仅当天有效）")
    viewed_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="最近点开快捷记录弹窗时间"
    )


# 手机端有独立入口的三类快捷状态（其余两类仍在状态记录页填写）
QUICK_STATE_TYPES = (TYPE_APPETITE, TYPE_MOOD, TYPE_MYALGIA)

STATE_MODELS = {
    TYPE_APPETITE: AppetiteRecord,
    TYPE_MYALGIA: MyalgiaRecord,
    TYPE_INFLAMMATION: InflammationRecord,
    TYPE_MOOD: MoodRecord,
    TYPE_RECOVERY: RecoveryRecord,
}
