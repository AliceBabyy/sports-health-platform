"""饮食目标与饮食记录只读工具。

- 身份只从 RunnableConfig.configurable.user_id 注入，模型不能传 user_id。
- 只读当前用户的数据，复用饮食模块的目标/记录口径，不接受 SQL、表名或列名。
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.diet.constants import MEAL_LABELS, MEAL_ORDER
from app.modules.diet.models import DietRecord
from app.modules.diet.service import _record_dict, goal_info
from database import SessionLocal

MEAL_TYPE = Literal["all", "breakfast", "lunch", "dinner", "snack"]


def _user_id(config: RunnableConfig) -> int:
    uid = config.get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法查询个人数据")
    return uid


def _resolve_range(
    start_date: date | None,
    end_date: date | None,
    days_back: int | None,
    today: date,
) -> tuple[date | None, date | None]:
    """统一解析范围：都不传 = 全部历史；days_back = 最近 N 天（含今天）。"""
    if days_back is not None:
        if days_back < 1:
            raise AppError(400, "days_back 需为正整数")
        return today - timedelta(days=days_back - 1), today
    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise AppError(400, "start_date 不能晚于 end_date")
        return start_date, end_date
    if start_date is not None or end_date is not None:
        raise AppError(400, "请同时提供 start_date 与 end_date，或改用 days_back")
    return None, None


@tool
async def get_diet_goal(
    target_date: date | None = None,
    config: RunnableConfig = None,
) -> dict:
    """读取当前用户的饮食目标设定，以及指定日期实际生效的热量与三大营养素目标。

    什么时候用：
    - 用户问“我的饮食目标是什么 / 每天该吃多少热量和蛋白质 / 训练日和休息日目标一样吗”；
    - 评价最近吃得够不够、离目标差多少、要不要调整目标前，先看当前目标与指定日期生效标准。

    参数：
    - target_date：可选，YYYY-MM-DD，默认今天；用于判断该日期生效的是训练日还是休息日标准。

    返回：
    - date（查询日期）、has_goal（是否已设置目标）、saved（保存的目标结构，null 表示尚未设置）、
      effective/current_target（该日期实际生效的四项目标）、is_split（是否分训练日/休息日）、
      day_type（该日期生效标准）、default_day_type、note（口径说明）。
    - saved 中 mode=auto 为智能推荐目标、manual 为手动设置；is_split=true 时 training/rest 分别为
      训练日/休息日目标，否则目标只在 training 字段中给出。
    """
    uid = _user_id(config)
    with SessionLocal() as db:
        user = db.get(User, uid)
        if user is None:
            raise AppError(404, "用户不存在")
        data = goal_info(db, user, target_date)
    data["has_goal"] = bool(data.get("saved"))
    data["note"] = (
        "saved 为页面保存的目标结构（null 表示尚未设置饮食目标）；"
        "is_split=true 时 training/rest 分别为训练日/休息日目标；"
        "effective 与 current_target 为该日期实际生效的四项目标；"
        "day_type 为该日期生效标准（training/rest），default_day_type 为默认标准。"
    )
    return data


@tool
async def get_diet_records(
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    meal_type: MEAL_TYPE = "all",
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """读取当前用户的饮食记录，并按日期汇总热量与营养摄入。

    什么时候用：
    - 用户问“今天/最近吃了什么”“最近一周饮食情况”“每餐热量和蛋白质多少”“离目标差多少”等；
    - 饮食记录每次进食一条，不代表每天必须吃满三餐，未记录不等于没吃；没有记录的日期不补造数据。

    范围（都可选）：
    - days_back：最近 N 天（含今天）；或 start_date + end_date（YYYY-MM-DD，含两端）；
    - 都不传：取全部历史记录；用户明确要某段区间时才按区间取，不要默认拉全量。
    - meal_type：all（默认）/ breakfast / lunch / dinner / snack。
    - limit：可选，只要最近 N 条记录时传；按日期倒序、同日按最新记录优先。

    返回：
    - records[]：饮食记录明细（food_name、amount_g、unit_name、unit_count、energy_kcal、protein_g、
      fat_g、carb_g、fiber_g、sodium_mg、meal_type、meal_label、note 等），数值是记录时按食物库折算的快照；
    - days[]：按日期倒序的每日汇总，含 record_count、intake（当日热量/蛋白/脂肪/碳水/纤维/钠合计）与
      meals（按早/午/晚/加餐分组的条数与热量/三大营养素合计）；
    - total（范围内总条数）、count（本次返回条数）、range、meal_type、limit、meal_labels、note。
    - 仅包含饮食记录，不含补剂/营养素剂量记录（diet_supplement_records）；需对比目标时配合 get_diet_goal。
    """
    uid = _user_id(config)
    if meal_type not in ("all", *MEAL_ORDER):
        raise AppError(400, "meal_type 不合法")
    if limit is not None and limit < 1:
        raise AppError(400, "limit 需为正整数")
    today = date.today()
    start, end = _resolve_range(start_date, end_date, days_back, today)

    with SessionLocal() as db:
        q = db.query(DietRecord).filter(DietRecord.user_id == uid)
        if start is not None:
            q = q.filter(DietRecord.record_date >= start)
        if end is not None:
            q = q.filter(DietRecord.record_date <= end)
        if meal_type != "all":
            q = q.filter(DietRecord.meal_type == meal_type)
        total = q.count()
        q = q.order_by(DietRecord.record_date.desc(), DietRecord.id.desc())
        if limit is not None:
            q = q.limit(limit)
        records = [_record_dict(row) for row in q.all()]

    macro_keys = ("energy_kcal", "protein_g", "fat_g", "carb_g")
    extra_keys = ("fiber_g", "sodium_mg")
    days_map: dict[str, dict] = {}
    for rec in records:
        day_key = rec["record_date"]
        day = days_map.get(day_key)
        if day is None:
            day = {
                "date": day_key,
                "record_count": 0,
                "intake": {key: 0.0 for key in (*macro_keys, *extra_keys)},
                "meals": {
                    meal: {"record_count": 0, **{key: 0.0 for key in macro_keys}}
                    for meal in MEAL_ORDER
                },
            }
            days_map[day_key] = day
        day["record_count"] += 1
        for key in macro_keys:
            value = float(rec.get(key) or 0)
            day["intake"][key] += value
            day["meals"][rec["meal_type"]][key] += value
        for key in extra_keys:
            day["intake"][key] += float(rec.get(key) or 0)
        day["meals"][rec["meal_type"]]["record_count"] += 1

    days = []
    for day in days_map.values():
        day["intake"] = {key: round(value, 1) for key, value in day["intake"].items()}
        for meal in day["meals"].values():
            for key in macro_keys:
                meal[key] = round(meal[key], 1)
        days.append(day)

    return {
        "range": {
            "start_date": start.isoformat() if start else None,
            "end_date": end.isoformat() if end else None,
            "days_back": days_back,
        },
        "meal_type": meal_type,
        "limit": limit,
        "total": total,
        "count": len(records),
        "meal_labels": dict(MEAL_LABELS),
        "records": records,
        "days": days,
        "note": (
            "仅饮食记录，不含补剂记录；records 为逐条明细，days 为按日期倒序的摄入汇总；"
            "未记录的日期或餐次不代表没吃，fiber_g/sodium_mg 为空的记录按 0 累计。"
        ),
    }