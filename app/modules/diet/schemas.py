"""饮食模块 Pydantic 请求模型（严格校验，拒绝多余字段）。"""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _strip_required(value: str, field_label: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{field_label}不能为空")
    return cleaned


class DietRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_date: date | None = None
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"]
    food_id: int = Field(gt=0)
    amount_g: float = Field(gt=0, le=5000)
    unit_name: str = Field(default="", max_length=32)
    unit_count: float | None = Field(default=None, gt=0, le=999)
    note: str = Field(default="", max_length=200)

    @field_validator("unit_name")
    @classmethod
    def _clean_unit(cls, value: str) -> str:
        return (value or "").strip()

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str) -> str:
        return (value or "").strip()


class DietRecordUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_date: date | None = None
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] | None = None
    food_id: int | None = Field(default=None, gt=0)
    amount_g: float | None = Field(default=None, gt=0, le=5000)
    unit_name: str | None = Field(default=None, max_length=32)
    unit_count: float | None = Field(default=None, gt=0, le=999)
    note: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        return self

    @field_validator("unit_name")
    @classmethod
    def _clean_unit(cls, value: str | None) -> str | None:
        return None if value is None else value.strip()

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        return None if value is None else value.strip()


class _CustomFoodBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    alias: str = Field(default="", max_length=160)
    energy_kcal: float = Field(ge=0, le=1000)
    protein_g: float = Field(default=0, ge=0, le=100)
    fat_g: float = Field(default=0, ge=0, le=100)
    carb_g: float = Field(default=0, ge=0, le=100)
    fiber_g: float | None = Field(default=None, ge=0, le=100)
    sodium_mg: float | None = Field(default=None, ge=0, le=100000)
    serving_name: str = Field(default="", max_length=32)
    serving_grams: float | None = Field(default=None, gt=0, le=5000)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _strip_required(value, "食物名称")

    @field_validator("alias", "serving_name")
    @classmethod
    def _clean_optional_text(cls, value: str) -> str:
        return (value or "").strip()

    @model_validator(mode="after")
    def _serving_pair(self):
        has_name = bool(self.serving_name)
        has_grams = self.serving_grams is not None
        if has_name != has_grams:
            raise ValueError("常用份量名称与克数需同时填写")
        return self


class DietFoodCustomCreate(_CustomFoodBase):
    """用户自定义食物：每 100g 营养素 + 可选别名与常用份量。"""


class AdminDietFoodPayload(_CustomFoodBase):
    """管理员官方食物新增/整单编辑：在自定义食物字段基础上必填两级分类。"""

    category_l1: str = Field(min_length=1, max_length=64)
    category_l2: str = Field(min_length=1, max_length=64)

    @field_validator("category_l1", "category_l2")
    @classmethod
    def _clean_category(cls, value: str) -> str:
        return (value or "").strip()

    @model_validator(mode="after")
    def _check_category(self):
        from app.modules.diet.taxonomy import TAXONOMY

        mapping = {l1: set(children) for l1, children in TAXONOMY}
        if self.category_l1 not in mapping or self.category_l2 not in mapping[self.category_l1]:
            raise ValueError("请选择有效的食物分类")
        return self


class DietFoodAiAsk(BaseModel):
    """自定义食物「问问 AI」：用户输入的食物名称或一段描述。"""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def _clean_question(cls, value: str) -> str:
        text = (value or "").strip()
        if not text:
            raise ValueError("请先输入食物名称或描述")
        return text


class DietFoodCustomUpdate(BaseModel):
    """用户自定义食物修改：只传需要改的字段。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    alias: str | None = Field(default=None, max_length=160)
    energy_kcal: float | None = Field(default=None, ge=0, le=1000)
    protein_g: float | None = Field(default=None, ge=0, le=100)
    fat_g: float | None = Field(default=None, ge=0, le=100)
    carb_g: float | None = Field(default=None, ge=0, le=100)
    fiber_g: float | None = Field(default=None, ge=0, le=100)
    sodium_mg: float | None = Field(default=None, ge=0, le=100000)
    serving_name: str | None = Field(default=None, max_length=32)
    serving_grams: float | None = Field(default=None, gt=0, le=5000)

    @model_validator(mode="after")
    def _validate(self):
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        if self.name is not None:
            self.name = _strip_required(self.name, "食物名称")
        if self.alias is not None:
            self.alias = self.alias.strip()
        if self.serving_name is not None:
            self.serving_name = self.serving_name.strip()
        has_name = bool(self.serving_name)
        has_grams = self.serving_grams is not None
        if has_name != has_grams:
            raise ValueError("常用份量名称与克数需同时填写")
        return self


class GoalActivityInput(BaseModel):
    """自动推荐的运动量输入（用户在确认卡选「自己填」时一次性提交，不落库）。"""

    model_config = ConfigDict(extra="forbid")

    strength_sessions: float = Field(ge=0, le=14)
    strength_minutes: float = Field(ge=0, le=300)
    aerobic_sessions: float = Field(ge=0, le=14)
    aerobic_minutes: float = Field(ge=0, le=300)

    @model_validator(mode="after")
    def _check_pairs(self):
        for prefix, label in (("strength", "抗阻"), ("aerobic", "有氧")):
            sessions = getattr(self, f"{prefix}_sessions")
            minutes = getattr(self, f"{prefix}_minutes")
            if sessions > 0 and not (5 <= minutes <= 300):
                raise ValueError(f"{label}训练有次数时单次时长需在 5~300 分钟")
            if sessions == 0 and minutes != 0:
                raise ValueError(f"{label}训练次数为 0 时时长需为 0")
        return self


class DietGoalBasicsUpdate(BaseModel):
    """自动推荐缺失的基础数据补全（必填四项不可跳过；体脂率可选）。"""

    model_config = ConfigDict(extra="forbid")

    gender: Literal["男", "女"] | None = None
    age: int | None = Field(default=None, ge=1, le=120)
    height_cm: float | None = Field(default=None, ge=80, le=250)
    weight_kg: float | None = Field(default=None, ge=20, le=300)
    body_fat_pct: float | None = Field(default=None, ge=3, le=60)

    @model_validator(mode="after")
    def _at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("至少填写一项")
        return self


class DietGoalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["auto", "manual"]
    activity_level: Literal["sedentary", "light", "moderate", "active", "very_active"] = "light"
    goal_type: Literal["lose", "maintain", "gain"] = "maintain"
    target_kcal: float | None = Field(default=None, ge=500, le=8000)
    protein_g: float | None = Field(default=None, ge=0, le=1000)
    fat_g: float | None = Field(default=None, ge=0, le=1000)
    carb_g: float | None = Field(default=None, ge=0, le=1000)
    activity: GoalActivityInput | None = None


SupplementUnit = Literal["mg", "g", "μg", "IU", "mL", "粒", "片", "袋", "勺"]


def _clean_supplement_name(value: str) -> str:
    cleaned = _strip_required(value, "名称")
    if len(cleaned) > 60:
        raise ValueError("名称不能超过 60 个字符")
    return cleaned


def _clean_supplement_amount(value: float) -> float:
    rounded = round(float(value), 2)
    if rounded <= 0:
        raise ValueError("剂量需大于 0")
    if abs(float(value) - rounded) > 1e-9:
        raise ValueError("剂量最多保留 2 位小数")
    if rounded > 100000:
        raise ValueError("剂量不能超过 100000")
    return rounded


class DietSupplementCreate(BaseModel):
    """新增每日营养素 / 补剂记录。"""

    model_config = ConfigDict(extra="forbid")

    record_date: date | None = None
    supplement_id: int | None = Field(default=None, gt=0)
    name: str = Field(min_length=1, max_length=60)
    amount: float = Field(gt=0, le=100000)
    unit: SupplementUnit = "mg"

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _clean_supplement_name(value)

    @field_validator("amount")
    @classmethod
    def _clean_amount(cls, value: float) -> float:
        return _clean_supplement_amount(value)


class DietSupplementUpdate(BaseModel):
    """编辑每日营养素 / 补剂记录（不改日期）。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    amount: float | None = Field(default=None, gt=0, le=100000)
    unit: SupplementUnit | None = None

    @model_validator(mode="after")
    def _at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        if self.name is not None:
            self.name = _clean_supplement_name(self.name)
        if self.amount is not None:
            self.amount = _clean_supplement_amount(self.amount)
        return self