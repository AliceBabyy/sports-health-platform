"""把技能包装成 LangChain 工具：模型按需选择，或由服务端注入斜杠调用。"""
from __future__ import annotations

import re
from datetime import date

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool

from app.ai.skills import get_package
from app.core.exceptions import AppError
from app.modules.agent.models import AgentSkill, AgentSkillVersion
from app.modules.agent.skills.argument import validate_args
from app.modules.agent.skills.execution import execute_skill
from app.modules.agent.skills.management import resolved_from_version
from app.modules.agent.skills.registry import ResolvedSkill, build_args_model, describe_skill
from app.modules.skills_knowledge import search as search_knowledge
from config import settings
from database import SessionLocal

_SLASH_PREFIX_RE = re.compile(r"^/\S+\s*")


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法执行技能")
    return uid


def _retrieval_query(text: str) -> str:
    """用用户原话做检索词；斜杠调用时去掉开头的 /技能名。"""
    return _SLASH_PREFIX_RE.sub("", (text or "").strip()).strip()


def _attach_knowledge(db, resolved: ResolvedSkill, result: dict, query: str) -> None:
    """技能调用时顺带做一次知识库检索，省掉模型“先调技能再调检索”的额外往返。"""
    if resolved.kind != "prompt" or not query:
        return
    if not getattr(settings, "skill_rag_enabled", True):
        return
    package = get_package(resolved.key)
    if package is None or not package.references:
        return
    try:
        found = search_knowledge(
            db, resolved.key, query,
            limit=int(getattr(settings, "skill_rag_default_limit", 3)),
            prefer_keyword=True,
        )
    except Exception:  # 检索失败不能拖垮技能调用，模型仍可用检索工具补
        return
    chunks = found.get("chunks") or []
    if not chunks:
        return
    result["knowledge"] = {
        "query": found.get("query"),
        "mode": found.get("mode"),
        "count": len(chunks),
        "chunks": [
            {
                "chunk_id": item.get("chunk_id"),
                "source": item.get("source"),
                "heading_path": item.get("heading_path"),
                "text": item.get("text"),
            }
            for item in chunks
        ],
        "note": "已按用户当前问题检索过知识库；这些块可直接引用，通常已足够回答。",
    }
    facts = result.get("facts")
    if isinstance(facts, dict):
        facts["knowledge_chunks"] = len(chunks)
    summary = result.get("summary") or ""
    result["summary"] = (
        summary
        + "\n\n【知识库已自动检索】结果见 knowledge.chunks，直接按这些块回答；"
        "不要再调用 search_skill_knowledge，也不要为了补上下文反复调用 get_skill_chunks——"
        "只有用户明确要完整计划表或整节动作清单时才续读一次。"
    )


def build_skill_tool(skill: ResolvedSkill) -> StructuredTool:
    schema = build_args_model(skill)
    skill_id = skill.id
    version_no = skill.version_no

    async def _run(config: RunnableConfig = None, **kwargs):
        uid = _user_id(config)
        with SessionLocal() as db:
            row = db.get(AgentSkill, skill_id)
            if row is None or row.status != "active" or row.current_version_no != version_no:
                return {"ok": False, "status": "disabled", "summary": "该技能已停用或版本已变更，请重新发送命令。"}
            if row.scope == "user" and row.owner_user_id != uid:
                return {"ok": False, "status": "forbidden", "summary": "无权调用该技能。"}
            version = db.query(AgentSkillVersion).filter(
                AgentSkillVersion.skill_id == skill_id,
                AgentSkillVersion.version_no == version_no,
            ).first()
            if version is None:
                return {"ok": False, "status": "not_found", "summary": "技能版本不存在。"}
            resolved = resolved_from_version(row, version)
            args, errors, warnings, missing = validate_args(resolved, kwargs, date.today())
            if errors or missing:
                return {"ok": False, "status": "invalid_args", "errors": errors,
                        "missing": missing, "summary": "技能参数不完整或无效。"}
            configurable = (config or {}).get("configurable", {})
            parse_meta = configurable.get("skill_parse") or {"strategy": "tool_args", "warnings": warnings}
            parse_meta = {**parse_meta, "warnings": [*parse_meta.get("warnings", []), *warnings]}
            result = execute_skill(
                db, uid, resolved, args,
                trigger=configurable.get("skill_trigger", "model"),
                conversation_id=configurable.get("conversation_id"),
                parse_meta=parse_meta,
            )
            if result.get("ok"):
                _attach_knowledge(
                    db, resolved, result,
                    _retrieval_query(configurable.get("last_user_text", "")),
                )
            db.commit()
            return result

    return StructuredTool.from_function(
        coroutine=_run,
        name=skill.tool_name,
        description=describe_skill(skill),
        args_schema=schema,
    )
