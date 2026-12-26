"""饮食自定义食物「问问 AI」：单次结构化调用，估算每 100g 营养与常用份量字段。

只返回自定义食物表单现有字段，不落库、不进入会话；用户确认后由前端回填表单，再走原有保存流程。
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.models.registry import ModelConfigurationError
from app.ai.runtime.invoke import AIServiceError, invoke_structured
from app.core.exceptions import AppError
from app.modules.diet.schemas import DietFoodCustomCreate

FEATURE_KEY = "diet.food_ai"
PROMPT_ID = "diet_food_ai.v1"
QUESTION_MAX_CHARS = 500


class AiCustomFoodOut(BaseModel):
    """解码期宽松约束：模型给出的数值先原样接住，再由 normalize 收敛到表单合法范围。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", description="食物名称，简洁中文名；完全不是食物时留空字符串")
    alias: str | None = Field(default=None, description="常见别名或俗称，没有就留空")
    energy_kcal: float | None = Field(default=None, description="每 100 克可食部热量 kcal")
    protein_g: float | None = Field(default=None, description="每 100 克蛋白质 g")
    fat_g: float | None = Field(default=None, description="每 100 克脂肪 g")
    carb_g: float | None = Field(default=None, description="每 100 克碳水化合物 g")
    fiber_g: float | None = Field(default=None, description="每 100 克膳食纤维 g，可空")
    sodium_mg: float | None = Field(default=None, description="每 100 克钠 mg，可空")
    serving_name: str | None = Field(default=None, description="常用份量名称，如 1 碗；没有就留空")
    serving_grams: float | None = Field(default=None, description="该份量对应克数 g；没有就留空")


def _round1(value: float, low: float, high: float) -> float:
    return round(min(max(float(value), low), high), 1)


def normalize(raw: AiCustomFoodOut | dict) -> dict:
    """把模型输出收敛成自定义食物表单字段；无法识别为食物时抛 400。"""
    data = raw.model_dump() if isinstance(raw, AiCustomFoodOut) else dict(raw or {})
    name = str(data.get("name") or "").strip()[:120]
    if not name:
        raise AppError(400, "没能识别出食物信息，请换个说法再试")

    def pick(key: str, low: float, high: float) -> float | None:
        value = data.get(key)
        if value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if number != number:  # NaN
            return None
        return _round1(number, low, high)

    protein = pick("protein_g", 0.0, 100.0)
    fat = pick("fat_g", 0.0, 100.0)
    carb = pick("carb_g", 0.0, 100.0)
    energy = pick("energy_kcal", 0.0, 1000.0)
    if energy is None:
        if protein is None and fat is None and carb is None:
            raise AppError(400, "没能识别出食物的营养信息，请补充描述后再试")
        energy = round((protein or 0) * 4 + (carb or 0) * 4 + (fat or 0) *9, 1)

    serving_name = str(data.get("serving_name") or "").strip()[:32]
    serving_grams = pick("serving_grams", 0.1, 5000.0)
    if not serving_name or serving_grams is None:
        serving_name = ""
        serving_grams = None

    payload = {
        "name": name,
        "alias": str(data.get("alias") or "").strip()[:160],
        "energy_kcal": energy,
        "protein_g": protein if protein is not None else 0.0,
        "fat_g": fat if fat is not None else 0.0,
        "carb_g": carb if carb is not None else 0.0,
        "fiber_g": pick("fiber_g", 0.0, 100.0),
        "sodium_mg": pick("sodium_mg", 0.0, 100000.0),
        "serving_name": serving_name,
        "serving_grams": serving_grams,
    }
    try:
        return DietFoodCustomCreate(**payload).model_dump()
    except ValidationError as exc:
        raise AppError(400, "识别结果不完整，请补充描述后再试") from exc


def estimate_food(question: str) -> dict:
    """单次 LLM 调用：用户问题 + 固定提示词 → 结构化字段 → 收敛为表单字段。"""
    text = (question or "").strip()
    if not text:
        raise AppError(400, "请先输入食物名称或描述")
    if len(text) > QUESTION_MAX_CHARS:
        raise AppError(400, f"描述请控制在 {QUESTION_MAX_CHARS} 字以内")
    try:
        raw = invoke_structured(
            feature=FEATURE_KEY,
            prompt_id=PROMPT_ID,
            schema=AiCustomFoodOut,
            input_text=text,
            variables={},
        )
    except AIServiceError as exc:
        raise AppError(502, f"AI 估算失败：{exc}") from exc
    except ModelConfigurationError as exc:
        raise AppError(503, f"AI 估算未配置：{exc}") from exc
    return normalize(raw)