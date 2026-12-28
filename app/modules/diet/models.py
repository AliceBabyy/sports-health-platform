"""饮食管理模块 10 表模型。

表名统一 diet_ 前缀：
- diet_foods_library        食物库（owner_user_id 为空 = 官方/系统食物，非空 = 用户自定义食物）
- diet_food_aliases         别名（英文名 / 全拼 / 首字母 / 俗称）
- diet_food_portions        常用份量（如 1 碗 = 150g）
- diet_food_favorites       用户收藏的官方/系统食物
- diet_records              饮食记录（营养值写入时快照）
- diet_goals                每日目标（auto 智能推荐 / manual 手动设置）
- diet_daily_training       每日训练组合（有氧/力量各 4 档，共 16 种组合）
- diet_supplements_library  常用营养素 / 补剂预置目录
- diet_supplement_favorites 用户收藏的常用营养素 / 补剂
- diet_supplement_records   每日营养素 / 补剂记录（纯剂量，不参与热量统计）
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

JsonType = JSON().with_variant(JSONB(astext_type=Text()), "postgresql")


class DietFoodsLibrary(Base):
    """饮食食物库（系统共享 + 用户自定义）。"""

    __tablename__ = "diet_foods_library"
    __table_args__ = (
        Index("uq_diet_foods_library_system_code", "food_code", unique=True, postgresql_where=text("owner_user_id IS NULL AND food_code IS NOT NULL"), sqlite_where=text("owner_user_id IS NULL AND food_code IS NOT NULL")),
        Index("uq_diet_foods_library_owner_name", "owner_user_id", "name_norm", unique=True, postgresql_where=text("owner_user_id IS NOT NULL"), sqlite_where=text("owner_user_id IS NOT NULL")),
        Index("ix_diet_foods_library_name_norm", "name_norm"),
        Index("ix_diet_foods_library_owner", "owner_user_id"),
        Index("ix_diet_foods_library_category", "category_l1", "category_l2"),
        CheckConstraint(
            "source IN ('cn_food_composition_v6', 'cn_food_composition_cdc', "
            "'jp_mext_2020', 'usda_fdc', 'hk_cfs', 'custom', 'official')",
            name="ck_diet_foods_library_source",
        ),
        CheckConstraint("owner_user_id IS NULL OR source = 'custom'", name="ck_diet_foods_library_owner_source"),
        CheckConstraint("energy_kcal IS NULL OR energy_kcal >= 0", name="ck_diet_foods_library_energy"),
        CheckConstraint(
            "(protein_g IS NULL OR protein_g >= 0) AND (fat_g IS NULL OR fat_g >= 0) AND (carb_g IS NULL OR carb_g >= 0)",
            name="ck_diet_foods_library_macros",
        ),
        {"comment": "饮食食物库（系统共享 + 用户自定义）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, comment="自定义食物归属用户 FK；NULL 表示官方/系统食物")
    food_code: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None, comment="系统食物来源编码")
    name: Mapped[str] = mapped_column(String(120), nullable=False, comment="食物名称")
    name_norm: Mapped[str] = mapped_column(String(120), nullable=False, comment="规范化名称")
    english_name: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="", comment="英文名")
    category_l1: Mapped[str] = mapped_column(String(64), nullable=False, default="", server_default="", comment="一级分类（大类）")
    category_l2: Mapped[str] = mapped_column(String(64), nullable=False, default="", server_default="", comment="二级分类（小类）")
    edible_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True, comment="可食部 %")
    energy_kcal: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 热量 kcal")
    energy_kj: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 能量 kJ")
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 蛋白质 g")
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 脂肪 g")
    carb_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 碳水 g")
    fiber_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 膳食纤维 g")
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="每 100g 钠 mg")
    gi: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True, comment="升糖指数 GI")
    extra_nutrients: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict, server_default=text("'{}'"), comment="其余营养成分 jsonb")
    raw_values: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict, server_default=text("'{}'"), comment="核心字段原始文本 jsonb")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="custom", server_default="custom", comment="来源：cn_food_composition_v6 / cn_food_composition_cdc / jp_mext_2020 / usda_fdc / hk_cfs / custom / official")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")


class DietFoodAlias(Base):
    """食物别名：英文名 / 全拼 / 首字母 / 俗称。"""

    __tablename__ = "diet_food_aliases"
    __table_args__ = (
        UniqueConstraint("food_id", "alias_norm", name="uq_diet_food_aliases_food_norm"),
        CheckConstraint("alias_type IN ('english', 'pinyin', 'initials', 'common')", name="ck_diet_food_aliases_type"),
        Index("ix_diet_food_aliases_norm", "alias_norm"),
        Index("ix_diet_food_aliases_food", "food_id"),
        {"comment": "饮食食物别名"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    food_id: Mapped[int] = mapped_column(ForeignKey("diet_foods_library.id", ondelete="CASCADE"), nullable=False, comment="所属食物 FK")
    alias: Mapped[str] = mapped_column(String(160), nullable=False, comment="别名原文")
    alias_norm: Mapped[str] = mapped_column(String(160), nullable=False, comment="规范化别名")
    alias_type: Mapped[str] = mapped_column(String(16), nullable=False, default="common", server_default="common", comment="别名类型")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")


class DietFoodPortion(Base):
    """食物常用份量。"""

    __tablename__ = "diet_food_portions"
    __table_args__ = (
        UniqueConstraint("food_id", "unit_name", name="uq_diet_food_portions_food_unit"),
        CheckConstraint("grams > 0", name="ck_diet_food_portions_grams"),
        Index("ix_diet_food_portions_food", "food_id"),
        {"comment": "饮食食物常用份量"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    food_id: Mapped[int] = mapped_column(ForeignKey("diet_foods_library.id", ondelete="CASCADE"), nullable=False, comment="所属食物 FK")
    unit_name: Mapped[str] = mapped_column(String(32), nullable=False, comment="份量名称")
    grams: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False, comment="对应可食部克数")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", comment="展示顺序")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")


class DietFoodFavorite(Base):
    """用户收藏的官方/系统食物。"""

    __tablename__ = "diet_food_favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "food_id", name="uq_diet_food_favorites_user_food"),
        Index("ix_diet_food_favorites_user", "user_id", "created_at"),
        Index("ix_diet_food_favorites_food", "food_id"),
        {"comment": "饮食食物收藏（用户收藏官方食物）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, comment="收藏用户 FK")
    food_id: Mapped[int] = mapped_column(ForeignKey("diet_foods_library.id", ondelete="CASCADE"), nullable=False, comment="收藏食物 FK")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="收藏时间")


class DietRecord(Base):
    """饮食记录（营养值快照）。"""

    __tablename__ = "diet_records"
    __table_args__ = (
        CheckConstraint("meal_type IN ('breakfast', 'lunch', 'dinner', 'snack')", name="ck_diet_records_meal_type"),
        CheckConstraint("amount_g > 0 AND amount_g <= 5000", name="ck_diet_records_amount"),
        CheckConstraint("unit_count IS NULL OR (unit_count > 0 AND unit_count <= 999)", name="ck_diet_records_unit_count"),
        Index("ix_diet_records_user_date", "user_id", "record_date"),
        Index("ix_diet_records_food", "food_id"),
        {"comment": "饮食记录"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, comment="归属用户 FK")
    record_date: Mapped[date] = mapped_column(Date, nullable=False, comment="进食日期")
    meal_type: Mapped[str] = mapped_column(String(16), nullable=False, comment="餐次")
    food_id: Mapped[int | None] = mapped_column(ForeignKey("diet_foods_library.id", ondelete="SET NULL"), nullable=True, comment="关联食物 FK")
    food_name: Mapped[str] = mapped_column(String(120), nullable=False, comment="食物名称快照")
    amount_g: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False, comment="食用量（可食部克数）")
    unit_name: Mapped[str] = mapped_column(String(32), nullable=False, default="", server_default="", comment="录入所用份量名称")
    unit_count: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="份数")
    energy_kcal: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False, default=0, server_default="0", comment="本次摄入热量 kcal")
    protein_g: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False, default=0, server_default="0", comment="本次摄入蛋白质 g")
    fat_g: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False, default=0, server_default="0", comment="本次摄入脂肪 g")
    carb_g: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False, default=0, server_default="0", comment="本次摄入碳水 g")
    fiber_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True, comment="本次摄入膳食纤维 g")
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True, comment="本次摄入钠 mg")
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="", comment="备注")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")


class DietGoal(Base):
    """饮食每日目标（自动模式保存休息日基础快照；每日训练组合另表记录）。"""

    __tablename__ = "diet_goals"
    __table_args__ = (
        CheckConstraint("mode IN ('auto', 'manual')", name="ck_diet_goals_mode"),
        CheckConstraint("activity_level IN ('sedentary', 'light', 'moderate', 'active', 'very_active')", name="ck_diet_goals_activity"),
        CheckConstraint("goal_type IN ('lose', 'maintain', 'gain')", name="ck_diet_goals_type"),
        CheckConstraint(
            "default_strength_level IN ('none', 'light', 'medium', 'high')",
            name="ck_diet_goals_strength_level",
        ),
        CheckConstraint(
            "default_cardio_level IN ('none', 'light', 'medium', 'high')",
            name="ck_diet_goals_cardio_level",
        ),
        CheckConstraint("addback_pct IN (0, 50, 100)", name="ck_diet_goals_addback_pct"),
        CheckConstraint("average_steps IS NULL OR (average_steps >= 0 AND average_steps <= 100000)", name="ck_diet_goals_average_steps"),
        CheckConstraint(
            "mode = 'auto' OR (target_kcal IS NOT NULL AND protein_g IS NOT NULL AND fat_g IS NOT NULL AND carb_g IS NOT NULL)",
            name="ck_diet_goals_manual",
        ),
        {"comment": "饮食每日目标（自动模式保存休息日基础目标快照，每日运动组合加回后生效；手动模式保存手填四项）"},
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, comment="用户 PK/FK")
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="auto", server_default="auto", comment="目标模式：auto 智能推荐 / manual 手动设置")
    activity_level: Mapped[str] = mapped_column(String(16), nullable=False, default="light", server_default="light", comment="历史保留的活动水平字段（新公式不再参与计算）")
    goal_type: Mapped[str] = mapped_column(String(16), nullable=False, default="maintain", server_default="maintain", comment="目标类型：lose 减脂 / maintain 保持 / gain 增重")
    target_kcal: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True, comment="手动目标热量 kcal；自动模式为休息日基础热量快照")
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True, comment="手动目标蛋白质 g；自动模式为休息日基础蛋白质快照")
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True, comment="手动目标脂肪 g；自动模式为休息日基础脂肪快照")
    carb_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True, comment="手动目标碳水 g；自动模式为休息日基础碳水快照")
    default_strength_level: Mapped[str] = mapped_column(String(8), nullable=False, default="none", server_default="none", comment="常用力量训练档位：none / light / medium / high")
    default_cardio_level: Mapped[str] = mapped_column(String(8), nullable=False, default="none", server_default="none", comment="常用有氧训练档位：none / light / medium / high")
    addback_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=50, server_default="50", comment="运动消耗加回比例（0 / 50 / 100）")
    average_steps: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="日常平均步数（选填，用于休息日活动系数；空值按 1.25）")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")


class DietDailyTraining(Base):
    """每日训练组合（16 种：力量 4 档 × 有氧 4 档）。"""

    __tablename__ = "diet_daily_training"
    __table_args__ = (
        UniqueConstraint("user_id", "record_date", name="uq_diet_daily_training_user_date"),
        CheckConstraint(
            "strength_level IN ('none', 'light', 'medium', 'high')",
            name="ck_diet_daily_training_strength_level",
        ),
        CheckConstraint(
            "cardio_level IN ('none', 'light', 'medium', 'high')",
            name="ck_diet_daily_training_cardio_level",
        ),
        Index("ix_diet_daily_training_user_date", "user_id", "record_date"),
        {"comment": "饮食每日训练组合（按日记录有氧/力量档位，两者均无视为休息日）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, comment="归属用户 FK")
    record_date: Mapped[date] = mapped_column(Date, nullable=False, comment="日期")
    strength_level: Mapped[str] = mapped_column(String(8), nullable=False, default="none", server_default="none", comment="力量训练档位：none / light / medium / high")
    cardio_level: Mapped[str] = mapped_column(String(8), nullable=False, default="none", server_default="none", comment="有氧训练档位：none / light / medium / high")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")


class DietSupplementLibrary(Base):
    """常用营养素 / 补剂预置目录。"""

    __tablename__ = "diet_supplements_library"
    __table_args__ = (
        UniqueConstraint("name", name="uq_diet_supplements_library_name"),
        CheckConstraint("default_amount > 0 AND default_amount <= 100000", name="ck_diet_supplements_library_amount"),
        CheckConstraint(
            "unit IN ('mg', 'g', 'μg', 'IU', 'mL', '粒', '片', '袋', '勺')",
            name="ck_diet_supplements_library_unit",
        ),
        {"comment": "饮食常用营养素/补剂预置目录（内置常用补剂、维生素与矿物质，供添加时快速选择）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    name: Mapped[str] = mapped_column(String(60), nullable=False, comment="补剂/营养素名称（唯一）")
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="其他", server_default="其他", comment="分组：维生素 / 矿物质 / 运动补剂 / 其他")
    default_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, comment="常见默认剂量（参考值，用户可修改）")
    unit: Mapped[str] = mapped_column(String(16), nullable=False, comment="剂量单位")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", comment="展示顺序（升序）")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")


class DietSupplementFavorite(Base):
    """用户收藏的常用营养素 / 补剂。"""

    __tablename__ = "diet_supplement_favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "supplement_id", name="uq_diet_supplement_favorites_user_supplement"),
        Index("ix_diet_supplement_favorites_user", "user_id", "created_at"),
        Index("ix_diet_supplement_favorites_supplement", "supplement_id"),
        {"comment": "用户收藏的常用营养素/补剂目录条目"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, comment="收藏用户 FK")
    supplement_id: Mapped[int] = mapped_column(
        ForeignKey("diet_supplements_library.id", ondelete="CASCADE"), nullable=False, comment="收藏的补剂目录 FK"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="收藏时间")


class DietSupplementRecord(Base):
    """每日营养素 / 补剂记录（纯剂量）。"""

    __tablename__ = "diet_supplement_records"
    __table_args__ = (
        CheckConstraint("amount > 0 AND amount <= 100000", name="ck_diet_supplement_records_amount"),
        CheckConstraint(
            "unit IN ('mg', 'g', 'μg', 'IU', 'mL', '粒', '片', '袋', '勺')",
            name="ck_diet_supplement_records_unit",
        ),
        Index("ix_diet_supplement_records_user_date", "user_id", "record_date"),
        Index("ix_diet_supplement_records_supplement", "supplement_id"),
        {"comment": "饮食每日营养素/补剂记录（只记名称 + 剂量 + 单位，不参与热量与宏量营养统计）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, comment="归属用户 FK")
    record_date: Mapped[date] = mapped_column(Date, nullable=False, comment="服用日期")
    supplement_id: Mapped[int | None] = mapped_column(
        ForeignKey("diet_supplements_library.id", ondelete="SET NULL"), nullable=True, comment="关联常用补剂目录 FK；目录被删或手动填写时为空"
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False, comment="补剂/营养素名称快照")
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, comment="剂量数值（最多 2 位小数）")
    unit: Mapped[str] = mapped_column(String(16), nullable=False, comment="剂量单位")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")