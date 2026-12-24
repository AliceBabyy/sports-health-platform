/* 随记页 /notes：便签墙（就地编辑 / 收起展开 / 拖拽排序）+ 笔记分页列表 + 详情/编辑弹窗。
   Markdown 渲染与序列化统一走 markdown.js 的 App.md，不在本文件另写一套。 */
(function () {
  const STICKY_PREVIEW = 9;
  const esc = App.escapeHtml;
  // 便签底色（与后端 NOTE_COLORS 一致）；paper 为默认白底，不额外加类
  const COLORS = [
    ["paper", "纸白"], ["butter", "奶油黄"], ["mint", "薄荷绿"], ["sky", "雾霾蓝"],
    ["blossom", "樱粉"], ["lilac", "香芋紫"], ["peach", "蜜桃橙"],
  ];

  const ICON_EDIT =
    '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M11.1 2.6l2.3 2.3-7.9 7.9H3.2v-2.3z" stroke-linejoin="round"/></svg>';
  const ICON_DEL =
    '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M2.8 4.4h10.4M6.2 4.4V2.9h3.6v1.5M4.6 4.4l.6 8.4h5.6l.6-8.4"/></svg>';
  const ICON_LIST =
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M6 4h7.4M6 8h7.4M6 12h7.4"/><circle cx="3" cy="4" r=".9" fill="currentColor" stroke="none"/>' +
    '<circle cx="3" cy="8" r=".9" fill="currentColor" stroke="none"/><circle cx="3" cy="12" r=".9" fill="currentColor" stroke="none"/></svg>';
  const ICON_LINK =
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M6.6 9.4a2.6 2.6 0 0 0 3.7 0l2-2a2.6 2.6 0 0 0-3.7-3.7l-1 1"/>' +
    '<path d="M9.4 6.6a2.6 2.6 0 0 0-3.7 0l-2 2a2.6 2.6 0 0 0 3.7 3.7l1-1"/></svg>';
  const ICON_PIN =
    '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M6 2.2h4M7 2.2v4L5.2 8.4v1.3h5.6V8.4L9 6.2v-4M8 9.7v4.1" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ICON_COPY =
    '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<rect x="5.3" y="5.3" width="8" height="8" rx="1.2"/>' +
    '<path d="M3.2 10.7V3.7c0-.7.5-1.2 1.2-1.2h6.9" stroke-linecap="round"/></svg>';

  const state = {
    stickies: Array.isArray(window.INIT_STICKIES) ? window.INIT_STICKIES.slice() : [],
    showAllStickies: false,
    expanded: {},
    editingSticky: null,     // { id:number|null, title, content }
    stickyOriginal: "",
    notes: window.INIT_NOTES || { list: [], total: 0, page: 1, page_size: 5, pages: 0, keyword: "" },
    keyword: (window.INIT_NOTES && window.INIT_NOTES.keyword) || "",
    page: (window.INIT_NOTES && window.INIT_NOTES.page) || 1,
    detail: null,
    detailMode: "text",      // text | chunks
    detailChunks: null,
    detailChunksLoading: false,
    editingNote: null,       // { id:number|null, ... }
    noteOriginal: "",
    saving: false,
    dragId: null,
    stickyRange: null,       // 最近一次留在便签编辑器内的选区（触屏点工具条时恢复）
  };

  let lastTouchAt = 0;
  let lastPointerType = "";
  document.addEventListener("touchstart", function () { lastTouchAt = Date.now(); }, { capture: true, passive: true });
  document.addEventListener("pointerdown", function (e) { lastPointerType = e.pointerType || ""; }, true);
  function isTouchTap() { return lastPointerType === "touch" || Date.now() - lastTouchAt < 800; }

  document.addEventListener("selectionchange", function () {
    if (!state.editingSticky) return;
    const editor = $("stickyEditor");
    const sel = window.getSelection();
    if (editor && sel && sel.rangeCount && editor.contains(sel.anchorNode)) {
      state.stickyRange = sel.getRangeAt(0).cloneRange();
    }
  });

  function fmtTime(iso) {
    if (!iso) return "—";
    return String(iso).replace("T", " ").slice(0, 16);
  }

  async function writeClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) {
      // 局域网 HTTP 不是安全上下文，navigator.clipboard 不可用时走后备方案
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      ta.style.pointerEvents = "none";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      ta.remove();
      return ok;
    }
  }

  async function copySticky(s) {
    const title = (s.title || "").trim();
    const content = (s.content || "").trim();
    const text = title && content ? title + "\n\n" + content : (content || title);
    if (!text) { App.toast("这条便签没有可复制的内容", true); return; }
    const ok = await writeClipboard(text);
    App.toast(ok ? "便签已复制" : "复制失败，请手动选择文字", !ok);
  }

  function $(id) { return document.getElementById(id); }

  /* ================= 便签 ================= */

  function stickyCardHtml(s, pinned) {
    const expanded = !!state.expanded[s.id];
    const color = s.color && s.color !== "paper" ? " is-color-" + s.color : "";
    return '<article class="note-card' + color + (pinned ? " is-pinned" : "") + '" data-id="' + s.id + '">' +
      '<div class="nc-head">' +
        (pinned
          ? '<span class="nc-pin" title="已置顶">' + ICON_PIN + '<span class="nc-pin-text">置顶</span></span>'
          : '<span class="nc-grip" title="拖动调整顺序">⠿</span>') +
        '<div class="nc-title' + (s.title ? "" : " is-empty") + '" title="' + esc(s.title) + '">' + esc(s.title) + '</div>' +
        '<div class="nc-tools">' +
          '<button type="button" class="nc-tool" data-sticky-act="copy" title="复制" aria-label="复制便签">' + ICON_COPY + '</button>' +
          '<button type="button" class="nc-tool' + (pinned ? " is-on" : "") + '" data-sticky-act="pin" title="' +
            (pinned ? "取消置顶" : "置顶") + '" aria-label="' + (pinned ? "取消置顶" : "置顶") + '">' + ICON_PIN + '</button>' +
          '<button type="button" class="nc-tool" data-sticky-act="edit" title="编辑" aria-label="编辑">' + ICON_EDIT + '</button>' +
          '<button type="button" class="nc-tool" data-sticky-act="delete" title="删除" aria-label="删除">' + ICON_DEL + '</button>' +
        '</div>' +
      '</div>' +
      '<div class="nc-body md' + (expanded ? "" : " clamped") + '">' + App.md.toHtml(s.content) + '</div>' +
      '<button type="button" class="nc-more" data-sticky-act="more" hidden>展开</button>' +
      '<div class="nc-foot">' +
        '<span>' + fmtTime(s.updated_at) + '</span><span class="nc-dot"></span>' +
        '<span class="nc-count">' + (s.char_count || 0) + ' 字</span>' +
      '</div>' +
      '</article>';
  }

  function stickyEditorHtml() {
    const draft = state.editingSticky;
    const color = draft.color || "paper";
    const colorClass = color !== "paper" ? " is-color-" + color : "";
    return '<article class="note-card is-editing' + colorClass + '" data-id="' + (draft.id == null ? "new" : draft.id) + '">' +
      '<div class="nc-head">' +
        '<span class="nc-grip" aria-hidden="true">⠿</span>' +
        '<input class="nc-title-input" id="stickyTitle" maxlength="120" placeholder="便签标题（可空）" value="' + esc(draft.title || "") + '">' +
      '</div>' +
      '<div class="nc-colors" role="group" aria-label="便签颜色">' +
        '<span class="nc-color-label">颜色</span>' +
        COLORS.map(function (item) {
          return '<button type="button" class="nc-color' + (item[0] === color ? " is-active" : "") +
            '" data-color="' + item[0] + '" title="' + item[1] + '" aria-label="' + item[1] + '"></button>';
        }).join("") +
      '</div>' +
      '<div class="md-toolbar" id="stickyToolbar">' +
        '<button type="button" class="md-btn" data-sticky-cmd="bold" title="加粗"><span class="b">B</span></button>' +
        '<button type="button" class="md-btn" data-sticky-cmd="italic" title="斜体"><span class="i">I</span></button>' +
        '<button type="button" class="md-btn" data-sticky-cmd="underline" title="下划线"><span class="u">U</span></button>' +
        '<button type="button" class="md-btn" data-sticky-cmd="strike" title="删除线"><span class="s">S</span></button>' +
        '<button type="button" class="md-btn" data-sticky-cmd="ul" title="列表化">☰</button>' +
        '<span class="md-sep"></span>' +
        '<span class="md-hint">选中文字后点按钮</span>' +
      '</div>' +
      '<div class="nc-editor md" id="stickyEditor" contenteditable="true" spellcheck="false"></div>' +
      '<div class="nc-edit-foot">' +
        '<span class="nc-count" id="stickyCount">0 字</span>' +
        '<span style="margin-left:auto"></span>' +
        '<button type="button" class="btn btn-sm" data-sticky-act="cancel">取消</button>' +
        '<button type="button" class="btn btn-sm btn-primary" data-sticky-act="save">保存</button>' +
      '</div>' +
      '</article>';
  }

  function renderStickies() {
    const pinnedList = state.stickies.filter(function (s) { return s.pinned; });
    const normalList = state.stickies.filter(function (s) { return !s.pinned; });
    const editing = state.editingSticky;

    let pinnedHtml = "";
    pinnedList.forEach(function (s) {
      pinnedHtml += (editing && editing.id === s.id) ? stickyEditorHtml() : stickyCardHtml(s, true);
    });
    $("pinnedGrid").innerHTML = pinnedHtml;
    $("stickyPinned").hidden = pinnedList.length === 0;
    $("pinnedCount").textContent = pinnedList.length + " 条";

    const switchMode = !!document.getElementById("notesModeTabs");
    const shown = (switchMode || state.showAllStickies) ? normalList : normalList.slice(0, STICKY_PREVIEW);
    let html = "";
    if (editing && editing.id == null) html += stickyEditorHtml();
    shown.forEach(function (s) {
      html += (editing && editing.id === s.id) ? stickyEditorHtml() : stickyCardHtml(s, false);
    });
    $("noteGrid").innerHTML = html;

    const total = state.stickies.length;
    $("stickyEmpty").hidden = !(total === 0 && !(editing && editing.id == null));

    const toggle = $("btnToggleStickies");
    toggle.hidden = switchMode || normalList.length <= STICKY_PREVIEW;
    toggle.textContent = state.showAllStickies ? "收起" : ("查看全部 " + normalList.length + " 条");

    if (state.editingSticky) {
      const editor = $("stickyEditor");
      // 编辑器内段落用 div：列表 / 引用按钮由浏览器在块级层面操作，不产生 <p><ul> 嵌套
      editor.innerHTML = App.md.toHtml(state.editingSticky.content || "", { paraTag: "div" });
      updateStickyCount();
      editor.focus();
      const range = document.createRange();
      range.selectNodeContents(editor);
      range.collapse(false);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      state.stickyRange = sel.rangeCount ? sel.getRangeAt(0).cloneRange() : null;
    }
    measureClamps();
  }

  function updateStickyCount() {
    const editor = $("stickyEditor");
    const count = $("stickyCount");
    if (!editor || !count) return;
    count.textContent = (editor.innerText || "").replace(/\s/g, "").length + " 字";
  }

  function measureClamps() {
    document.querySelectorAll("#pinnedGrid .note-card:not(.is-editing), #noteGrid .note-card:not(.is-editing)").forEach(function (card) {
      const id = Number(card.dataset.id);
      const body = card.querySelector(".nc-body");
      const more = card.querySelector(".nc-more");
      if (!body || !more) return;
      if (state.expanded[id]) {
        body.classList.remove("clamped");
        more.hidden = false;
        more.textContent = "收起";
        more.classList.add("is-open");
        return;
      }
      body.classList.add("clamped");
      const overflow = body.scrollHeight - body.clientHeight > 2;
      more.hidden = !overflow;
      more.textContent = "展开";
      more.classList.remove("is-open");
      if (!overflow) body.classList.remove("clamped");
    });
  }

  function snapshotSticky() {
    const title = $("stickyTitle");
    const editor = $("stickyEditor");
    return (title ? title.value.trim() : "") + "\u0001" + (editor ? App.md.fromHtml(editor) : "") +
      "\u0001" + ((state.editingSticky && state.editingSticky.color) || "paper");
  }

  function startStickyEdit(s) {
    if (state.editingSticky && !leaveStickyEditor()) return;
    state.editingSticky = {
      id: s ? s.id : null,
      title: s ? s.title : "",
      content: s ? s.content : "",
      color: s ? (s.color || "paper") : "paper",
    };
    state.expanded[s ? s.id : -1] = false;
    renderStickies();
    state.stickyOriginal = snapshotSticky();
  }

  // 换色只改当前卡片与色块选中态，不重渲染，避免丢掉正在输入的内容
  function setStickyColor(color) {
    if (!state.editingSticky) return;
    state.editingSticky.color = color;
    const card = document.querySelector(".note-card.is-editing");
    if (card) {
      card.className = "note-card is-editing" + (color !== "paper" ? " is-color-" + color : "");
      card.querySelectorAll(".nc-color").forEach(function (b) {
        b.classList.toggle("is-active", b.dataset.color === color);
      });
    }
  }

  function leaveStickyEditor() {
    // 返回 false 表示用户选择继续编辑
    if (!state.editingSticky) return true;
    const dirty = snapshotSticky() !== state.stickyOriginal;
    if (!dirty) { state.editingSticky = null; renderStickies(); return true; }
    App.confirmDialog({
      title: "放弃未保存的便签？",
      message: "这条便签还有未保存的内容，离开后无法恢复。",
      confirmText: "放弃修改",
      cancelText: "继续编辑",
    }).then(function (ok) {
      if (!ok) return;
      state.editingSticky = null;
      renderStickies();
    });
    return false;
  }

  async function saveSticky() {
    if (!state.editingSticky || state.saving) return;
    const titleEl = $("stickyTitle");
    const editor = $("stickyEditor");
    if (!titleEl || !editor) return;
    const title = titleEl.value.trim();
    const content = App.md.fromHtml(editor);
    if (!title && !content) { App.toast("便签内容不能为空", true); return; }
    const payload = {
      note_type: "sticky", title: title, content: content,
      color: state.editingSticky.color || "paper",
    };
    state.saving = true;
    try {
      if (state.editingSticky.id == null) {
        await App.api("/api/notes", { method: "POST", body: payload });
        App.toast("便签已保存");
      } else {
        await App.api("/api/notes/" + state.editingSticky.id, { method: "PUT", body: payload });
        App.toast("便签已更新");
      }
      state.editingSticky = null;
      await loadStickies();
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      state.saving = false;
    }
  }

  async function toggleStickyPin(s) {
    try {
      await App.api("/api/notes/" + s.id, {
        method: "PUT",
        body: { note_type: "sticky", pinned: !s.pinned },
      });
      App.toast(s.pinned ? "已取消置顶" : "已置顶");
      await loadStickies();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function deleteSticky(s) {    const ok = await App.confirmDialog({
      title: "删除便签",
      message: "确定删除「" + (s.title || "无标题便签") + "」？删除后不再出现在便签墙。",
      confirmText: "删除",
    });
    if (!ok) return;
    try {
      await App.api("/api/notes/" + s.id, { method: "DELETE" });
      App.toast("便签已删除");
      await loadStickies();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function loadStickies() {
    const res = await App.api("/api/notes/stickies");
    state.stickies = res.list || [];
    renderStickies();
  }

  function stickyExec(cmd) {
    const editor = $("stickyEditor");
    if (!editor) return;
    editor.focus();
    const sel = window.getSelection();
    // 触屏点按钮时焦点/选区可能先丢到按钮上：恢复到最近一次在编辑器内的选区再执行
    if (state.stickyRange && sel && (sel.rangeCount === 0 || !editor.contains(sel.anchorNode))) {
      try {
        sel.removeAllRanges();
        sel.addRange(state.stickyRange);
      } catch (e) { /* 选区失效则按当前光标执行 */ }
    }
    if (cmd === "bold") document.execCommand("bold");
    else if (cmd === "italic") document.execCommand("italic");
    else if (cmd === "underline") document.execCommand("underline");
    else if (cmd === "strike") document.execCommand("strikeThrough");
    else if (cmd === "ul") document.execCommand("insertUnorderedList");
    const cur = window.getSelection();
    if (cur && cur.rangeCount && editor.contains(cur.anchorNode)) {
      state.stickyRange = cur.getRangeAt(0).cloneRange();
    }
    updateStickyCount();
  }

  function bindStickyGrid() {
    const grid = $("noteGrid");
    const pinnedGrid = $("pinnedGrid");

    // 置顶栏也是独立的便签网格，复制 / 置顶 / 编辑 / 删除都要能响应
    [grid, pinnedGrid].forEach(function (container) {
      if (!container) return;

      container.addEventListener("input", function (e) {
        if (e.target.id === "stickyEditor") updateStickyCount();
      });

      container.addEventListener("click", function (e) {
        const colorBtn = e.target.closest("[data-color]");
        if (colorBtn) { setStickyColor(colorBtn.dataset.color); return; }
        const cmdBtn = e.target.closest("[data-sticky-cmd]");
        if (cmdBtn) { stickyExec(cmdBtn.dataset.stickyCmd); return; }
        const actBtn = e.target.closest("[data-sticky-act]");
        const card = e.target.closest(".note-card");
        if (!actBtn) {
          // 触屏没有 hover 工具条：点便签标题或正文直接进入就地编辑（桌面仍走 hover 工具条）
          if (card && !card.classList.contains("is-editing") && isTouchTap() &&
              e.target.closest(".nc-body, .nc-title") && !e.target.closest("a")) {
            const sel = window.getSelection();
            if (sel && !sel.isCollapsed) return;   // 正在选文字，保留选区
            const id = Number(card.dataset.id);
            const s = state.stickies.find(function (item) { return item.id === id; });
            if (s) startStickyEdit(s);
          }
          return;
        }
        const act = actBtn.dataset.stickyAct;
        if (act === "save") { saveSticky(); return; }
        if (act === "cancel") { leaveStickyEditor(); return; }
        const id = Number(card && card.dataset.id);
        const s = state.stickies.find(function (item) { return item.id === id; });
        if (!s) return;
        if (act === "copy") copySticky(s);
        else if (act === "edit") startStickyEdit(s);
        else if (act === "delete") deleteSticky(s);
        else if (act === "pin") toggleStickyPin(s);
        else if (act === "more") {
          state.expanded[id] = !state.expanded[id];
          renderStickies();
        }
      });

      // 触屏点编辑工具条/色板不抢编辑器焦点与选区，保证选中文字后点加粗仍然生效
      container.addEventListener("pointerdown", function (e) {
        if (e.target.closest(".note-card.is-editing") && e.target.closest(".md-btn")) {
          e.preventDefault();
        }
      }, { passive: false });

      // 拖拽只在按手柄时开启，避免正文里的文字选不中；工具条按钮不抢焦点，保住正文选区
      container.addEventListener("mousedown", function (e) {
        if (e.target.closest(".md-btn")) { e.preventDefault(); return; }
        const card = e.target.closest(".note-card");
        if (!card || card.classList.contains("is-editing")) return;
        card.draggable = !!e.target.closest(".nc-grip");
      });
    });

    document.addEventListener("mouseup", function () {
      grid.querySelectorAll('.note-card[draggable="true"]').forEach(function (c) { c.draggable = false; });
    });

    grid.addEventListener("dragstart", function (e) {
      const card = e.target.closest(".note-card");
      if (!card || card.classList.contains("is-editing")) { e.preventDefault(); return; }
      if (!e.target.closest(".nc-grip")) { e.preventDefault(); return; }
      state.dragId = Number(card.dataset.id);
      card.classList.add("is-dragging");
      e.dataTransfer.effectAllowed = "move";
      try { e.dataTransfer.setData("text/plain", String(state.dragId)); } catch (err) { /* 忽略 */ }
    });

    grid.addEventListener("dragover", function (e) {
      if (state.dragId == null) return;
      e.preventDefault();
      const card = e.target.closest(".note-card");
      const dragging = grid.querySelector(".note-card.is-dragging");
      if (!card || !dragging || card === dragging || card.classList.contains("is-editing")) return;
      const rect = card.getBoundingClientRect();
      const after = (e.clientY - rect.top) > rect.height / 2;
      grid.insertBefore(dragging, after ? card.nextSibling : card);
    });

    grid.addEventListener("dragend", function () {
      const dragging = grid.querySelector(".note-card.is-dragging");
      if (dragging) dragging.classList.remove("is-dragging");
      if (state.dragId == null) return;
      state.dragId = null;
      const shownIds = Array.prototype.map.call(
        grid.querySelectorAll(".note-card:not(.is-editing)"),
        function (c) { return Number(c.dataset.id); }
      );
      const rest = state.stickies.map(function (s) { return s.id; }).filter(function (id) {
        return shownIds.indexOf(id) < 0;
      });
      persistStickyOrder(shownIds.concat(rest));
    });
  }

  async function persistStickyOrder(ids) {
    const before = state.stickies.map(function (s) { return s.id; }).join(",");
    if (before === ids.join(",")) return;
    try {
      await App.api("/api/notes/reorder", { method: "POST", body: { ids: ids } });
      await loadStickies();
    } catch (err) {
      App.toast(err.message, true);
      await loadStickies();
    }
  }

  /* ================= 笔记列表 ================= */

  function renderNotes() {
    const body = $("noteBody");
    const data = state.notes;
    if (!data.list.length) {
      body.innerHTML = '<tr><td colspan="4"><div class="empty-state">' +
        (state.keyword ? "没有匹配「" + esc(state.keyword) + "」的笔记。" : "还没有笔记，点「新建笔记」写一篇。") +
        '</div></td></tr>';
    } else {
      body.innerHTML = data.list.map(function (n) {
        return '<tr data-id="' + n.id + '"' + (n.pinned ? ' class="is-pinned"' : "") + '>' +
          '<td class="col-title cell-lead" data-label="标题" title="' + esc(n.title) + '"><div class="col-title-inner">' +
            '<button type="button" class="pin-btn' + (n.pinned ? " is-on" : "") + '" data-note-act="pin" title="' +
              (n.pinned ? "取消置顶" : "置顶") + '" aria-label="' + (n.pinned ? "取消置顶" : "置顶") + '">' + ICON_PIN + '</button>' +
            '<span class="col-title-text">' + esc(n.title) + '</span>' +
            (n.pinned ? '<span class="pin-tag">置顶</span>' : "") +
          '</div></td>' +
          '<td class="col-sum" data-label="摘要" title="' + esc(n.summary || "") + '">' +
            (n.summary ? esc(n.summary) : '<span style="color:var(--color-text-tertiary)">—</span>') + '</td>' +
          '<td class="col-time" data-label="更新时间">' + fmtTime(n.updated_at) + '</td>' +
          '<td data-label="操作"><div class="op-cell">' +
            '<button type="button" class="btn btn-sm" data-note-act="detail">查看详情</button>' +
            '<button type="button" class="btn btn-sm" data-note-act="edit">编辑</button>' +
            '<button type="button" class="btn btn-sm btn-danger" data-note-act="delete">删除</button>' +
          '</div></td></tr>';
      }).join("");
    }
    renderNotePagination();
  }

  function renderNotePagination() {
    const wrap = $("notePagination");
    const res = state.notes;
    if (!res.total) { wrap.innerHTML = ""; return; }
    let html = '<div class="pagination"><span>共 ' + res.total + ' 条 · 每页 ' + res.page_size + ' 条</span>';
    if (res.pages > 1) {
      html += '<button class="btn btn-sm" data-pg="' + (res.page - 1) + '" ' + (res.page <= 1 ? "disabled" : "") + '>上一页</button>';
      for (let p = 1; p <= res.pages; p++) {
        html += '<button class="btn btn-sm ' + (p === res.page ? "active" : "") + '" data-pg="' + p + '">' + p + '</button>';
      }
      html += '<button class="btn btn-sm" data-pg="' + (res.page + 1) + '" ' + (res.page >= res.pages ? "disabled" : "") + '>下一页</button>';
    }
    wrap.innerHTML = html + "</div>";
  }

  async function loadNotes(page) {
    state.page = Math.max(1, page || 1);
    const url = "/api/notes?page=" + state.page + "&page_size=" + (window.NOTES_PAGE_SIZE || 5) +
      "&q=" + encodeURIComponent(state.keyword);
    const res = await App.api(url);
    state.notes = res;
    renderNotes();
  }

  /* ================= 笔记详情 ================= */

  function renderDetailMeta(n) {
    return '<span class="tag tag-gray no-dot">笔记</span>' +
      '<span>创建于 ' + fmtTime(n.created_at) + '</span><span class="nc-dot"></span>' +
      '<span>更新于 ' + fmtTime(n.updated_at) + '</span><span class="nc-dot"></span>' +
      '<span>' + (n.char_count || 0) + ' 字</span>';
  }

  function setDetailMode(mode) {
    state.detailMode = mode;
    const chunks = mode === "chunks";
    $("detailNoteBody").hidden = chunks;
    $("detailChunksBody").hidden = !chunks;
    $("btnDetailChunks").textContent = chunks ? "返回全文" : "块视图";
    $("detailNoteHint").textContent = chunks
      ? "块视图显示切块边界与版本指纹，点块可定位高亮"
      : "点击遮罩不会关闭，避免误触丢失阅读位置";
    if (chunks) $("detailChunksBody").scrollTop = 0;
    else $("detailNoteBody").scrollTop = 0;
  }

  function renderDetailChunks(data) {
    const chunks = data.chunks || [];
    if (!chunks.length) {
      $("detailChunksBody").innerHTML = '<p class="nm-tip">这篇笔记还没有切块，保存一次正文即可生成。</p>';
      return;
    }
    const summary = "共 " + (data.total || chunks.length) + " 块" +
      (data.truncated ? "，仅显示前 " + chunks.length + " 块" : "") +
      " · 块内偏移相对整篇正文";
    let html = '<div class="chunk-summary">' + esc(summary) + "</div>";
    chunks.forEach(function (chunk) {
      const heading = chunk.heading_path ? esc(chunk.heading_path) : "正文开头";
      const hash = String(chunk.text_hash || "").slice(0, 8);
      html += '<article class="chunk-card" data-chunk-id="' + chunk.chunk_id + '" tabindex="0">' +
        '<div class="chunk-card-head">' +
        '<span class="chunk-no">#' + chunk.ordinal + "</span>" +
        '<span class="chunk-heading">' + heading + "</span>" +
        '<span class="chunk-fact">' + chunk.chars + " 字</span>" +
        '<span class="chunk-fact chunk-range">' + chunk.start_offset + "–" + chunk.end_offset + "</span>" +
        '<span class="chunk-hash">' + esc(hash) + "</span>" +
        "</div>" +
        '<pre class="chunk-text">' + esc(chunk.text || "") + "</pre>" +
        "</article>";
    });
    $("detailChunksBody").innerHTML = html;
  }

  async function loadDetailChunks() {
    if (state.detailChunks || state.detailChunksLoading || !state.detail) return;
    state.detailChunksLoading = true;
    $("detailChunksBody").innerHTML = '<p class="nm-tip">正在读取切块…</p>';
    try {
      const data = await App.api("/api/notes/" + state.detail.id + "/chunks");
      state.detailChunks = data;
      renderDetailChunks(data);
    } catch (err) {
      $("detailChunksBody").innerHTML = '<p class="nm-tip">' + esc(err.message) + "</p>";
    } finally {
      state.detailChunksLoading = false;
    }
  }

  function toggleDetailChunks() {
    if (state.detailMode === "chunks") {
      setDetailMode("text");
      return;
    }
    setDetailMode("chunks");
    loadDetailChunks();
  }

  function openDetail(note) {
    state.detail = note;
    state.detailChunks = null;
    state.detailChunksLoading = false;
    $("detailNoteTitle").textContent = note.title || "无标题笔记";
    $("detailNoteMeta").innerHTML = renderDetailMeta(note);
    $("detailNoteBody").innerHTML = App.md.toHtml(note.content) || '<p class="nm-tip">（这篇笔记还没有正文）</p>';
    $("detailChunksBody").innerHTML = "";
    setDetailMode("text");
    App.openModal("noteDetailModal");
  }

  /* ================= 笔记编辑 ================= */

  function snapshotNote() {
    return [$("editNoteTitleInput").value.trim(), $("editNoteSummary").value.trim(),
      $("editNoteSort").value.trim(), App.md.fromHtml($("noteEditor"))].join("\u0001");
  }

  function updateNoteHint() {
    const text = ($("noteEditor").innerText || "").replace(/\s/g, "").length;
    $("editNoteHint").textContent = text + " 字" + (state.noteOriginal && snapshotNote() !== state.noteOriginal ? " · 未保存" : "");
  }

  function openNoteEditor(note) {
    state.editingNote = note || null;
    $("editNoteTitle").textContent = note ? "编辑笔记" : "新建笔记";
    $("editNoteMeta").textContent = note
      ? "更新于 " + fmtTime(note.updated_at) + " · 正文所见即所得，支持插入表格"
      : "正文所见即所得，支持标题、列表、引用、代码与表格";
    $("editNoteTitleInput").value = note ? (note.title || "") : "";
    $("editNoteSummary").value = note ? (note.summary || "") : "";
    $("editNoteSort").value = note && note.sort != null ? note.sort : "";
    $("noteEditor").innerHTML = App.md.toHtml(note ? note.content : "", { paraTag: "div" });
    state.noteOriginal = snapshotNote();
    updateNoteHint();
    App.openModal("noteEditModal");
    syncTableHint();
    setTimeout(function () {
      ($("editNoteTitleInput")).focus();
    }, 30);
  }

  function closeNoteEditor() {
    state.noteOriginal = "";
    state.editingNote = null;
    App.closeModal("noteEditModal");
  }

  function requestCloseNoteEditor() {
    const dirty = state.noteOriginal && snapshotNote() !== state.noteOriginal;
    if (!dirty) { closeNoteEditor(); return; }
    App.confirmDialog({
      title: "放弃未保存的修改？",
      message: "这篇笔记有未保存的修改，关闭后无法恢复。",
      confirmText: "放弃修改",
      cancelText: "继续编辑",
    }).then(function (ok) { if (ok) closeNoteEditor(); });
  }

  async function saveNote() {
    if (state.saving) return;
    const title = $("editNoteTitleInput").value.trim();
    if (!title) { App.toast("请填写标题", true); $("editNoteTitleInput").focus(); return; }
    const sortRaw = $("editNoteSort").value.trim();
    const payload = {
      note_type: "note",
      title: title,
      summary: $("editNoteSummary").value.trim() || null,
      content: App.md.fromHtml($("noteEditor")),
      sort: sortRaw === "" ? null : parseInt(sortRaw, 10),
    };
    if (payload.sort != null && Number.isNaN(payload.sort)) { App.toast("排序要填整数", true); return; }
    state.saving = true;
    try {
      if (state.editingNote && state.editingNote.id) {
        await App.api("/api/notes/" + state.editingNote.id, { method: "PUT", body: payload });
        App.toast("笔记已保存");
        closeNoteEditor();
        await loadNotes(state.page);
      } else {
        await App.api("/api/notes", { method: "POST", body: payload });
        App.toast("笔记已新建");
        closeNoteEditor();
        await loadNotes(1);
      }
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      state.saving = false;
    }
  }

  /* ---------- 富文本工具条 ---------- */

  function currentBlockTag() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return "";
    let node = sel.getRangeAt(0).startContainer;
    if (node.nodeType === 3) node = node.parentNode;
    while (node && node.id !== "noteEditor") {
      if (/^(H[1-6]|P|BLOCKQUOTE|LI|DIV)$/.test(node.tagName || "")) return node.tagName;
      node = node.parentNode;
    }
    return "";
  }

  function insertTable(editor) {
    const rows = 3;
    const cols = 3;
    let html = '<table><thead><tr>';
    for (let c = 1; c <= cols; c++) html += '<th>列 ' + c + '</th>';
    html += '</tr></thead><tbody>';
    for (let r = 1; r <= rows; r++) {
      html += '<tr>';
      for (let c = 1; c <= cols; c++) html += '<td><br></td>';
      html += '</tr>';
    }
    html += '</tbody></table><p><br></p>';
    editor.focus();
    document.execCommand("insertHTML", false, html);
  }

  function wrapCode(editor) {
    const sel = window.getSelection();
    const text = sel && sel.rangeCount ? sel.toString() : "";
    editor.focus();
    document.execCommand("insertHTML", false, "<code>" + esc(text || "代码") + "</code>");
  }

  function insertLink() {
    const sel = window.getSelection();
    const text = sel && sel.rangeCount ? sel.toString().trim() : "";
    const url = window.prompt("链接地址（http/https 开头）", "https://");
    if (!url || !/^https?:\/\//i.test(url)) return;
    if (text) document.execCommand("createLink", false, url);
    else document.execCommand("insertHTML", false, '<a href="' + esc(url) + '">' + esc(url) + "</a>");
  }

  function editorExec(cmd) {
    const editor = $("noteEditor");
    editor.focus();
    if (cmd === "bold") document.execCommand("bold");
    else if (cmd === "italic") document.execCommand("italic");
    else if (cmd === "strike") document.execCommand("strikeThrough");
    else if (cmd === "h2") document.execCommand("formatBlock", false, currentBlockTag() === "H2" ? "p" : "h2");
    else if (cmd === "quote") document.execCommand("formatBlock", false, currentBlockTag() === "BLOCKQUOTE" ? "p" : "blockquote");
    else if (cmd === "code") wrapCode(editor);
    else if (cmd === "ul") document.execCommand("insertUnorderedList");
    else if (cmd === "ol") document.execCommand("insertOrderedList");
    else if (cmd === "hr") document.execCommand("insertHorizontalRule");
    else if (cmd === "table") insertTable(editor);
    else if (cmd === "link") insertLink();
    updateNoteHint();
    syncTableHint();
  }

  function tableOfSelection() {
    const cell = cellOfSelection();
    let node = cell;
    while (node && node.id !== "noteEditor") {
      if (node.tagName === "TABLE") return node;
      node = node.parentNode;
    }
    return null;
  }

  // 光标所在的单元格（<td>/<th>）；不在表格里返回 null
  function cellOfSelection() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return null;
    let node = sel.getRangeAt(0).startContainer;
    if (node.nodeType === 3) node = node.parentNode;
    while (node && node.id !== "noteEditor") {
      if (node.tagName === "TD" || node.tagName === "TH") return node;
      node = node.parentNode;
    }
    return null;
  }

  function makeCell(tag) {
    const cell = document.createElement(tag);
    cell.innerHTML = "<br>";
    return cell;
  }

  function tableBodyOf(table) {
    let body = table.querySelector("tbody");
    if (!body) { body = document.createElement("tbody"); table.appendChild(body); }
    return body;
  }

  function insertRow(cell, below) {
    const tr = cell.parentNode;
    const table = tableOfSelection();
    if (!table) return;
    const cols = tr.children.length;
    const newTr = document.createElement("tr");
    for (let i = 0; i < cols; i++) newTr.appendChild(makeCell("td"));
    if (tr.parentNode.tagName === "THEAD") {
      // 表头行上下都往表体插：新行作为第一条数据行
      const body = tableBodyOf(table);
      body.insertBefore(newTr, body.firstChild);
    } else {
      tr.parentNode.insertBefore(newTr, below ? tr.nextSibling : tr);
    }
    placeCaret(newTr.firstChild);
  }

  function insertCol(cell, right) {
    const cellIndex = cell.cellIndex;
    const table = tableOfSelection();
    if (!table) return;
    table.querySelectorAll("tr").forEach(function (row) {
      const ref = row.children[cellIndex] || null;
      const tag = row.parentNode.tagName === "THEAD" ? "th" : "td";
      const newCell = makeCell(tag);
      if (!ref) row.appendChild(newCell);
      else row.insertBefore(newCell, right ? ref.nextSibling : ref);
    });
    const tr = cell.parentNode;
    const target = tr.children[right ? cellIndex + 1 : cellIndex];
    if (target) placeCaret(target);
  }

  function placeCaret(node) {
    if (!node) return;
    const range = document.createRange();
    range.selectNodeContents(node);
    range.collapse(true);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  function deleteRow(cell) {
    const table = tableOfSelection();
    const tr = cell.parentNode;
    if (!table) return;
    const rows = table.querySelectorAll("tr");
    if (rows.length <= 1) { table.remove(); return; }
    tr.remove();
    const body = table.querySelector("tbody");
    if (body && !body.children.length) body.remove();
    updateNoteHint();
    syncTableHint();
  }

  function deleteCol(cell) {
    const table = tableOfSelection();
    if (!table) return;
    const index = cell.cellIndex;
    const rows = Array.prototype.slice.call(table.querySelectorAll("tr"));
    const widest = rows.reduce(function (max, row) { return Math.max(max, row.children.length); }, 0);
    if (widest <= 1) { table.remove(); return; }
    rows.forEach(function (row) { if (row.children[index]) row.children[index].remove(); });
    updateNoteHint();
    syncTableHint();
  }

  // Tab / Shift+Tab 在表格里跳格；最后一格按 Tab 直接补一行，和常见表格编辑器一致
  function moveCell(backward) {
    const cell = cellOfSelection();
    const table = tableOfSelection();
    if (!cell || !table) return false;
    const cells = Array.prototype.slice.call(table.querySelectorAll("th,td"));
    const idx = cells.indexOf(cell);
    const next = cells[backward ? idx - 1 : idx + 1];
    if (!next) {
      if (backward) { placeCaret(cells[cells.length - 1]); return true; }
      insertRow(cell, true);
      return true;
    }
    placeCaret(next);
    return true;
  }

  function syncTableHint() {
    const hint = $("tableHint");
    const inTable = !!cellOfSelection();
    hint.classList.toggle("is-idle", !inTable);
    hint.querySelectorAll("button[data-table-act]").forEach(function (b) { b.disabled = !inTable; });
  }

  /* ================= 事件绑定 ================= */

  function bindNotes() {
    // 图标类按钮用 SVG，避免 ☰ / 🔗 在不同字体下被渲染成文字或彩色 emoji
    document.querySelectorAll('#noteToolbar [data-cmd="ul"]').forEach(function (b) { b.innerHTML = ICON_LIST; });
    document.querySelectorAll('#noteToolbar [data-cmd="link"]').forEach(function (b) { b.innerHTML = ICON_LINK; });

    $("btnNewSticky").addEventListener("click", function () { startStickyEdit(null); });
    $("btnNewNote").addEventListener("click", function () { openNoteEditor(null); });
    $("btnToggleStickies").addEventListener("click", function () {
      state.showAllStickies = !state.showAllStickies;
      renderStickies();
    });

    let searchTimer = 0;
    const doSearch = function () {
      const kw = $("noteSearch").value.trim();
      if (kw === state.keyword) return;
      state.keyword = kw;
      loadNotes(1).catch(function (err) { App.toast(err.message, true); });
    };
    $("noteSearch").addEventListener("input", function () {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(doSearch, 300);
    });
    $("noteSearch").addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); clearTimeout(searchTimer); doSearch(); }
    });
    $("btnNoteSearch").addEventListener("click", doSearch);

    $("noteBody").addEventListener("click", async function (e) {
      const btn = e.target.closest("[data-note-act]");
      if (!btn) return;
      const tr = btn.closest("tr");
      const id = Number(tr && tr.dataset.id);
      const row = state.notes.list.find(function (n) { return n.id === id; });
      if (!row) return;
      if (btn.dataset.noteAct === "pin") {
        try {
          await App.api("/api/notes/" + id, {
            method: "PUT",
            body: { note_type: "note", pinned: !row.pinned },
          });
          App.toast(row.pinned ? "已取消置顶" : "已置顶，排到列表最前");
          await loadNotes(1);
        } catch (err) { App.toast(err.message, true); }
        return;
      }
      if (btn.dataset.noteAct === "detail" || btn.dataset.noteAct === "edit") {
        try {
          const note = await App.api("/api/notes/" + id);
          if (btn.dataset.noteAct === "detail") openDetail(note);
          else openNoteEditor(note);
        } catch (err) { App.toast(err.message, true); }
      } else if (btn.dataset.noteAct === "delete") {
        const ok = await App.confirmDialog({
          title: "删除笔记",
          message: "确定删除「" + row.title + "」？删除后从列表移除，不再出现在 AI 检索里。",
          confirmText: "删除",
        });
        if (!ok) return;
        try {
          await App.api("/api/notes/" + id, { method: "DELETE" });
          App.toast("笔记已删除");
          await loadNotes(state.notes.page);
        } catch (err) { App.toast(err.message, true); }
      }
    });

    $("notePagination").addEventListener("click", function (e) {
      const b = e.target.closest("button[data-pg]");
      if (!b || b.disabled) return;
      loadNotes(parseInt(b.dataset.pg, 10)).catch(function (err) { App.toast(err.message, true); });
    });

    // 详情弹窗
    $("btnDetailClose").addEventListener("click", function () { App.closeModal("noteDetailModal"); });
    $("btnDetailClose2").addEventListener("click", function () { App.closeModal("noteDetailModal"); });
    $("btnDetailChunks").addEventListener("click", toggleDetailChunks);
    $("detailChunksBody").addEventListener("click", function (e) {
      const card = e.target.closest(".chunk-card");
      if (!card) return;
      $("detailChunksBody").querySelectorAll(".chunk-card.is-active").forEach(function (item) {
        item.classList.remove("is-active");
      });
      card.classList.add("is-active");
      card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    });
    $("btnDetailEdit").addEventListener("click", function () {
      const note = state.detail;
      App.closeModal("noteDetailModal");
      if (note) openNoteEditor(note);
    });

    // 编辑弹窗
    $("btnEditClose").addEventListener("click", requestCloseNoteEditor);
    $("btnEditCancel").addEventListener("click", requestCloseNoteEditor);
    $("btnEditSave").addEventListener("click", saveNote);
    ["editNoteTitleInput", "editNoteSummary", "editNoteSort"].forEach(function (id) {
      $(id).addEventListener("input", updateNoteHint);
    });
    $("noteEditor").addEventListener("input", function () { updateNoteHint(); syncTableHint(); });
    $("noteEditor").addEventListener("keyup", syncTableHint);
    $("noteEditor").addEventListener("mouseup", syncTableHint);
    $("noteEditor").addEventListener("click", syncTableHint);
    $("noteToolbar").addEventListener("mousedown", function (e) {
      // 同便签工具条：按钮不抢焦点，选区留在正文
      if (e.target.closest(".md-btn")) e.preventDefault();
    });
    $("noteToolbar").addEventListener("click", function (e) {
      const btn = e.target.closest("[data-cmd]");
      if (btn) editorExec(btn.dataset.cmd);
    });
    $("tableHint").addEventListener("click", function (e) {
      const btn = e.target.closest("[data-table-act]");
      if (!btn || btn.disabled) return;
      const cell = cellOfSelection();
      if (!cell) return;
      const act = btn.dataset.tableAct;
      if (act === "row-above") insertRow(cell, false);
      else if (act === "row-below") insertRow(cell, true);
      else if (act === "col-left") insertCol(cell, false);
      else if (act === "col-right") insertCol(cell, true);
      else if (act === "row-del") deleteRow(cell);
      else if (act === "col-del") deleteCol(cell);
      else if (act === "table-del") {
        const table = tableOfSelection();
        if (table) table.remove();
      }
      updateNoteHint();
      syncTableHint();
    });
    $("noteEditor").addEventListener("keydown", function (e) {
      if (e.key !== "Tab") return;
      if (!cellOfSelection()) return;
      e.preventDefault();
      if (moveCell(e.shiftKey)) { updateNoteHint(); syncTableHint(); }
    });
    $("noteEditModal").addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); saveNote(); }
    });

    bindStickyGrid();
  }

  function init() {
    bindNotes();
    renderStickies();
    renderNotes();
    syncTableHint();
    if (state.keyword) $("noteSearch").value = state.keyword;
    // 字体 / 宽度变化后重新判定是否真的溢出，避免不该出现的「展开」
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(measureClamps);
    window.addEventListener("load", measureClamps);
    let resizeTimer = null;
    window.addEventListener("resize", function () {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(measureClamps, 120);
    });
  }

  init();
})();
