"""Agent 工具定义：@tool 包装、身份注入、只读边界。

边界（代码强制，不依赖提示词）：
- user_id 从 RunnableConfig 读取，模型不可填、不可伪造；每个工具内部用独立短 session。
- 工具全部只读，不接受模型生成的 SQL，也不暴露表名 / 列名参数。
- 参数只保留“查什么、查多大范围”：日期范围与条数均可选，不设跨度 / 条数上限。
  - 不传任何范围参数 = 全部历史数据（供用户明确要求全量时使用）。
  - 具体拉多少由模型按用户意图决定（最近 N 天 / 指定区间 / 最近 N 条 / 全量）。
"""
from datetime import date, timedelta
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from app.core.access import is_female
from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.state_record.models import STATE_TYPES
from database import SessionLocal
from . import queries
from .diet import get_diet_goal, get_diet_records
from .knowledge import get_knowledge_chunks, search_knowledge
from .skill_knowledge import get_skill_chunks, search_skill_knowledge
from .training_library import get_training_library

BODY_METRIC = Literal[
    "all",
    "height", "weight", "body_fat",
    "neck", "shoulder_width", "arm", "chest", "waist", "hip", "thigh", "calf",
    "target_weight", "target_body_fat",
    "target_arm", "target_chest", "target_waist", "target_hip", "target_thigh", "target_calf",
]
SPORT = Literal["all", "fitness", "swim", "dance"]
STATUS = Literal["all", "planned", "recorded"]
STATE_TYPE = Literal["all", *STATE_TYPES]  # type: ignore[valid-type]
NOTE_TYPE = Literal["all", "sticky", "note"]


def _resolve_range(
    start_date: date | None,
    end_date: date | None,
    days_back: int | None,
    today: date,
) -> tuple[date | None, date | None]:
    """统一解析范围：都不传 = 全量（None, None）；days_back = 最近 N 天（含今天）。"""
    if days_back is not None:
        if days_back < 1:
            raise AppError(400, "days_back 需为正整数")
        return today - timedelta(days=days_back - 1), today
    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise AppError(400, "start_date 不能晚于 end_date")
        return start_date, end_date
    if start_date is not None or end_date is not None:
        raise AppError(400, "请同时提供 start_date 与 end_date，或改用 days_back")
    return None, None


def _resolve_limit(limit: int | None) -> int | None:
    if limit is not None and limit < 1:
        raise AppError(400, "limit 需为正整数")
    return limit


def _user_id(config: RunnableConfig) -> int:
    uid = config.get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法查询个人数据")
    return uid


@tool
async def get_workout_summary(
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    sport: SPORT = "all",
    config: RunnableConfig = None,
) -> dict:
    """按时间范围统计已完成运动（次数、时长、热量、活跃天数；计划与记录分开计数）。

    可直接给 start_date 与 end_date，或给 days_back 表示最近 N 天（含今天）；
    不传任何时间参数表示统计全部历史数据——只有用户明确要看全部 / 总账时才这样调用。
    """
    uid = _user_id(config)
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    with SessionLocal() as db:
        return queries.workout_summary(db, uid, start, end, sport)


@tool
async def get_fitness_records(
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    status: STATUS = "all",
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取健身计划 / 记录明细：日期、状态、起止时间、时长、心率、热量、备注、动作明细与容量、练后心得。

    范围可选：给 days_back（最近 N 天）或 start_date + end_date；都不传取全部历史。
    limit 可选：只要最近 N 条时传，不传返回范围内全部。问训练内容、容量、动作安排、某段时间练了什么时调用。
    """
    uid = _user_id(config)
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    limit = _resolve_limit(limit)
    with SessionLocal() as db:
        return queries.fitness_records(db, uid, start, end, status, limit)


@tool
async def get_swim_records(
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    status: STATUS = "all",
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取游泳计划 / 记录明细：日期、状态、距离、时长、配速、划频、泳姿、练习计划、心率、热量、心得。

    范围可选：给 days_back（最近 N 天）或 start_date + end_date；都不传取全部历史。
    limit 可选：问“最近几次”时传 N，问全部游泳数据时不传。问游泳表现、配速、划频、训练量时调用。
    """
    uid = _user_id(config)
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    limit = _resolve_limit(limit)
    with SessionLocal() as db:
        return queries.swim_records(db, uid, start, end, status, limit)


@tool
async def get_dance_records(
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    status: STATUS = "all",
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取舞蹈计划 / 记录明细：日期、状态、舞种、老师、风格、时长、心率、热量、课程评分与心得。

    范围可选：给 days_back 或 start_date + end_date；都不传取全部历史；limit 为可选条数。
    问上过什么课、老师、风格、舞蹈训练量时调用。
    """
    uid = _user_id(config)
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    limit = _resolve_limit(limit)
    with SessionLocal() as db:
        return queries.dance_records(db, uid, start, end, status, limit)


@tool
async def get_body_measurements(
    metric: BODY_METRIC = "all",
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取身材数据：metric=all 返回基础 / 期望 / 围度 / 目标四组按日期合并的完整记录；
    指定指标则返回该指标的实测点序列（趋势）。

    范围可选：days_back 或 start_date + end_date；都不传取全部历史测量。
    问体重、体脂率、围度变化、历史身材记录时调用。
    """
    uid = _user_id(config)
    if metric not in queries.BODY_METRIC_WHITELIST and metric != "all":
        raise AppError(400, "不支持该身材指标")
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    with SessionLocal() as db:
        return queries.body_measurements(db, uid, metric, start, end)


@tool
async def get_state_records(
    type: STATE_TYPE = "all",
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取状态记录：食欲 appetite / 肌肉疼痛 myalgia / 炎症 inflammation / 情绪 mood / 恢复 recovery。

    食欲 appetite 用 level（五档单选键：none 无食欲 / low 食欲冷淡 / normal 食欲正常 /
    slightly_high 食欲略高 / high 食欲亢奋，可空，中文见 level_label）；
    肌肉疼痛、炎症、恢复用 star（0~5 可空，0=最低分，越高越明显/越好）；
    情绪 mood 用 state 四象限多选（positive_high 积极高唤醒 / positive_low 积极低唤醒 /
    negative_high 消极高唤醒 / negative_low 消极低唤醒），外加 remark 描述。
    范围可选：days_back 或 start_date + end_date；都不传取全部历史；limit 为可选条数。
    问某天 / 某段时间的食欲、肌肉酸痛、炎症、情绪或恢复状态时调用。
    """
    uid = _user_id(config)
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    limit = _resolve_limit(limit)
    with SessionLocal() as db:
        return queries.state_records(db, uid, start, end, type, limit)


@tool
async def get_cycle_records(
    start_date: date | None = None,
    end_date: date | None = None,
    days_back: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取生理周期数据：参考周期 / 参考经期、月经记录（起止日期与派生长度）、每日疼痛等级与 note、今日所在阶段。

    范围可选，作用于月经记录与周期日志；不传取全部历史。
    问经期、周期长度、下次预测、当前阶段、疼痛对训练的影响时调用。仅女性账号可用，其他账号调用报错。
    """
    uid = _user_id(config)
    start, end = _resolve_range(start_date, end_date, days_back, date.today())
    with SessionLocal() as db:
        user = db.get(User, uid)
        if user is None or not is_female(user.gender):
            raise AppError(403, "仅女性账号开放生理周期数据")
        return queries.cycle_records(db, uid, start, end)


@tool
async def get_notes(
    keyword: str | None = None,
    note_type: NOTE_TYPE = "all",
    limit: int | None = None,
    config: RunnableConfig = None,
) -> dict:
    """取用户的随记：便签（sticky，短句）与笔记（note，长文），返回标题、摘要、正文、更新时间。

    传 keyword 时先按关键词（标题 > 摘要 > 正文）召回；关键词命中为空、或不够 limit 时，
    才用语义向量补足差额，所以关键词命中永远排在语义命中前面。
    返回的 matched_by 标明每条是靠 keyword / vector 找到的，matched_in 是关键词命中的字段。
    不传 keyword 则按排序值 / 更新时间取最近的全部随记；limit 可选，只要最近 N 条时传。
    正文有上下文预算：单条过长会截断（truncated），整次返回也有字数上限。
    用户问“我之前记过什么 / 笔记里有没有提过 X / 帮我找一下那条便签”时调用。
    """
    uid = _user_id(config)
    keyword = (keyword or "").strip()
    if len(keyword) > 60:
        raise AppError(400, "keyword 最多 60 字")
    limit = _resolve_limit(limit)
    with SessionLocal() as db:
        return queries.notes_search(db, uid, keyword, note_type, limit)


@tool
async def get_note_chunks(
    note_id: int,
    keyword: str | None = None,
    chunk_ids: list[int] | None = None,
    limit: int = 10,
    config: RunnableConfig = None,
) -> dict:
    """读取一条随记的正文块（chunk），用于查看被截断的后半段或给写入做精确定位。

    先调 get_notes 拿到 note_id 与 outline（每条的块索引），再按需取块：
    - 传 chunk_ids：直接取指定块，适合用户已经在看 outline、或上一轮已定位到某块；
    - 传 keyword：块内关键词优先，不够 limit 才用块向量补位；
    - 都不传：按 ordinal 顺序列前 limit 块。
    每个块返回 chunk_id、heading_path、start_offset/end_offset、text_hash 与完整正文；
    text_hash 是块版本凭据，改正文时必须与 chunk_id 一起传给 patch_note。
    用户问“那条笔记后半段写了什么 / 某个小节内容”时调用，不要凭截断正文猜测。
    """
    uid = _user_id(config)
    keyword = (keyword or "").strip()
    if len(keyword) > 60:
        raise AppError(400, "keyword 最多 60 字")
    if limit < 1 or limit > 30:
        raise AppError(400, "limit 需在 1~30 之间")
    if chunk_ids is not None:
        if not chunk_ids:
            raise AppError(400, "chunk_ids 不能为空列表")
        if len(chunk_ids) > 20:
            raise AppError(400, "chunk_ids 一次最多 20 个")
    with SessionLocal() as db:
        return queries.note_chunks(db, uid, note_id, keyword, chunk_ids, limit)


@tool
async def get_profile_info(config: RunnableConfig = None) -> dict:
    """取当前登录用户的个人基本信息：昵称、性别、年龄、账号状态、注册时间、健康档案。

    健康档案按专项组织：目标、饮食、运动、健身、睡眠、生活方式、生理期（仅女性）、形体、伤病、补充；
    每个专项返回最近一套问答与最近三套历史（开放式文本，未答项为空，可能整体为空）。
    问“我的性别 / 年龄 / 昵称”等基本资料，或问“我的目标 / 饮食 / 训练习惯 / 有什么限制”时调用；
    身高体重等身体数据请用身材工具，运动记录请用对应运动工具。
    """
    uid = _user_id(config)
    with SessionLocal() as db:
        return queries.profile_info(db, uid)


ALL_TOOLS = [
    get_workout_summary,
    get_fitness_records,
    get_swim_records,
    get_dance_records,
    get_body_measurements,
    get_state_records,
    get_cycle_records,
    get_notes,
    get_note_chunks,
    get_profile_info,
    search_knowledge,
    get_knowledge_chunks,
    search_skill_knowledge,
    get_skill_chunks,
    get_training_library,
    get_diet_goal,
    get_diet_records,
]
