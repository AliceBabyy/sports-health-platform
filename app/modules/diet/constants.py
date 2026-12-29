"""饮食模块常量：餐次、份量与限制。"""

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