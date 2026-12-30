from pydantic import BaseModel, ConfigDict, Field


class DictItemCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=128)
    parent_code: str | None = Field(default=None, max_length=64)
    sort_order: int = 0
    enabled: bool = True


class DictItemUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, max_length=64)
    label: str | None = Field(default=None, max_length=128)
    sort_order: int | None = None
    enabled: bool | None = None