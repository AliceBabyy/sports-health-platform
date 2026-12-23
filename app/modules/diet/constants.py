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

# 自动目标口径（写进 docs/ARCHITECTURE.md）：Mifflin-St Jeor + 活动系数；
# 减脂 = TDEE - 400（不低于 1200/1500 kcal 下限，若下限高于 TDEE 则取 TDEE）；
# 增重 = TDEE + 300；蛋白质 1.6 g/kg 体重，脂肪 25% 热量，剩余给碳水。
PROTEIN_PER_KG = 1.6
FAT_ENERGY_RATIO = 0.25
LOSE_DEFICIT_KCAL = 400
GAIN_SURPLUS_KCAL = 300
KCAL_FLOOR_MALE = 1500
KCAL_FLOOR_FEMALE = 1200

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