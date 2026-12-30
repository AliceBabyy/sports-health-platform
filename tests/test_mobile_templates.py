"""手机端独立模板栈：设备选择规则与模板编译基线测试。"""
from pathlib import Path

from starlette.requests import Request

from app.core.templating import is_mobile_request, resolve_template, templates

IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
ANDROID_UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
)
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
IPAD_UA = (
    "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)


def _request(user_agent: str = DESKTOP_UA, query: str = "", cookie: str = "") -> Request:
    headers = [(b"user-agent", user_agent.encode())]
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": query.encode(),
            "headers": headers,
        }
    )


def test_mobile_detection_by_ua():
    assert is_mobile_request(_request(IPHONE_UA)) is True
    assert is_mobile_request(_request(ANDROID_UA)) is True
    assert is_mobile_request(_request(DESKTOP_UA)) is False
    # iPad 仍走桌面模板
    assert is_mobile_request(_request(IPAD_UA)) is False


def test_view_override_beats_ua_and_cookie():
    req = _request(DESKTOP_UA, query="view=mobile", cookie="sh_view=desktop")
    assert is_mobile_request(req) is True
    assert resolve_template(req, "overview/index.html") == "mobile/overview/index.html"

    req = _request(IPHONE_UA, query="view=desktop", cookie="sh_view=mobile")
    assert is_mobile_request(req) is False
    assert resolve_template(req, "overview/index.html") == "overview/index.html"

    # cookie 持久化选择优先于 UA
    assert is_mobile_request(_request(DESKTOP_UA, cookie="sh_view=mobile")) is True
    assert is_mobile_request(_request(IPHONE_UA, cookie="sh_view=desktop")) is False


def test_mobile_template_tree_compiles_and_is_self_contained():
    root = Path(templates.env.loader.searchpath[0]) / "mobile"
    files = sorted(root.rglob("*.html"))
    assert len(files) >= 25
    for path in files:
        rel = path.relative_to(Path(templates.env.loader.searchpath[0])).as_posix()
        templates.env.get_template(rel)
        text = path.read_text(encoding="utf-8")
        assert "/static/css/" not in text  # 手机端页面不再引用桌面端 CSS
    base = (root / "base.html").read_text(encoding="utf-8")
    assert "/static/mobile/css/layout.css" in base
    assert "/static/mobile/css/ui-v3.css" in base
    assert "/static/mobile/js/app.js" in base
    assert "layout/sidebar.html" not in base
    assert "sidebar-toggle" not in base
    topbar = (root / "layout" / "topbar.html").read_text(encoding="utf-8")
    assert "m-topbar-brand" in topbar and "breadcrumb" not in topbar
    desktop_base = (Path(templates.env.loader.searchpath[0]) / "base.html").read_text(encoding="utf-8")
    assert "ui-v3.css" not in desktop_base
    assert "bottom_tabs.html" not in desktop_base
    desktop_layout = (Path(templates.env.loader.searchpath[0]).parent / "static" / "css" / "layout.css").read_text(encoding="utf-8")
    assert ".bottom-tabs { display: none !important; }" in desktop_layout
    assert ".sidebar,\n  .sidebar-scrim,\n  .sidebar-toggle { display: none !important; }" not in desktop_layout


def test_mobile_direct_navigation_profile_hub_and_record_archives():
    root = Path(templates.env.loader.searchpath[0]) / "mobile"
    tabs = (root / "layout" / "bottom_tabs.html").read_text(encoding="utf-8")
    for href in ('href="/body"', 'href="/diet"', 'href="/overview"',
                 'href="/notes"', 'href="/agent"', 'href="/profile?home=1"'):
        assert href in tabs
    assert 'href="/state-record"' not in tabs
    assert "<span>记录</span>" not in tabs
    assert "<span>随记</span>" in tabs
    assert tabs.count('class="btab') == 6
    for removed_sheet in ("sheetRecord", "sheetSport", "sheetProfile"):
        assert removed_sheet not in tabs

    hub = (root / "profile" / "home.html").read_text(encoding="utf-8")
    assert 'class="me-identity" href="/profile"' in hub
    assert 'href="/reports?type=weekly"' in hub
    for href in ('href="/training?records=1"', 'href="/dance?records=1"',
                 'href="/swim?records=1"', 'href="/state-record?records=1"',
                 'href="/cycle?records=1"', 'href="/body?records=1#basic/1"'):
        assert href in hub

    archive_ids = {
        "body/index.html": "bodyRecordsCard",
        "training/index.html": "trainingRecordsCard",
        "swim/index.html": "swimRecordsCard",
        "dance/index.html": "danceRecordsCard",
        "state_record/index.html": "stateRecordsCard",
        "cycle/index.html": "cycleRecordsCard",
    }
    for rel, element_id in archive_ids.items():
        text = (root / rel).read_text(encoding="utf-8")
        assert f'id="{element_id}"' in text
        assert "mobile-record-archive" in text
    base = (root / "base.html").read_text(encoding="utf-8")
    assert "records-focus" in base


def test_mobile_keyboard_back_navigation_rulers_and_agent_model_header():
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    body = (mobile / "body" / "index.html").read_text(encoding="utf-8")
    assert "BODY_USER_GENDER" in body
    assert "mobile/js/pages/ruler-input.js" in body
    assert "mobile/js/pages/body-ruler.js" in body
    desktop_body = (root / "body" / "index.html").read_text(encoding="utf-8")
    assert "body-ruler.js" not in desktop_body

    agent = (mobile / "agent" / "index.html").read_text(encoding="utf-8")
    head = agent.split('class="chat-head"', 1)[1].split('class="chat-body"', 1)[0]
    composer = agent.split('class="composer-row"', 1)[1]
    assert 'id="chatModel"' in head
    assert 'id="chatModel"' not in composer

    static = root.parent / "static" / "mobile"
    app_js = (static / "js" / "app.js").read_text(encoding="utf-8")
    assert "revealFocused" in app_js
    assert "data-mobile-back" in app_js
    ruler_js = (static / "js" / "pages" / "body-ruler.js").read_text(encoding="utf-8")
    assert "gender === '男' ? 175" in ruler_js
    assert "gender === '男' ? 75" in ruler_js
    assert "gender === '女' ? 160" in ruler_js
    assert "gender === '女' ? 60" in ruler_js


def test_mobile_record_home_cycle_autosave_and_compact_controls():
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    home = (mobile / "state_record" / "home.html").read_text(encoding="utf-8")
    assert "本月概览" not in home and "record-overview" not in home
    assert 'id="calGrid"' in home and 'id="calTitle"' in home and "pages/state_record.css" in home
    assert "sport-shortcuts record-shortcuts" in home
    assert '/state-record?panel=daily&date=' in home
    assert 'href="/cycle"' in home
    state_daily = (mobile / "state_record" / "index.html").read_text(encoding="utf-8")
    assert "mobile-page-links" not in state_daily and "page-jump" not in state_daily

    cycle = (mobile / "cycle" / "index.html").read_text(encoding="utf-8")
    assert "当日笔记" in cycle
    assert "btnSaveTodayNote" not in cycle
    assert "mobile/js/pages/cycle.js" in cycle
    cycle_js = (root.parent / "static" / "mobile" / "js" / "pages" / "cycle.js").read_text(encoding="utf-8")
    assert "setTimeout(flushNote, 800)" in cycle_js
    assert "state.selected" in cycle_js and "'/api/cycle/note/' + day" in cycle_js
    assert "cycleNoteSlot" in cycle_js and "noteSlot.appendChild(noteCard)" in cycle_js

    body_home = (mobile / "body" / "index.html").read_text(encoding="utf-8")
    assert body_home.index('id="btnAddBasic"') < body_home.index("stat_card('当前体重'")
    assert "stat_card('身高'" not in body_home
    assert body_home.index('id="btnAddGirth"') < body_home.index("('chest','胸围')")
    assert 'href="/body/analysis"' in body_home

    agent = (mobile / "agent" / "index.html").read_text(encoding="utf-8")
    assert "mobile/js/pages/agent-model.js" in agent
    desktop_agent = (root / "agent" / "index.html").read_text(encoding="utf-8")
    assert "agent-model.js" not in desktop_agent

    app_js = (root.parent / "static" / "mobile" / "js" / "app.js").read_text(encoding="utf-8")
    assert "isProfileHome" in app_js and "rootPaths" in app_js
    css = (root.parent / "static" / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")
    assert "#btnImportExcel" in css and "#btnImportJson" in css
    assert ".ov-cal-cell .cd-marks .ov-chip.fit" in css
    assert "background: var(--ov-fit) !important" in css
    assert ".oc-fitness" not in css
    assert ".body-metrics-actions" in css and "border: 1px solid currentColor !important" in css
    assert ".record-shortcuts" in css
    assert "body.mobile-view .pc-items tbody td.pc-c-sets { grid-column: 2; }" in css
    assert "body.mobile-view .plan-form-item .pf-cell-full" in css and "grid-column: 2 / 5;" in css
    assert ".plan-time-row" in css
    training_home = (mobile / "training" / "index.html").read_text(encoding="utf-8")
    assert 'type="date" id="planStartDate"' not in training_home
    assert 'type="date" id="planEndDate"' not in training_home
    assert 'type="hidden" id="planStartDate"' in training_home
    assert 'type="hidden" id="planEndDate"' in training_home
    assert "startDate.value = dateInput.value" in training_home and "MutationObserver" in training_home
    assert 'id="planTimingRow" data-mobile-timing="1"' in training_home
    assert training_home.index('id="planTimingRow"') > training_home.index('name="date"')
    assert training_home.index('id="planTimingRow"') < training_home.index('name="remark"')
    training_js = (root.parent / "static" / "js" / "training.js").read_text(encoding="utf-8")
    assert "timingRow.style.display = (!mobileTiming || showMetrics)" in training_js
    assert "mobileTiming && !recordEditor" in training_js


def test_mobile_navigation_entries_and_2026_12_24_layout_refinements():
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    static = root.parent / "static"

    body_home = (mobile / "body" / "index.html").read_text(encoding="utf-8")
    assert "健康数据" in body_home and "body-head-row" in body_home
    assert body_home.index('class="body-head-row"') < body_home.index('id="btnExportExcel"')
    assert 'class="home-entry-btn" href="/cycle"' in body_home

    overview = (mobile / "overview" / "index.html").read_text(encoding="utf-8")
    assert 'class="ov-record-entry" href="/state-record?panel=daily"' in overview

    tl_tpl = (mobile / "training_library" / "index.html").read_text(encoding="utf-8")
    assert 'class="archive-back tl-back" href="/profile?home=1"' in tl_tpl
    assert 'id="tlMineAdd" data-mine-only hidden' in tl_tpl
    assert tl_tpl.index('id="tlMineAdd"') < tl_tpl.index('id="tlAddBtn"')
    assert 'id="tlAddBtn"' not in tl_tpl.split('class="page-head tl-head"', 1)[1].split('id="tlTabs"', 1)[0]
    tl_js = (static / "js" / "training_library.js").read_text(encoding="utf-8")
    assert "data-mine-only" in tl_js and "state.scope !== 'mine'" in tl_js

    app_js = (static / "mobile" / "js" / "app.js").read_text(encoding="utf-8")
    assert "'/training-library': '/profile?home=1'" in app_js
    assert "'/cycle': '/body'" in app_js
    assert "'/state-record': '/overview'" in app_js

    diet_tpl = (mobile / "diet" / "index.html").read_text(encoding="utf-8")
    head_html = diet_tpl.split('class="page-head diet-head"', 1)[1].split('class="diet-date-bar"', 1)[0]
    assert 'class="diet-head-row"' in head_html
    assert 'id="dietGoalBtn"' in head_html and 'id="dietAddBtn"' in head_html
    assert "diet-sheet-grabber" not in diet_tpl

    notes_tpl = (mobile / "notes" / "index.html").read_text(encoding="utf-8")
    assert 'id="notesModeTabs"' in notes_tpl
    assert 'id="notesPanelSticky"' in notes_tpl and 'id="notesPanelNotes"' in notes_tpl
    assert "data-notes-view=\"sticky\"" in notes_tpl and "data-notes-view=\"notes\"" in notes_tpl
    notes_js = (static / "js" / "notes.js").read_text(encoding="utf-8")
    assert "notesModeTabs" in notes_js and "switchMode" in notes_js

    css = (static / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")
    for marker in (
        ".body-head-row", ".home-entry-btn", ".ov-record-entry", ".tl-mine-add",
        ".diet-head-row", ".diet-modal::before", ".diet-result-add", ".notes-switch", ".notes-panel-head",
        "td.col-sum", ".tl-filter-row .tl-multi-btn",
        ".msg-row.assistant .msg-avatar { display: none !important; }",
        ".msg-text .md-p + .md-p",
        "border-top: 0 !important",
        ".agent-chat .chat-head",
        ".chat-input .web-toggle",
        "--m-chat-font",
        "--m-chat-teal",
        ".message-list {\n  padding-left: 24px !important;",
        ".chat-composer-wrap {\n  padding-left: 24px !important;",
        ".msg-text .md-p { margin: 0 0 22px; }",
        "font-size: 18px;\n  line-height: 1.4;\n  font-weight: 700 !important;",
        "font-weight: 700 !important;\n  color: #1c2926;",
        "border: 1.5px solid var(--m-chat-teal) !important;",
        "background: #fff !important;",
        "border-radius: 18px 18px 4px 18px;",
        "background: #e4f5f2;",
    ):
        assert marker in css
    base_html = (mobile / "base.html").read_text(encoding="utf-8")
    assert "/static/mobile/css/ui-v3.css?v=20261229a" in base_html


def test_mobile_v268_home_analysis_diet_and_quick_state_entries():
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    static = root.parent / "static"

    analysis = (mobile / "body" / "analysis.html").read_text(encoding="utf-8")
    assert "数据分析" in analysis and "/static/mobile/css/pages/body.css" in analysis
    assert "js/body.js" in analysis
    router = (root.parent / "modules" / "body" / "router_pages.py").read_text(encoding="utf-8")
    assert '"/body/analysis"' in router and "body/analysis.html" in router

    body_home = (mobile / "body" / "index.html").read_text(encoding="utf-8")
    assert 'id="homeMoodBtn"' in body_home and 'data-quick-state="mood"' in body_home
    assert "mobile/js/quick-state.js" in body_home
    assert "home-entry-row" in body_home
    assert 'href="/body/analysis"' in body_home and 'href="/cycle"' in body_home
    assert "trendChart" not in body_home and "body-detail-grid" not in body_home

    diet_tpl = (mobile / "diet" / "index.html").read_text(encoding="utf-8")
    assert 'id="dietAppetiteBtn"' in diet_tpl and 'data-quick-state="appetite"' in diet_tpl
    assert "mobile/js/quick-state.js" in diet_tpl
    diet_js = (static / "js" / "diet.js").read_text(encoding="utf-8")
    assert "window.getDietSelectedDate" in diet_js

    training_tpl = (mobile / "training" / "index.html").read_text(encoding="utf-8")
    assert 'id="trainingPainBtn"' in training_tpl and 'data-quick-state="myalgia"' in training_tpl
    assert "mobile/js/quick-state.js" in training_tpl

    quick_js = (static / "mobile" / "js" / "quick-state.js").read_text(encoding="utf-8")
    for marker in ("/api/state-record/daily?date=", "'/api/state-record/' + recordId",
                   "getDietSelectedDate", "data-level", "data-mood", "data-star",
                   "positive_high", "positive_low", "negative_high", "negative_low"):
        assert marker in quick_js

    state_js = (static / "js" / "state_record.js").read_text(encoding="utf-8")
    assert "MOBILE_EXTERNAL_TYPES" in state_js and "detailTypes()" in state_js

    css = (static / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")
    for marker in ("V2.68", ".quick-state-btn", ".home-entry-row", ".diet-meal-add.btn",
                   ".diet-step-back", ".qs-mood-grid", ".qs-stars"):
        assert marker in css


def test_mobile_v270_refinements_body_state_training_profile():
    """V2.70：首页围度左对齐、状态记录过滤已迁移项、健身 kg-only 与弹窗重设计、账号资料页重设计。"""
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    static = root.parent / "static"

    body_home = (mobile / "body" / "index.html").read_text(encoding="utf-8")
    assert "stat_card('身高'" not in body_home
    assert "身高体重与身材维度的连续记录" not in body_home
    ui = (static / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")
    assert ".girth-grid .body-metrics-actions" in ui

    router_pages = (root.parent / "modules" / "state_record" / "router_pages.py").read_text(encoding="utf-8")
    assert '("appetite", "mood", "myalgia")' in router_pages
    router_api = (root.parent / "modules" / "state_record" / "router_api.py").read_text(encoding="utf-8")
    assert "exclude" in router_api
    state_js = (static / "js" / "state_record.js").read_text(encoding="utf-8")
    assert "MOBILE_EXTERNAL_TYPES" in state_js and "'&exclude=' + MOBILE_EXTERNAL_TYPES.join(',')" in state_js
    state_tpl = (mobile / "state_record" / "index.html").read_text(encoding="utf-8")
    assert "state_record.js?v=20261224d" in state_tpl

    training_tpl = (mobile / "training" / "index.html").read_text(encoding="utf-8")
    assert "<span>肌肉疼痛状况</span>" in training_tpl
    assert "weight-unit-switch" not in training_tpl
    assert "training.css?v=20261224f" in training_tpl
    app_js = (static / "mobile" / "js" / "app.js").read_text(encoding="utf-8")
    assert "sh_weight_unit" not in app_js
    training_css = (static / "mobile" / "css" / "pages" / "training.css").read_text(encoding="utf-8")
    for marker in ("V2.70", "#modalPlan"):
        assert marker in training_css
    assert "tm-head-spacer" in training_tpl

    profile_tpl = (mobile / "profile" / "index.html").read_text(encoding="utf-8")
    for marker in ("profile-hero", "profile-avatar", "profile-section", "profile-account-links",
                   'id="formProfile"', 'id="formPassword"', 'id="modalAccountDelete"'):
        assert marker in profile_tpl
    assert 'id="profileName"' in profile_tpl and 'id="profileAvatar"' in profile_tpl
    assert "profile-aside" not in profile_tpl


def test_mobile_v271_training_mode_plan_save_and_reset():
    """V2.71：按计划训练保存时更新原计划为记录态；训练工作台新增时间重置（含二次确认）。"""
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    static = root.parent / "static"

    training_tpl = (mobile / "training" / "index.html").read_text(encoding="utf-8")
    assert 'id="tmReset"' in training_tpl and 'id="tmPause"' in training_tpl
    assert "training_mode.js?v=20261225c" in training_tpl
    assert "training_mode.css?v=20261225c" in training_tpl
    assert 'id="tmPrep"' in training_tpl and 'id="tmPrepSkip"' in training_tpl
    assert 'id="tmPrepWord"' in training_tpl and "tm-prep-ring" in training_tpl
    assert 'id="tmPrepCount"' in training_tpl

    mode_js = (static / "js" / "training_mode.js").read_text(encoding="utf-8")
    assert "App.api('/api/training/' + session.planId, { method: 'PUT', body: built.body })" in mode_js
    assert "finishTrainingSaved" in mode_js
    assert "计划已更新为训练记录" in mode_js
    assert "原计划更新为训练记录" in mode_js
    assert "el('tmReset').addEventListener" in mode_js
    assert "重置训练时间？" in mode_js and "session.accumulatedMs = 0" in mode_js
    assert "err.status === 404" in mode_js
    # 训练开始过渡：准备 1 秒（顶部数字 2，可跳至开始）→ 开始 1 秒（数字 1）→ 创建会话进入工作台
    assert "function runTrainingIntro(mode, plan, onStart)" in mode_js
    assert "setTimeout(showIntroStart, 1000)" in mode_js
    assert "setTimeout(finishTrainingIntro, 1000)" in mode_js
    assert "el('tmPrepCount').textContent = '2'" in mode_js and "el('tmPrepCount').textContent = '1'" in mode_js
    assert "el('tmPrepSkip').addEventListener" in mode_js or "introSkip.addEventListener" in mode_js
    assert "runTrainingIntro('free', null" in mode_js and "runTrainingIntro('plan', plan" in mode_js

    mode_css = (static / "mobile" / "css" / "pages" / "training_mode.css").read_text(encoding="utf-8")
    for marker in (".tm-timer-actions", ".tm-reset-btn", ".tm-prep-orbit", ".tm-prep-core", "@keyframes tmPrepArc"):
        assert marker in mode_css

    schema = (root.parent / "modules" / "training" / "schemas.py").read_text(encoding="utf-8")
    assert 'status: Literal["planned", "recorded"] | None = None' in schema
    service = (root.parent / "modules" / "training" / "service.py").read_text(encoding="utf-8")
    assert "训练记录不能改回计划" in service


def test_mobile_back_navigation_contract_covers_all_non_root_pages():
    root = Path(templates.env.loader.searchpath[0])
    mobile = root / "mobile"
    static = root.parent / "static"

    app_js = (static / "mobile" / "js" / "app.js").read_text(encoding="utf-8")
    # 底栏直达页面是根页面，不注入返回键；/profile?home=1 是「我的」主页面
    assert "const rootPaths = ['/body', '/diet', '/overview', '/notes', '/agent'];" in app_js
    assert "const isProfileHome = path === '/profile' && params.get('home') === '1';" in app_js
    assert "if (isProfileHome) return;" in app_js
    assert "if (rootPaths.indexOf(path) !== -1) return;" in app_js
    assert "head.querySelector('.archive-back, [data-mobile-back]')" in app_js
    # 所有非根页面都有返回父页面 fallback 或静态返回
    expected_fallbacks = {
        "/training": "/overview", "/swim": "/overview", "/dance": "/overview",
        "/state-record": "/overview", "/cycle": "/body", "/body/analysis": "/body",
        "/diet/report": "/diet",
        "/training-library": "/profile?home=1", "/reports": "/profile?home=1",
        "/profile": "/profile?home=1", "/profile/health-profile": "/body",
        "/agent/skills": "/agent", "/agent/personas": "/agent",
        "/system/users-management": "/profile?home=1", "/system/scheduler": "/profile?home=1",
        "/system/personas": "/profile?home=1", "/system/skills": "/profile?home=1",
        "/system/ai": "/profile?home=1", "/system/knowledge": "/profile?home=1",
        "/system/training-library": "/profile?home=1",
    }
    for path, fallback in expected_fallbacks.items():
        assert f"'{path}': '{fallback}'" in app_js
    assert "path.indexOf('/system/users-management/') === 0" in app_js
    assert "path.indexOf('/system/') === 0" in app_js

    # 动态注入依赖 .content 内存在 .page-head；无页头的用户详情改用静态返回键
    dynamic_head_templates = [
        "agent/skills.html", "agent/personas.html", "report/index.html",
        "diet/report.html",
        "profile/index.html", "profile/health_profile.html",
        "training/index.html", "swim/index.html", "dance/index.html",
        "cycle/index.html", "state_record/index.html", "state_record/home.html",
        "system/users_management.html", "system/scheduler.html", "system/personas.html",
        "system/skills.html", "system/knowledge.html", "system/ai.html",
        "system/training_library.html",
    ]
    for rel in dynamic_head_templates:
        html = (mobile / rel).read_text(encoding="utf-8")
        assert 'class="page-head' in html, f"{rel} 缺少 .page-head，无法注入返回键"

    ud = (mobile / "system" / "user_detail.html").read_text(encoding="utf-8")
    assert 'href="/system/users-management"' in ud and 'data-mobile-back="1"' in ud
    # 用户详情页头会被脚本重绘，静态返回键必须在脚本生成的 HTML 里同样带标记
    ud_js = (static / "js" / "system_user_detail.js").read_text(encoding="utf-8")
    assert ud_js.count('href="/system/users-management" data-mobile-back="1"') == 2
    tl = (mobile / "training_library" / "index.html").read_text(encoding="utf-8")
    assert 'class="archive-back tl-back" href="/profile?home=1"' in tl

    # 从「我的」进入的六类归档页均有静态返回（records-focus 时跳过动态注入）
    for rel in ("body/index.html", "cycle/index.html", "training/index.html",
                "swim/index.html", "dance/index.html", "state_record/index.html"):
        html = (mobile / rel).read_text(encoding="utf-8")
        assert 'request.query_params.get(\'records\') == \'1\'' in html
        assert 'class="archive-back" href="/profile?home=1"' in html

    # 官方动作库返回键独占一行，避免把 flex 页头标题/新增按钮挤坏
    css = (static / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")
    assert "body.mobile-view .stl-page .stl-head > .mobile-back" in css


def test_mobile_swim_dance_daily_cards_replace_horizontal_tables():
    root = Path(templates.env.loader.searchpath[0])
    static = root.parent / "static"
    swim_js = (static / "js" / "swim.js").read_text(encoding="utf-8")
    dance_js = (static / "js" / "dance.js").read_text(encoding="utf-8")
    css = (static / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")

    # 手机端当日计划/记录渲染卡片，桌面端保留原表格
    assert "const mobileView = document.body.classList.contains('mobile-view');" in swim_js
    assert "const mobileView = document.body.classList.contains('mobile-view');" in dance_js
    for js in (swim_js, dance_js):
        assert "daily-tables" in js and "daily-mcards" in js
        assert "mobileView ? '<div class=\"daily-mcards" in js
    assert "function swimDayCard(r)" in swim_js and "function danceDayCard(r)" in dance_js
    # 泳姿/舞蹈类型、指标、备注与卡片操作均保留
    assert "App.previewText(r.practice_plan, 15)" in swim_js
    assert "data-daily=\"todo\"" in swim_js and "data-daily=\"edit\"" in swim_js
    assert "dance_type" in dance_js and "STAR_TEXT[r.stars]" in dance_js
    assert "data-daily=\"todo\"" in dance_js and "data-daily=\"edit\"" in dance_js

    # 手机端样式：隐藏裸表，卡片自适应，不再出现横向滚动条
    for marker in (
        "body.mobile-view .daily-tables { display: none !important; }",
        "body.mobile-view .daily-mcards {",
        "body.mobile-view .daily-mcard {",
        "body.mobile-view .daily-mcard .di-metrics {",
        "body.mobile-view .daily-mcard .di-actions .btn {",
        "body.mobile-view .swim-mcard .di-chip { background: #eef5ff; color: #3679c4; }",
        "@media (max-width: 360px) {",
    ):
        assert marker in css

    swim_tpl = (root / "mobile" / "swim" / "index.html").read_text(encoding="utf-8")
    dance_tpl = (root / "mobile" / "dance" / "index.html").read_text(encoding="utf-8")
    assert "/static/js/swim.js?v=20261225a" in swim_tpl
    assert "/static/js/dance.js?v=20261225a" in dance_tpl


def test_mobile_overview_advice_unread_marker():
    root = Path(__file__).resolve().parents[1]
    templates_dir = Path(templates.env.loader.searchpath[0])
    overview = (templates_dir / "mobile" / "overview" / "index.html").read_text(encoding="utf-8")
    assert "advice.get('unread')" in overview
    assert 'class="advice-unread" aria-hidden="true"></span>' in overview
    assert 'class="advice-unread" aria-hidden="true">!</span>' not in overview
    advice_js = (root / "app/static/mobile/js/advice.js").read_text(encoding="utf-8")
    assert "clearAdviceUnread" in advice_js
    assert "/api/daily-advice/viewed" in advice_js
    css = (root / "app/static/mobile/css/ui-v3.css").read_text(encoding="utf-8")
    assert ".mobile-view .advice-unread {" in css
    assert "background: var(--m-accent-deep);" in css
    assert "background: #ff7763;" not in css


def test_mobile_quick_state_unread_prompt_markup():
    """V2.90：心情/食欲/肌肉疼痛入口显示未填未点开提示，点开即清除并调用标记接口。"""
    root = Path(__file__).resolve().parents[1]
    templates_dir = Path(templates.env.loader.searchpath[0])
    checks = (
        (templates_dir / "mobile" / "body" / "index.html", "mood", "心情记录"),
        (templates_dir / "mobile" / "diet" / "index.html", "appetite", "食欲状况"),
        (templates_dir / "mobile" / "training" / "index.html", "myalgia", "肌肉疼痛状况"),
    )
    for path, type_key, label in checks:
        html = path.read_text(encoding="utf-8")
        assert f"get('{type_key}')" in html
        assert 'class="quick-state-dot" aria-hidden="true"></span>' in html
        assert 'class="quick-state-dot" aria-hidden="true">!</span>' not in html
        assert "data-quick-prompt=" in html
        assert "quick-state.js?v=20261226c" in html
    quick_js = (root / "app/static/mobile/js/quick-state.js").read_text(encoding="utf-8")
    for marker in ("syncPrompt", "dataset.quickPrompt", "quick-state-dot",
                   "/api/state-record/quick-viewed", "window.QuickState"):
        assert marker in quick_js
    assert "dot.textContent = '!'" not in quick_js
    training_js = (root / "app/static/js/training.js").read_text(encoding="utf-8")
    assert "dataset.date = day" in training_js and "QuickState.sync" in training_js
    css = (root / "app/static/mobile/css/ui-v3.css").read_text(encoding="utf-8")
    assert "body.mobile-view .quick-state-dot {" in css
    assert "background: var(--m-accent-deep);" in css
    assert "background: #ff7763;" not in css
    templating = (root / "app/core/templating.py").read_text(encoding="utf-8")
    assert "quick_state_prompts" in templating and "quick_prompts" in templating
    router = (root / "app/modules/state_record/router_api.py").read_text(encoding="utf-8")
    assert '"/quick-viewed"' in router
    for tpl in ("body/index.html", "diet/index.html", "training/index.html"):
        assert "quick_state_prompts" in (templates_dir / "mobile" / tpl).read_text(encoding="utf-8")


def test_mobile_quick_state_prompt_and_date_picker():
    """V2.92：快捷状态弹窗顶部主题色引导语，日期胶囊点击唤起日期选择并重新读取当日记录。"""
    root = Path(__file__).resolve().parents[1]
    quick_js = (root / "app/static/mobile/js/quick-state.js").read_text(encoding="utf-8")
    for marker in ("记录一下今天的心情吧~", "记录一下今天的食欲吧~", "记录一下今天的肌肉疼痛状况吧~",
                   'id="qsPrompt"', 'class="qs-date-pick"', 'id="qsDate"', 'type="date"',
                   "onDateChange", "/api/state-record/daily?date="):
        assert marker in quick_js
    assert "qs-prev" not in quick_js and "qs-next" not in quick_js and "前一天" not in quick_js
    css = (root / "app/static/mobile/css/ui-v3.css").read_text(encoding="utf-8")
    assert "body.mobile-view .qs-prompt {" in css
    assert "color: var(--m-accent-deep);" in css
    assert "body.mobile-view .qs-date-pick {" in css
    assert "body.mobile-view .qs-date-input {" in css


def test_system_save_success_uses_centered_alert_dialog():
    """V2.95：内置角色/技能/知识库/AI 配置保存成功改用居中结果弹窗，不再用底部 toast。"""
    root = Path(__file__).resolve().parents[1]
    for app_js in (root / "app/static/js/common.js", root / "app/static/mobile/js/app.js"):
        text = app_js.read_text(encoding="utf-8")
        for marker in ("alertDialog(opts = {})", "id = 'alertMask'", "alert-mask", "alert-modal",
                       'role="alertdialog"', "App.openModal('alertMask')"):
            assert marker in text
    for name in ("system_personas.js", "system_skills.js", "system_knowledge.js", "system_ai.js"):
        js = (root / "app/static/js" / name).read_text(encoding="utf-8")
        assert "App.alertDialog(" in js
    assert 'App.toast("来源已保存，已生效")' not in (root / "app/static/js/system_ai.js").read_text(encoding="utf-8")
    assert 'App.toast("已保存")' not in (root / "app/static/js/system_skills.js").read_text(encoding="utf-8")
    assert 'App.toast("知识库已保存")' not in (root / "app/static/js/system_knowledge.js").read_text(encoding="utf-8")
    desktop_css = (root / "app/static/css/base.css").read_text(encoding="utf-8")
    mobile_css = (root / "app/static/mobile/css/ui-v3.css").read_text(encoding="utf-8")
    assert ".modal-mask.alert-mask { z-index: 130; align-items: center; justify-content: center; }" in desktop_css
    assert "body.mobile-view .modal-mask.alert-mask { align-items: center; justify-content: center; }" in mobile_css
    assert "body.mobile-view .modal.alert-modal" in mobile_css


def test_mobile_swim_dance_header_actions_share_title_row():
    root = Path(templates.env.loader.searchpath[0])
    static = root.parent / "static"
    for rel in ("swim/index.html", "dance/index.html"):
        html = (root / "mobile" / rel).read_text(encoding="utf-8")
        assert '<div class="page-head sport-head">' in html
    css = (static / "mobile" / "css" / "ui-v3.css").read_text(encoding="utf-8")
    for marker in (
        "body.mobile-view .page-head.sport-head {",
        "body.mobile-view .page-head.sport-head > .mobile-back,",
        "body.mobile-view .page-head.sport-head > .archive-back {",
        "body.mobile-view .page-head.sport-head > h1 {",
        "body.mobile-view .page-head.sport-head .page-head-actions {",
        "flex-wrap: nowrap !important;",
        "margin: 0 0 0 auto !important;",
    ):
        assert marker in css
