"""饮食模块常量：餐次、目标参数、份量与限制。"""

MEAL_ORDER: tuple[str, ...] = ("breakfast", "lunch", "dinner", "snack")
MEAL_LABELS: dict[str, str] = {
    "breakfast": "早餐",
    "lunch": "午餐",
    "dinner": "晚餐",
    "snack": "加餐",
}

SOURCE_SYSTEM = "cn_food_composition_v6"
SOURCE_CDC = "cn_food_composition_cdc"
SOURCE_MEXT = "jp_mext_2020"
SOURCE_USDA = "usda_fdc"
SOURCE_HK_CFS = "hk_cfs"
SOURCE_CUSTOM = "custom"
SOURCE_OFFICIAL = "official"

# 后导入的来源与既有系统食物同名时只保留先导入版本，避免重复条目
DEDUPE_BY_NAME_SOURCES = (SOURCE_CDC, SOURCE_MEXT, SOURCE_USDA, SOURCE_HK_CFS)

ALIAS_TYPES = ("english", "pinyin", "initials", "common")
ALIAS_LABELS: dict[str, str] = {
    "name": "名称",
    "english": "英文名",
    "pinyin": "拼音",
    "initials": "首字母",
    "common": "别名",
}

# 自动目标：活动系数 / 目标类型 / 活动水平中文标签
ACTIVITY_FACTORS: dict[str, float] = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.9,
}
ACTIVITY_LABELS: dict[str, str] = {
    "sedentary": "久坐少动",
    "light": "轻度活动（每周 1~3 次）",
    "moderate": "中度活动（每周 3~5 次）",
    "active": "较高活动（每周 6~7 次）",
    "very_active": "很高活动（体力工作/每天训练）",
}
GOAL_TYPE_LABELS: dict[str, str] = {
    "lose": "减脂",
    "maintain": "保持",
    "gain": "增重",
}

# 智能推荐口径（2026-12-28 训练组合版）：
# 休息日基础：BMR（体脂率 14 天内可用时 Katch-McArdle，否则 Mifflin-St Jeor）
#   × 日常步数活动系数（<4000 1.20 / 4000~7499 1.25 / 7500~9999 1.30 / ≥10000 1.35，未填 1.25），
#   再按目标类型调整（减脂 -400 / 保持 0 / 增重 +300，减脂套用安全下限）。
# 训练日：在休息日目标上叠加「体重 ×（力量档位系数 + 有氧档位系数）× 加回比例」，
#   力量 0/1.5/3.4/6.3 kcal/kg，有氧 0/1.9/4.2/7.8 kcal/kg（无/轻/中/高）；
#   加回比例默认减脂 50%、保持/增重 100%，可选 0/50/100%；加回热量主要加到碳水。
PROTEIN_PER_KG = 1.6
FAT_ENERGY_RATIO = 0.25
FAT_MIN_PER_KG = 0.6
LOSE_DEFICIT_KCAL = 400
GAIN_SURPLUS_KCAL = 300
KCAL_FLOOR_MALE = 1500
KCAL_FLOOR_FEMALE = 1200
BODY_FAT_FRESH_DAYS = 14
WEIGHT_FRESH_DAYS = 14
KATCH_MCARDLE_BASE = 370
KATCH_MCARDLE_PER_KG = 21.6

TRAINING_LEVELS: tuple[str, ...] = ("none", "light", "medium", "high")
TRAINING_LEVEL_LABELS: dict[str, str] = {
    "none": "无",
    "light": "轻",
    "medium": "中",
    "high": "高",
}
STRENGTH_LEVEL_COEFFICIENTS: dict[str, float] = {
    "none": 0.0,
    "light": 1.5,
    "medium": 3.4,
    "high": 6.3,
}
CARDIO_LEVEL_COEFFICIENTS: dict[str, float] = {
    "none": 0.0,
    "light": 1.9,
    "medium": 4.2,
    "high": 7.8,
}
ADDBACK_OPTIONS: tuple[int, ...] = (0, 50, 100)
DEFAULT_ADDBACK_BY_GOAL: dict[str, int] = {
    "lose": 50,
    "maintain": 100,
    "gain": 100,
}
STEP_ACTIVITY_BANDS: tuple[dict[str, float | int | str], ...] = (
    {"min": 0, "max": 3999, "factor": 1.20, "label": "少于 4000 步"},
    {"min": 4000, "max": 7499, "factor": 1.25, "label": "4000~7499 步"},
    {"min": 7500, "max": 9999, "factor": 1.30, "label": "7500~9999 步"},
    {"min": 10000, "max": None, "factor": 1.35, "label": "10000 步以上"},
)
DEFAULT_STEP_ACTIVITY_FACTOR = 1.25
AVERAGE_STEPS_MIN = 0
AVERAGE_STEPS_MAX = 100000

PER_100G_FIELDS = ("energy_kcal", "energy_kj", "protein_g", "fat_g", "carb_g", "fiber_g", "sodium_mg")
EXTRA_NUTRIENT_FIELDS = (
    "water",
    "cholesterol",
    "ash",
    "vitaminA",
    "carotene",
    "retinol",
    "thiamine",
    "riboflavin",
    "niacin",
    "vitaminC",
    "vitaminE",
    "calcium",
    "phosphorus",
    "potassium",
    "magnesium",
    "iron",
    "zinc",
    "selenium",
    "copper",
    "manganese",
)