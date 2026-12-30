"""饮食每日目标 AI 推荐：算法（BMR / PAL 规则 / TDEE / 目标热量 / 三大营养素）、
近 30 天运动统计与可选 LLM 活动系数微调。

所有确定性计算均由本模块完成；LLM 只在 `llm_enhance=True` 时对 PAL 做 ±0.10 以内
的微调，异常/超时/越界会被校验拒绝并回退到规则值。
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.ai.models.registry import ModelConfigurationError
from app.ai.runtime.invoke import AIServiceError, invoke_structured
from app.core.sport_contract import SportStatus
from app.modules.body.models import BodyBasicRecord
from app.modules.dance.models import DanceRecord
from app.modules.diet.goal_config import (
    ACTIVITY_WINDOW_DAYS,
    AGE_RANGE,
    BODY_FAT_RANGE,
    CAL_FLOOR,
    CARB_MIN_G,
    FAT_MIN_ENERGY_RATIO,
    FAT_MIN_G_PER_KG,
    GOAL_CONFIG,
    GOAL_TYPE_LABELS,
    GOAL_TYPES,
    HEIGHT_RANGE,
    KATCH_BASE,
    KATCH_PER_LBM_KG,
    LLM_PAL_MAX_DEV,
    LLM_PAL_TIMEOUT_SECONDS,
    MAX_DEFICIT_RATIO,
    MAX_SURPLUS_RATIO,
    PAL_DEFAULT_STEPS,
    PAL_MAX,
    PAL_MIN,
    PAL_STEP,
    PROTEIN_MIN_G_PER_KG,
    SPORT_COUNT_TIERS,
    SPORT_MINUTES_TIERS,
    STEP_BASE_MAX_PAL,
    STEP_BASE_TABLE,
    WEIGHT_RANGE,
)
from app.modules.swim.models import SwimRecord
from app.modules.training.models import TrainingRecord

FEATURE_KEY = "diet.goal_pal"
PROMPT_ID = "diet_goal_pal.v1"
EXERCISE_MODES = ("A", "B", "C", "D")


class GoalInputError(ValueError):
    """推荐输入缺失或非法（服务层转 400）。"""


class GoalInfeasibleError(ValueError):
    """热量目标无法同时满足宏量营养素下限（服务层转 400）。"""


class PalAiOut(BaseModel):
    """LLM 结构化输出：只允许一个活动系数与简短理由。"""

    model_config = ConfigDict(extra="forbid")

    pal: float = Field(description="活动系数，1.15~1.90，步长 0.05，且与规则参考值偏差不超过 0.10")
    reason: str = Field(default="", description="一句话说明微调依据，不超过 60 字")


def round_half_up(value: float, digits: int = 1) -> float:
    quant = Decimal(1).scaleb(-digits)
    return float(Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP))


def today_local() -> date:
    return date.today()


# ---------------------------------------------------------------------------
# 数据读取：基础资料、身材记录、近 30 天运动统计
# ---------------------------------------------------------------------------

def _latest_body_value(db: Session, user_id: int, column) -> tuple[float | None, str | None]:
    row = (
        db.query(column, BodyBasicRecord.record_date)
        .filter(BodyBasicRecord.user_id == user_id, column.isnot(None))
        .order_by(BodyBasicRecord.record_date.desc())
        .first()
    )
    if row is None or row[0] is None:
        return None, None
    return float(row[0]), row[1].isoformat() if row[1] else None


def basic_context(db: Session, user) -> dict:
    """读取基础数据（每字段最近一条非空记录），并给出缺失项清单。"""
    gender = (user.gender or "").strip()
    if gender not in ("男", "女"):
        gender = None
    age = int(user.age) if user.age is not None and AGE_RANGE[0] <= int(user.age) <= AGE_RANGE[1] else None
    height, height_date = _latest_body_value(db, user.id, BodyBasicRecord.height_cm)
    weight, weight_date = _latest_body_value(db, user.id, BodyBasicRecord.weight_kg)
    body_fat, body_fat_date = _latest_body_value(db, user.id, BodyBasicRecord.body_fat_pct)

    if height is not None and not (HEIGHT_RANGE[0] <= height <= HEIGHT_RANGE[1]):
        height, height_date = None, None
    if weight is not None and not (WEIGHT_RANGE[0] <= weight <= WEIGHT_RANGE[1]):
        weight, weight_date = None, None

    body_fat_ignored = False
    body_fat_raw = body_fat
    if body_fat is not None and not (BODY_FAT_RANGE[0] <= body_fat <= BODY_FAT_RANGE[1]):
        body_fat_ignored = True
        body_fat = None

    missing = []
    if gender is None:
        missing.append({"key": "gender", "label": "性别", "kind": "select", "options": ["男", "女"]})
    if age is None:
        missing.append({"key": "age", "label": "年龄", "unit": "岁", "min": AGE_RANGE[0], "max": AGE_RANGE[1]})
    if height is None:
        missing.append({"key": "height_cm", "label": "身高", "unit": "cm", "min": HEIGHT_RANGE[0], "max": HEIGHT_RANGE[1]})
    if weight is None:
        missing.append({"key": "weight_kg", "label": "体重", "unit": "kg", "min": WEIGHT_RANGE[0], "max": WEIGHT_RANGE[1]})

    optional_missing = []
    if body_fat is None:
        item = {"key": "body_fat_pct", "label": "体脂率", "unit": "%", "min": BODY_FAT_RANGE[0], "max": BODY_FAT_RANGE[1]}
        if body_fat_ignored:
            item["ignored"] = True
            item["raw"] = round(body_fat_raw, 1)
        optional_missing.append(item)

    return {
        "gender": gender,
        "age": age,
        "height_cm": round(height, 1) if height is not None else None,
        "height_date": height_date,
        "weight_kg": round(weight, 1) if weight is not None else None,
        "weight_date": weight_date,
        "body_fat_pct": round(body_fat, 1) if body_fat is not None else None,
        "body_fat_date": body_fat_date,
        "body_fat_ignored": body_fat_ignored,
        "body_fat_raw": round(body_fat_raw, 1) if body_fat_raw is not None else None,
        "missing": missing,
        "optional_missing": optional_missing,
    }


def _record_minutes(duration_s, start_time, end_time) -> float | None:
    if duration_s is not None and float(duration_s) > 0:
        return float(duration_s) / 60.0
    if start_time is not None and end_time is not None and end_time > start_time:
        minutes = (end_time - start_time).total_seconds() / 60.0
        if minutes > 0:
            return minutes
    return None


def activity_stats(db: Session, user_id: int, today: date | None = None) -> dict:
    """近 30 天记录态运动统计（30 天含今天，周数 = 30/7）。"""
    today = today or today_local()
    window_start = today - timedelta(days=ACTIVITY_WINDOW_DAYS - 1)
    weeks = ACTIVITY_WINDOW_DAYS / 7.0

    def collect(models: tuple) -> tuple[list[float], set[date], int]:
        durations: list[float] = []
        dates: set[date] = set()
        count = 0
        for model in models:
            rows = (
                db.query(model.date, model.duration_s, model.start_time, model.end_time)
                .filter(
                    model.user_id == user_id,
                    model.status == SportStatus.RECORDED,
                    model.date >= window_start,
                    model.date <= today,
                )
                .all()
            )
            for row_date, duration_s, start_time, end_time in rows:
                count += 1
                if row_date is not None:
                    dates.add(row_date)
                minutes = _record_minutes(duration_s, start_time, end_time)
                if minutes is not None:
                    durations.append(minutes)
        return durations, dates, count

    s_durations, s_dates, s_count = collect((TrainingRecord,))
    a_durations, a_dates, a_count = collect((DanceRecord, SwimRecord))
    all_dates = s_dates | a_dates

    def group(durations: list[float], count: int, dates: set[date]) -> dict:
        avg_min = round_half_up(sum(durations) / len(durations), 1) if durations else 0.0
        return {
            "freq": round_half_up(count / weeks, 1) if count else 0.0,
            "minutes": avg_min,
            "record_count": count,
            "date_count": len(dates),
            "duration_count": len(durations),
        }

    training_days = round_half_up(len(all_dates) / weeks, 1) if all_dates else 0.0
    training_days = max(0.0, min(7.0, training_days))
    return {
        "window_start": window_start.isoformat(),
        "window_end": today.isoformat(),
        "window_days": ACTIVITY_WINDOW_DAYS,
        "has_records": bool(s_count or a_count),
        "strength": group(s_durations, s_count, s_dates),
        "aerobic": group(a_durations, a_count, a_dates),
        "training_days": training_days,
    }


def goal_ai_context(db: Session, user, today: date | None = None) -> dict:
    today = today or today_local()
    basic = basic_context(db, user)
    stats = activity_stats(db, user.id, today)
    return {
        "today": today.isoformat(),
        "basic": basic,
        "activity": stats,
    }


# ---------------------------------------------------------------------------
# 算法 A：BMR
# ---------------------------------------------------------------------------

def calc_bmr(gender: str, age: int, height_cm: float, weight_kg: float, body_fat_pct: float | None) -> dict:
    body_fat_ignored = False
    valid_bf = body_fat_pct is not None and BODY_FAT_RANGE[0] <= float(body_fat_pct) <= BODY_FAT_RANGE[1]
    if body_fat_pct is not None and not valid_bf:
        body_fat_ignored = True
    if valid_bf:
        lean_mass = weight_kg * (1.0 - float(body_fat_pct) / 100.0)
        bmr = KATCH_BASE + KATCH_PER_LBM_KG * lean_mass
        formula = "katch_mcardle"
    else:
        if gender == "男":
            bmr = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age + 5.0
        else:
            bmr = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age - 161.0
        formula = "mifflin"
    return {
        "bmr_kcal": round_half_up(bmr, 1),
        "bmr_exact": bmr,
        "bmr_formula": formula,
        "body_fat_ignored": body_fat_ignored,
    }


# ---------------------------------------------------------------------------
# 算法 B：PAL 规则
# ---------------------------------------------------------------------------

def round_pal(value: float) -> float:
    steps = Decimal(str(value / PAL_STEP)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return float(Decimal(str(steps)) * Decimal(str(PAL_STEP)))


def pal_is_valid(value: float | None) -> bool:
    if value is None:
        return False
    try:
        num = float(value)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(num) or num < PAL_MIN - 1e-9 or num > PAL_MAX + 1e-9:
        return False
    steps = num / PAL_STEP
    return abs(steps - round(steps)) < 1e-6


def step_base_pal(steps: int | None) -> tuple[float, bool]:
    if steps is None:
        return PAL_DEFAULT_STEPS, True
    for upper, pal in STEP_BASE_TABLE:
        if steps < upper:
            return pal, False
    return STEP_BASE_MAX_PAL, False


def _count_bonus(sessions: float) -> float:
    for threshold, bonus in sorted(SPORT_COUNT_TIERS, key=lambda item: item[0], reverse=True):
        if sessions >= threshold:
            return bonus
    return 0.0


def _minutes_bonus(weekly_minutes: float) -> float:
    for threshold, bonus in sorted(SPORT_MINUTES_TIERS, key=lambda item: item[0], reverse=True):
        if weekly_minutes >= threshold:
            return bonus
    return 0.0


def sport_bonus(sessions: float, minutes_per_session: float) -> float:
    sessions = max(0.0, float(sessions or 0))
    minutes = max(0.0, float(minutes_per_session or 0))
    if sessions <= 0:
        return 0.0
    return max(_count_bonus(sessions), _minutes_bonus(sessions * minutes))


def calc_pal_rule(
    steps: int | None,
    exercise_mode: str,
    strength_freq: float,
    strength_min: float,
    aerobic_freq: float,
    aerobic_min: float,
) -> dict:
    base, steps_estimated = step_base_pal(steps)
    if exercise_mode == "D":
        s_bonus = a_bonus = 0.0
    else:
        use_strength = exercise_mode in ("B", "C")
        use_aerobic = exercise_mode in ("A", "C")
        s_bonus = sport_bonus(strength_freq, strength_min) if use_strength else 0.0
        a_bonus = sport_bonus(aerobic_freq, aerobic_min) if use_aerobic else 0.0
    pal = round_pal(min(PAL_MAX, max(PAL_MIN, base + s_bonus + a_bonus)))
    return {
        "pal": pal,
        "steps_base": base,
        "strength_bonus": round(s_bonus, 2),
        "aerobic_bonus": round(a_bonus, 2),
        "steps_estimated": steps_estimated,
    }


# ---------------------------------------------------------------------------
# LLM 活动系数微调（可选）
# ---------------------------------------------------------------------------

def _pal_input_text(
    *,
    steps: int | None,
    steps_estimated: bool,
    exercise_mode: str,
    strength_freq: float,
    strength_min: float,
    aerobic_freq: float,
    aerobic_min: float,
    pal_rule: float,
    pal_detail: dict,
) -> str:
    def pair(freq: float, minutes: float) -> str:
        if freq <= 0:
            return "无"
        return f"每周 {round_half_up(freq, 1):g} 次，每次约 {round_half_up(minutes, 1):g} 分钟"

    lines = [
        "用户运动信息：",
        f"- 日均步数：{'未填写（按默认档估算）' if steps is None else str(int(steps))}",
        f"- 运动习惯选项：{exercise_mode}（A 有氧 / B 无氧 / C 都有 / D 无）",
        f"- 力量训练：{pair(strength_freq, strength_min)}" if exercise_mode in ("B", "C") else "- 力量训练：无",
        f"- 有氧训练：{pair(aerobic_freq, aerobic_min)}" if exercise_mode in ("A", "C") else "- 有氧训练：无",
        f"- 规则计算明细：步数基准 {pal_detail['steps_base']:.2f} + 力量加成 {pal_detail['strength_bonus']:.2f} + 有氧加成 {pal_detail['aerobic_bonus']:.2f}",
        f"- 规则参考活动系数：{pal_rule:.2f}",
        "",
        "请只根据上述信息在参考值 ±0.10 以内给出一个微调后的活动系数，并说明一句理由。",
    ]
    return "\n".join(lines)


def _invoke_pal_llm(input_text: str) -> PalAiOut:
    return invoke_structured(
        feature=FEATURE_KEY,
        prompt_id=PROMPT_ID,
        schema=PalAiOut,
        input_text=input_text,
        variables={},
        timeout=LLM_PAL_TIMEOUT_SECONDS,
    )


def try_llm_pal(pal_rule: float, input_text: str) -> tuple[float | None, str, str]:
    """返回 (pal, reason, fail_reason)。失败时 pal 为 None，由调用方回退规则值。"""
    last_reason = "AI 估算异常，已按规则值兜底"
    for attempt in range(2):
        try:
            out = _invoke_pal_llm(input_text)
        except ModelConfigurationError as exc:
            return None, "", f"AI 估算未配置，已按规则值兜底（{exc}）"
        except AIServiceError:
            last_reason = "AI 估算异常，已按规则值兜底"
            continue
        except Exception:
            last_reason = "AI 估算异常，已按规则值兜底"
            continue
        pal = getattr(out, "pal", None)
        reason = str(getattr(out, "reason", "") or "").strip()[:120]
        if pal_is_valid(pal) and abs(float(pal) - float(pal_rule)) <= LLM_PAL_MAX_DEV + 1e-9:
            return round_pal(float(pal)), reason, ""
    return None, "", last_reason


# ---------------------------------------------------------------------------
# 算法 C：TDEE 与单日目标热量
# ---------------------------------------------------------------------------

def calc_day_target(tdee: float, goal_type: str, day_key: str, gender: str) -> dict:
    cfg = GOAL_CONFIG[goal_type]
    offset = float(cfg[f"{day_key}_offset"])
    raw = tdee + offset
    adjusted = False
    notes: list[str] = []
    if offset < 0:
        floor = CAL_FLOOR[gender]
        min_allowed = max(floor, tdee * (1.0 - MAX_DEFICIT_RATIO))
        if raw < min_allowed:
            raw = min_allowed
            adjusted = True
            if min_allowed == floor and floor >= tdee * (1.0 - MAX_DEFICIT_RATIO):
                notes.append(f"热量低于安全下限，已按每日不低于 {int(floor)} kcal 调整")
            else:
                notes.append("热量缺口超过 25%，已按 TDEE 的 75% 调整")
    elif offset > 0 and goal_type == "gain":
        max_allowed = tdee * (1.0 + MAX_SURPLUS_RATIO)
        if raw > max_allowed:
            raw = max_allowed
            adjusted = True
            notes.append("增重盈余超过 20%，已按 TDEE 的 120% 调整")
    target = int(round_half_up(raw, 0))
    return {"target_kcal": target, "raw_kcal": round_half_up(raw, 1), "adjusted": adjusted, "notes": notes}


# ---------------------------------------------------------------------------
# 算法 D：三大营养素与校验
# ---------------------------------------------------------------------------

def calc_macros(target_kcal: int, weight_kg: float, goal_type: str, gender: str) -> dict:
    cfg = GOAL_CONFIG[goal_type]["female" if gender == "女" else "male"]
    p_raw = weight_kg * float(cfg["protein"])
    f_raw = weight_kg * float(cfg["fat"])
    p_floor = weight_kg * PROTEIN_MIN_G_PER_KG
    f_floor = max(weight_kg * FAT_MIN_G_PER_KG, target_kcal * FAT_MIN_ENERGY_RATIO / 9.0)

    notes: list[str] = []
    p = max(p_raw, p_floor)
    f = max(f_raw, f_floor)
    if p > p_raw + 1e-9:
        notes.append("蛋白质已按 1.2 g/kg 下限调整")
    if f > f_raw + 1e-9:
        notes.append("脂肪已按 0.5 g/kg 且不低于 20% 热量下限调整")

    def calc_c(protein: float, fat: float) -> float:
        return (target_kcal - 4.0 * protein - 9.0 * fat) / 4.0

    carb = calc_c(p, f)
    if carb < CARB_MIN_G:
        if f > f_floor + 1e-9:
            f = f_floor
            notes.append("碳水不足，已先降低脂肪至下限")
        carb = calc_c(p, f)
        if carb < CARB_MIN_G and p > p_floor + 1e-9:
            p = p_floor
            notes.append("碳水仍不足，已降低蛋白质至下限")
            carb = calc_c(p, f)
        if carb < CARB_MIN_G:
            raise GoalInfeasibleError("当前热量目标无法同时满足蛋白质、脂肪与碳水下限，请选择更温和的目标类型或调整身体数据")

    p_r = round_half_up(p, 1)
    f_r = round_half_up(f, 1)
    c_r = round_half_up(calc_c(p_r, f_r), 1)
    if c_r < 0:
        raise GoalInfeasibleError("当前热量目标无法同时满足蛋白质、脂肪与碳水下限，请选择更温和的目标类型或调整身体数据")
    for _ in range(10):
        diff = target_kcal - (4.0 * p_r + 9.0 * f_r + 4.0 * c_r)
        if abs(diff) <= 0.5:
            break
        c_r = round_half_up(c_r + diff / 4.0, 1)
    kcal_diff = round(target_kcal - (4.0 * p_r + 9.0 * f_r + 4.0 * c_r), 2)
    return {
        "target_kcal": int(target_kcal),
        "protein_g": p_r,
        "fat_g": f_r,
        "carb_g": c_r,
        "kcal_check_ok": abs(kcal_diff) <= 0.5,
        "kcal_diff": kcal_diff,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# 推荐总入口
# ---------------------------------------------------------------------------

def _validate_basic(data: dict) -> dict:
    gender = data.get("gender")
    if gender not in ("男", "女"):
        raise GoalInputError("请补充性别（男/女）")
    age = data.get("age")
    if age is None or not (AGE_RANGE[0] <= int(age) <= AGE_RANGE[1]):
        raise GoalInputError(f"请填写 {AGE_RANGE[0]}~{AGE_RANGE[1]} 岁的年龄")
    height = data.get("height_cm")
    if height is None or not (HEIGHT_RANGE[0] <= float(height) <= HEIGHT_RANGE[1]):
        raise GoalInputError(f"请填写 {int(HEIGHT_RANGE[0])}~{int(HEIGHT_RANGE[1])} cm 的身高")
    weight = data.get("weight_kg")
    if weight is None or not (WEIGHT_RANGE[0] <= float(weight) <= WEIGHT_RANGE[1]):
        raise GoalInputError(f"请填写 {int(WEIGHT_RANGE[0])}~{int(WEIGHT_RANGE[1])} kg 的体重")
    body_fat = data.get("body_fat_pct")
    if body_fat is not None:
        body_fat = float(body_fat)
        if not (0.0 <= body_fat <= 100.0):
            body_fat = None
    return {
        "gender": gender,
        "age": int(age),
        "height_cm": float(height),
        "weight_kg": float(weight),
        "body_fat_pct": body_fat,
    }


def compute_recommendation(data: dict) -> dict:
    """按最终设计计算推荐目标；不访问数据库、不写库（LLM 调用除外）。"""
    goal_type = data.get("goal_type")
    if goal_type not in GOAL_TYPES:
        raise GoalInputError("请选择有效的目标类型")
    exercise_mode = data.get("exercise_mode") or "D"
    if exercise_mode not in EXERCISE_MODES:
        raise GoalInputError("请选择有效的运动习惯")

    basic = _validate_basic(data)
    gender = basic["gender"]
    weight = basic["weight_kg"]
    height = basic["height_cm"]
    age = basic["age"]
    bmi = round_half_up(weight / ((height / 100.0) ** 2), 1)
    if bmi < 18.5 and goal_type in ("mild_lose", "standard_lose"):
        raise GoalInputError(f"BMI 偏低（{bmi}），不建议减脂，请选择维持或增重")

    bmr_info = calc_bmr(gender, age, height, weight, basic["body_fat_pct"])
    adjustments: list[str] = []
    if bmr_info["body_fat_ignored"]:
        adjustments.append("体脂率异常已忽略，基础代谢改用 Mifflin-St Jeor 公式")
    elif basic["body_fat_pct"] is None:
        adjustments.append("未提供体脂率，基础代谢按 Mifflin-St Jeor 公式计算")
    else:
        adjustments.append("基础代谢按 Katch-McArdle 公式计算")

    steps = data.get("steps")
    if steps is not None:
        steps = int(steps)
        if steps < 0 or steps > 100000:
            raise GoalInputError("日均步数需在 0~100000 之间")

    use_strength = exercise_mode in ("B", "C")
    use_aerobic = exercise_mode in ("A", "C")
    strength_freq = float(data.get("strength_freq") or 0) if use_strength else 0.0
    strength_min = float(data.get("strength_min") or 0) if use_strength else 0.0
    aerobic_freq = float(data.get("aerobic_freq") or 0) if use_aerobic else 0.0
    aerobic_min = float(data.get("aerobic_min") or 0) if use_aerobic else 0.0
    for label, freq, minutes in (("力量训练", strength_freq, strength_min), ("有氧训练", aerobic_freq, aerobic_min)):
        if freq < 0 or freq > 14:
            raise GoalInputError(f"{label}每周次数需在 0~14 之间")
        if minutes < 0 or minutes > 600:
            raise GoalInputError(f"{label}每次时长需在 0~600 分钟之间")
        if freq > 0 and minutes <= 0:
            raise GoalInputError(f"请填写{label}每次运动时长")

    pal_rule_info = calc_pal_rule(steps, exercise_mode, strength_freq, strength_min, aerobic_freq, aerobic_min)
    pal_rule = pal_rule_info["pal"]
    steps_estimated = pal_rule_info["steps_estimated"]

    pal = pal_rule
    pal_source = "rule"
    pal_fallback = False
    pal_llm_reason = ""
    llm_attempted = False

    accepted_pal = data.get("accepted_pal")
    if accepted_pal is not None:
        try:
            accepted_val = float(accepted_pal)
        except (TypeError, ValueError):
            accepted_val = None
        if accepted_val is not None and pal_is_valid(accepted_val) and abs(accepted_val - pal_rule) <= LLM_PAL_MAX_DEV + 1e-9:
            pal = round_pal(accepted_val)
            pal_source = "llm" if abs(pal - pal_rule) > 1e-9 else "rule"
    elif data.get("llm_enhance") and exercise_mode != "D":
        llm_attempted = True
        input_text = _pal_input_text(
            steps=steps,
            steps_estimated=steps_estimated,
            exercise_mode=exercise_mode,
            strength_freq=strength_freq,
            strength_min=strength_min,
            aerobic_freq=aerobic_freq,
            aerobic_min=aerobic_min,
            pal_rule=pal_rule,
            pal_detail=pal_rule_info,
        )
        llm_pal, llm_reason, fail_reason = try_llm_pal(pal_rule, input_text)
        if llm_pal is not None:
            pal = llm_pal
            pal_source = "llm" if abs(pal - pal_rule) > 1e-9 else "rule"
            pal_llm_reason = llm_reason
        else:
            pal_fallback = True
            pal_llm_reason = fail_reason
            adjustments.append(fail_reason)

    tdee = bmr_info["bmr_exact"] * pal
    tdee_rounded = round_half_up(tdee, 1)

    if steps_estimated:
        adjustments.append("步数未填写，活动系数按默认档 1.20 估算")

    has_exercise = exercise_mode != "D" and (strength_freq > 0 or aerobic_freq > 0)
    if exercise_mode != "D" and not has_exercise:
        adjustments.append("未填写有效运动频率，按不运动处理（不区分训练日/休息日）")

    if has_exercise:
        training_days = data.get("training_days")
        if training_days is None:
            derived = strength_freq + aerobic_freq
            training_days = round_half_up(derived, 1) if derived > 0 else 1.0
        else:
            try:
                training_days = float(training_days)
            except (TypeError, ValueError) as exc:
                raise GoalInputError("每周训练天数需在 1~7 之间") from exc
            if not (1.0 <= training_days <= 7.0):
                raise GoalInputError("每周训练天数需在 1~7 之间")
            training_days = round_half_up(training_days, 1)
        training_days = max(1.0, min(7.0, training_days))
        split = True
    else:
        training_days = 0
        split = False

    def build_target(day_key: str, day_label: str) -> dict:
        day_target = calc_day_target(tdee, goal_type, day_key, gender)
        for note in day_target["notes"]:
            adjustments.append(f"{day_label}：{note}")
        macros = calc_macros(day_target["target_kcal"], weight, goal_type, gender)
        for note in macros["notes"]:
            adjustments.append(f"{day_label}：{note}")
        return {
            "target_kcal": macros["target_kcal"],
            "protein_g": macros["protein_g"],
            "fat_g": macros["fat_g"],
            "carb_g": macros["carb_g"],
            "kcal_check_ok": macros["kcal_check_ok"],
            "kcal_diff": macros["kcal_diff"],
            "raw_kcal": day_target["raw_kcal"],
            "calorie_adjusted": day_target["adjusted"],
        }

    if split:
        training = build_target("train", "训练日")
        rest = build_target("rest", "休息日")
        weekly_avg = round_half_up(
            (training_days * training["target_kcal"] + (7 - training_days) * rest["target_kcal"]) / 7.0,
            1,
        )
    else:
        training = build_target("rest", "单套目标")
        rest = None
        weekly_avg = float(training["target_kcal"])

    meta = {
        "recommend_mode": "ai" if data.get("llm_enhance") else "smart",
        "bmr": bmr_info["bmr_kcal"],
        "bmr_formula": bmr_info["bmr_formula"],
        "tdee": tdee_rounded,
        "pal": pal,
        "pal_rule": pal_rule,
        "pal_source": pal_source,
        "pal_fallback": pal_fallback,
        "pal_llm_attempted": llm_attempted,
        "pal_llm_reason": pal_llm_reason,
        "pal_estimated": steps_estimated,
        "pal_detail": pal_rule_info,
        "steps": steps,
        "steps_estimated": steps_estimated,
        "exercise_mode": exercise_mode,
        "strength_freq": strength_freq,
        "strength_min": strength_min,
        "aerobic_freq": aerobic_freq,
        "aerobic_min": aerobic_min,
        "training_days": training_days,
        "body_fat_pct_used": basic["body_fat_pct"] if not bmr_info["body_fat_ignored"] else None,
        "body_fat_ignored": bmr_info["body_fat_ignored"],
        "adjustments": adjustments,
    }

    return {
        "goal_type": goal_type,
        "goal_type_label": GOAL_TYPE_LABELS[goal_type],
        "goal_subtype": goal_type,
        "recommend_mode": "ai" if data.get("llm_enhance") else "smart",
        "gender": gender,
        "age": age,
        "height_cm": round_half_up(height, 1),
        "weight_kg": round_half_up(weight, 1),
        "body_fat_pct": round_half_up(basic["body_fat_pct"], 1) if basic["body_fat_pct"] is not None else None,
        "bmi": bmi,
        "bmr_kcal": bmr_info["bmr_kcal"],
        "bmr_formula": bmr_info["bmr_formula"],
        "body_fat_ignored": bmr_info["body_fat_ignored"],
        "pal": pal,
        "pal_rule": pal_rule,
        "pal_source": pal_source,
        "pal_fallback": pal_fallback,
        "pal_estimated": steps_estimated,
        "pal_detail": pal_rule_info,
        "pal_reason": pal_llm_reason,
        "tdee_kcal": tdee_rounded,
        "training_days": training_days,
        "is_split": split,
        "weekly_avg_kcal": weekly_avg,
        "training": training,
        "rest": rest,
        "adjustments": adjustments,
        "meta": meta,
    }


def merge_basic_from_request(stored: dict, payload: dict) -> dict:
    """请求中显式提供的基础数据覆盖自动读取值（用于缺失补填/确认页修改）。"""
    merged = dict(stored)
    for key in ("gender", "age", "height_cm", "weight_kg", "body_fat_pct"):
        value = payload.get(key)
        if value is not None and value != "":
            merged[key] = value
    # 自动读取到异常体脂率且本次未重新填写时，保留异常值让算法显式忽略并回退 Mifflin
    if payload.get("body_fat_pct") is None and stored.get("body_fat_ignored") and stored.get("body_fat_raw") is not None:
        merged["body_fat_pct"] = stored["body_fat_raw"]
    return merged
