"""健身动作库受控写工具：新建、修改（含启停）与删除当前用户自己的动作。

边界由代码强制，不依赖提示词：
- user_id 只从 RunnableConfig 注入，模型不可填、不可伪造；
- 所有查询与写入带当前 user_id 过滤，不能改其他用户的动作；
- 入参由 Pydantic 严格校验（extra=forbid），不接受 user_id、source、表名或 SQL；
- 删除是物理删除且不可恢复，先在工具说明和提示词中要求先用读工具定位、复述并取得用户确认；
- 名称在同一用户内唯一，重名返回 invalid（409 的友好结果）。
"""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.exceptions import AppError
from app.modules.training_library import service as library_service
from app.modules.training_library.schemas import TrainingLibraryCreate, TrainingLibraryUpdate
from database import SessionLocal


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法操作健身动作库")
    return uid


def _error(exc: AppError) -> dict:
    status = {400: "invalid", 403: "forbidden", 404: "not_found", 409: "conflict"}.get(
        exc.status, "error"
    )
    return {"ok": False, "status": status, "summary": exc.message}


class UpdateTrainingLibraryItemIn(TrainingLibraryUpdate):
    """修改动作入参：item_id + 至少一个可改字段；不接受 user_id / source / 时间字段。"""

    model_config = ConfigDict(extra="forbid")

    item_id: int = Field(ge=1, description="要修改的动作 id，先用 get_training_library 定位")

    @model_validator(mode="after")
    def _require_editable_change(self) -> "UpdateTrainingLibraryItemIn":
        fields = set(self.model_fields_set) - {"item_id"}
        if not fields:
            raise ValueError("除 item_id 外至少提供一个要修改的字段")
        for field in fields:
            if getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class DeleteTrainingLibraryItemIn(BaseModel):
    """删除动作入参：只接受当前用户自己的动作 id。"""

    model_config = ConfigDict(extra="forbid")

    item_id: int = Field(ge=1, description="要删除的动作 id，先用 get_training_library 定位")


async def _create_training_library_item(
    name: str,
    body_part: str,
    alias: str = "",
    category: str = "力量",
    movement_pattern: str = "",
    target_muscles: str = "",
    equipment: str = "",
    steps: str = "",
    cues: str = "",
    common_mistakes: str = "",
    alternatives: str = "",
    notes: str = "",
    enabled: bool = True,
    config: RunnableConfig = None,
) -> dict:
    uid = _user_id(config)
    try:
        payload = TrainingLibraryCreate(
            name=name,
            alias=alias,
            category=category,
            body_part=body_part,
            movement_pattern=movement_pattern,
            target_muscles=target_muscles,
            equipment=equipment,
            steps=steps,
            cues=cues,
            common_mistakes=common_mistakes,
            alternatives=alternatives,
            notes=notes,
            enabled=enabled,
        )
        with SessionLocal() as db:
            item = library_service.create_item(db, uid, payload, source="ai")
    except AppError as exc:
        return _error(exc)
    except ValueError as exc:
        return {"ok": False, "status": "invalid", "summary": str(exc)}
    return {
        "ok": True,
        "status": "created",
        "item_id": item["id"],
        "item": item,
        "summary": f"已新建动作《{item['name']}》（{item['body_part']}）。",
    }


create_training_library_item_tool = StructuredTool.from_function(
    coroutine=_create_training_library_item,
    name="create_training_library_item",
    description=(
        "在当前用户的「我的自定义动作」中新建一个动作。只在用户明确要求把某个动作加入自己的动作库时调用；"
        "先用 get_training_library 检查是否已有同名动作，避免重复。"
        "name 和 body_part 必填；category 为 力量 / 拉伸与灵活性（默认 力量）；movement_pattern 可空；"
        "按用户给出的内容填写 alias / target_muscles / equipment / steps / cues / common_mistakes / "
        "alternatives / notes，缺失的不要编造；enabled 默认 true。"
        "不要传 user_id、source、表名或 SQL；返回 status=created 才表示保存成功。"
    ),
    args_schema=TrainingLibraryCreate,
)


async def _update_training_library_item(
    item_id: int,
    name: str | None = None,
    alias: str | None = None,
    category: str | None = None,
    body_part: str | None = None,
    movement_pattern: str | None = None,
    target_muscles: str | None = None,
    equipment: str | None = None,
    steps: str | None = None,
    cues: str | None = None,
    common_mistakes: str | None = None,
    alternatives: str | None = None,
    notes: str | None = None,
    enabled: bool | None = None,
    favorited: bool | None = None,
    config: RunnableConfig = None,
) -> dict:
    uid = _user_id(config)
    fields = {
        key: value
        for key, value in {
            "name": name,
            "alias": alias,
            "category": category,
            "body_part": body_part,
            "movement_pattern": movement_pattern,
            "target_muscles": target_muscles,
            "equipment": equipment,
            "steps": steps,
            "cues": cues,
            "common_mistakes": common_mistakes,
            "alternatives": alternatives,
            "notes": notes,
            "enabled": enabled,
            "favorited": favorited,
        }.items()
        if value is not None
    }
    try:
        payload = TrainingLibraryUpdate(**fields)
        with SessionLocal() as db:
            item = library_service.update_item(db, uid, item_id, payload)
    except AppError as exc:
        return _error(exc)
    except ValueError as exc:
        return {"ok": False, "status": "invalid", "summary": str(exc)}
    changed = sorted(fields.keys())
    if changed == ["enabled"]:
        label = "已启用" if fields.get("enabled") is True else "已停用"
        summary = f"{label}动作《{item['name']}》。"
    elif changed == ["favorited"]:
        label = "已收藏" if fields.get("favorited") is True else "已取消收藏"
        summary = f"{label}动作《{item['name']}》。"
    else:
        summary = f"已修改动作《{item['name']}》。"
    return {
        "ok": True,
        "status": "updated",
        "item_id": item["id"],
        "changed": changed,
        "item": item,
        "summary": summary,
    }


update_training_library_item_tool = StructuredTool.from_function(
    coroutine=_update_training_library_item,
    name="update_training_library_item",
    description=(
        "修改当前用户健身动作库中的已有动作、收藏它，或启用 / 停用它。"
        "先用 get_training_library 定位 item_id，向用户复述要改的内容并确认后再调用；只传需要改的字段，"
        "未传字段保持原值；传空串可清空可空文本字段；enabled=false 停用、enabled=true 启用；"
        "favorited=true 收藏、favorited=false 取消收藏。官方动作（is_official=true）内容只读，"
        "只能修改 enabled 或 favorited；改官方动作其他字段会返回 forbidden。"
        "不要传 user_id、source、表名或 SQL；重名会返回 conflict，不覆盖已有动作。"
    ),
    args_schema=UpdateTrainingLibraryItemIn,
)


async def _delete_training_library_item(item_id: int, config: RunnableConfig = None) -> dict:
    uid = _user_id(config)
    try:
        with SessionLocal() as db:
            current = library_service.get_item(db, uid, item_id)
            library_service.delete_item(db, uid, item_id)
    except AppError as exc:
        return _error(exc)
    return {
        "ok": True,
        "status": "deleted",
        "item_id": item_id,
        "summary": f"已删除动作《{current['name']}》。",
    }


delete_training_library_item_tool = StructuredTool.from_function(
    coroutine=_delete_training_library_item,
    name="delete_training_library_item",
    description=(
        "删除当前用户自建的「我的自定义动作」，删除后不可恢复。官方动作不可删除（返回 forbidden）。"
        "先用 get_training_library 定位 item_id，向用户复述动作名称并取得明确确认后再调用；"
        "只删除动作库条目，不影响已有训练计划或记录里的动作名称。"
        "不要传 user_id 或表名；返回 status=deleted 才表示删除成功。"
    ),
    args_schema=DeleteTrainingLibraryItemIn,
)