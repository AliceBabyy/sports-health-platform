"""技能知识库工具：检索知识块与按块续读（只读，不含用户数据）。

技能执行只返回 SKILL.md 指令；参考文档由模型按指令调用这两个工具读取，
避免一次把整份知识库塞进上下文。
"""
from langchain_core.tools import tool

from app.ai.skills import get_package
from app.core.exceptions import AppError
from app.modules.agent.models import AgentSkill
from app.modules.skills_knowledge import read_chunks as read_chunks_service
from app.modules.skills_knowledge import search as search_service
from database import SessionLocal


def _ensure_skill(db, skill_key: str) -> str:
    key = (skill_key or "").strip().lower().replace("-", "_")
    row = db.query(AgentSkill).filter(
        AgentSkill.scope == "system",
        AgentSkill.skill_key == key,
        AgentSkill.status == "active",
    ).first()
    if row is None or row.current_version_no is None:
        raise AppError(404, f"技能不存在或未启用：{skill_key}")
    if get_package(key) is None:
        raise AppError(404, f"技能包不存在：{skill_key}")
    return key


@tool
async def search_skill_knowledge(
    skill: str,
    query: str,
    limit: int | None = None,
    source: str | None = None,
) -> dict:
    """检索技能包的参考知识库，返回最相关的知识块（只读）。

    什么时候用：技能执行后返回的指令提到“知识索引 / references / 参考文档”，
    而当前问题需要其中的具体做法、细节或数据时。

    怎么用：
    - skill：技能键，即 skill_<键> 里的键，如 tanchengyi_fitness；
    - query：一个具体主题或用户原话，如“三分化推拉腿怎么排”“胸肌找不到发力感”；
    - limit：返回块数，默认 5，最多 10；
    - source：可限定单个参考文件，如 references/three-split.md，默认全库。

    返回 chunks[] 里每块带 source、heading_path、text、chunk_id；
    关键词没命中时会自动用向量补位。需要用上下文时拿 chunk_id 调 get_skill_chunks，
    不要凭记忆补全没返回的内容；技能没有知识库时 count=0，直接按指令回答。
    """
    with SessionLocal() as db:
        key = _ensure_skill(db, skill)
        return search_service(db, key, query, limit=limit, source=source)


@tool
async def get_skill_chunks(
    skill: str,
    chunk_ids: list[int] | None = None,
    source: str | None = None,
    heading: str | None = None,
    ordinal: int | None = None,
    limit: int | None = None,
) -> dict:
    """读取技能知识块：按块号精确取，或按来源文件 + 标题/序号取上下文（只读）。

    什么时候用：search_skill_knowledge 返回的块被截断、需要相邻段落，
    或要沿着某个小标题看完整一节时。
    参数：
    - chunk_ids：search 返回的块号，最多 10 个；
    - source + ordinal：取该文件指定块及前后各 1 块；
    - source + heading：取该文件标题包含这段文字的所有块；
    - 只给 source：按顺序返回该文件前 limit 块。
    chunk_id 只在当前索引版本内有效，索引更新后需重新检索。
    """
    with SessionLocal() as db:
        key = _ensure_skill(db, skill)
        return read_chunks_service(
            db, key, chunk_ids=chunk_ids, source=source,
            heading=heading, ordinal=ordinal, limit=limit,
        )
