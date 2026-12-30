"""昨日饮食报告的结构化输出与接口入参。"""
from datetime import date as date_type

from pydantic import BaseModel, ConfigDict, Field


class MacroItem(BaseModel):
    """热量/三大营养素单项：只写状态与短评，摄入与目标数字由代码填充。"""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(description="固定四项之一：energy_kcal / protein_g / carb_g / fat_g")
    level: str = Field(description="达标 / 偏少 / 略高 / 偏高 / 偏低 / 无法判断")
    comment: str = Field(default="", description="针对昨天的一句话点评，≤30 字，不写摄入与目标数字")


class MacroBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[MacroItem] = Field(default_factory=list, description="必须且只能是 4 项宏量，顺序固定")


class NutrientItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="营养素名称，如 钙 / 维生素 C / 膳食纤维 / EPA+DHA")
    role: str = Field(default="", description="一句通俗作用介绍，≤24 字，只写基础生理功能")
    level: str = Field(description="充足 / 适中 / 偏少 / 略高 / 有摄入 / 未摄入 / 无法判断")
    amount_text: str = Field(default="", description="估算量文本，如 约 486 mg；没把握可留空只给定性词")
    note: str = Field(default="", description="针对昨天饮食的一句说明，≤40 字")
    confidence: str | None = Field(default=None, description="AI 估算项必填：high / medium / low；食物库核算项留 null")
    source: str = Field(description="library / ai / supplement / mixed")


class NutrientGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(description="essential / conditionally_essential / beneficial / other")
    verdict: str = Field(default="", description="组短结论，≤12 字，可空")
    summary: str = Field(default="", description="组总结，≤70 字，可空")
    items: list[NutrientItem] = Field(default_factory=list, description="按当天饮食自选 0~6 项，不固定清单、不凑数")


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(description="建议标题，≤14 字")
    detail: str = Field(description="具体做法，≤60 字")


class DietDailyReport(BaseModel):
    """模型结构化输出：总结 + 宏量状态 + 四个营养板块 + 点评建议 + 局限说明。"""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(description="≤50 字一句话总结，只讲热量、蛋白质、碳水、脂肪")
    macro: MacroBlock
    groups: list[NutrientGroup] = Field(default_factory=list, description="固定四个 key，顺序 essential / conditionally_essential / beneficial / other")
    highlights: list[str] = Field(default_factory=list, description="值得肯定 2~3 条，每条 ≤48 字")
    suggestions: list[Suggestion] = Field(default_factory=list, description="可以试试 2~4 条")
    caveats: list[str] = Field(default_factory=list, description="数据局限说明 1~3 条")


class DietReportRegenerateIn(BaseModel):
    """手动重新生成入参：默认昨天。"""

    model_config = ConfigDict(extra="forbid")

    date: date_type | None = None


class DietReportViewedIn(BaseModel):
    """标记已查看入参：默认昨天。"""

    model_config = ConfigDict(extra="forbid")

    date: date_type | None = None