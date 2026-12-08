"""游泳记录 schemas：配速/划频只读派生字段不接收前端提交。

2026-11 计划态字段化：status=planned 时仅目标距离必填，时长/主泳姿/起止时间均可空；
status=recorded 时需距离 + 时长（未填时长但填了起止时间时由 service 推导）；remark 计划/记录均可填。
2026-12-05 游泳时长精确到秒：表单提交 duration_min + duration_sec，由模型统一换算为 duration_s 落库；
start_time/end_time 保留兼容旧数据与导入派生，游泳页自本版起不再展示。
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SwimRecordIn(BaseModel):
    date: date
    start_time: datetime | None = None
    end_time: datetime | None = None
    status: Literal["planned", "recorded"] = "recorded"
    distance_m: int | None = Field(default=None, ge=1)
    # 时长统一落 duration_s（秒）；表单按「分钟 + 秒」提交，二者至少一项时覆盖 duration_s。
    duration_s: int | None = Field(default=None, ge=1)
    duration_min: int | None = Field(default=None, ge=0, le=1440)
    duration_sec: int | None = Field(default=None, ge=0, le=59)
    main_stroke: str | None = Field(default=None)  # 主泳姿（计划态必填，记录态可空）
    remark: str | None = Field(default=None, max_length=255)  # 备注
    practice_plan: str | None = Field(default=None, max_length=2000)  # 练习计划（可换行长文本）
    avg_heart_rate: int | None = Field(default=None, ge=1, le=300)
    max_heart_rate: int | None = Field(default=None, ge=1, le=300)
    total_strokes: int | None = Field(default=None, ge=0)
    laps: int | None = Field(default=None, ge=0)
    calories: Decimal | None = None
    avg_stroke_rate: float | None = Field(default=None, ge=0, le=200)  # 平均划频（记录态可手填，次/分）

    @model_validator(mode="after")
    def _compose_duration(self):
        """分钟 + 秒 → 总秒数；两项都没传时保留调用方直接给的 duration_s。"""
        if self.duration_min is not None or self.duration_sec is not None:
            total = (self.duration_min or 0) * 60 + (self.duration_sec or 0)
            self.duration_s = total if total > 0 else None
        return self



class SwimNoteIn(BaseModel):
    """游泳练后心得：自我评估星级 + 泳姿感悟 + 其他。"""
    rating: int | None = Field(default=None, ge=1, le=5)
    stroke_insight: str | None = Field(default=None)
    notes: str | None = Field(default=None)
