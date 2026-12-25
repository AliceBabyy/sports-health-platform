"""健身训练 schemas。"""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ItemGroupIn(BaseModel):
    """动作下的一行负荷段：重量 / 组数 / 每组个数（均可空，三项全空的行落库时丢弃）。"""
    model_config = ConfigDict(extra="forbid")

    weight_kg: float | None = Field(default=None, allow_inf_nan=False)  # 重量可空，任意数值、保留两位小数
    sets: int | None = Field(default=None, ge=1, le=99)                # 组数可空，1~99
    reps: str | None = Field(default=None, max_length=32)              # 每组个数，字符串，可空

    @model_validator(mode="after")
    def _normalize_reps(self):
        if self.reps is not None and not self.reps.strip():
            self.reps = None
        return self

    @property
    def is_empty(self) -> bool:
        return self.weight_kg is None and self.sets is None and self.reps is None


class PlanItemIn(BaseModel):
    """训练动作：动作名称 + 备注 + 负荷行数组（2026-12-24 起一个动作可有多行负荷）。

    兼容旧载荷 / 旧导入文件：未传 groups 时，顶层 weight_kg / sets / reps 作为单行负荷简写；
    同时传了 groups 时忽略顶层平铺字段。
    """
    model_config = ConfigDict(extra="forbid")

    exercise_name: str = Field(min_length=1, max_length=128)
    remark: str | None = Field(default=None, max_length=255)           # 动作备注，可多行，可空
    groups: list[ItemGroupIn] = Field(default_factory=list, max_length=20)
    weight_kg: float | None = Field(default=None, allow_inf_nan=False)  # 兼容旧写法：单行负荷简写
    sets: int | None = Field(default=None, ge=1, le=99)                # 兼容旧写法
    reps: str | None = Field(default=None, max_length=32)              # 兼容旧写法

    @model_validator(mode="after")
    def _fold_legacy_single_group(self):
        if not self.groups and (self.weight_kg is not None or self.sets is not None or self.reps is not None):
            self.groups = [ItemGroupIn(weight_kg=self.weight_kg, sets=self.sets, reps=self.reps)]
        return self


class PlanSaveIn(BaseModel):
    """编辑计划/记录（2026-11-04 起可改归属日期：计划挪期、记录补录/改期均支持）。

    起止时间与训练时长计划态/记录态均可填（均可空）；填了起止时间且未手填时长时，后端自动推导时长。
    2026-12-25 起可选 status：训练模式按计划完成时随内容一并把原计划更新为 recorded（已记录不可改回 planned）。
    """
    date: date
    status: Literal["planned", "recorded"] | None = None
    items: list[PlanItemIn] = Field(default_factory=list)
    remark: str | None = Field(default=None, max_length=255)  # 备注（计划/记录均可填）
    warm_up: str | None = Field(default=None, max_length=255)  # 热身动作（计划/记录均可填）
    start_time: datetime | None = None      # 开始训练时刻（ISO，计划/记录均可填、可空）
    end_time: datetime | None = None         # 结束训练时刻（ISO，计划/记录均可填、可空）
    duration_s: int | None = Field(default=None, ge=0, le=24 * 3600)  # 训练时长秒，可空
    avg_heart_rate: int | None = Field(default=None, ge=1, le=300)
    max_heart_rate: int | None = Field(default=None, ge=1, le=300)
    calories: Decimal | None = Field(default=None, ge=0)


class PlanCreateIn(PlanSaveIn):
    """新建计划/记录（2026-11-04 起 status 可指定：前端「＋ 新建记录」直接落 recorded）。"""
    date: date
    status: Literal["planned", "recorded"] = "planned"


class JsonImportPlanIn(BaseModel):
    """JSON 导入：一个计划对象（2026-11-04 新增；2026-11-07 起支持起止时间）。"""

    date: date
    start_time: datetime | None = None                         # 训练开始（ISO，可空）
    end_time: datetime | None = None                           # 训练结束（ISO，可空）
    remark: str | None = Field(default=None, max_length=255)  # 备注可空
    warm_up: str | None = Field(default=None, max_length=255)  # 热身动作可空
    avg_heart_rate: int | None = Field(default=None, ge=1, le=300)   # 平均心率（可空）
    max_heart_rate: int | None = Field(default=None, ge=1, le=300)   # 最大心率（可空）
    calories: Decimal | None = Field(default=None, ge=0)             # 消耗 kcal（可空）
    items: list[PlanItemIn] = Field(min_length=1)             # 动作至少 1 条


class JsonImportIn(BaseModel):
    """JSON 导入：整体请求体 {plans: [...]}。"""

    plans: list[JsonImportPlanIn] = Field(min_length=1, max_length=200)


class TrainingNoteIn(BaseModel):
    """健身练后心得：自我评估星级 + 最佳动作 + 复盘反思 + 下一步想法。"""
    rating: int | None = Field(default=None, ge=1, le=5)
    best_movement: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None)
    next_steps: str | None = Field(default=None)