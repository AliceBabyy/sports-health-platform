"""饮食目标：训练组合系数、步数活动系数与取整辅助。"""
from __future__ import annotations

import math

from app.modules.diet.constants import (
    ADDBACK_OPTIONS,
    CARDIO_LEVEL_COEFFICIENTS,
    DEFAULT_ADDBACK_BY_GOAL,
    DEFAULT_STEP_ACTIVITY_FACTOR,
    STEP_ACTIVITY_BANDS,
    STRENGTH_LEVEL_COEFFICIENTS,
    TRAINING_LEVEL_LABELS,
    TRAINING_LEVELS,
)


def round_half_up(value: float, digits: int = 0) -> int:
    factor = 10**digits
    return int(math.floor(float(value) * factor + 0.5))


def round10(value: float) -> int:
    return int(math.floor(float(value) / 10.0 + 0.5) * 10)


def normalize_level(value: str | None) -> str:
    return value if value in TRAINING_LEVELS else "none"


def normalize_addback(value: int | None, goal_type: str) -> int:
    if value in ADDBACK_OPTIONS:
        return int(value)
    return int(DEFAULT_ADDBACK_BY_GOAL.get(goal_type, 100))


def step_activity_factor(average_steps: int | None) -> tuple[float, str]:
    """按日常平均步数返回活动系数与区间说明；空值按默认 1.25。"""
    if average_steps is None:
        return DEFAULT_STEP_ACTIVITY_FACTOR, "未填步数，按默认 1.25"
    steps = max(int(average_steps), 0)
    for band in STEP_ACTIVITY_BANDS:
        lower = int(band["min"])
        upper = band["max"]
        if steps >= lower and (upper is None or steps <= int(upper)):
            return float(band["factor"]), str(band["label"])
    return DEFAULT_STEP_ACTIVITY_FACTOR, "未填步数，按默认 1.25"


def combo_coefficients(strength_level: str, cardio_level: str) -> tuple[float, float, float]:
    strength = normalize_level(strength_level)
    cardio = normalize_level(cardio_level)
    s_coeff = float(STRENGTH_LEVEL_COEFFICIENTS[strength])
    c_coeff = float(CARDIO_LEVEL_COEFFICIENTS[cardio])
    return s_coeff, c_coeff, round(s_coeff + c_coeff, 2)


def combo_label(strength_level: str, cardio_level: str) -> str:
    strength = normalize_level(strength_level)
    cardio = normalize_level(cardio_level)
    if strength == "none" and cardio == "none":
        return "休息日"
    parts: list[str] = []
    if strength != "none":
        parts.append(f"力量{TRAINING_LEVEL_LABELS[strength]}")
    if cardio != "none":
        parts.append(f"有氧{TRAINING_LEVEL_LABELS[cardio]}")
    return " + ".join(parts)


def exercise_summary(
    weight_kg: float,
    strength_level: str,
    cardio_level: str,
    addback_pct: int,
) -> dict:
    """按 16 种内置组合计算运动估算消耗与加回热量（均取整到 10 kcal）。"""
    strength = normalize_level(strength_level)
    cardio = normalize_level(cardio_level)
    s_coeff, c_coeff, total_coeff = combo_coefficients(strength, cardio)
    raw_exercise = float(weight_kg) * total_coeff
    exercise_kcal = round10(raw_exercise)
    addback_kcal = round10(exercise_kcal * (addback_pct / 100.0))
    return {
        "strength_level": strength,
        "cardio_level": cardio,
        "strength_label": TRAINING_LEVEL_LABELS[strength],
        "cardio_label": TRAINING_LEVEL_LABELS[cardio],
        "training_label": combo_label(strength, cardio),
        "strength_coeff": s_coeff,
        "cardio_coeff": c_coeff,
        "combo_coeff": total_coeff,
        "exercise_kcal": exercise_kcal,
        "addback_pct": int(addback_pct),
        "addback_kcal": addback_kcal,
        "extra_carb_g": round_half_up(addback_kcal / 4.0),
        "is_rest": strength == "none" and cardio == "none",
    }


def training_options() -> dict:
    """前端选择器使用的档位、系数、加回选项与步数区间。"""
    level_rows = []
    for level in TRAINING_LEVELS:
        level_rows.append(
            {
                "key": level,
                "label": TRAINING_LEVEL_LABELS[level],
                "strength_coeff": STRENGTH_LEVEL_COEFFICIENTS[level],
                "cardio_coeff": CARDIO_LEVEL_COEFFICIENTS[level],
            }
        )
    return {
        "levels": level_rows,
        "addback_options": list(ADDBACK_OPTIONS),
        "default_addback_by_goal": DEFAULT_ADDBACK_BY_GOAL,
        "step_default_factor": DEFAULT_STEP_ACTIVITY_FACTOR,
        "step_bands": [dict(band) for band in STEP_ACTIVITY_BANDS],
    }
