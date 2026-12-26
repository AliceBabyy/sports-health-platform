"""内置知识库工具：检索知识块与按块续读（只读静态知识，不读取用户数据）。

知识库范围由角色/通用对话的 ``knowledge_grants`` 决定，运行时经 ``RunnableConfig`` 的
``configurable.knowledge_kb_keys`` 注入（None=全部启用库、列表=显式白名单、缺省=无权限），
模型不能通过参数扩大范围；``kb_key`` 参数只能在已授权范围内进一步收窄。
"""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.config import get_stream_writer

from app.core.exceptions import AppError
from app.modules.knowledge import search as knowledge_search
from config import settings
from database import SessionLocal

MAX_QUERY_CHARS = 300
MAX_CHUNK_IDS = 10


def _emit_thinking(content: str) -> None:
    """通过 LangGraph custom 流推送一条思考阶段提示；单测直接调用工具时静默跳过。"""
    text = (content or "").strip()
    if not text:
        return
    try:
        get_stream_writer()({"type": "thinking", "content": text})
    except Exception:
        pass


def _fail(payload: dict) -> dict:
    _emit_thinking(f"知识库检索未执行：{payload.get('summary') or '未知原因'}")
    return payload


def _searching_text(names: list[str]) -> str:
    if len(names) == 1:
        return f"正在检索知识库：{names[0]}"
    return f"正在检索知识库：{'、'.join(names)}（共 {len(names)} 个）"


def _searched_text(result: dict, names: list[str]) -> str:
    if not result.get("ok", True):
        return f"知识库检索未完成：{result.get('summary') or '未知原因'}"
    counts: dict[str, int] = {}
    for chunk in result.get("chunks") or []:
        name = chunk.get("kb_name") or chunk.get("kb_key") or "未知知识库"
        counts[name] = counts.get(name, 0) + 1
    if counts:
        detail = "、".join(f"{name} {count} 块" for name, count in counts.items())
        return f"已检索知识库：{detail}，正在整理结论"
    if names:
        return f"已检索知识库：{'、'.join(names)}（未命中内容），正在整理结论"
    return "已检索知识库：当前没有可用的知识库，正在整理结论"


def kb_scope_from_config(config: RunnableConfig | None) -> list[str] | None:
    """读取本轮可检索的 kb_key 白名单：None=全部启用库；缺省按无权限处理（失败关闭）。"""
    configurable = (config or {}).get("configurable", {}) or {}
    if "knowledge_kb_keys" not in configurable:
        return []
    raw = configurable.get("knowledge_kb_keys")
    if raw is None:
        return None
    return [str(item) for item in raw]


def _error(exc: AppError) -> dict:
    status = {400: "invalid", 403: "forbidden", 404: "not_found"}.get(exc.status, "error")
    return {"ok": False, "status": status, "summary": exc.message}


def _disabled() -> dict:
    return {"ok": False, "status": "disabled", "summary": "内置知识库检索未启用"}


def _normalise_kb_key(kb_key: str | None) -> str | None:
    value = (kb_key or "").strip().lower()
    return value or None


@tool
async def search_knowledge(
    query: str,
    limit: int | None = None,
    kb_key: str | None = None,
    config: RunnableConfig = None,
) -> dict:
    """检索平台内置知识库，返回最相关的文档片段（只读静态知识，不读取用户数据）。

    什么时候用：用户问健身原理、训练动作要点与常见错误、增肌减脂常识、营养与恢复、
    男女力量训练差异等通用知识，或需要给训练/饮食建议补充依据时，优先检索平台知识库，
    再结合结果回答；用户个人记录仍用对应的数据工具查询。

    参数：
    - query：具体主题或用户问题，如“渐进超负荷怎么安排”“卧推肩胛怎么稳定”“女性力量训练和男性有什么差异”；
    - limit：返回块数，默认 4，最多 10；
    - kb_key：可选，限定单个知识库（只能填可用能力清单里当前角色已授权的 kb_key）；不传则在已授权的全部知识库中检索。

    返回 chunks[] 每块带 kb_key / kb_name / document_title / heading_path / source / text / chunk_id；
    关键词优先、向量补位。块被截断、或需要相邻段落 / 某个小标题整节时，用 chunk_id 或
    document_id + ordinal / heading 调 get_knowledge_chunks；不要凭记忆补全没返回的内容。
    检索为空（mode=empty）或返回 forbidden 时如实说明知识库没有找到，不要假装检索过。
    """
    if not bool(getattr(settings, "knowledge_rag_enabled", True)):
        return _fail(_disabled())
    keyword = (query or "").strip()
    if not keyword:
        return _fail({"ok": False, "status": "invalid", "summary": "query 不能为空"})
    if len(keyword) > MAX_QUERY_CHARS:
        return _fail({"ok": False, "status": "invalid", "summary": f"query 最多 {MAX_QUERY_CHARS} 字"})
    scope = kb_scope_from_config(config)
    kb = _normalise_kb_key(kb_key)
    if kb and scope is not None and kb not in scope:
        return _fail({"ok": False, "status": "forbidden", "summary": f"当前角色未授权该知识库：{kb}"})
    try:
        with SessionLocal() as db:
            names = [base.name for base in knowledge_search.scope_bases(db, scope, kb_key=kb)]
            _emit_thinking(
                _searching_text(names) if names else "正在检索知识库：当前没有可用的知识库"
            )
            result = knowledge_search.search(
                db, keyword, kb_keys=scope, kb_key=kb, limit=limit,
            )
            _emit_thinking(_searched_text(result, names))
            return result
    except AppError as exc:
        return _fail(_error(exc))


@tool
async def get_knowledge_chunks(
    chunk_ids: list[int] | None = None,
    kb_key: str | None = None,
    document_id: int | None = None,
    heading: str | None = None,
    ordinal: int | None = None,
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """读取内置知识库的知识块：按块号精确取，或按文档 + 标题 / 序号取上下文（只读）。

    什么时候用：search_knowledge 返回的块被截断、需要相邻段落或同一文档里更完整的说明时。

    参数：
    - chunk_ids：search_knowledge 返回的 chunk_id，一次最多 10 个；
    - document_id + ordinal：取该文档指定块及前后各 1 块；
    - document_id + heading：取该文档标题路径包含这段文字的所有块（如“卧推”或“常见错误”）；
    - document_id：只给文档 ID 时按顺序返回该文档前 limit 块；
    - kb_key：可选，限定单个知识库（只能填可用能力清单里已授权的 kb_key）；
    - limit：返回块数，默认 4、最多 10（传 chunk_ids 时自动至少返回所传块数，最多 10）。

    chunk_id 只在当前索引版本内有效，知识库文档重建后需重新检索。
    """
    if not bool(getattr(settings, "knowledge_rag_enabled", True)):
        return _disabled()
    scope = kb_scope_from_config(config)
    kb = _normalise_kb_key(kb_key)
    if kb and scope is not None and kb not in scope:
        return {"ok": False, "status": "forbidden", "summary": f"当前角色未授权该知识库：{kb}"}
    heading_text = (heading or "").strip()
    if ordinal is not None and document_id is None:
        return {"ok": False, "status": "invalid", "summary": "按 ordinal 取相邻块时必须传 document_id"}
    if heading_text and document_id is None:
        return {"ok": False, "status": "invalid", "summary": "按 heading 取整节时必须传 document_id"}
    if chunk_ids is not None:
        if not chunk_ids:
            return {"ok": False, "status": "invalid", "summary": "chunk_ids 不能为空列表"}
        if len(chunk_ids) > MAX_CHUNK_IDS:
            return {"ok": False, "status": "invalid", "summary": f"chunk_ids 一次最多 {MAX_CHUNK_IDS} 个"}
        if limit is None:
            default_limit = int(getattr(settings, "knowledge_rag_default_limit", 4))
            max_limit = int(getattr(settings, "knowledge_rag_max_limit", 10))
            limit = min(max(default_limit, len(chunk_ids)), max_limit)
    try:
        with SessionLocal() as db:
            return knowledge_search.read_chunks(
                db,
                chunk_ids=chunk_ids,
                kb_keys=scope,
                kb_key=kb,
                document_id=document_id,
                heading=heading_text or None,
                ordinal=ordinal,
                limit=limit,
            )
    except AppError as exc:
        return _error(exc)