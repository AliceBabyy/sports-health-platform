"""模板渲染公共件：Jinja2 实例与页面公共上下文注入。"""
import re
from datetime import date
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.core.access import ADMIN_ROLE, is_female

BASE_DIR = Path(__file__).resolve().parents[2]  # 项目根目录
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

# 手机端与桌面端模板彻底分目录：桌面端 app/templates/*.html，手机端 app/templates/mobile/*.html。
# 页面路由保持同一 URL，由 resolve_template 按「?view= 覆盖 > cookie > UA > 默认桌面」选择模板。
VIEW_COOKIE = "sh_view"
VIEW_OVERRIDES = ("mobile", "desktop")
_MOBILE_UA_RE = re.compile(r"iPhone|iPod|Windows Phone|IEMobile|Opera Mini|Mobile", re.I)


def is_mobile_request(request: Request) -> bool:
    """判断当前页面请求是否使用手机端模板。

    优先级：`?view=mobile|desktop`（预览/强制切换，随后写入 cookie）> cookie > 手机 UA > 桌面。
    iPad 归类桌面；Android 平板 UA 不含 Mobile，自然归桌面；`Sec-CH-UA-Mobile: ?1` 作为补充信号。
    """
    override = request.query_params.get("view")
    if override in VIEW_OVERRIDES:
        return override == "mobile"
    saved = request.cookies.get(VIEW_COOKIE)
    if saved in VIEW_OVERRIDES:
        return saved == "mobile"
    ua = request.headers.get("user-agent", "")
    if "ipad" in ua.lower():
        return False
    if request.headers.get("sec-ch-ua-mobile") == "?1":
        return True
    return bool(_MOBILE_UA_RE.search(ua))


def resolve_template(request: Request, template_name: str) -> str:
    """按请求设备返回模板路径：手机端统一走 `mobile/` 子目录，桌面端保持原路径。"""
    if template_name.startswith("mobile/"):
        return template_name
    return f"mobile/{template_name}" if is_mobile_request(request) else template_name

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 侧边栏结构（2026-12-21 改版）：动作分组为一级菜单「运动」，随记独立为一级菜单；
# 分组头可跳转对应页面，chevron 仅负责展开/收起二级子菜单。
# short：折叠态（仅两字/缩写）显示文本；page_title：侧栏名称与页面标题不一致时保留原面包屑标题。
NAV_GROUPS = [
    {"key": "body", "url": "/body", "label": "身材数据", "short": "身材", "children": []},
    {
        "key": "overview",
        "url": "/overview",
        "label": "运动",
        "short": "运动",
        "page_title": "运动训练/计划",
        "children": [
            {"key": "reports", "url": "/reports", "label": "周/月运动报告", "short": "周/月运动报告"},
            {"key": "training", "url": "/training", "label": "💪健身", "short": "健身"},
            {"key": "swim", "url": "/swim", "label": "🏊‍♀️游泳", "short": "游泳"},
            {"key": "dance", "url": "/dance", "label": "💃舞蹈", "short": "舞蹈"},
        ],
    },
    {"key": "diet", "url": "/diet", "label": "饮食", "short": "饮食", "children": []},
    {"key": "state_record", "url": "/state-record", "label": "状态记录", "short": "状态", "children": []},
    {"key": "cycle", "url": "/cycle", "label": "生理周期", "short": "周期", "children": []},
    {"key": "notes", "url": "/notes", "label": "随记", "short": "随记", "children": []},
    {"key": "agent", "url": "/agent", "label": "AI助手", "short": "AI", "children": [
        {"key": "agent_chat", "url": "/agent", "label": "对话", "short": "对话"},
        {"key": "agent_skills", "url": "/agent/skills", "label": "技能管理", "short": "技能管理"},
        {"key": "agent_personas", "url": "/agent/personas", "label": "角色管理", "short": "角色管理"},
    ]},
    {"key": "profile", "url": "/profile", "label": "个人信息与档案", "short": "档案", "children": [
        {"key": "profile_basic", "url": "/profile", "label": "账号资料", "short": "资料"},
        {"key": "health_profile", "url": "/profile/health-profile", "label": "健康/运动档案", "short": "档案"},
        {"key": "training_library", "url": "/training-library", "label": "健身动作库管理", "short": "动作库"},
    ]},
    {
        "key": "system",
        "url": "/system/scheduler",
        "label": "系统设置",
        "short": "系统",
        "children": [
            {"key": "users_management", "url": "/system/users-management", "label": "用户管理", "short": "用户"},
            {"key": "system_training_library", "url": "/system/training-library", "label": "官方动作库", "short": "动作库"},
                {"key": "system_diet", "url": "/system/diet", "label": "官方食物库", "short": "食物库"},
            {"key": "scheduler", "url": "/system/scheduler", "label": "定时任务", "short": "定时"},
            {"key": "system_personas", "url": "/system/personas", "label": "内置角色", "short": "角色"},
            {"key": "system_skills", "url": "/system/skills", "label": "内置技能", "short": "技能"},
            {"key": "system_knowledge", "url": "/system/knowledge", "label": "内置知识库", "short": "知识库"},
            {"key": "system_ai", "url": "/system/ai", "label": "AI 配置", "short": "AI"},
            {"key": "system_dictionaries", "url": "/system/dictionaries", "label": "业务字典", "short": "字典"},
        ],
    },
]

PAGE_TITLE = {g["key"]: g.get("page_title", g["label"]) for g in NAV_GROUPS}
# 二级子菜单模块（健身/游泳/舞蹈）也应有面包屑标题
for g in NAV_GROUPS:
    for c in g.get("children", []):
        PAGE_TITLE[c["key"]] = c["label"]


def _sidebar_cycle_info(user_id: int):
    """侧边栏左下角“今天”小卡：周期第 N 天 + 今日运动等级（延迟 import 防循环依赖）。"""
    from app.modules.cycle.service import get_today_summary

    return get_today_summary(user_id)


def _sidebar_daily_advice(user_id: int, today: date) -> dict:
    """侧边栏「今日训练建议」轻量读取：一条索引查询，不调模型（延迟 import 防循环依赖）。"""
    from app.modules.daily_advice.service import get_for_sidebar

    return get_for_sidebar(user_id, today)


def _quick_state_prompts(user_id: int, today: date) -> dict:
    """手机端状态快捷入口（食欲/心情/肌肉疼痛）未填未点开提示标记。"""
    from app.modules.state_record.service import quick_prompts
    from database import SessionLocal

    with SessionLocal() as db:
        return quick_prompts(db, user_id, today)


def render_page(request: Request, template_name: str, ctx: dict | None = None) -> object:
    """渲染业务页：自动注入登录用户、分组导航高亮、今日信息与常量。

    性别联动：仅女性账号显示“生理周期”导航入口与侧栏周期卡片（cycle_today 置空）；
    男性与未填性别的账号一律不显示。
    角色联动：非管理员不显示「系统设置」分组，进入管理员区由 AdminGateMiddleware 拦截。
    分组展开：active 落在分组头或其子菜单时，该分组默认展开（group_open）。
    面包屑：page_title 默认取当前 active 模块名，页面可显式覆盖。
    """
    user = getattr(request.state, "user", None)
    today = date.today()  # 按请求取当天：进程长跑跨天也不会把「今天」停留在启动日
    is_admin_user = user is not None and user.role == ADMIN_ROLE
    cycle_info = {}
    female = user is not None and is_female(user.gender)
    if female:
        try:
            cycle_info = _sidebar_cycle_info(user.id)
        except Exception:  # 周期数据异常不阻塞页面
            cycle_info = {}
    advice_info = None
    if user is not None:
        try:
            advice_info = _sidebar_daily_advice(user.id, today)
        except Exception:  # 建议读取异常不阻塞页面，侧栏降级为缺失态
            advice_info = None
    from app.core import constants as C

    ctx = dict(ctx or {})
    active = ctx.get("active", "")
    quick_prompts = {}
    if user is not None and active in ("body", "diet", "training") and is_mobile_request(request):
        try:
            quick_prompts = _quick_state_prompts(user.id, today)
        except Exception:  # 快捷提示查询异常不阻塞页面
            quick_prompts = {}
    nav_groups = [
        g
        for g in NAV_GROUPS
        if not (g["key"] == "cycle" and not female) and (g["key"] != "system" or is_admin_user)
    ]
    group_open = ""
    for g in nav_groups:
        if g.get("children") and active in (g["key"], *(c["key"] for c in g["children"])):
            group_open = g["key"]
            break
    base = {
        "user": user,
        "is_admin": is_admin_user,
        "today": today,
        "today_str": today.strftime("%Y.%m.%d"),
        "weekday_cn": WEEKDAY_CN[today.weekday()],
        "nav_groups": nav_groups,
        "group_open": group_open,
        "page_title": ctx.get("page_title") or PAGE_TITLE.get(active, "主页"),
        "cycle_today": cycle_info,
        "daily_advice": advice_info,
        "quick_state_prompts": quick_prompts,
        "C": C,
    }
    base.update(ctx)
    response = templates.TemplateResponse(request, resolve_template(request, template_name), base)
    view = request.query_params.get("view")
    if view in VIEW_OVERRIDES:
        # 预览/强制切换后记住选择，避免后续站内跳转又跳回 UA 默认模板
        response.set_cookie(VIEW_COOKIE, view, max_age=30 * 24 * 3600, samesite="lax", path="/")
    return response
