"""健身训练 AI 导入：输出契约（解码期硬约束）、清洗、校验、落库。

输出模型只负责“约束形状与枚举”，业务真值约束（重量范围、条数上限等）留给
`json_import.validate_json_plans`，避免模型为了满足 schema 去编造数据。
"""
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.electronic_trainer.ai_import import ImportProfile
from app.modules.electronic_trainer.ai_normalize import (
    clean_str,
    pair_times,
    parse_date,
    to_int,
    to_number,
    to_weight_kg,
)
from app.modules.training import json_import


class AiTrainingGroupOut(BaseModel):
    """动作下的一行负荷：同一重量 / 组数 / 每组次数（2026-12-24 起一个动作可有多行）。"""
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    weight_kg: float | None = Field(default=None, description="重量，单位 kg")
    sets: int | None = Field(default=None, description="组数")
    reps: str | None = Field(default=None, description="每组次数，保留原始写法，如 10+8+6")

    @field_validator("reps", mode="before")
    @classmethod
    def _text(cls, value):
        return clean_str(value)

    @field_validator("weight_kg", mode="before")
    @classmethod
    def _weight(cls, value):
        return to_weight_kg(value)

    @field_validator("sets", mode="before")
    @classmethod
    def _sets(cls, value):
        return to_int(value)


class AiTrainingItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    exercise_name: str = Field(description="动作名称，如 杠铃卧推")
    groups: list[AiTrainingGroupOut] = Field(
        default_factory=list, description="该动作的负荷行：同一重量/组数/次数为一行，不同重量或次数另起一行"
    )
    remark: str | None = Field(default=None, description="该动作的一句话备注，只在用户明确提到时填写")

    @field_validator("exercise_name", mode="before")
    @classmethod
    def _name(cls, value):
        return clean_str(value) or ""

    @field_validator("remark", mode="before")
    @classmethod
    def _remark(cls, value):
        return clean_str(value)

    @field_validator("groups", mode="before")
    @classmethod
    def _groups(cls, value):
        return value or []


class AiTrainingPlanOut(BaseModel):
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    date: str = Field(description="训练日期，YYYY-MM-DD")
    start_time: str | None = Field(default=None, description="开始时刻 HH:MM；只知道一端时留空")
    end_time: str | None = Field(default=None, description="结束时刻 HH:MM；只知道一端时留空")
    remark: str | None = Field(default=None, description="用户对这次训练的简短描述")
    warm_up: str | None = Field(default=None, description="这次训练的热身动作，只在用户明确提到时填写")
    avg_heart_rate: int | None = Field(default=None, description="平均心率，bpm")
    max_heart_rate: int | None = Field(default=None, description="最大心率，bpm")
    calories: float | None = Field(default=None, description="消耗热量，kcal")
    items: list[AiTrainingItemOut] = Field(default_factory=list, description="这次训练做的动作列表")

    @field_validator("date", mode="before")
    @classmethod
    def _date(cls, value):
        return clean_str(value) or ""

    @field_validator("start_time", "end_time", "remark", "warm_up", mode="before")
    @classmethod
    def _text(cls, value):
        return clean_str(value)

    @field_validator("avg_heart_rate", "max_heart_rate", mode="before")
    @classmethod
    def _heart_rate(cls, value):
        return to_int(value)

    @field_validator("calories", mode="before")
    @classmethod
    def _calories(cls, value):
        return to_number(value)

    @field_validator("items", mode="before")
    @classmethod
    def _items(cls, value):
        return value or []


class AiTrainingOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plans: list[AiTrainingPlanOut] = Field(default_factory=list, description="训练记录数组")
    warnings: list[str] = Field(default_factory=list, description="需要提醒用户的问题，中文短句")

    @field_validator("plans", "warnings", mode="before")
    @classmethod
    def _lists(cls, value):
        return value or []


def _clean_reps(value) -> str | None:
    """每组次数保留原始组合写法，只去掉尾部单位（模型常带「次」）。"""
    text = clean_str(value, max_length=32)
    if text is None:
        return None
    return text[:-1] if text.endswith("次") and len(text) > 1 else text


def _clean_groups(item: dict) -> list[dict]:
    """动作负荷行：优先 groups 数组；模型退回平铺写法时按单行兼容。"""
    raw_groups = item.get("groups")
    if not isinstance(raw_groups, list):
        raw_groups = []
    groups: list[dict] = []
    for g in raw_groups:
        if not isinstance(g, dict):
            continue
        cleaned = {
            "weight_kg": to_weight_kg(g.get("weight_kg")),
            "sets": to_int(g.get("sets")),
            "reps": _clean_reps(g.get("reps")),
        }
        if cleaned["weight_kg"] is None and cleaned["sets"] is None and cleaned["reps"] is None:
            continue
        groups.append(cleaned)
    if not groups and any(item.get(k) is not None for k in ("weight_kg", "sets", "reps")):
        groups.append({
            "weight_kg": to_weight_kg(item.get("weight_kg")),
            "sets": to_int(item.get("sets")),
            "reps": _clean_reps(item.get("reps")),
        })
    return groups


def normalize(raw: dict, today: date) -> tuple[dict, list[str]]:
    warnings = [text for text in (clean_str(w) for w in (raw.get("warnings") or [])) if text]
    plans = raw.get("plans")
    if isinstance(plans, dict):
        plans = [plans]
    if not isinstance(plans, list):
        plans = []

    out: list[dict] = []
    for plan in plans:
        if not isinstance(plan, dict):
            continue
        day = parse_date(plan.get("date"), today)
        if day is None:
            day = today
            warnings.append("有一条记录没给出有效日期，已按今天处理")
        start, end = pair_times(day, plan.get("start_time"), plan.get("end_time"))
        if (plan.get("start_time") or plan.get("end_time")) and start is None:
            warnings.append("有一条记录的起止时间不完整，已不写入时间")

        items: list[dict] = []
        for item in plan.get("items") or []:
            if not isinstance(item, dict):
                continue
            name = clean_str(item.get("exercise_name"), max_length=128)
            if name is None:
                continue
            items.append({
                "exercise_name": name,
                "groups": _clean_groups(item),
                "remark": clean_str(item.get("remark"), max_length=255),
            })
        if not items:
            warnings.append("有一条记录没有可用的动作，已跳过")
            continue

        out.append({
            "date": day.isoformat(),
            "start_time": start,
            "end_time": end,
            "remark": clean_str(plan.get("remark"), max_length=255),
            "warm_up": clean_str(plan.get("warm_up"), max_length=255),
            "avg_heart_rate": to_int(plan.get("avg_heart_rate")),
            "max_heart_rate": to_int(plan.get("max_heart_rate")),
            "calories": to_number(plan.get("calories")),
            "items": items,
        })
    return {"plans": out}, warnings


def persist(db, user_id: int, plans: list) -> tuple[list[int], dict]:
    ids, items_imported = json_import.persist_valid_plans(db, user_id, plans)
    return ids, {"items_imported": items_imported}


PROFILE = ImportProfile(
    sport="training",
    prompt_id="sport_import_training.v5",
    key="plans",
    schema=AiTrainingOut,
    normalize=normalize,
    validate=json_import.validate_json_plans,
    persist=persist,
)
