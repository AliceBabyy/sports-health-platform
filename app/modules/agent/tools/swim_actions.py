"""Agent 受控写工具：修改已有游泳计划（planned）。

边界由代码强制，不依赖提示词：
- user_id 从 RunnableConfig 注入，模型不可填、不可伪造；
- 只接受 planned 计划，不接受模型指定或改回 status，也不修改已完成记录；
- 按 swim_id + user_id 定位本人数据，越权或不存在一律 404；
- 修改字段复用游泳模块 `SwimRecordIn` 与 `service.update_record`，不新造落库通道；
- 备注 / 练习计划传空串清空，未传则保留原值；记录态字段不开放。
"""
from __future__ import annotations

from datetime import date as DateType

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.constants import SWIM_STROKE_LABELS, SWIM_STROKES, TR_STATUS_PLANNED
from app.core.exceptions import AppError
from app.modules.swim import service as swim_service
from app.modules.swim.models import SwimRecord
from app.modules.swim.schemas import SwimRecordIn
from database import SessionLocal

FIELD_LABELS = {
    "date": "日期",
    "distance_m": "目标距离",
    "duration_s": "目标时长",
    "main_stroke": "主泳姿",
    "practice_plan": "练习计划",
    "remark": "备注",
}

_STROKE_CN_TO_KEY = {label: key for key, label in SWIM_STROKE_LABELS.items()}


class UpdateSwimPlansIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    swim_id: int = Field(ge=1, description="要修改的游泳计划 id")
    date: DateType | None = Field(default=None, description="改到哪一天（YYYY-MM-DD）；不传则保留")
    distance_m: int | None = Field(default=None, ge=1, description="新的目标距离（米）；不传则保留")
    duration_min: int | None = Field(
        default=None, ge=0, le=1440,
        description="新的目标时长分钟数；与 duration_sec 可只传一个；都不传则保留",
    )
    duration_sec: int | None = Field(
        default=None, ge=0, le=59,
        description="新的目标时长秒数（0~59）；与 duration_min 可只传一个",
    )
    main_stroke: str | None = Field(
        default=None, max_length=16,
        description="新的主泳姿：自由泳/蛙泳/仰泳/蝶泳/混合或英文 key；传空串清空",
    )
    practice_plan: str | None = Field(
        default=None, max_length=2000,
        description="新的练习计划（可多行：热身、分组、技术、配速安排）；传空串清空，不传则保留",
    )
    remark: str | None = Field(
        default=None, max_length=255,
        description="新的简短备注；传空串清空，不传则保留",
    )


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法修改游泳计划")
    return int(uid)


def _text(value: str | None) -> str | None:
    return (value or "").strip() or None


def _stroke(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    key = _STROKE_CN_TO_KEY.get(text, text)
    if key not in SWIM_STROKES:
        raise AppError(400, "主泳姿应为：自由泳/蛙泳/仰泳/蝶泳/混合")
    return key


def _duration(row: SwimRecord, payload: UpdateSwimPlansIn) -> int | None:
    if payload.duration_min is None and payload.duration_sec is None:
        return row.duration_s
    total = (payload.duration_min or 0) * 60 + (payload.duration_sec or 0)
    return total if total > 0 else None


def update_swim_plans(db: Session, user_id: int, payload: UpdateSwimPlansIn) -> dict:
    """修改 planned 游泳计划：日期 / 目标距离 / 目标时长 / 主泳姿 / 练习计划 / 备注。"""
    row = (
        db.query(SwimRecord)
        .filter(SwimRecord.id == payload.swim_id, SwimRecord.user_id == user_id)
        .first()
    )
    if row is None:
        raise AppError(404, "游泳计划不存在")
    if row.status != TR_STATUS_PLANNED:
        raise AppError(400, "该条已是游泳记录，不能按计划修改")

    new_date = payload.date or row.date
    new_distance = payload.distance_m if payload.distance_m is not None else row.distance_m
    new_duration = _duration(row, payload)
    new_stroke = _stroke(payload.main_stroke) if payload.main_stroke is not None else row.main_stroke
    new_plan = _text(payload.practice_plan) if payload.practice_plan is not None else row.practice_plan
    new_remark = _text(payload.remark) if payload.remark is not None else row.remark

    changed: list[str] = []
    if new_date != row.date:
        changed.append("date")
    if new_distance != row.distance_m:
        changed.append("distance_m")
    if new_duration != row.duration_s:
        changed.append("duration_s")
    if new_stroke != row.main_stroke:
        changed.append("main_stroke")
    if new_plan != row.practice_plan:
        changed.append("practice_plan")
    if new_remark != row.remark:
        changed.append("remark")

    if not changed:
        return {
            "ok": True,
            "status": "no_change",
            "swim_id": row.id,
            "date": row.date.isoformat(),
            "changed": [],
            "summary": "提交的内容和现有游泳计划一致，没有重复写入。",
        }

    updated = swim_service.update_record(
        db, user_id, row.id,
        SwimRecordIn(
            date=new_date,
            status=TR_STATUS_PLANNED,
            distance_m=new_distance,
            duration_s=new_duration,
            main_stroke=new_stroke,
            practice_plan=new_plan,
            remark=new_remark,
            start_time=row.start_time,
            end_time=row.end_time,
            avg_heart_rate=row.avg_heart_rate,
            max_heart_rate=row.max_heart_rate,
            total_strokes=row.total_strokes,
            laps=row.laps,
            calories=row.calories,
            avg_stroke_rate=row.avg_stroke_rate,
        ),
    )
    labels = "、".join(FIELD_LABELS.get(field, field) for field in changed)
    return {
        "ok": True,
        "status": "updated",
        "swim_id": updated.id,
        "date": updated.date.isoformat(),
        "changed": changed,
        "summary": f"已修改 {updated.date.month} 月 {updated.date.day} 日的游泳计划：{labels}。",
    }


async def _update_swim_plans(
    swim_id: int,
    date: DateType | None = None,
    distance_m: int | None = None,
    duration_min: int | None = None,
    duration_sec: int | None = None,
    main_stroke: str | None = None,
    practice_plan: str | None = None,
    remark: str | None = None,
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = UpdateSwimPlansIn(
        swim_id=swim_id, date=date, distance_m=distance_m,
        duration_min=duration_min, duration_sec=duration_sec,
        main_stroke=main_stroke, practice_plan=practice_plan, remark=remark,
    )
    with SessionLocal() as db:
        return update_swim_plans(db, user_id, payload)


update_swim_plans_tool = StructuredTool.from_function(
    coroutine=_update_swim_plans,
    name="update_swim_plans",
    description=(
        "修改已有游泳计划（planned）的日期、目标距离、目标时长、主泳姿、练习计划或备注。"
        "先用 get_swim_records 定位 swim_id，向用户复述并确认后再调用；只传要改的字段。"
        "practice_plan 是练习计划，支持多行（热身、分组、技术、配速安排）；传空串清空，不传则保留。"
        "时长用 duration_min / duration_sec 传，工具自动换算为秒；未传则保留原目标时长。"
        "不能改状态，不能修改已完成的游泳记录；不传 user_id、status、表名或 SQL。"
        "内容与现有计划一致时返回 no_change。"
    ),
    args_schema=UpdateSwimPlansIn,
)
