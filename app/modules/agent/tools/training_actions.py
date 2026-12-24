"""Agent 受控写工具：健身计划新建 / 修改 / 删除与健身记录修改。

与只读工具（definitions.py）严格区分，边界由代码强制，不依赖提示词：
- user_id 从 RunnableConfig 注入，模型不可填、不可伪造；不暴露 user_id / status；
- 计划工具只写 planned，记录工具只改 recorded，不接受模型把记录改回计划；
- 新建计划可批量（plans[] 1~10 个），每个计划按日期 + 动作做防重复；
- 修改计划 / 记录只按 training_id 定位本人数据，越权或不存在一律 404；
- 修改动作明细是整体替换，复用训练模块 update_plan，不新造落库通道；
- 删除计划支持批量，只删 planned；任一条不是计划则整批不删，避免误删记录；
- 动作明细经 Pydantic 严格校验（extra=forbid），约束与训练模块 PlanItemIn 对齐。
"""
from __future__ import annotations

import re
from datetime import date as DateType
from datetime import datetime, time as TimeType

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.core.constants import TR_STATUS_PLANNED, TR_STATUS_RECORDED, today_local
from app.core.exceptions import AppError
from app.modules.training import service as training_service
from app.modules.training.models import TrainingRecord
from database import SessionLocal

TIME_RE = re.compile(r"^(\d{1,2})[:：](\d{1,2})(?:[:：](\d{1,2}))?$")

FIELD_LABELS = {
    "date": "日期",
    "remark": "备注",
    "warm_up": "热身动作",
    "items": "动作",
    "start_time": "开始时间",
    "end_time": "结束时间",
    "duration_s": "时长",
    "avg_heart_rate": "平均心率",
    "max_heart_rate": "最大心率",
    "calories": "热量",
}


class TrainingPlanGroupIn(BaseModel):
    """动作下的一行负荷（2026-12-24 起一个动作可多行，每行一组重量/组数/每组个数，均可空）。"""
    model_config = ConfigDict(extra="forbid")

    weight_kg: float | None = Field(default=None, allow_inf_nan=False, ge=0, le=1000,
                                    description="负重 kg，可空")
    sets: int | None = Field(default=None, ge=1, le=99, description="组数，可空")
    reps: str | None = Field(default=None, max_length=32,
                             description="每组次数，可空（如 8 或 8-10 或 10+8+6）")

    @property
    def is_empty(self) -> bool:
        return self.weight_kg is None and self.sets is None and not (self.reps or "").strip()


class TrainingPlanItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_name: str = Field(min_length=1, max_length=128, description="动作名称")
    groups: list[TrainingPlanGroupIn] = Field(
        default_factory=list, max_length=20,
        description="该动作的负荷行：同一重量/组数/次数为一行，不同重量或次数另起一行；徒手/拉伸可留空",
    )
    remark: str | None = Field(default=None, max_length=255,
                               description="该动作的一句话备注，可空")
    # 兼容旧写法：只传单行负荷时的平铺字段；groups 已有内容时忽略
    weight_kg: float | None = Field(default=None, allow_inf_nan=False, ge=0, le=1000,
                                    description="兼容旧写法，通常不传，请用 groups")
    sets: int | None = Field(default=None, ge=1, le=99, description="兼容旧写法，通常不传，请用 groups")
    reps: str | None = Field(default=None, max_length=32, description="兼容旧写法，通常不传，请用 groups")

    @model_validator(mode="after")
    def _fold_legacy_single_group(self):
        if not self.groups and (self.weight_kg is not None or self.sets is not None or self.reps):
            self.groups = [TrainingPlanGroupIn(weight_kg=self.weight_kg, sets=self.sets, reps=self.reps)]
        return self

    def effective_groups(self) -> list[TrainingPlanGroupIn]:
        return [g for g in self.groups if not g.is_empty]


class TrainingPlanCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: DateType | None = Field(
        default=None,
        description="计划日期（YYYY-MM-DD），仅在用户明确指定日期时填写；不传按今天",
    )
    remark: str | None = Field(default=None, max_length=255, description="计划备注，可空")
    warm_up: str | None = Field(default=None, max_length=255,
                                description="热身动作，可空（如 快走5分钟 + 肩袖激活2组）")
    items: list[TrainingPlanItemIn] = Field(min_length=1, max_length=30,
                                            description="这套计划的动作，至少 1 个")


class CreateTrainingPlansIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plans: list[TrainingPlanCreateIn] = Field(
        min_length=1, max_length=10,
        description="要新建的健身计划，1~10 个；只建一套就传 1 个元素",
    )


class UpdateTrainingPlansIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    training_id: int = Field(ge=1, description="要修改的健身计划 id")
    date: DateType | None = Field(default=None, description="改到哪一天（YYYY-MM-DD）")
    remark: str | None = Field(default=None, max_length=255,
                               description="新的备注；传空串清空，不传则保留")
    warm_up: str | None = Field(default=None, max_length=255,
                                description="新的热身动作；传空串清空，不传则保留")
    items: list[TrainingPlanItemIn] | None = Field(
        default=None, min_length=1, max_length=30,
        description="新的完整动作列表（整体替换）；不传则保留原动作",
    )


class DeleteTrainingPlansIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    training_ids: list[int] = Field(min_length=1, max_length=50,
                                    description="要删除的健身计划 id，1~50 个")


class UpdateTrainingRecordsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    training_id: int = Field(ge=1, description="要修改的健身记录 id")
    date: DateType | None = Field(default=None, description="改到哪一天（YYYY-MM-DD）")
    remark: str | None = Field(default=None, max_length=255,
                               description="新的备注；传空串清空，不传则保留")
    warm_up: str | None = Field(default=None, max_length=255,
                                description="新的热身动作；传空串清空，不传则保留")
    items: list[TrainingPlanItemIn] | None = Field(
        default=None, min_length=1, max_length=30,
        description="新的完整动作列表（整体替换）；不传则保留原动作",
    )
    start_time: str | None = Field(default=None, max_length=32,
                                   description="开始时间，HH:MM 或完整 ISO；传空串清空")
    end_time: str | None = Field(default=None, max_length=32,
                                 description="结束时间，HH:MM 或完整 ISO；传空串清空")
    duration_s: int | None = Field(default=None, ge=0, le=24 * 3600,
                                   description="训练时长（秒）；传空则按起止时间推导")
    avg_heart_rate: int | None = Field(default=None, ge=1, le=300, description="平均心率，可空")
    max_heart_rate: int | None = Field(default=None, ge=1, le=300, description="最大心率，可空")
    calories: float | None = Field(default=None, ge=0, allow_inf_nan=False,
                                   description="消耗热量 kcal，可空")


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法修改健身数据")
    return int(uid)


def _num(value) -> float | None:
    return round(float(value), 2) if value is not None else None


def _remark(value: str | None) -> str | None:
    return (value or "").strip() or None


def _group_signature(group) -> tuple:
    return (_num(group.weight_kg), group.sets, (group.reps or "").strip() or None)


def _item_signature(items) -> tuple:
    return tuple(
        (
            item.exercise_name,
            tuple(_group_signature(g) for g in item.effective_groups()),
            _remark(item.remark),
        )
        for item in items
    )


def _record_signature(plan: TrainingRecord) -> tuple:
    return tuple(
        (
            item.exercise_name,
            tuple(_group_signature(g) for g in item.groups),
            item.remark or None,
        )
        for item in plan.items
    )


def _current_items(plan: TrainingRecord) -> list[TrainingPlanItemIn]:
    """把现有动作复制成入参模型，避免整体替换时清空 ORM 列表影响遍历。"""
    return [
        TrainingPlanItemIn(
            exercise_name=item.exercise_name,
            groups=[
                TrainingPlanGroupIn(weight_kg=_num(g.weight_kg), sets=g.sets, reps=g.reps)
                for g in item.groups
            ],
            remark=item.remark,
        )
        for item in plan.items
    ]


def _find_duplicate(db: Session, user_id: int, plan_date: DateType,
                    items: list[TrainingPlanItemIn]) -> TrainingRecord | None:
    target = _item_signature(items)
    for plan in training_service.get_plans_by_date(db, user_id, plan_date):
        if plan.status != TR_STATUS_PLANNED:
            continue
        if _record_signature(plan) == target:
            return plan
    return None


def _date_label(plan_date: DateType) -> str:
    if plan_date == today_local():
        return "今天"
    return f"{plan_date.month} 月 {plan_date.day} 日"


def _date_list_label(dates: list[DateType]) -> str:
    labels = "、".join(_date_label(day) for day in dates[:3])
    if len(dates) > 3:
        labels += f" 等 {len(dates)} 天"
    return labels


def _labels(fields: list[str]) -> str:
    return "、".join(FIELD_LABELS.get(field, field) for field in fields)


def _parse_time(value: str | None, day: DateType) -> datetime | None:
    """HH:MM / 完整 ISO → datetime；空串表示清空。"""
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace(" ", "T"))
    except ValueError:
        pass
    match = TIME_RE.match(text)
    if match:
        try:
            return datetime.combine(day, TimeType(
                int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
            ))
        except ValueError:
            pass
    raise AppError(400, f"时间格式无法识别：{value}，请用 HH:MM 或完整 ISO")


# ---------- 新建健身计划 ----------

def create_training_plans(db: Session, user_id: int, payload: CreateTrainingPlansIn) -> dict:
    """批量新建 planned 计划：逐个按日期 + 动作防重复，复用 create_plan。"""
    created: list[dict] = []
    existing: list[dict] = []

    for plan_in in payload.plans:
        plan_date = plan_in.date or today_local()
        duplicate = _find_duplicate(db, user_id, plan_date, plan_in.items)
        if duplicate is not None:
            existing.append({
                "plan_id": duplicate.id,
                "date": plan_date.isoformat(),
                "item_count": len(plan_in.items),
            })
            continue

        plan = training_service.create_plan(
            db, user_id, plan_date, plan_in.items,
            remark=plan_in.remark,
            warm_up=plan_in.warm_up,
            status=TR_STATUS_PLANNED,
        )
        created.append({
            "plan_id": plan.id,
            "date": plan_date.isoformat(),
            "item_count": len(plan_in.items),
        })

    if created and not existing:
        if len(created) == 1:
            summary = (f"已新建 1 个健身计划（{_date_label(DateType.fromisoformat(created[0]['date']))}，"
                       f"{created[0]['item_count']} 个动作）。")
        else:
            dates = [DateType.fromisoformat(item["date"]) for item in created]
            summary = f"已新建 {len(created)} 个健身计划（{_date_list_label(dates)}）。"
        status = "created"
    elif created and existing:
        summary = (f"已新建 {len(created)} 个健身计划；另有 {len(existing)} 个同日期完全相同的计划"
                   "已存在，未重复添加。")
        status = "mixed"
    else:
        summary = "这些日期已有完全相同的健身计划，未重复添加。"
        status = "already_exists"

    return {
        "ok": True,
        "status": status,
        "created": created,
        "existing": existing,
        "created_ids": [item["plan_id"] for item in created],
        "existing_ids": [item["plan_id"] for item in existing],
        "plan_count": len(created),
        "item_count": sum(item["item_count"] for item in created),
        "summary": summary,
    }


# ---------- 修改健身计划 ----------

def update_training_plans(db: Session, user_id: int, payload: UpdateTrainingPlansIn) -> dict:
    """修改 planned 计划：只支持日期 / 备注 / 动作，动作整体替换。"""
    plan = training_service.get_plan_or_404(db, user_id, payload.training_id)
    if plan.status != TR_STATUS_PLANNED:
        raise AppError(400, "该条已是健身记录，请用 update_training_records 修改")

    new_date = payload.date or plan.date
    new_remark = _remark(payload.remark) if payload.remark is not None else plan.remark
    new_warm_up = _remark(payload.warm_up) if payload.warm_up is not None else plan.warm_up
    new_items = payload.items if payload.items is not None else _current_items(plan)

    changed: list[str] = []
    if new_date != plan.date:
        changed.append("date")
    if new_remark != plan.remark:
        changed.append("remark")
    if new_warm_up != plan.warm_up:
        changed.append("warm_up")
    if _item_signature(new_items) != _record_signature(plan):
        changed.append("items")

    if not changed:
        return {
            "ok": True,
            "status": "no_change",
            "training_id": plan.id,
            "date": plan.date.isoformat(),
            "changed": [],
            "summary": "提交的内容和现有计划一致，没有重复写入。",
        }

    updated = training_service.update_plan(
        db, user_id, plan.id, new_date, new_items, remark=new_remark,
        warm_up=new_warm_up,
        start_time=plan.start_time, end_time=plan.end_time, duration_s=plan.duration_s,
        avg_heart_rate=plan.avg_heart_rate, max_heart_rate=plan.max_heart_rate,
        calories=plan.calories,
    )
    return {
        "ok": True,
        "status": "updated",
        "training_id": updated.id,
        "date": updated.date.isoformat(),
        "changed": changed,
        "item_count": len(updated.items),
        "summary": f"已修改 {_date_label(updated.date)}的健身计划：{_labels(changed)}。",
    }


# ---------- 删除健身计划 ----------

def delete_training_plans(db: Session, user_id: int, payload: DeleteTrainingPlansIn) -> dict:
    """批量删除 planned 计划；任一条不存在或不是计划则整批不删。"""
    unique_ids = list(dict.fromkeys(payload.training_ids))
    rows = (
        db.query(TrainingRecord)
        .filter(TrainingRecord.user_id == user_id, TrainingRecord.id.in_(unique_ids))
        .all()
    )
    found = {row.id: row for row in rows}

    failed: list[dict] = []
    for training_id in unique_ids:
        row = found.get(training_id)
        if row is None:
            failed.append({"training_id": training_id, "reason": "not_found"})
        elif row.status != TR_STATUS_PLANNED:
            failed.append({"training_id": training_id, "reason": "not_planned"})

    if failed:
        return {
            "ok": False,
            "status": "invalid",
            "deleted": [],
            "failed": failed,
            "summary": "有记录不存在或已是健身记录，未删除任何计划；已完成的记录不能在这里删除。",
        }

    result = training_service.batch_delete_plans(db, user_id, unique_ids)
    deleted = result.get("deleted", [])
    return {
        "ok": True,
        "status": "deleted",
        "deleted": deleted,
        "failed": [],
        "summary": f"已删除 {len(deleted)} 个健身计划。",
    }


# ---------- 修改健身记录 ----------

def update_training_records(db: Session, user_id: int, payload: UpdateTrainingRecordsIn) -> dict:
    """修改 recorded 记录：日期 / 备注 / 动作 / 起止时间 / 时长 / 心率 / 热量。"""
    plan = training_service.get_plan_or_404(db, user_id, payload.training_id)
    if plan.status != TR_STATUS_RECORDED:
        raise AppError(400, "只有已完成的健身记录可以修改；计划请用 update_training_plans")

    new_date = payload.date or plan.date
    new_remark = _remark(payload.remark) if payload.remark is not None else plan.remark
    new_warm_up = _remark(payload.warm_up) if payload.warm_up is not None else plan.warm_up
    new_items = payload.items if payload.items is not None else _current_items(plan)
    new_start = _parse_time(payload.start_time, new_date) if payload.start_time is not None else plan.start_time
    new_end = _parse_time(payload.end_time, new_date) if payload.end_time is not None else plan.end_time
    if new_start is not None and new_end is not None and new_end <= new_start:
        raise AppError(400, "结束时间必须晚于开始时间")

    if payload.duration_s is not None:
        new_duration = payload.duration_s
    elif new_start != plan.start_time or new_end != plan.end_time:
        new_duration = None  # 改了起止时间且没手填时长 → 交给 service 按起止推导
    else:
        new_duration = plan.duration_s

    new_avg_hr = payload.avg_heart_rate if payload.avg_heart_rate is not None else plan.avg_heart_rate
    new_max_hr = payload.max_heart_rate if payload.max_heart_rate is not None else plan.max_heart_rate
    new_calories = payload.calories if payload.calories is not None else _num(plan.calories)

    changed: list[str] = []
    if new_date != plan.date:
        changed.append("date")
    if new_remark != plan.remark:
        changed.append("remark")
    if new_warm_up != plan.warm_up:
        changed.append("warm_up")
    if _item_signature(new_items) != _record_signature(plan):
        changed.append("items")
    if new_start != plan.start_time:
        changed.append("start_time")
    if new_end != plan.end_time:
        changed.append("end_time")
    if new_duration != plan.duration_s:
        changed.append("duration_s")
    if new_avg_hr != plan.avg_heart_rate:
        changed.append("avg_heart_rate")
    if new_max_hr != plan.max_heart_rate:
        changed.append("max_heart_rate")
    if _num(new_calories) != _num(plan.calories):
        changed.append("calories")

    if not changed:
        return {
            "ok": True,
            "status": "no_change",
            "training_id": plan.id,
            "date": plan.date.isoformat(),
            "changed": [],
            "summary": "提交的内容和现有记录一致，没有重复写入。",
        }

    updated = training_service.update_plan(
        db, user_id, plan.id, new_date, new_items, remark=new_remark,
        warm_up=new_warm_up,
        start_time=new_start, end_time=new_end, duration_s=new_duration,
        avg_heart_rate=new_avg_hr, max_heart_rate=new_max_hr, calories=new_calories,
    )
    return {
        "ok": True,
        "status": "updated",
        "training_id": updated.id,
        "date": updated.date.isoformat(),
        "changed": changed,
        "item_count": len(updated.items),
        "duration_s": updated.duration_s,
        "summary": f"已修改 {_date_label(updated.date)}的健身记录：{_labels(changed)}。",
    }


# ---------- 工具包装 ----------

async def _create_training_plans(
    plans: list[TrainingPlanCreateIn],
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = CreateTrainingPlansIn(plans=plans)
    with SessionLocal() as db:
        return create_training_plans(db, user_id, payload)


async def _update_training_plans(
    training_id: int,
    date: DateType | None = None,
    remark: str | None = None,
    warm_up: str | None = None,
    items: list[TrainingPlanItemIn] | None = None,
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = UpdateTrainingPlansIn(
        training_id=training_id, date=date, remark=remark, warm_up=warm_up, items=items
    )
    with SessionLocal() as db:
        return update_training_plans(db, user_id, payload)


async def _delete_training_plans(
    training_ids: list[int],
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = DeleteTrainingPlansIn(training_ids=training_ids)
    with SessionLocal() as db:
        return delete_training_plans(db, user_id, payload)


async def _update_training_records(
    training_id: int,
    date: DateType | None = None,
    remark: str | None = None,
    warm_up: str | None = None,
    items: list[TrainingPlanItemIn] | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    duration_s: int | None = None,
    avg_heart_rate: int | None = None,
    max_heart_rate: int | None = None,
    calories: float | None = None,
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = UpdateTrainingRecordsIn(
        training_id=training_id, date=date, remark=remark, warm_up=warm_up, items=items,
        start_time=start_time, end_time=end_time, duration_s=duration_s,
        avg_heart_rate=avg_heart_rate, max_heart_rate=max_heart_rate, calories=calories,
    )
    with SessionLocal() as db:
        return update_training_records(db, user_id, payload)


create_training_plans_tool = StructuredTool.from_function(
    coroutine=_create_training_plans,
    name="create_training_plans",
    description=(
        "新建一个或多个健身计划（planned）。仅在用户明确确认保存后调用；"
        "plans 传 1~10 个计划，只建一套就传 1 个。每个计划含 items（1~30 个动作，至少 1 个）、"
        "可选 date（YYYY-MM-DD，默认今天）、remark 和 warm_up（热身动作）；每个动作的 groups 是负荷行数组"
        "（每行 weight_kg / sets / reps，可多行，也可留空），并带一句 remark（动作备注）。"
        "同一日期已有完全相同的计划会返回 already_exists，不重复添加。"
        "不要传 status、user_id、表名或 SQL；计划相关字段以外的心率、热量、起止时间不要传。"
    ),
    args_schema=CreateTrainingPlansIn,
)

update_training_plans_tool = StructuredTool.from_function(
    coroutine=_update_training_plans,
    name="update_training_plans",
    description=(
        "修改已有健身计划（planned）的日期、备注、热身动作或动作明细。"
        "先用 get_fitness_records 定位 training_id，向用户复述并确认后再调用；只传要改的字段。"
        "items 是完整动作列表，会整体替换，必须先读取现有动作再合并修改；不传 items 则保留原动作。"
        "每个动作的 groups 负荷行与 remark 也要原样带上，未传会清空该动作的负荷行/备注。"
        "已是健身记录请用 update_training_records；不传 status、user_id 或记录态字段。"
        "内容与现有计划一致时返回 no_change。"
    ),
    args_schema=UpdateTrainingPlansIn,
)

delete_training_plans_tool = StructuredTool.from_function(
    coroutine=_delete_training_plans,
    name="delete_training_plans",
    description=(
        "删除已有健身计划（planned），training_ids 支持 1~50 个。"
        "删除不可恢复，必须先向用户复述要删的计划并取得明确确认；只删计划，不删已完成的健身记录。"
        "任一条不存在或已是记录时整批不删并返回 invalid；删除成功返回 deleted。"
    ),
    args_schema=DeleteTrainingPlansIn,
)

update_training_records_tool = StructuredTool.from_function(
    coroutine=_update_training_records,
    name="update_training_records",
    description=(
        "修改已有健身记录（recorded）的日期、备注、热身动作、动作、起止时间、时长、心率或热量。"
        "先用 get_fitness_records 定位 training_id，向用户复述并确认后再调用；只传要改的字段。"
        "items 是完整动作列表，会整体替换，必须先读取现有动作再合并修改；不传 items 则保留原动作。"
        "每个动作的 groups 负荷行与 remark 也要原样带上，未传会清空该动作的负荷行/备注。"
        "起止时间用 HH:MM 或完整 ISO；改了起止时间又没传 duration_s 时按起止推导时长。"
        "不能改状态，计划请用 update_training_plans；新建记录仍用 import_sport_records。"
        "内容与现有记录一致时返回 no_change。"
    ),
    args_schema=UpdateTrainingRecordsIn,
)
