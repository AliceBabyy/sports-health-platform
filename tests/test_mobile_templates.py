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
    assert body_home.index('id="btnAddBasic"') > body_home.index("stat_card('当前体重'")
    assert body_home.index('id="btnAddBasic"') < body_home.index("stat_card('身高'")
    assert body_home.index('id="btnAddGirth"') < body_home.index("('chest','胸围')")

    agent = (mobile / "agent" / "index.html").read_text(encoding="utf-8")
    assert "mobile/js/pages/agent-model.js" in agent
    desktop_agent = (root / "agent" / "index.html").read_text(encoding="utf-8")
    assert "agent-model.js" not in desktop_agent

    app_js = (root.parent / "static" / "mobile" / "js" / "app.js").read_text(encoding="utf-8")
    assert "isProfileHome" in app_js and "isRecordHome" in app_js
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
    ):
        assert marker in css
