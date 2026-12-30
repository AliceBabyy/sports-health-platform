"""健身动作库只读工具：按当前用户查询可见动作（官方动作 + 自己的自定义动作，不读取其他用户数据）。

动作库是结构化主数据，训练原理 / 动作讲解仍在内置知识库；制定或调整健身计划前，
先按目标部位和关键词查询动作库，优先从用户动作库中选动作、看要点与替代方案。
"""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from app.core.exceptions import AppError
from app.modules.training_library import service as library_service
from database import SessionLocal

DEFAULT_LIMIT = 20
MAX_LIMIT = 50
MAX_KEYWORD_CHARS = 60


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法查询健身动作库")
    return uid


@tool
async def get_training_library(
    keyword: str | None = None,
    body_part: str | None = None,
    category: str | None = None,
    movement_pattern: str | None = None,
    equipment: str | list[str] | None = None,
    include_disabled: bool = False,
    scope: str | None = None,
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """查询当前用户的健身动作库（官方动作 + 自己的自定义动作），返回动作名称、部位、主流程度、图片、启用/收藏状态与动作说明。

    什么时候用：
    - 制定、调整或讲解健身计划前，先按目标部位 / 关键词查询当前用户已启用的动作库，
      从库里选动作并参考要点、常见错误和替代方案，不要凭空编造用户库里没有的动作；
    - 用户问“我的动作库里有哪些练胸动作 / 有没有壶铃动作 / 某个动作怎么练”时；
    - 要修改、启停或删除动作前，先用本工具定位动作 id 并复述给用户确认。

    参数：
    - keyword：按动作名称、英文别名、目标肌群、器械或动作模式模糊匹配，可空；
    - body_part：限定部位，只能是 胸 / 背 / 肩 / 手臂 / 下肢 / 臀部 / 核心 / 全身 / 颈部；
    - category：限定分类，只能是 力量 / 热身/康复；
    - movement_pattern：限定动作模式，如 水平推 / 水平拉 / 膝主导 / 髋主导 / 核心 / 全身；
    - equipment：按器械类型或关键词过滤，可传单个字符串或字符串数组（多选）；标准类型如 自重 / 哑铃 / 杠铃 / 绳索 / 固定器械 / 弹力带 / 壶铃 / 史密斯机 等，多选时命中任意一个即返回，也支持任意器械关键词；
    - include_disabled：默认 false，只返回启用动作；用户要看已停用动作时传 true；
    - scope：视图范围，all（默认，全部动作）/ favorites（只看用户收藏的动作）/ mine（只看用户自建的自定义动作）；
    - limit：返回条数，默认 20，最多 50。

    返回 items[] 每项带 id、name、alias、category、popularity（官方动作常用程度标签，如 ★★★ 最主流）、
    popularity_code（3_star / 2_star / 1_star，用户自定义动作为空）、body_part、movement_pattern、
    target_muscles、equipment、steps、cues、common_mistakes、alternatives、notes、images、enabled、favorited、
    is_official（true 表示官方动作，只读，用户只能启用/停用或收藏）、editable。
    推荐动作时可优先考虑官方动作里的 3_star 最主流动作；动作库为空或筛选无结果时如实说明，不要编造动作。
    """
    uid = _user_id(config)
    text = (keyword or "").strip()
    if len(text) > MAX_KEYWORD_CHARS:
        return {"ok": False, "status": "invalid", "summary": f"keyword 最多 {MAX_KEYWORD_CHARS} 字"}
    if limit is None:
        limit = DEFAULT_LIMIT
    if limit < 1:
        return {"ok": False, "status": "invalid", "summary": "limit 需为正整数"}
    limit = min(limit, MAX_LIMIT)
    try:
        with SessionLocal() as db:
            data = library_service.list_items(
                db,
                uid,
                q=text,
                body_part=body_part or "",
                category=category or "",
                movement_pattern=movement_pattern or "",
                equipment=equipment or "",
                scope=(scope or "all").strip() or "all",
                enabled=None if include_disabled else True,
                page=1,
                page_size=limit,
            )
    except AppError as exc:
        status = {400: "invalid", 403: "forbidden", 404: "not_found"}.get(exc.status, "error")
        return {"ok": False, "status": status, "summary": exc.message}
    return {
        "ok": True,
        "count": len(data["list"]),
        "total": data["total"],
        "enabled_only": not include_disabled,
        "counts": data["counts"],
        "options": data["options"],
        "items": data["list"],
    }