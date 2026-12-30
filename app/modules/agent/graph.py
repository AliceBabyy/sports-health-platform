"""LangGraph 图：工具循环（V2.4 支持按用户技能集装配）。

结构：START → agent ⇄ tools → END。
- agent 节点：bind_tools 后的模型，自主决定是否调用只读工具或技能；
- tools 节点：ToolNode 执行工具/技能，结果作为 ToolMessage 回到 agent；
- 条件边：agent 最后一条消息带 tool_calls 则继续工具循环，否则结束。
- 健康档案测试保存成功后进入 finalize 节点，固定输出结束语并终止，不再回到模型续问。
身份（user_id）由服务端经 config 注入，工具从 config 读取，模型不可填。
"""
import base64
import json
from datetime import datetime

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage, convert_to_openai_messages
from langchain_core.messages.utils import trim_messages
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import MessagesState
from langgraph.prebuilt import ToolNode

from app.ai.models.registry import get_model
from app.ai.prompts.loader import load_system_prompt
from app.core.exceptions import AppError
from app.modules.agent.personas.runtime import DEFAULT_PERSONA_BLOCK
from app.modules.agent.tools import ALL_TOOLS
from app.modules.agent.tools.action_definitions import ACTION_TOOLS
from app.modules.agent.tools.interaction import ASK_TOOL_NAME
from app.modules.agent.tools.web_search import WEB_SEARCH_TOOL_NAME
from app.modules.file import service as file_service
from database import SessionLocal

MAX_HISTORY_MESSAGES = 20

# 续写模式取值：写入 agent_chat.v22 的 {run_mode}，具体规则由提示词定义，代码只负责传递模式
AGENT_CHAT_PROMPT_ID = "agent_chat.v22"
RUN_MODE_NORMAL = "常规"
RUN_MODE_CONTINUE = "续写"


def _emit_thinking(state: MessagesState, run_mode: str) -> None:
    """通过 custom 流推送一条阶段提示；只走 SSE，不进入 State 或 checkpointer。"""
    last_message = state["messages"][-1] if state["messages"] else None
    if getattr(last_message, "name", None) == "search_knowledge" and isinstance(
        last_message, ToolMessage
    ):
        # 知识库检索工具已通过 custom 流发送“正在检索/已检索知识库”阶段提示，保留到正文开始
        return
    if run_mode == RUN_MODE_CONTINUE:
        content = "正在继续生成回答"
    elif isinstance(last_message, ToolMessage):
        content = "已拿到工具结果，正在整理结论"
    else:
        content = "正在理解问题并组织回答"
    get_stream_writer()({"type": "thinking", "content": content})


# 联网工具只在用户打开输入框「联网」开关的那一轮 bind 给模型，同时写进 capabilities；
# 未开启时不列入能力清单，避免模型误以为可以检索外部信息。
WEB_SEARCH_CAPABILITY = (
    "## 联网搜索（本轮已开启）\n"
    "- web_search：检索外部网页与新闻（Tavily）；只用于平台外的实时信息，"
    "回答需保留来源标题与链接。"
)


def _should_continue(state: MessagesState) -> str:
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tools"
    return END


PROFILE_SAVE_TOOL = "save_health_profile_aspect"
PROFILE_SAVE_STATUSES = {"created", "updated", "replaced", "already_exists"}


def _profile_save_payload(message: ToolMessage) -> dict | None:
    """解析健康档案保存工具的结构化结果；非该工具或结果不可解析时返回 None。"""
    if getattr(message, "name", None) != PROFILE_SAVE_TOOL:
        return None
    raw = message.content
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return None
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _after_tools(state: MessagesState) -> str:
    """健康档案专项保存成功后直接收口，避免模型在同一个会话里自动开始下一项。"""
    payload = _profile_save_payload(state["messages"][-1])
    if payload and payload.get("ok") and payload.get("status") in PROFILE_SAVE_STATUSES:
        return "finalize_profile_save"
    return "agent"


def _finalize_profile_save(state: MessagesState) -> dict:
    """固定输出本轮结果并结束，不再给模型继续提问的机会。"""
    payload = _profile_save_payload(state["messages"][-1]) or {}
    status = payload.get("status")
    skill_name = payload.get("skill_name") or "健康档案"
    question_count = payload.get("question_count")
    answered_count = payload.get("answered_count")
    status_text = {
        "created": f"已新增一套{skill_name}专项问答",
        "updated": f"已更新{skill_name}专项问答",
        "replaced": f"已重新测试并替换{skill_name}专项问答",
        "already_exists": f"{skill_name}专项问答已是最新，未重复写入",
    }.get(status, f"已写入{skill_name}")
    detail = []
    if question_count is not None:
        detail.append(f"共 {question_count} 题")
    if answered_count is not None:
        detail.append(f"记录 {answered_count} 题答案")
    suffix = f"（{'，'.join(detail)}）" if detail else ""
    return {
        "messages": [AIMessage(
            content=(
                f"{status_text}{suffix}。本轮专项结束；"
                "如需补另一项，请手动触发对应的专项命令。"
            )
        )]
    }


ACTION_TOOL_NAMES = {tool.name for tool in ACTION_TOOLS}


def default_capabilities(tools=None) -> str:
    """交互工具、只读工具与受控写工具分组；技能由 runtime 另行追加。"""
    tools = tools or ALL_TOOLS
    interaction: list[str] = []
    readonly: list[str] = []
    actions: list[str] = []
    for tool in tools:
        if tool.name.startswith("skill_") or tool.name == WEB_SEARCH_TOOL_NAME:
            continue
        entry = f"- {tool.name}：{(tool.description or '').splitlines()[0]}"
        if tool.name == ASK_TOOL_NAME:
            interaction.append(entry)
        elif tool.name in ACTION_TOOL_NAMES:
            actions.append(entry)
        else:
            readonly.append(entry)
    sections: list[str] = []
    if interaction:
        sections.append("## 与用户交互（调用后会暂停等待回答）\n" + "\n".join(interaction))
    if readonly:
        sections.append("## 只读数据工具\n" + "\n".join(readonly))
    if actions:
        sections.append("## 写入操作（需用户确认后调用）\n" + "\n".join(actions))
    return "\n\n".join(sections)


def _last_human_images(messages) -> list[int]:
    """最近一条用户消息附带的图片 file_id（存在 HumanMessage.additional_kwargs["images"]）。"""
    for message in reversed(messages):
        if getattr(message, "type", None) != "human":
            continue
        raw = (getattr(message, "additional_kwargs", None) or {}).get("images")
        if not isinstance(raw, list):
            return []
        return [item for item in raw if isinstance(item, int) and not isinstance(item, bool)]
    return []


def _load_image_urls(file_ids: list[int], user_id) -> list[str]:
    """把 file_id 还原成 data URL（只带最近一条用户消息的图；历史轮次仅保留文字）。"""
    if not file_ids or not user_id:
        return []
    urls: list[str] = []
    with SessionLocal() as db:
        for file_id in file_ids:
            try:
                data, mime = file_service.read_file(db, int(user_id), int(file_id))
            except AppError:
                continue
            urls.append(f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}")
    return urls


def _content_blocks(content) -> list[dict]:
    """把消息内容归一成 OpenAI 内容块列表（字符串 → text 块，已有块原样保留）。"""
    if isinstance(content, list):
        return [block for block in content if isinstance(block, dict)]
    text = content if isinstance(content, str) else ""
    return [{"type": "text", "text": text}] if text else []


def _attach_images(trimmed: list, urls: list[str]) -> list:
    """把最近一条用户消息的内容换成多模态内容块（文本 + image_url）。

    trim_messages 会把 convert_to_openai_messages 产出的 dict 还原成 BaseMessage，
    因此这里同时兼容 dict 与 BaseMessage 两种形态。
    """
    if not urls:
        return trimmed
    image_blocks = [{"type": "image_url", "image_url": {"url": url}} for url in urls]
    for index in range(len(trimmed) - 1, -1, -1):
        item = trimmed[index]
        if isinstance(item, dict):
            if item.get("role") != "user":
                continue
            blocks = [*_content_blocks(item.get("content")), *image_blocks]
            trimmed[index] = {**item, "content": blocks}
            return trimmed
        if getattr(item, "type", None) == "human":
            blocks = [*_content_blocks(getattr(item, "content", "")), *image_blocks]
            trimmed[index] = item.model_copy(update={"content": blocks})
            return trimmed
    return trimmed


def make_agent_node(tools, capabilities: str):
    async def agent_node(state: MessagesState, config) -> dict:
        configurable = config["configurable"]
        model_name = configurable.get("model_name")
        web_on = bool(configurable.get("web_search")) and any(
            tool.name == WEB_SEARCH_TOOL_NAME for tool in tools
        )
        bound_tools = tools if web_on else [
            tool for tool in tools if tool.name != WEB_SEARCH_TOOL_NAME
        ]
        images = _last_human_images(state["messages"])
        # 本轮带图时必须选用声明了图片输入能力的模型，能力不够直接报错而不是静默丢图
        model = get_model(
            model_name, feature="agent.chat", required="vision" if images else "text"
        ).bind_tools(bound_tools)

        now = datetime.now()
        persona_block = configurable.get("persona_block") or DEFAULT_PERSONA_BLOCK
        run_mode = configurable.get("run_mode") or RUN_MODE_NORMAL
        _emit_thinking(state, run_mode)
        cap_text = capabilities
        hint = configurable.get("skill_hint") or ""
        if hint:
            cap_text = f"{cap_text}\n\n{hint}"
        knowledge_hint = configurable.get("knowledge_hint") or ""
        if knowledge_hint:
            cap_text = f"{cap_text}\n\n{knowledge_hint}"
        if web_on:
            cap_text = f"{cap_text}\n\n{WEB_SEARCH_CAPABILITY}"
        system_text = load_system_prompt(
            AGENT_CHAT_PROMPT_ID,
            today=now.date().isoformat(),
            weekday="周" + "一二三四五六日"[now.weekday()],
            now_time=now.strftime("%H:%M"),
            capabilities=cap_text,
            persona_block=persona_block,
            run_mode=run_mode,
        )

        trimmed = trim_messages(
            convert_to_openai_messages(state["messages"]),
            max_tokens=MAX_HISTORY_MESSAGES,
            strategy="last",
            token_counter=len,
            start_on="human",
            include_system=True,
        )
        if images:
            trimmed = _attach_images(
                trimmed, _load_image_urls(images, configurable.get("user_id"))
            )
        response = await model.ainvoke([SystemMessage(content=system_text), *trimmed])
        return {"messages": [response]}

    return agent_node


def build_graph(checkpointer, tools=None, capabilities: str | None = None):
    tools = tools or ALL_TOOLS
    capabilities = capabilities or default_capabilities(tools)
    graph = StateGraph(MessagesState)
    graph.add_node("agent", make_agent_node(tools, capabilities))
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("finalize_profile_save", _finalize_profile_save)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        _should_continue,
        {"tools": "tools", END: END},
    )
    graph.add_conditional_edges(
        "tools",
        _after_tools,
        {"agent": "agent", "finalize_profile_save": "finalize_profile_save"},
    )
    graph.add_edge("finalize_profile_save", END)
    return graph.compile(checkpointer=checkpointer)

