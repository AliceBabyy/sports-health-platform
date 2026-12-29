"""饮食每日目标 AI 推荐配置：目标档位、热量调整、安全下限、PAL 规则参数。

所有算法参数集中在这里，业务逻辑只读取配置，不硬编码数值。
"""
from __future__ import annotations

# 四档目标类型
GOAL_TYPES: tuple[str, ...] = ("mild_lose", "standard_lose", "maintain", "gain")
GOAL_TYPE_LABELS: dict[str, str] = {
    "mild_lose": "温和减脂",
    "standard_lose": "标准减脂",
    "maintain": "维持",
    "gain": "增重",
}
# 兼容 diet_goals.goal_type 旧 CHECK 约束（lose/maintain/gain）
GOAL_TYPE_LEGACY: dict[str, str] = {
    "mild_lose": "lose",
    "standard_lose": "lose",
    "maintain": "maintain",
    "gain": "gain",
}

# 目标配置：训练日/休息日热量调整（kcal）与蛋白/脂肪系数（g/kg 体重）
GOAL_CONFIG: dict[str, dict] = {
    "mild_lose": {
        "train_offset": -250,
        "rest_offset": -400,
        "female": {"protein": 1.7, "fat": 0.8},
        "male": {"protein": 1.9, "fat": 0.7},
    },
    "standard_lose": {
        "train_offset": -350,
        "rest_offset": -500,
        "female": {"protein": 1.8, "fat": 0.7},
        "male": {"protein": 2.0, "fat": 0.6},
    },
    "maintain": {
        "train_offset": 50,
        "rest_offset": -50,
        "female": {"protein": 1.8, "fat": 0.8},
        "male": {"protein": 2.0, "fat": 0.7},
    },
    "gain": {
        "train_offset": 350,
        "rest_offset": 250,
        "female": {"protein": 2.0, "fat": 0.9},
        "male": {"protein": 2.2, "fat": 0.8},
    },
}

# 安全约束与宏量下限
CAL_FLOOR: dict[str, float] = {"女": 1200.0, "男": 1500.0}
MAX_DEFICIT_RATIO = 0.25
MAX_SURPLUS_RATIO = 0.20
PROTEIN_MIN_G_PER_KG = 1.2
FAT_MIN_G_PER_KG = 0.5
FAT_MIN_ENERGY_RATIO = 0.20
CARB_MIN_G = 50.0
BMI_LOSE_MIN = 18.5

# 基础数据合法范围
WEIGHT_RANGE = (20.0, 300.0)
HEIGHT_RANGE = (100.0, 250.0)
AGE_RANGE = (10, 120)
BODY_FAT_RANGE = (3.0, 60.0)

# BMR 公式系数
KATCH_BASE = 370.0
KATCH_PER_LBM_KG = 21.6

# PAL 规则参数
PAL_MIN = 1.15
PAL_MAX = 1.90
PAL_STEP = 0.05
PAL_DEFAULT_STEPS = 1.20

# 步数基准档（左闭右开）：(上限（不含）, 基准 PAL)
STEP_BASE_TABLE: tuple[tuple[int, float], ...] = (
    (1071, 1.15),
    (2857, 1.20),
    (4643, 1.25),
    (6429, 1.30),
    (8214, 1.35),
    (10000, 1.40),
    (11786, 1.45),
    (13571, 1.50),
)
STEP_BASE_MAX_PAL = 1.55

# 运动加成档位：次数档 / 周总时长（分钟）档，各取较高档
# 次数：0 次→0；1~2 次→0.05；3~4 次→0.10；>=5 次→0.15
# 周总时长：<60 分钟→0；60~119→0.05；120~239→0.10；>=240→0.15
SPORT_COUNT_TIERS: tuple[tuple[float, float], ...] = (
    (1, 0.05),
    (3, 0.10),
    (5, 0.15),
)
SPORT_MINUTES_TIERS: tuple[tuple[float, float], ...] = (
    (60, 0.05),
    (120, 0.10),
    (240, 0.15),
)

# 运动记录统计窗口与 LLM 微调边界
ACTIVITY_WINDOW_DAYS = 30
LLM_PAL_MAX_DEV = 0.10
LLM_PAL_TIMEOUT_SECONDS = 20.0
