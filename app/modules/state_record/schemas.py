"""状态记录 schemas：各记录项共用日期 / 类型 / 描述，评分按类型区分。

- 食欲（appetite）使用 `level`：五档单选键，可空；
- 情绪（mood）使用 `state`：四象限多选键数组，可空；
- 其余三类使用 `star`：0~5，可空（null 表示未评星，0 为明确最低分）。
"""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.state_record.models import (
    APPETITE_LEVEL_KEYS,
    MOOD_STATE_KEYS,
    STATE_TYPES,
    TYPE_APPETITE,
    TYPE_MOOD,
)


class StateRecordIn(BaseModel):
    """新增 / 编辑入参：type 定位落在哪张表；食欲传 level，情绪传 state，其余传 star。"""

    date: date
    type: Literal[tuple(STATE_TYPES)]  # type: ignore[valid-type]
    star: int | None = Field(default=None, ge=0, le=5)
    level: Literal[tuple(APPETITE_LEVEL_KEYS)] | None = None  # type: ignore[valid-type]
    state: list[Literal[tuple(MOOD_STATE_KEYS)]] | None = None  # type: ignore[valid-type]
    remark: str | None = Field(default=None, max_length=255)

    @field_validator("state")
    @classmethod
    def _normalize_state(cls, value):
        """去重保序；空数组按未选落库（与 null 同义）。"""
        if not value:
            return None
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _check_type_fields(self):
        if self.type == TYPE_MOOD:
            if self.star is not None:
                raise ValueError("情绪记录使用 state 多选，不再接受 star")
            if self.level is not None:
                raise ValueError("仅食欲记录支持 level")
        elif self.type == TYPE_APPETITE:
            if self.star is not None:
                raise ValueError("食欲记录使用 level 五档，不再接受 star")
            if self.state:
                raise ValueError("仅情绪记录支持 state")
        else:
            if self.level is not None:
                raise ValueError("仅食欲记录支持 level")
            if self.state:
                raise ValueError("仅情绪记录支持 state")
        return self


class StateBatchItem(BaseModel):
    id: int = Field(ge=1)
    type: Literal[tuple(STATE_TYPES)]  # type: ignore[valid-type]


class StateQuickViewIn(BaseModel):
    """快捷状态入口点开标记：类型限食欲/心情/肌肉疼痛，日期由前端传当天。"""
    type: str = Field(pattern=r"^(appetite|mood|myalgia)$")
    date: date


class StateBatchDeleteIn(BaseModel):
    """跨表批量删除：每条记录自带类型定位表。"""

    items: list[StateBatchItem] = Field(min_length=1, max_length=200)
