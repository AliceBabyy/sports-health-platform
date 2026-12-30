/* AI Agent 前端：会话管理、消息渲染、fetch + ReadableStream 手动解析 SSE（EventSource 不支持 POST） */
(function () {
  const conversations = [...window.INIT_CONVERSATIONS];
  const personas = [...(window.INIT_PERSONAS || [])];
  // 进入页面默认停留在一个新会话窗口，不自动选中历史会话；首条消息发送时才惰性创建后端会话
  let currentId = null;
  let streaming = false;
  let stopping = false;
  let activeStream = null; // { controller, turn }：当前进行中的流，用于中断
  let interruptedTurn = null; // 最近一次被用户停止、可用「继续」接写的回答
  let lastUserText = "";
  let activeAsk = null; // 当前唯一等待回答的卡片，主输入框也复用它作答
  let askEdit = null; // 正在回改的已答提问卡片 {block}：一次只允许一张进入编辑态
  let inlineEdit = null; // 正在就地编辑的用户提问 {node, messageId, text, input}
  let webSearchOn = false; // 本轮联网开关：默认关闭，只对下一次发送（含重生成/续写/作答）生效
  let pendingImages = []; // 待发送图片：[{id, thumb, url}]，先经 /file/upload(purpose=chat_image) 落盘
  const MAX_CHAT_IMAGES = 3; // 与后端 settings.agent_max_images 保持一致
  const CHAT_IMAGE_PURPOSE = "chat_image";
  const CHAT_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
  const CHAT_IMAGE_MAX_BYTES = 5 * 1024 * 1024;
  const SKILL_SUGGEST_LIMIT = 20; // 10 个档案专项 + 其他技能，不能按 8 条截断
  const skillPick = { all: [], items: [], index: 0, open: false, loaded: false, loading: false, personaId: null };

  const SIDEBAR_KEY = "sh.agent.sessions.collapsed";
  const CURRENT_KEY = "sh.agent.current";
  const DRAFT_PREFIX = "sh.agent.draft."; // 输入草稿：用户 + 会话 id 分键，新建态用 new
  const DRAFT_USER = window.CURRENT_USER_ID != null ? String(window.CURRENT_USER_ID) : "anon";

  const ICON_COPY =
    '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<rect x="5.5" y="5.5" width="7" height="7" rx="1.5"/>' +
    '<path d="M10.5 5.5v-2a1.5 1.5 0 0 0-1.5-1.5h-4a1.5 1.5 0 0 0-1.5 1.5v4a1.5 1.5 0 0 0 1.5 1.5h2"/>' +
    '</svg>';
  const ICON_REGEN =
    '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M13.5 8a5.5 5.5 0 1 1-1.61-3.89"/>' +
    '<path d="M13.5 2.5v2.6h-2.6"/>' +
    '</svg>';
  const ICON_NOTE =
    '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M4.1 2.6h7.8v10.8L8 10.3l-3.9 3.1z" stroke-linejoin="round"/>' +
    '</svg>';
  const ICON_MORE =
    '<svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true">' +
    '<circle cx="8" cy="3" r="1.3"/><circle cx="8" cy="8" r="1.3"/><circle cx="8" cy="13" r="1.3"/>' +
    '</svg>';
  const ICON_SEND =
    '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">' +
    '<path d="M8 12V4M3.5 8.5 8 4l4.5 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>' +
    '</svg>';
  // 流式期间同一按钮变为停止：方形图标 + 深色底，避免和发送态混淆
  const ICON_STOP =
    '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">' +
    '<rect x="4" y="4" width="8" height="8" rx="1.6" fill="currentColor"/>' +
    '</svg>';
  const ICON_CONTINUE =
    '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">' +
    '<path d="M5.2 3.1 12 8l-6.8 4.9z" fill="currentColor"/>' +
    '</svg>';
  const ICON_EDIT =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M10.6 2.9 13.1 5.4 6 12.5l-3 .8.8-3z" stroke-linejoin="round"/>' +
    '</svg>';
  const ICON_PERSONA =
    '<svg class="s-persona-icon" viewBox="0 0 16 16" width="11" height="11" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<circle cx="8" cy="5.5" r="2.2"/>' +
    '<path d="M3.8 13c.4-2.1 2-3.1 4.2-3.1s3.8 1 4.2 3.1"/>' +
    '</svg>';
  const ICON_PIN =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">' +
    '<path d="M4.2 2.6h7.6v10.8L8 10.4l-3.8 3z" stroke-linejoin="round"/>' +
    '</svg>';
  const ICON_IMAGE =
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.2" aria-hidden="true">' +
    '<rect x="2" y="3" width="12" height="10" rx="1.6"/>' +
    '<circle cx="5.8" cy="6.3" r="1" fill="currentColor" stroke="none"/>' +
    '<path d="M3.2 11.3 6.4 8.6l2 1.8 1.8-1.5 2.5 2.4" stroke-linecap="round" stroke-linejoin="round"/>' +
    '</svg>';

  const els = {
    workbench: document.getElementById("agentWorkbench"),
    sessionList: document.getElementById("sessionList"),
    btnNewChat: document.getElementById("btnNewChat"),
    btnNewPersona: document.getElementById("btnNewPersona"),
    btnToggleSessions: document.getElementById("btnToggleSessions"),
    chatTitle: document.getElementById("chatTitle"),
    chatBody: document.getElementById("chatBody"),
    chatModel: document.getElementById("chatModel"),
    messageScroll: document.getElementById("messageScroll"),
    messageList: document.getElementById("messageList"),
    questionRail: document.getElementById("questionRail"),
    questionRailMarks: document.getElementById("questionRailMarks"),
    questionRailPanel: document.getElementById("questionRailPanel"),
    chatWelcome: document.getElementById("chatWelcome"),
    welcomeTitle: document.getElementById("welcomeTitle"),
    chatInput: document.getElementById("chatInput"),
    btnSend: document.getElementById("btnSend"),
    btnWebSearch: document.getElementById("btnWebSearch"),
    chatAttach: document.getElementById("chatAttach"),
    btnPickImage: document.getElementById("btnPickImage"),
    chatImageInput: document.getElementById("chatImageInput"),
    skillSuggest: document.getElementById("skillSuggest"),
    suggestList: document.getElementById("suggestList"),
  };

  /* ---------- 联网开关 ---------- */
  // 默认不联网；开关只在本次页面会话内有效，刷新后回到关闭态
  const WEB_TITLE_OFF = "开启联网：本轮会检索外部网页（Tavily）";
  const WEB_TITLE_ON = "本轮已开启联网：回答会标注外部来源";
  const WEB_TITLE_UNAVAILABLE = "联网搜索未配置：请先在服务端配置 TAVILY_API_KEY";

  function webAvailable() {
    return window.WEB_SEARCH_AVAILABLE !== false;
  }

  function setWebSearch(on) {
    webSearchOn = !!on && webAvailable();
    els.btnWebSearch.setAttribute("aria-pressed", webSearchOn ? "true" : "false");
    els.btnWebSearch.title = !webAvailable()
      ? WEB_TITLE_UNAVAILABLE
      : (webSearchOn ? WEB_TITLE_ON : WEB_TITLE_OFF);
    els.btnWebSearch.disabled = !webAvailable();
  }

  // 只有开启时才带 web_search=true；默认请求体保持不变
  function withWebFlag(payload) {
    if (webSearchOn) payload.web_search = true;
    return payload;
  }

  /* ---------- 图片消息：选图 / 粘贴 / 拖拽 → /file/upload(purpose=chat_image) ---------- */
  function visionModelNames() {
    return (window.VISION_MODELS || []).map(String);
  }

  function currentModelName() {
    return (els.chatModel && els.chatModel.value) || window.DEFAULT_MODEL || "";
  }

  function modelSupportsVision() {
    const name = currentModelName();
    return !!name && visionModelNames().indexOf(name) >= 0;
  }

  function canAttachImages() {
    if (!modelSupportsVision()) {
      App.toast("当前模型不支持图片输入，请切换支持图片的模型", true);
      return false;
    }
    if (activeAsk) {
      App.toast("当前在等待回答问题，请先文字作答或跳过，下一轮再发送图片", true);
      return false;
    }
    return true;
  }

  function checkImageFile(file) {
    if (!file || CHAT_IMAGE_TYPES.indexOf((file.type || "").toLowerCase()) < 0) {
      App.toast("仅支持 JPG / PNG / WebP 图片", true);
      return false;
    }
    if (file.size > CHAT_IMAGE_MAX_BYTES) {
      App.toast("单张图片不能超过 5MB", true);
      return false;
    }
    return true;
  }

  // 上传一张图，返回 {id, url, thumb}；上传失败由调用方 toast
  async function uploadChatImage(file) {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("purpose", CHAT_IMAGE_PURPOSE);
    const data = await App.postMultipart("/file/upload", fd);
    return {
      id: data.id,
      url: data.url || ("/file/" + data.id),
      thumb: data.thumb_url || ("/file/" + data.id + "/thumb"),
    };
  }

  async function addPendingFiles(files) {
    const list = Array.from(files || []).filter(Boolean);
    if (!list.length || !canAttachImages()) return;
    for (const file of list) {
      if (pendingImages.length >= MAX_CHAT_IMAGES) {
        App.toast("最多附带 " + MAX_CHAT_IMAGES + " 张图片", true);
        break;
      }
      if (!checkImageFile(file)) continue;
      try {
        pendingImages.push(await uploadChatImage(file));
      } catch (err) {
        App.toast(err.message || "图片上传失败", true);
      }
    }
    renderPendingImages();
    if (els.chatInput) els.chatInput.focus();
  }

  function renderPendingImages() {
    if (!els.chatAttach) return;
    els.chatAttach.hidden = pendingImages.length === 0;
    els.chatAttach.innerHTML = pendingImages.map((img, i) =>
      '<span class="attach-item">' +
        '<img src="' + img.thumb + '" alt="待发送图片 ' + (i + 1) + '">' +
        '<button type="button" class="attach-remove" data-attach-index="' + i +
          '" aria-label="移除图片 ' + (i + 1) + '">✕</button>' +
      '</span>'
    ).join("");
  }

  function resetPendingImages() {
    pendingImages = [];
    renderPendingImages();
  }

  /* 局域网 IP + HTTP 属非安全上下文，crypto.randomUUID 不存在；按 getRandomValues/Math.random 降级 */
  function newClientMsgId() {
    const c = window.crypto;
    if (c && typeof c.randomUUID === "function") return c.randomUUID();
    if (c && typeof c.getRandomValues === "function") {
      const bytes = c.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] & 0x0f) | 0x40;
      bytes[8] = (bytes[8] & 0x3f) | 0x80;
      const hex = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
      return hex.slice(0, 8) + "-" + hex.slice(8, 12) + "-" + hex.slice(12, 16) +
        "-" + hex.slice(16, 20) + "-" + hex.slice(20);
    }
    return "c" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  }

  /* ---------- 欢迎语 ---------- */
  function greeting() {
    const h = new Date().getHours();
    if (h < 6) return "夜深了";
    if (h < 11) return "上午好";
    if (h < 14) return "中午好";
    if (h < 18) return "下午好";
    return "晚上好";
  }

  function syncWelcome(show) {
    els.chatWelcome.style.display = show ? "" : "none";
    els.chatBody.classList.toggle("is-empty", show);
    autoGrow();
  }

  function current() {
    return conversations.find(c => c.id === currentId) || null;
  }

  /* 选中会话持久化：URL 优先（刷新、复制链接都能回到同一会话），localStorage 兜底 */
  function rememberConversation(id) {
    if (id == null) localStorage.removeItem(CURRENT_KEY);
    else localStorage.setItem(CURRENT_KEY, String(id));
    const url = new URL(window.location.href);
    if (id == null) url.searchParams.delete("conversation_id");
    else url.searchParams.set("conversation_id", String(id));
    window.history.replaceState(null, "", url);
  }

  function restoreConversationId() {
    const raw = new URL(window.location.href).searchParams.get("conversation_id");
    const candidates = [];
    if (raw) candidates.push(Number(raw));
    const stored = Number(localStorage.getItem(CURRENT_KEY));
    if (stored) candidates.push(stored);
    return candidates.find(id => conversations.some(c => c.id === id)) || null;
  }

  /* 输入草稿：切换会话、去别的菜单页再回来（整页刷新）都不丢已输入内容。
     每个会话一个键，新建态单独用 new；发送成功后连同 new 一起清掉。 */
  function draftKey(id) {
    return DRAFT_PREFIX + DRAFT_USER + "." + (id == null ? "new" : id);
  }

  function saveDraft() {
    const text = els.chatInput.value;
    try {
      if (text) localStorage.setItem(draftKey(currentId), text);
      else localStorage.removeItem(draftKey(currentId));
    } catch (e) {
      // 无痕模式或配额不足：退化为不持久化，不影响正常输入
    }
  }

  function restoreDraft() {
    let text = "";
    try { text = localStorage.getItem(draftKey(currentId)) || ""; } catch (e) { text = ""; }
    if (els.chatInput.value === text) return;
    els.chatInput.value = text;
    autoGrow();
  }

  function clearDraft() {
    // 首条消息发送时会话才落库，键从 new 换成真实 id，两处都要清
    try {
      localStorage.removeItem(draftKey(null));
      localStorage.removeItem(draftKey(currentId));
    } catch (e) {
      // ignore
    }
  }

  function conversationTitle(conv) {
    if (!conv) return "";
    return conv.persona_name ? conv.title + " · " + conv.persona_name : conv.title;
  }

  /* ---------- 会话列表 ---------- */
  function conversationTimestamp(conv) {
    const ts = conv && conv.last_message_at ? Date.parse(conv.last_message_at) : 0;
    return Number.isNaN(ts) ? 0 : ts;
  }

  // 与服务端列表口径一致：置顶优先，再按最近消息时间、id 倒序
  function sortConversations() {
    conversations.sort((a, b) =>
      (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) ||
      conversationTimestamp(b) - conversationTimestamp(a) ||
      b.id - a.id
    );
  }

  function sessionItemHtml(c) {
    return '<div class="session-item' + (c.id === currentId ? ' active' : '') +
      (c.kind === "persona" ? ' persona-session' : '') +
      (c.pinned ? ' pinned' : '') + '" data-id="' + c.id + '">' +
      '<span class="s-title">' + App.escapeHtml(c.title) + '</span>' +
      (c.pinned
        ? '<span class="s-pin" title="已置顶" aria-label="已置顶">' + ICON_PIN + '</span>'
        : '') +
      (c.kind === "persona" && c.persona_name
        ? '<span class="s-persona" title="角色会话 · ' + App.escapeHtml(c.persona_name) + '">' +
          ICON_PERSONA + '<span class="s-persona-name">' + App.escapeHtml(c.persona_name) + '</span></span>'
        : '') +
      '<span class="s-actions">' +
        '<button class="s-more" data-act="menu" type="button" title="更多" aria-label="更多">' + ICON_MORE + '</button>' +
      '</span>' +
    '</div>';
  }

  function renderSessions() {
    sortConversations();
    if (!conversations.length) {
      els.sessionList.innerHTML = '<div class="chat-empty">暂无会话</div>';
      return;
    }
    const pinned = conversations.filter(c => c.pinned);
    const rest = conversations.filter(c => !c.pinned);
    const parts = [];
    if (pinned.length) {
      parts.push(
        '<div class="session-group">' +
          '<div class="session-group-title">置顶</div>' +
          pinned.map(sessionItemHtml).join("") +
        '</div>'
      );
    }
    if (rest.length) {
      parts.push(
        '<div class="session-group">' +
          (pinned.length ? '<div class="session-group-title">全部会话</div>' : '') +
          rest.map(sessionItemHtml).join("") +
        '</div>'
      );
    }
    els.sessionList.innerHTML = parts.join("");
  }

  /* 会话操作菜单：body 级固定定位弹层，避免被侧栏滚动容器裁剪 */
  function closeMenus() {
    const m = document.getElementById("sessionMenu");
    if (m) m.classList.remove("open");
  }

  function openSessionMenu(id, anchorBtn) {
    closeMenus();
    let menu = document.getElementById("sessionMenu");
    if (!menu) {
      menu = document.createElement("div");
      menu.id = "sessionMenu";
      menu.className = "s-menu";
      document.body.appendChild(menu);
      menu.addEventListener("click", e => {
        const b = e.target.closest("button");
        if (!b) return;
        closeMenus();
        if (b.dataset.act === "rename") startRename(Number(menu.dataset.id));
        else if (b.dataset.act === "pin") togglePin(Number(menu.dataset.id));
        else if (b.dataset.act === "delete") remove(Number(menu.dataset.id));
      });
    }
    menu.dataset.id = id;
    const conv = conversations.find(c => c.id === id);
    menu.innerHTML =
      '<button type="button" data-act="pin">' + (conv && conv.pinned ? '取消置顶' : '置顶') + '</button>' +
      '<button type="button" data-act="rename">重命名</button>' +
      '<button type="button" data-act="delete" class="danger">删除会话</button>';
    const r = anchorBtn.getBoundingClientRect();
    menu.style.right = (window.innerWidth - r.right) + "px";
    if (r.bottom + 116 > window.innerHeight) {
      menu.style.top = "auto";
      menu.style.bottom = (window.innerHeight - r.top + 4) + "px";
    } else {
      menu.style.bottom = "auto";
      menu.style.top = (r.bottom + 4) + "px";
    }
    menu.classList.add("open");
  }

  function syncModelSelect(conv) {
    els.chatModel.value = (conv && conv.model_name) || "";
  }

  /* ---------- 消息渲染：流式与历史共用同一套 turn 结构 ---------- */
  function actionsHtml(withRegen = true, withContinue = false) {
    return '<div class="msg-actions">' +
      '<button type="button" class="msg-act" data-act="copy" title="复制" aria-label="复制">' + ICON_COPY + '</button>' +
      (withContinue
        ? '<button type="button" class="msg-act msg-act-continue" data-act="continue" title="从中断处继续生成" aria-label="继续生成">' +
          ICON_CONTINUE + '<span>继续</span></button>'
        : '') +
      (withRegen
        ? '<button type="button" class="msg-act" data-act="regen" title="重新生成" aria-label="重新生成">' + ICON_REGEN + '</button>'
        : '') +
      '<button type="button" class="msg-act" data-act="note" title="保存为笔记" aria-label="保存为笔记">' + ICON_NOTE + '</button>' +
    '</div>';
  }

  // 通用：把一段气泡 HTML 插入消息列表并返回节点（流式/历史共用）
  function appendNode(html, options = {}) {
    const empty = els.messageList.querySelector(".chat-empty");
    if (empty) empty.remove();
    const wrap = document.createElement("div");
    wrap.innerHTML = html;
    const node = wrap.firstElementChild;
    els.messageList.appendChild(node);
    if (options.scroll !== false) autoScroll();
    return node;
  }

  // 用户气泡下方常驻操作：编辑与复制；编辑时就地换成「确认重新生成 / 取消」
  const USER_ACTIONS_HTML =
    '<button type="button" class="msg-user-act" data-act="edit" title="编辑并重新发送" aria-label="编辑并重新发送">' +
      ICON_EDIT + '<span>编辑</span></button>' +
    '<button type="button" class="msg-user-act" data-act="copy-user" title="复制这条提问" aria-label="复制这条提问">' +
      ICON_COPY + '<span>复制</span></button>';

  function normalizeImages(images) {
    return (images || []).map(img => (img && typeof img === "object")
      ? {
          id: img.id,
          url: img.url || ("/file/" + img.id),
          thumb: img.thumb || img.thumb_url || ("/file/" + img.id + "/thumb"),
        }
      : { id: img, url: "/file/" + img, thumb: "/file/" + img + "/thumb" });
  }

  function imagesHtml(images) {
    const list = normalizeImages(images);
    if (!list.length) return "";
    return '<div class="msg-images">' + list.map(img =>
      '<a class="msg-image" href="' + img.url + '" target="_blank" rel="noopener" title="查看大图">' +
      '<img src="' + img.thumb + '" alt="用户发送的图片" loading="lazy"></a>'
    ).join("") + '</div>';
  }

  // 用户气泡内容：文字 + 图片缩略图（纯图片消息不渲染空文字行）
  function setUserBubble(node, text, images) {
    const bubble = node.querySelector(".msg-bubble");
    if (!bubble) return;
    const list = normalizeImages(images);
    const body = text || "";
    bubble.classList.toggle("is-image-only", !body && list.length > 0);
    bubble.innerHTML = (body ? '<div class="msg-text"></div>' : "") + imagesHtml(list);
    const textEl = bubble.querySelector(".msg-text");
    if (textEl) textEl.textContent = body;
    node.dataset.images = JSON.stringify(list.map(img => img.id));
  }

  function appendUserBubble(content, options = {}) {
    const node = appendNode('<div class="msg-row user"><div class="msg-body">' +
      '<div class="msg-bubble"></div>' +
      '<div class="msg-user-actions">' + USER_ACTIONS_HTML + '</div>' +
      '</div></div>', options);
    setUserBubble(node, content || "", options.images || []);
    if (options.id) node.dataset.messageId = options.id;
    if (options.trackQuestion !== false) scheduleQuestionRail();
    return node;
  }

  function resetUserActions(node) {
    const actions = node.querySelector(".msg-user-actions");
    if (actions) actions.innerHTML = USER_ACTIONS_HTML;
  }

  function scrollBottom() {
    els.messageScroll.scrollTop = els.messageScroll.scrollHeight;
  }

  // 流式期间不自动跟随底部；也不再主动把回答起点带入视口，位置完全交给用户
  function autoScroll() {
    if (streaming) return;
    scrollBottom();
  }

  // 只给用户主动点击问题定位条时使用；流式过程中不调用
  function scrollToNodeStart(node, offset = 18, smooth = false) {
    if (!node || !els.messageScroll) return;
    const scroller = els.messageScroll;
    const nodeTop = node.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
    const top = Math.max(0, scroller.scrollTop + nodeTop - offset);
    if (smooth) scroller.scrollTo({ top, behavior: "smooth" });
    else scroller.scrollTop = top;
  }

  // 开始生成时只做一次：临时补足底部空间，让本轮用户提问气泡能贴住消息区顶部；
  // 之后不跟随内容，滚动仍完全交给用户
  function beginStreamView(anchor = null) {
    els.messageList.classList.add("is-streaming");
    els.messageList.style.removeProperty("--stream-tail-space");
    if (!anchor || !els.messageScroll) return;
    const scroller = els.messageScroll;
    const anchorTop = anchor.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop;
    const afterAnchor = els.messageList.scrollHeight - anchorTop;
    // 默认 padding-bottom 是 18px；补到刚好能让 anchor 顶边落在滚动容器顶部
    const tail = Math.max(18, scroller.clientHeight - afterAnchor + 18);
    if (tail > 18) els.messageList.style.setProperty("--stream-tail-space", tail + "px");
    requestAnimationFrame(() => scrollToNodeStart(anchor, 0));
  }

  function previousQuestionRow(node) {
    let cursor = node && node.previousElementSibling;
    while (cursor) {
      if (cursor.classList.contains("msg-row") && cursor.classList.contains("user")) {
        return cursor;
      }
      cursor = cursor.previousElementSibling;
    }
    return null;
  }

  function endStreamView() {
    els.messageList.classList.remove("is-streaming");
    els.messageList.style.removeProperty("--stream-tail-space");
  }

  /* ---------- 右侧问题定位条 ---------- */
  let questionRailFrame = 0;
  let questionRailBuildFrame = 0;

  function questionRows() {
    return Array.from(els.messageList.querySelectorAll(".msg-row.user"));
  }

  function questionText(row) {
    const bubble = row.querySelector(".msg-bubble");
    const input = row.querySelector(".msg-bubble-input");
    const text = (input ? input.value : (bubble ? bubble.textContent : ""))
      .replace(/\s+/g, " ")
      .trim();
    return text || (row.querySelector(".msg-images") ? "图片消息" : "未命名问题");
  }

  function questionRailItems() {
    return Array.from(els.questionRail.querySelectorAll("[data-question-index]"));
  }

  function setActiveQuestion(index) {
    questionRailItems().forEach(el => {
      const active = Number(el.dataset.questionIndex) === index;
      el.classList.toggle("is-active", active);
      if (active) el.setAttribute("aria-current", "true");
      else el.removeAttribute("aria-current");
    });
  }

  function revealActiveQuestion() {
    const active = els.questionRailPanel.querySelector(".question-item.is-active");
    if (!active) return;
    const panel = els.questionRailPanel;
    const target = active.offsetTop - (panel.clientHeight - active.offsetHeight) / 2;
    panel.scrollTop = Math.max(0, Math.min(target, panel.scrollHeight - panel.clientHeight));
  }

  function openQuestionRail() {
    updateActiveQuestion();
    revealActiveQuestion();
  }

  function updateActiveQuestion() {
    if (!els.questionRail || els.questionRail.hidden) return;
    const rows = questionRows();
    if (!rows.length) return;
    const scrollerTop = els.messageScroll.getBoundingClientRect().top;
    let active = 0;
    rows.forEach((row, index) => {
      if (row.getBoundingClientRect().top - scrollerTop <= 120) active = index;
    });
    setActiveQuestion(active);
  }

  function scheduleActiveQuestion() {
    if (questionRailFrame) return;
    questionRailFrame = requestAnimationFrame(() => {
      questionRailFrame = 0;
      updateActiveQuestion();
    });
  }

  function rebuildQuestionRail() {
    if (!els.questionRail) return;
    const rows = questionRows();
    els.questionRailMarks.innerHTML = rows.map((row, index) => {
      const text = App.escapeHtml(questionText(row));
      return '<button type="button" class="question-mark" data-question-index="' + index +
        '" title="' + text + '" aria-label="定位到问题：' + text + '"></button>';
    }).join("");
    els.questionRailPanel.innerHTML = rows.map((row, index) => {
      const text = App.escapeHtml(questionText(row));
      return '<button type="button" class="question-item" data-question-index="' + index +
        '" title="' + text + '" aria-label="定位到问题：' + text + '">' +
          '<span class="question-text">' + text + '</span>' +
          '<span class="question-dash" aria-hidden="true"></span>' +
        '</button>';
    }).join("");
    els.questionRail.hidden = rows.length === 0;
    if (rows.length) updateActiveQuestion();
  }

  function scheduleQuestionRail() {
    if (questionRailBuildFrame) return;
    questionRailBuildFrame = requestAnimationFrame(() => {
      questionRailBuildFrame = 0;
      rebuildQuestionRail();
    });
  }

  function scrollToQuestion(index) {
    const row = questionRows()[index];
    if (!row) return;
    scrollToNodeStart(row, 24, true);
    setActiveQuestion(index);
    revealActiveQuestion();
  }

  // 一条 AI 回答 = 一个 turn 对象；流式、历史恢复、重新生成、中途问答共用同一套状态
  const ASSISTANT_SHELL =
    '<div class="msg-row assistant">' +
      '<div class="msg-avatar">AI</div>' +
      '<div class="msg-body">' +
        '<div class="msg-bubble">' +
          '<div class="tool-trace"></div><div class="msg-blocks"></div>' +
        '</div>' +
      '</div>' +
    '</div>';

  function createTurn(node) {
    const bubble = node.querySelector(".msg-bubble");
    const turn = {
      node: node,
      bubble: bubble,
      trace: bubble.querySelector(".tool-trace"),
      blocksEl: bubble.querySelector(".msg-blocks"),
      blocks: [],
      toolRuns: [],
      thinkingEl: null,
      thinkingStartedAt: 0,
      meta: {},
      failure: null,
      stopped: false,
      completed: false,
      busy: false,
      closed: false,
      raf: 0,
    };
    node.__turn = turn;
    return turn;
  }

  function appendAssistantTurn(streaming, options = {}) {
    const turn = createTurn(appendNode(ASSISTANT_SHELL, options));
    if (streaming) turn.bubble.classList.add("streaming");
    return turn;
  }

  function turnText(turn) {
    return turn.blocks
      .filter(b => b.type === "text" && b.content)
      .map(b => b.content)
      .join("\n\n");
  }

  // 正文按段渲染：每个 text 段一个 .msg-text，ask 段一张问答卡片
  function textBlockNode(turn, block) {
    if (block._node && block._node.parentNode) return block._node;
    const el = document.createElement("div");
    el.className = "msg-text";
    turn.blocksEl.appendChild(el);
    block._node = el;
    return el;
  }

  // delta 每帧只在下一个动画帧渲染一次，避免长回答反复全量解析 Markdown
  function appendDelta(turn, content) {
    collapseThinking(turn);
    let last = turn.blocks[turn.blocks.length - 1];
    if (!last || last.type !== "text") {
      last = { type: "text", content: "" };
      turn.blocks.push(last);
    }
    last.content += content;
    if (turn.raf) return;
    turn.raf = requestAnimationFrame(() => {
      turn.raf = 0;
      if (turn.closed) return;
      textBlockNode(turn, last).innerHTML = renderMarkdown(last.content);
      // 不在 delta 里滚动：保持回答起点位置，滚轮完全交给用户
    });
  }

  /* ---------- 思考提示 ---------- */
  // custom 事件只写当前阶段，不进入 blocks / turnText；首个正文 delta 后自动收起
  function ensureThinking(turn) {
    if (turn.thinkingEl) return turn.thinkingEl;
    const el = document.createElement("details");
    el.className = "msg-thinking";
    el.open = true;
    el.innerHTML =
      '<summary class="thinking-summary">' +
        '<span class="thinking-dot"></span>' +
        '<span class="thinking-label">正在思考…</span>' +
      '</summary>' +
      '<div class="thinking-body" aria-live="polite"></div>';
    turn.bubble.insertBefore(el, turn.trace);
    turn.thinkingEl = el;
    return el;
  }

  function appendThinking(turn, content) {
    const text = String(content || "").trim();
    if (!text) return;
    const el = ensureThinking(turn);
    // 新一段阶段提示（上一段已收起，或提问后恢复）重新计时，避免把用户作答时间算进去
    if (!turn.thinkingStartedAt || el.classList.contains("done")) {
      turn.thinkingStartedAt = Date.now();
    }
    el.classList.remove("done");
    el.querySelector(".thinking-label").textContent = "正在思考…";
    const body = el.querySelector(".thinking-body");
    if (body.textContent !== text) body.textContent = text;
    if (!turn.closed) el.open = true;
  }

  function collapseThinking(turn) {
    const el = turn.thinkingEl;
    if (!el || el.classList.contains("done")) return;
    const elapsed = Math.max(
      1,
      Math.round((Date.now() - (turn.thinkingStartedAt || Date.now())) / 1000)
    );
    el.open = false;
    el.classList.add("done");
    el.querySelector(".thinking-label").textContent = "已思考 " + elapsed + " 秒";
  }

  /* ---------- 中途提问卡片 ---------- */
  // 同一轮里连续提问时给出题号，便于用户回到上一题改答案
  function askSeq(turn, block) {
    let index = 0;
    for (const item of turn.blocks) {
      if (item.type !== "ask") continue;
      index += 1;
      if (item === block) return index;
    }
    return 0;
  }

  function askTotal(turn) {
    return turn.blocks.filter(item => item.type === "ask").length;
  }

  // 同一轮里排在这道题之前、且已经作答过的那道题
  function previousAsk(turn, block) {
    const asks = turn.blocks.filter(item => item.type === "ask");
    const prev = asks[asks.indexOf(block) - 1];
    return prev && (prev.answer || prev.skipped) ? prev : null;
  }

  // 只有本轮还停在待答问题上才允许回改：此时答案尚未被保存类工具落库
  function canReviseAsk(turn, block) {
    if (streaming || turn.busy || block.pending) return false;
    if (!block.answer && !block.skipped) return false;
    return !!(activeAsk && activeAsk.turn === turn && activeAsk.block.pending);
  }

  function startAskEdit(turn, block) {
    if (streaming || !block) return;
    askEdit = { block };
    renderAskCard(turn, block);
    if (block._node && block._node.scrollIntoView) {
      block._node.scrollIntoView({ block: "nearest" });
    }
  }

  function cancelAskEdit(turn, block) {
    if (askEdit && askEdit.block === block) askEdit = null;
    renderAskCard(turn, block);
  }

  // 回改提交：后端原地替换该题的答案并重新挂起当前问题，不新增消息、不重跑模型
  async function saveAskEdit(turn, block, answer) {
    if (streaming || block.saving) return;
    const conv = current();
    if (!conv) return;
    block.saving = true;
    renderAskCard(turn, block);
    try {
      const res = await App.api("/api/agent/conversations/" + conv.id + "/messages/ask-update", {
        method: "POST",
        body: { ask_index: askSeq(turn, block), answer: answer },
      });
      block.answer = res.answer || answer;
      block.skipped = false;
      block.pending = false;
      block.revised = true;
      askEdit = null;
      App.toast("已更新回答");
    } catch (err) {
      askEdit = null;
      App.toast(err.message, true);
    } finally {
      block.saving = false;
      renderAskCard(turn, block);
    }
  }

  function askEditForm(turn, block) {
    const wrap = document.createElement("div");
    const reply = document.createElement("div");
    reply.className = "ask-reply";
    const input = document.createElement("input");
    input.className = "input ask-input";
    input.type = "text";
    input.placeholder = "修改这道题的回答";
    input.value = block.answer || "";

    // 原题带选项时保留胶囊：点击只回填到输入框，不直接提交
    const options = block.options || [];
    if (options.length) {
      const row = document.createElement("div");
      row.className = "ask-options";
      options.forEach(opt => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "ask-opt" + (opt === input.value ? " active" : "");
        chip.textContent = opt;
        chip.addEventListener("click", () => {
          input.value = opt;
          row.querySelectorAll(".ask-opt").forEach(node => node.classList.toggle("active", node === chip));
          input.focus();
        });
        row.appendChild(chip);
      });
      wrap.appendChild(row);
    }

    const save = document.createElement("button");
    save.type = "button";
    save.className = "btn btn-primary ask-send";
    save.textContent = block.saving ? "保存中…" : "保存";
    save.disabled = !!block.saving;
    const submit = () => {
      if (block.saving) return;
      const text = input.value.trim();
      if (!text) { App.toast("回答不能为空", true); return; }
      saveAskEdit(turn, block, text);
    };
    save.addEventListener("click", submit);
    input.addEventListener("keydown", e => {
      if (e.isComposing) return;
      if (e.key === "Enter") { e.preventDefault(); submit(); }
      else if (e.key === "Escape") { e.preventDefault(); cancelAskEdit(turn, block); }
    });
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "ask-skip";
    cancel.textContent = "取消";
    cancel.addEventListener("click", () => cancelAskEdit(turn, block));
    reply.appendChild(input);
    reply.appendChild(save);
    reply.appendChild(cancel);
    wrap.appendChild(reply);
    setTimeout(() => {
      if (!input.isConnected) return;
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    }, 0);
    return wrap;
  }

  function askCardNode(turn, block) {
    const waiting = !block.answer && !!block.pending;
    const editing = askEdit !== null && askEdit.block === block;
    const card = document.createElement("div");
    card.className = "ask-card" + (waiting ? " is-pending" : "") + (editing ? " is-editing" : "");

    const label = document.createElement("div");
    label.className = "ask-label";
    if (askTotal(turn) > 1) {
      const no = document.createElement("span");
      no.className = "ask-no";
      no.textContent = "第 " + askSeq(turn, block) + " 题";
      label.appendChild(no);
    }
    const state = document.createElement("span");
    state.textContent = block.skipped ? "已跳过" : block.answer ? "已回复" : waiting ? "需要你回答" : "待回答";
    label.appendChild(state);
    if (block.revised) {
      const tag = document.createElement("span");
      tag.className = "ask-tag";
      tag.textContent = "已修改";
      label.appendChild(tag);
    }
    // 待答卡片可回到上一题；已答卡片可回改（仅当本轮还有待答问题时）
    const action = editing ? null : (block.pending
      ? (previousAsk(turn, block) ? { text: "上一题", jump: previousAsk(turn, block) } : null)
      : (canReviseAsk(turn, block) ? { text: "修改", jump: null } : null));
    if (action) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ask-label-btn";
      btn.textContent = action.text;
      btn.addEventListener("click", () => startAskEdit(turn, action.jump || block));
      label.appendChild(btn);
    }
    card.appendChild(label);

    const question = document.createElement("div");
    question.className = "ask-question";
    question.textContent = block.question || "";
    card.appendChild(question);

    if (editing) {
      card.appendChild(askEditForm(turn, block));
      return card;
    }
    if (block.skipped && !block.answer) {
      const note = document.createElement("div");
      note.className = "ask-answer ask-skipped";
      note.textContent = "未作答，按已有信息继续";
      card.appendChild(note);
      return card;
    }
    if (block.answer) {
      const answer = document.createElement("div");
      answer.className = "ask-answer";
      answer.textContent = block.answer;
      card.appendChild(answer);
      return card;
    }
    // 历史里未回答、且当前没有挂起（异常态）时只展示问题，不给输入
    if (!waiting) return card;

    const selected = [];
    const options = block.options || [];
    let sendBtn = null;
    if (options.length) {
      const row = document.createElement("div");
      row.className = "ask-options";
      options.forEach(opt => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ask-opt";
        btn.textContent = opt;
        btn.addEventListener("click", () => {
          if (turn.busy) return;
          if (!block.multiple) { submitAsk(turn, block, opt); return; }
          btn.classList.toggle("active");
          const idx = selected.indexOf(opt);
          if (idx >= 0) selected.splice(idx, 1); else selected.push(opt);
          if (sendBtn) sendBtn.disabled = !selected.length;
        });
        row.appendChild(btn);
      });
      card.appendChild(row);
    }

    const reply = document.createElement("div");
    reply.className = "ask-reply";
    const input = document.createElement("input");
    input.className = "input ask-input";
    input.type = "text";
    input.placeholder = options.length ? "或直接输入回答" : "输入你的回答";
    sendBtn = document.createElement("button");
    sendBtn.type = "button";
    sendBtn.className = "btn btn-primary ask-send";
    sendBtn.textContent = "发送";
    if (block.multiple) sendBtn.disabled = true;

    const submit = () => {
      if (turn.busy) return;
      let text = "";
      if (block.multiple && selected.length) text = selected.join("、");
      else if (input.value.trim()) text = input.value.trim();
      if (!text) return;
      submitAsk(turn, block, text);
    };
    sendBtn.addEventListener("click", submit);
    input.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); submit(); }
    });
    reply.appendChild(input);
    reply.appendChild(sendBtn);
    const skipBtn = document.createElement("button");
    skipBtn.type = "button";
    skipBtn.className = "ask-skip";
    skipBtn.textContent = "跳过";
    skipBtn.addEventListener("click", () => {
      if (turn.busy) return;
      submitAsk(turn, block, "", true);
    });
    reply.appendChild(skipBtn);
    card.appendChild(reply);
    return card;
  }

  function renderAskCard(turn, block) {
    const card = askCardNode(turn, block);
    if (block._node && block._node.parentNode) block._node.replaceWith(card);
    else turn.blocksEl.appendChild(card);
    block._node = card;
    if (!block.answer && block.pending) activeAsk = { turn, block };
    else if (activeAsk && activeAsk.block === block) activeAsk = null;
  }

  function appendAskBlock(turn, data) {
    const block = {
      type: "ask",
      question: data.question || "",
      options: data.options || [],
      multiple: !!data.multiple,
      answer: null,
      skipped: false,
      pending: true,
    };
    turn.blocks.push(block);
    renderAskCard(turn, block);
  }

  // 作答/跳过就是下一条消息：后端检测到挂起的 ask_user 后在同一轮恢复
  async function submitAsk(turn, block, answer, skipped = false) {
    if (streaming || turn.busy) return;
    const conv = current();
    if (!conv) return;
    const text = String(answer || "").trim();
    if (!skipped && !text) return;

    turn.busy = true;
    turn.closed = false;
    turn.bubble.classList.add("streaming");
    block.answer = skipped ? null : text;
    block.skipped = skipped;
    block.pending = false;
    renderAskCard(turn, block);
    setStreamingUI(true);

    const payload = withWebFlag({ content: skipped ? "跳过" : text, client_msg_id: newClientMsgId() });
    if (skipped) payload.skip_ask = true;
    if (els.chatModel.value) payload.model_name = els.chatModel.value;
    await runStream("/api/agent/conversations/" + conv.id + "/messages", payload, turn);
    turn.busy = false;

    if (turn.stopped) {
      // 中断保留服务端挂起的提问：等收口完成后重拉，卡片回到待作答态
      await awaitStop();
      await loadMessages(conv);
      return;
    }
    setStreamingUI(false);

    if (turn.failure) {
      App.toast(turn.failure, true);
      turn.bubble.classList.remove("streaming");
      block.answer = null;
      block.skipped = false;
      block.pending = true;
      renderAskCard(turn, block);
      turn.failure = null;
      return;
    }
    finalizeTurn(turn);
    if (turn.meta.title) conv.title = turn.meta.title;
    if (turn.meta.last_message_at) conv.last_message_at = turn.meta.last_message_at;
    els.chatTitle.textContent = conversationTitle(conv);
    renderSessions();
  }

  function traceLine(kind, label, done) {
    const line = document.createElement("div");
    line.className = "tool-line " + (done ? "done" : "loading");
    line.innerHTML = '<span class="tool-dot"></span><span class="tool-name"></span>';
    line.querySelector(".tool-name").textContent =
      (done ? toolEgressLabel(kind) : toolIngressLabel(kind)) + label + (done ? "" : "…");
    return line;
  }

  function renderTraceSteps(trace) {
    const el = document.createElement("details");
    el.className = "tool-steps";
    const items = trace.map(step => {
      const skipped = step.status === "skipped";
      return '<li class="trace-item' + (skipped ? " skipped" : "") + '">' +
        '<span class="trace-stage">' + App.escapeHtml(step.label || step.stage || "") + "</span>" +
        '<span class="trace-detail">' + App.escapeHtml(step.detail || "") + "</span>" +
        "</li>";
    }).join("");
    el.innerHTML = "<summary>过程 " + trace.length + " 步</summary>" +
      '<ol class="trace-list">' + items + "</ol>";
    return el;
  }

  function startToolRun(turn, data) {
    const run = {
      tool: data.tool,
      label: data.label || data.tool,
      kind: data.kind || "base",
      call_id: data.call_id || null,
      args: data.args || {},
      data: null,
    };
    run.line = traceLine(run.kind, run.label, false);
    turn.trace.appendChild(run.line);
    turn.toolRuns.push(run);
    autoScroll();
  }

  // 结果优先按 call_id 配对，缺失时回退到第一个未回填的 run
  function finishToolRun(turn, data) {
    let run = null;
    if (data.call_id) {
      run = turn.toolRuns.find(r => r.call_id === data.call_id && r.data === null);
    }
    if (!run) run = turn.toolRuns.find(r => r.data === null);
    if (!run) return;
    run.data = data.data;
    if (!run.line) {
      run.line = traceLine(run.kind, run.label, false);
      turn.trace.appendChild(run.line);
    }
    run.line.classList.remove("loading");
    run.line.classList.add("done");
    run.line.querySelector(".tool-name").textContent = toolEgressLabel(run.kind) + run.label;
    const trace = run.data && run.data.trace;
    if (Array.isArray(trace) && trace.length && !run.stepsNode) {
      run.stepsNode = renderTraceSteps(trace);
      run.line.after(run.stepsNode);
    }
    autoScroll();
  }

  function applyEvent(turn, evt) {
    const d = evt.data || {};
    if (evt.event === "start") {
      if (d.last_message_at) {
        const conv = conversations.find(c => c.id === d.conversation_id) || current();
        if (conv) {
          conv.last_message_at = d.last_message_at;
          renderSessions();
        }
      }
    }
    else if (evt.event === "tool_start") startToolRun(turn, d);
    else if (evt.event === "tool_result") finishToolRun(turn, d);
    else if (evt.event === "thinking") appendThinking(turn, d.content || "");
    else if (evt.event === "delta") appendDelta(turn, d.content || "");
    else if (evt.event === "ask") appendAskBlock(turn, d);
    else if (evt.event === "done") { collapseThinking(turn); turn.meta = d; turn.completed = true; }
    else if (evt.event === "error") turn.failure = d.message || "生成失败";
  }

  // 历史恢复：服务端已给出有序正文段（含 ask）与工具轨迹，直接灌进同一 turn 结构
  function hydrateTurn(turn, item) {
    turn.blocks = (item.blocks || [])
      .filter(b => b && (b.type === "ask" || (b.type === "text" && b.content)))
      .map(b => ({ ...b }));
    (item.tool_runs || []).forEach(run => {
      turn.toolRuns.push({
        tool: run.tool,
        label: run.label || run.tool,
        kind: run.kind || "base",
        call_id: run.call_id || null,
        args: run.args || {},
        data: run.data,
        line: null,
      });
    });
  }

  // 收口：按段重建正文与问答卡片、补完成态工具行、挂明细与操作按钮
  function finalizeTurn(turn, interrupted = false) {
    collapseThinking(turn);
    if (turn.raf) { cancelAnimationFrame(turn.raf); turn.raf = 0; }
    turn.node.querySelectorAll(".tool-detail").forEach(node => node.remove());
    turn.node.querySelectorAll(".tool-steps").forEach(node => node.remove());
    turn.toolRuns.forEach(run => { run.stepsNode = null; });
    const oldActions = turn.node.querySelector(".msg-actions");
    if (oldActions) oldActions.remove();
    const oldNote = turn.bubble.querySelector(".msg-stopped");
    if (oldNote) oldNote.remove();
    turn.blocksEl.innerHTML = "";
    askEdit = null;
    // 先认定这张待答卡片，后面的已答卡片据此显示「修改 / 上一题」
    const pending = turn.blocks.find(b => b.type === "ask" && b.pending && !b.answer);
    activeAsk = pending ? { turn, block: pending } : null;
    turn.blocks.forEach(block => {
      block._node = null;
      if (block.type === "ask") renderAskCard(turn, block);
      else if (block.content) {
        textBlockNode(turn, block).innerHTML = renderMarkdown(block.content);
      }
    });
    turn.toolRuns.forEach(run => {
      if (!run.line) {
        run.line = traceLine(run.kind, run.label, true);
        turn.trace.appendChild(run.line);
      }
      const trace = run.data && run.data.trace;
      if (Array.isArray(trace) && trace.length) {
        run.stepsNode = renderTraceSteps(trace);
        run.line.after(run.stepsNode);
      }
      const detail = renderToolDetail(run);
      if (detail) turn.bubble.appendChild(detail);
    });
    const text = turnText(turn);
    turn.node.dataset.raw = text;
    turn.bubble.classList.remove("streaming");
    if (interrupted) markStopped(turn);
    const waiting = turn.blocks.some(b => b.type === "ask" && b.pending && !b.answer);
    turn.node.querySelector(".msg-body").insertAdjacentHTML(
      "beforeend", actionsHtml(!waiting, interrupted && !waiting)
    );
    turn.closed = true;
    endStreamView();
  }

  // 停止后的标记：只在这一条回答末尾留一行说明，不阻塞后续提问
  function markStopped(turn) {
    if (turn.bubble.querySelector(".msg-stopped")) return;
    const note = document.createElement("div");
    note.className = "msg-stopped";
    note.textContent = "已停止生成";
    turn.bubble.appendChild(note);
  }

  /* ---------- 生成中占位与轮询 ---------- */
  let pollTimer = 0;
  let renderedConvId = null; // 上一次整表渲染的会话，用于首次进入时滚到底

  function stopPolling() {
    if (pollTimer) {
      clearTimeout(pollTimer);
      pollTimer = 0;
    }
  }

  function schedulePoll(conv) {
    stopPolling();
    pollTimer = setTimeout(() => {
      pollTimer = 0;
      if (!conv || currentId !== conv.id || streaming || stopping) return;
      loadMessages(conv);
    }, 2500);
  }

  function appendGenerating() {
    const wrap = document.createElement("div");
    wrap.innerHTML =
      '<div class="msg-row assistant is-generating">' +
        '<div class="msg-avatar">AI</div>' +
        '<div class="msg-body"><div class="msg-bubble">' +
          '<div class="msg-generating">' +
            '<span class="dots"><i></i><i></i><i></i></span><span>正在生成…</span>' +
          '</div>' +
        '</div></div>' +
      '</div>';
    els.messageList.appendChild(wrap.firstElementChild);
  }

  async function loadMessages(conv) {
    stopPolling();
    endStreamView();
    inlineEdit = null; // 整表重建后旧节点失效，就地编辑态一并退出
    if (!conv) {
      els.messageList.innerHTML = "";
      rebuildQuestionRail();
      syncWelcome(true);
      return;
    }
    const nearBottom =
      els.messageScroll.scrollHeight - els.messageScroll.scrollTop - els.messageScroll.clientHeight < 80;
    const initialRender = conv.id !== renderedConvId;
    renderedConvId = conv.id;
    try {
      const res = await App.api("/api/agent/conversations/" + conv.id + "/messages");
      const turns = res.turns || [];
      const generating = !!res.generating;
      els.messageList.innerHTML = "";
      activeAsk = null;
      askEdit = null;
      interruptedTurn = null;
      turns.forEach(item => {
        if (item.user != null) appendUserBubble(item.user, { id: item.id, images: item.images || [] });
        if ((item.blocks || []).length || (item.tool_runs || []).length) {
          const turn = appendAssistantTurn();
          hydrateTurn(turn, item);
          finalizeTurn(turn, !!item.interrupted);
          if (item.interrupted) interruptedTurn = turn;
        }
      });
      // 后端还在生成：占位提示并开始轮询，生成结束后自动刷新成完整回答
      if (generating) appendGenerating();
      rebuildQuestionRail();
      if (!turns.length && !generating) {
        syncWelcome(true);
        return;
      }
      syncWelcome(false);
      if (nearBottom || initialRender) scrollBottom();
      if (generating) schedulePoll(conv);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function selectConversation(id) {
    if (streaming) { App.toast("请等待当前回复完成"); return; }
    closeSkillSuggest();
    inlineEdit = null;
    currentId = id;
    rememberConversation(id);
    const conv = current();
    els.chatTitle.textContent = conversationTitle(conv);
    syncModelSelect(conv);
    renderSessions();
    restoreDraft(); // 先恢复草稿再拉消息，避免请求期间新输入被覆盖
    await loadMessages(conv);
    await loadSkillOptions(true);
  }

  /* ---------- 新建 / 重命名 / 删除 ---------- */
  // 新建只有两条路径：普通会话等首条消息时惰性创建；角色会话因要固定角色才立即创建。
  // 两条路都走后端同一口径——同类会话最多保留一个空会话，重复新建直接复用。
  async function createConversation(personaId) {
    const body = { model_name: els.chatModel.value || null };
    if (personaId) body.persona_id = personaId;
    const conv = await App.api("/api/agent/conversations", { method: "POST", body });
    const index = conversations.findIndex(c => c.id === conv.id);
    if (index >= 0) conversations[index] = conv;
    else conversations.push(conv);
    renderSessions();
    return conv;
  }

  async function ensureConversation() {
    const conv = current();
    if (conv) return conv;
    const created = await createConversation();
    currentId = created.id;
    rememberConversation(created.id);
    renderSessions();
    return created;
  }

  // 「新建会话」只回到空白新建态，不落库：会话列表里不会再堆出一排空的新会话
  async function newChat() {
    if (streaming) return;
    if (currentId === null) { els.chatInput.focus(); return; }
    inlineEdit = null;
    currentId = null;
    renderedConvId = null;
    rememberConversation(null);
    els.chatTitle.textContent = "";
    syncModelSelect(null);
    activeAsk = null;
    askEdit = null;
    interruptedTurn = null;
    closeSkillSuggest();
    renderSessions();
    restoreDraft();
    await loadMessages(null);
    await loadSkillOptions(true);
    els.chatInput.focus();
  }

  async function newPersonaChat(personaId) {
    if (streaming) return;
    try {
      const conv = await createConversation(personaId);
      await selectConversation(conv.id);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  /* 角色选择弹窗：选好后创建角色会话，整段会话固定该角色，不可切换 */
  function openPersonaModal() {
    if (streaming) return;
    if (!personas.length) { App.toast("暂无可用角色"); return; }
    const list = document.getElementById("personaPickList");
    list.innerHTML = personas.map(p =>
      '<button type="button" class="persona-pick" data-persona-id="' + p.id + '">' +
        '<span class="p-head">' +
          '<span class="p-name">' + App.escapeHtml(p.name) + '</span>' +
          '<span class="p-tag">' + (p.scope === "system" ? '内置' : '我的角色') + '</span>' +
        '</span>' +
        (p.description
          ? '<span class="p-desc">' + App.escapeHtml(p.description) + '</span>'
          : '') +
      '</button>'
    ).join("");
    App.openModal("personaModal");
  }

  function startRename(id) {
    const item = els.sessionList.querySelector('.session-item[data-id="' + id + '"]');
    const conv = conversations.find(c => c.id === id);
    if (!item || !conv) return;
    const titleEl = item.querySelector(".s-title");
    const input = document.createElement("input");
    input.className = "s-rename-input input";
    input.value = conv.title;
    titleEl.replaceWith(input);
    input.focus();
    input.select();

    let settled = false;
    async function commit() {
      if (settled) return;
      settled = true;
      const val = input.value.trim();
      if (val && val !== conv.title) {
        try {
          const updated = await App.api("/api/agent/conversations/" + id, {
            method: "PUT",
            body: { title: val },
          });
          conv.title = updated.title;
          if (currentId === id) els.chatTitle.textContent = conversationTitle(conv);
        } catch (err) {
          App.toast(err.message, true);
        }
      }
      renderSessions();
    }

    input.addEventListener("keydown", e => {
      if (e.key === "Enter") { e.preventDefault(); commit(); }
      else if (e.key === "Escape") { settled = true; renderSessions(); }
    });
    input.addEventListener("blur", commit);
  }

  async function togglePin(id) {
    const conv = conversations.find(c => c.id === id);
    if (!conv) return;
    const pinned = !conv.pinned;
    try {
      const updated = await App.api("/api/agent/conversations/" + id + "/pin", {
        method: "PUT",
        body: { pinned },
      });
      conv.pinned = !!updated.pinned;
      sortConversations();
      renderSessions();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function remove(id) {
    const conv = conversations.find(c => c.id === id);
    if (!conv) return;
    const ok = await App.confirmDialog({
      title: "删除会话",
      message: "确定删除「" + conv.title + "」？删除后不可找回，全部消息将一并删除。",
      confirmText: "删除",
    });
    if (!ok) return;
    try {
      await App.api("/api/agent/conversations/" + id, { method: "DELETE" });
      conversations.splice(conversations.findIndex(c => c.id === id), 1);
      try { localStorage.removeItem(draftKey(id)); } catch (e) { /* ignore */ }
      if (currentId === id) {
        currentId = conversations.length ? conversations[0].id : null;
        rememberConversation(currentId);
        const c = current();
        els.chatTitle.textContent = conversationTitle(c);
        syncModelSelect(c);
        restoreDraft();
        await loadMessages(c);
      }
      renderSessions();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  /* ---------- 安全的极简 Markdown 渲染（先转义，后白名单替换，无 XSS） ---------- */
  function splitMdRow(rowStr) {
    let s = rowStr.trim();
    if (s.startsWith("|")) s = s.slice(1);
    if (s.endsWith("|")) s = s.slice(0, -1);
    return s.split("|").map(c => c.trim());
  }

  function isTableSep(s) {
    return s.includes("-") && /^[\s:|-]+$/.test(s);
  }

  function inlineMd(s) {
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
    return s;
  }

  function renderMarkdown(src) {
    const lines = App.escapeHtml(src).split("\n");
    const out = [];
    let i = 0;
    let list = null;
    const closeList = () => { if (list) { out.push("</" + list + ">"); list = null; } };

    while (i < lines.length) {
      const t = lines[i].trim();

      if (t.startsWith("|") && i + 1 < lines.length && isTableSep(lines[i + 1].trim())) {
        closeList();
        const header = splitMdRow(t);
        i += 2;
        const body = [];
        while (i < lines.length && lines[i].trim().startsWith("|")) {
          body.push(splitMdRow(lines[i].trim()));
          i++;
        }
        let table = '<table class="md-table"><thead><tr>' +
          header.map(c => "<th>" + inlineMd(c) + "</th>").join("") + "</tr></thead>";
        if (body.length) {
          table += "<tbody>" + body.map(r =>
            "<tr>" + r.map(c => "<td>" + inlineMd(c) + "</td>").join("") + "</tr>").join("") + "</tbody>";
        }
        out.push('<div class="md-table-wrap">' + table + "</table></div>");
        continue;
      }

      const h = /^(#{1,4})\s+(.*)$/.exec(t);
      if (h) {
        closeList();
        out.push("<h" + h[1].length + ' class="md-h">' + inlineMd(h[2]) + "</h" + h[1].length + ">");
        i++;
        continue;
      }

      if (/^[-•]\s+/.test(t)) {
        if (list !== "ul") { closeList(); out.push('<ul class="md-ul">'); list = "ul"; }
        out.push("<li>" + inlineMd(t.replace(/^[-•]\s+/, "")) + "</li>");
        i++;
        continue;
      }

      if (/^\d+[.)]\s+/.test(t)) {
        if (list !== "ol") { closeList(); out.push('<ol class="md-ol">'); list = "ol"; }
        out.push("<li>" + inlineMd(t.replace(/^\d+[.)]\s+/, "")) + "</li>");
        i++;
        continue;
      }

      if (t === "") { closeList(); i++; continue; }

      closeList();
      out.push('<p class="md-p">' + inlineMd(t) + "</p>");
      i++;
    }
    closeList();
    return out.join("");
  }

  /* ---------- 工具状态与明细 ---------- */
  // 工具名与展示标签一律由服务端 tool_start / tool_result 下发；前端只保留类别到文案的映射
  const KIND_TEXT = {
    base: ["正在查询", "已查询"],
    action: ["正在保存", "已保存"],
    skill: ["正在运行", "已运行"],
  };
  function toolIngressLabel(kind) { return (KIND_TEXT[kind] || KIND_TEXT.base)[0]; }
  function toolEgressLabel(kind) { return (KIND_TEXT[kind] || KIND_TEXT.base)[1]; }

  // 明细只做展示：全量结果可能很长，表格最多铺 50 行，其余交给正文结论
  const MAX_DETAIL_ROWS = 50;

  function fmtDuration(s) {
    if (s == null) return "—";
    return Math.floor(s / 60) + "分" + (s % 60) + "秒";
  }

  function fmtStatus(s) {
    if (s === "planned") return "计划";
    if (s === "recorded") return "记录";
    return s == null ? "—" : String(s);
  }

  function rangeLabel(d) {
    const r = d && d.range;
    if (!r) return "";
    if (!r.start && !r.end) return "（全部历史）";
    return "（" + (r.start || "—") + " ~ " + (r.end || "—") + "）";
  }

  function detailTable(headers, rows) {
    const head = headers.map(h => "<th>" + App.escapeHtml(h) + "</th>").join("");
    const body = rows.map(r =>
      "<tr>" + r.map(c => "<td>" + (c == null ? "—" : App.escapeHtml(String(c))) + "</td>").join("") + "</tr>"
    ).join("");
    return '<table class="detail-table"><thead><tr>' + head + "</tr></thead><tbody>" + body + "</tbody></table>";
  }

  function cappedTable(headers, rows) {
    const shown = rows.slice(0, MAX_DETAIL_ROWS);
    const more = rows.length > MAX_DETAIL_ROWS
      ? '<p class="detail-more">共 ' + rows.length + " 条，此处仅展示前 " + MAX_DETAIL_ROWS + " 条</p>"
      : "";
    return detailTable(headers, shown) + more;
  }

  function renderToolDetail(run) {
    const d = run.data;
    if (!d || typeof d !== "object") return null;
    const details = document.createElement("details");
    details.className = "tool-detail";
    let summaryText = run.label;
    let inner = "";

    if (d.kind === "prompt") {
      summaryText = (d.name || run.label) + " · " + (d.version || "") + " 提示词技能";
      inner = '<div class="detail-sub">已加载技能提示词，按指令生成回答</div>';
      const meta = d.meta || {};
      if (meta.elapsed_ms != null) {
        inner += '<div class="ai-meta">应用 ' + (meta.elapsed_ms || 0) + " ms</div>";
      }
    } else if (d.skill && Array.isArray(d.outputs)) {
      summaryText = (d.name || run.label) + " · " + (d.version || "") +
        ((d.range && (d.range.start || d.range.end)) ? rangeLabel(d) : "");
      const rows = d.outputs.map(o => [o.label, o.display != null ? o.display : o.value]);
      inner = detailTable(["指标", "值"], rows);
      if (d.caveats && d.caveats.length) {
        inner += '<div class="detail-sub">说明</div><ul class="detail-list">' +
          d.caveats.map(c => "<li>" + App.escapeHtml(c) + "</li>").join("") + "</ul>";
      }
      const meta = d.meta || {};
      if (meta.strategy || meta.elapsed_ms != null) {
        inner += '<div class="ai-meta">解析 ' + App.escapeHtml(meta.strategy || "direct") +
          " · " + (meta.elapsed_ms || 0) + " ms</div>";
      }
    } else if (run.tool === "get_workout_summary") {
      summaryText += "明细" + rangeLabel(d);
      const labels = d.sport_labels || {};
      const per = d.per_sport || {};
      const rows = Object.keys(per).map(k => {
        const s = per[k];
        return [labels[k] || k, s.records, s.plans, s.minutes, s.kcal];
      });
      if (d.total) rows.push(["合计", d.total.records, d.total.plans, d.total.minutes, d.total.kcal]);
      inner = detailTable(["运动", "记录", "计划", "时长(分)", "热量(千卡)"], rows);
    } else if (run.tool === "get_fitness_records") {
      summaryText += "明细" + rangeLabel(d) + "（" + (d.count || 0) + " 条）";
      const rows = (d.records || []).map(r => [
        r.date, fmtStatus(r.status), r.item_count, r.total_sets, r.total_volume,
        fmtDuration(r.duration_s), r.remark || "—",
      ]);
      inner = cappedTable(["日期", "状态", "动作数", "总组数", "容量(kg)", "时长", "备注"], rows);
    } else if (run.tool === "get_swim_records") {
      summaryText += "明细" + rangeLabel(d) + "（" + (d.count || 0) + " 条）";
      const rows = (d.records || []).map(r => [
        r.date, fmtStatus(r.status), r.distance_m, fmtDuration(r.duration_s),
        r.pace, r.avg_stroke_rate, r.main_stroke_label || r.main_stroke, r.calories,
      ]);
      inner = cappedTable(["日期", "状态", "距离(m)", "时长", "配速", "划频", "泳姿", "热量"], rows);
    } else if (run.tool === "get_dance_records") {
      summaryText += "明细" + rangeLabel(d) + "（" + (d.count || 0) + " 条）";
      const rows = (d.records || []).map(r => [
        r.date, fmtStatus(r.status), r.dance_type, r.teacher, r.style,
        fmtDuration(r.duration_s), r.stars, r.calories,
      ]);
      inner = cappedTable(["日期", "状态", "舞种", "老师", "风格", "时长", "评分", "热量"], rows);
    } else if (run.tool === "get_body_measurements") {
      if (d.mode === "all") {
        const labels = d.metric_labels || {};
        const units = d.metric_units || {};
        const keys = [];
        (d.rows || []).forEach(r => {
          Object.keys(r.values || {}).forEach(k => { if (!keys.includes(k)) keys.push(k); });
        });
        const headers = ["日期"].concat(keys.map(k => (labels[k] || k) + "(" + (units[k] || "") + ")"));
        const rows = (d.rows || []).map(r => [r.date].concat(keys.map(k => r.values[k])));
        summaryText = "身材记录" + rangeLabel(d) + "（" + (d.count || 0) + " 天）";
        inner = cappedTable(headers, rows);
      } else {
        summaryText = (d.label || "身材") + "趋势" + rangeLabel(d) + "（" + (d.sample_count || 0) + " 个测量点）";
        inner = cappedTable(["日期", (d.label || "指标") + "(" + (d.unit || "") + ")"],
          (d.points || []).map(p => [p.date, p.value]));
      }
    } else if (run.tool === "get_state_records") {
      summaryText += "明细" + rangeLabel(d) + "（" + (d.count || 0) + " 条）";
      const rows = (d.records || []).map(r => [
        r.date, r.type_label, (r.star == null ? "未评" : r.star), r.remark || "—",
      ]);
      inner = cappedTable(["日期", "类型", "星级", "描述"], rows);
    } else if (run.tool === "get_cycle_records") {
      const t = d.today;
      summaryText += t && t.phase_label ? "（今日·" + t.phase_label + "）" : rangeLabel(d);
      const periodRows = (d.periods || []).map(p => [p.start_date, p.end_date, p.period_length, p.cycle_length]);
      const painRows = (d.pain_logs || []).map(p => [p.date, p.pain_level]);
      inner = '<p class="detail-sub">月经记录（' + (d.period_count || 0) + " 条）</p>" +
        cappedTable(["开始日", "结束日", "经期(天)", "周期(天)"], periodRows) +
        '<p class="detail-sub">每日疼痛（' + (d.pain_count || 0) + " 条）</p>" +
        cappedTable(["日期", "等级(0~3)"], painRows);
    } else if (run.tool === "get_notes") {
      summaryText = "随记" + (d.keyword ? "（" + d.keyword + "）" : "") +
        "（" + (d.count || 0) + " / " + (d.total || 0) + " 条）";
      const fieldText = { title: "标题", summary: "摘要", content: "正文" };
      const rows = (d.notes || []).map(r => [
        r.type_label, r.title || "—",
        (r.matched_in || []).map(f => fieldText[f] || f).join(" / ") || "—",
        r.updated_at ? String(r.updated_at).replace("T", " ").slice(0, 16) : "—",
      ]);
      inner = cappedTable(["类型", "标题", "命中", "更新时间"], rows);
    } else if (run.tool === "get_profile_info") {
      summaryText = "基本信息";
      inner = detailTable(["项目", "值"], [
        ["昵称", d.display_name], ["性别", d.gender], ["年龄", d.age],
        ["账号状态", d.status], ["注册时间", d.created_at],
      ]);
    }

    details.innerHTML = "<summary>" + App.escapeHtml(summaryText) + "</summary><div class='detail-body'>" + inner + "</div>";
    return details;
  }

  /* ---------- SSE 帧解析 ---------- */
  function parseFrame(raw) {
    let event = "message";
    const dataLines = [];
    raw.split("\n").forEach(line => {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    });
    let data = {};
    if (dataLines.length) {
      try { data = JSON.parse(dataLines.join("")); } catch (e) { /* 忽略坏帧 */ }
    }
    return { event, data };
  }

  /* 读取 SSE 流并逐帧回调；解析层与业务事件处理分离，发送/重新生成复用同一套 */
  async function consumeSse(res, onFrame) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop();
      frames.forEach(frame => onFrame(parseFrame(frame)));
    }
  }

  async function writeClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      ta.remove();
      return ok;
    }
  }

  async function copyAnswer(node) {
    const text = node.dataset.raw || "";
    if (!text.trim()) { App.toast("暂无内容可复制", true); return; }
    if (await writeClipboard(text)) App.toast("已复制");
    else App.toast("复制失败", true);
  }

  // 用户气泡复制：取气泡当前纯文本（正在就地编辑时取输入框内容）
  async function copyUserMessage(node) {
    const input = node.querySelector(".msg-bubble-input");
    const bubble = node.querySelector(".msg-bubble");
    const text = (input ? input.value : (bubble ? bubble.textContent : "")).trim();
    if (!text) { App.toast("暂无内容可复制", true); return; }
    if (await writeClipboard(text)) App.toast("已复制");
    else App.toast("复制失败", true);
  }

  /* ---------- 保存为笔记：把这条回答的原始 Markdown 落成随记（默认 type=note） ---------- */
  // 标题取首个标题行或首行正文，摘要取正文纯文本前 80 字；两者都只是默认值，用户可在「随记」里改。
  function noteMetaFrom(markdown) {
    const clean = function (s) {
      return String(s)
        .replace(/`{1,3}/g, "")
        .replace(/\*\*|__|~~/g, "")
        .replace(/^[-*+>]\s+/, "")
        .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
        .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
        .trim();
    };
    const lines = String(markdown).replace(/\r\n?/g, "\n").split("\n");
    let title = "";
    for (let i = 0; i < lines.length; i++) {
      const t = lines[i].trim();
      if (!t) continue;
      if (/^```/.test(t)) continue;
      const h = /^#{1,6}\s+(.*)$/.exec(t);
      title = h ? h[1] : t;
      break;
    }
    title = clean(title).slice(0, 40) || "AI 回答";
    const plain = clean(String(markdown).replace(/```[\s\S]*?```/g, " ").replace(/^#{1,6}\s+/gm, "").replace(/\s+/g, " "));
    const summary = plain.slice(0, 80);
    return { title: title, summary: summary && summary !== title ? summary : null };
  }

  async function saveAsNote(node, btn) {
    const text = node.dataset.raw || "";
    if (!text.trim()) { App.toast("暂无内容可保存", true); return; }
    if (btn.classList.contains("is-saved")) { App.toast("这条回答已保存为笔记"); return; }
    btn.disabled = true;
    try {
      const meta = noteMetaFrom(text);
      await App.api("/api/notes", {
        method: "POST",
        body: { note_type: "note", title: meta.title, summary: meta.summary, content: text },
      });
      btn.classList.add("is-saved");
      btn.title = "已保存为笔记";
      btn.setAttribute("aria-label", "已保存为笔记");
      App.toast("已保存为笔记，可在「随记」中查看");
    } catch (err) {
      App.toast(err.message, true);
      btn.disabled = false;
    }
  }

  /* ---------- 发送 + 流式接收 ---------- */
  // 流式期间发送按钮原地变成“停止”（方形图标 + 深色底），点击即中断本轮生成
  function setStreamingUI(on) {
    streaming = on;
    els.btnSend.classList.toggle("is-stop", on);
    els.btnSend.innerHTML = on ? ICON_STOP : ICON_SEND;
    els.btnSend.title = on ? "停止生成" : "发送";
    els.btnSend.setAttribute("aria-label", on ? "停止生成" : "发送");
    els.btnNewChat.disabled = on;
    els.btnNewPersona.disabled = on;
  }

  // 发送与重新生成共用：请求 → SSE 逐帧喂给同一个 turn，失败只记录不抛给页面
  async function runStream(path, payload, turn) {
    turn.failure = null;
    const controller = new AbortController();
    activeStream = { controller, turn };
    try {
      const res = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        let msg = "请求失败（" + res.status + "）";
        try { const j = await res.json(); if (j.error) msg = j.error; } catch (e) { /* 非 JSON */ }
        throw new Error(msg);
      }
      await consumeSse(res, evt => applyEvent(turn, evt));
    } catch (err) {
      // 用户主动停止导致的 abort 不算失败，由停止流程收口
      if (!turn.stopped) turn.failure = err.message || "生成失败";
    } finally {
      if (activeStream && activeStream.controller === controller) activeStream = null;
    }
  }

  /* ---------- 停止 / 继续 ---------- */
  // 立即断开前端流（用户点下去就停），再请服务端做一次收口：回滚半途的调用、保留半截回答。
  // 返回的 promise 用于让发送流程等到服务端占位释放后再收尾，避免紧接着发下一条时撞 409。
  let stopPromise = null;

  function stopStream() {
    if (!streaming || stopping) return Promise.resolve();
    stopping = true;
    const turn = activeStream ? activeStream.turn : null;
    if (turn && turn.completed) { stopping = false; return Promise.resolve(); }
    if (turn) turn.stopped = true;
    if (activeStream) activeStream.controller.abort();
    const conv = current();
    stopPromise = App.api(
      "/api/agent/conversations/" + (conv ? conv.id : "") + "/messages/stop", { method: "POST" }
    )
      .then(res => {
        if (res && conv) {
          if (res.title) conv.title = res.title;
          if (res.last_message_at) conv.last_message_at = res.last_message_at;
          els.chatTitle.textContent = conversationTitle(conv);
          renderSessions();
        }
      })
      .catch(() => { /* 前端流已断开，收口失败不打断用户操作 */ })
      .finally(() => { stopping = false; });
    return stopPromise;
  }

  async function awaitStop() {
    if (stopPromise) {
      await stopPromise;
      stopPromise = null;
    }
    setStreamingUI(false);
  }

  async function settleStopped(turn) {
    await awaitStop();
    finalizeTurn(turn, true);
    interruptedTurn = turn;
  }

  const CONTINUE_TEXT = /^(继续|接着|接着说|继续说|继续生成|继续吧|continue)[\s。，、!！?？]*$/i;

  function lastAssistantNode() {
    const rows = els.messageList.querySelectorAll(".msg-row.assistant");
    return rows.length ? rows[rows.length - 1] : null;
  }

  // 中断后只发“继续”这类短语：当作控制指令，不新开一轮，直接接写原回答
  function isContinueFollowUp(text) {
    if (!interruptedTurn) return false;
    if (lastAssistantNode() !== interruptedTurn.node) return false;
    return CONTINUE_TEXT.test(String(text).trim());
  }

  async function continueTurn(turn) {
    if (streaming || !turn) return;
    if (inlineEdit) cancelInlineEdit();
    const conv = current();
    if (!conv) return;
    const oldActions = turn.node.querySelector(".msg-actions");
    if (oldActions) oldActions.remove();
    const oldNote = turn.bubble.querySelector(".msg-stopped");
    if (oldNote) oldNote.remove();
    turn.failure = null;
    turn.stopped = false;
    turn.closed = false;
    turn.bubble.classList.add("streaming");
    interruptedTurn = null;
    setStreamingUI(true);
    beginStreamView(previousQuestionRow(turn.node));

    const payload = withWebFlag({ client_msg_id: newClientMsgId() });
    if (els.chatModel.value) payload.model_name = els.chatModel.value;

    await runStream("/api/agent/conversations/" + conv.id + "/messages/continue", payload, turn);
    setStreamingUI(false);

    if (turn.stopped) { await settleStopped(turn); return; }
    if (turn.failure) {
      App.toast(turn.failure, true);
      // 服务端可能已回滚本轮，重拉一次与持久化状态对齐
      await loadMessages(conv);
      return;
    }
    finalizeTurn(turn);
    if (turn.meta.title) conv.title = turn.meta.title;
    if (turn.meta.last_message_at) conv.last_message_at = turn.meta.last_message_at;
    els.chatTitle.textContent = conversationTitle(conv);
    renderSessions();
  }

  async function send() {
    if (streaming) return;
    if (inlineEdit) { App.toast("请先完成当前编辑或取消"); return; }
    const text = els.chatInput.value.trim();
    const sentImages = pendingImages.slice();
    if (!text && !sentImages.length) return;
    closeSkillSuggest();

    // 上一轮还在等回答：主输入框直接作为答案，不新开一轮（等待态只收文字）
    if (activeAsk) {
      if (sentImages.length) { canAttachImages(); return; }
      els.chatInput.value = "";
      autoGrow();
      clearDraft();
      submitAsk(activeAsk.turn, activeAsk.block, text);
      return;
    }

    if (sentImages.length && !modelSupportsVision()) {
      App.toast("当前模型不支持图片输入，请切换支持图片的模型", true);
      return;
    }

    // 中断后接着说“继续”：接写被中断的那条回答，不新增轮次（带图时按新提问处理）
    if (!sentImages.length && isContinueFollowUp(text)) {
      els.chatInput.value = "";
      autoGrow();
      clearDraft();
      continueTurn(interruptedTurn);
      return;
    }
    interruptedTurn = null;

    let conv;
    try {
      conv = await ensureConversation();
    } catch (err) {
      App.toast(err.message, true);
      return;
    }

    lastUserText = text;
    els.chatTitle.textContent = conversationTitle(conv);
    syncWelcome(false);
    const userNode = appendUserBubble(text, { scroll: false, images: sentImages });
    const turn = appendAssistantTurn(true, { scroll: false });
    els.chatInput.value = "";
    autoGrow();
    clearDraft();
    resetPendingImages();
    setStreamingUI(true);
    beginStreamView(userNode);

    const payload = withWebFlag({ content: text, client_msg_id: newClientMsgId() });
    if (sentImages.length) payload.images = sentImages.map(img => img.id);
    if (els.chatModel.value) payload.model_name = els.chatModel.value;

    await runStream("/api/agent/conversations/" + conv.id + "/messages", payload, turn);

    if (turn.stopped) { await settleStopped(turn); return; }
    setStreamingUI(false);

    if (turn.failure) {
      endStreamView();
      userNode.remove();
      turn.node.remove();
      scheduleQuestionRail();
      if (!els.messageList.children.length) syncWelcome(true);
      els.chatInput.value = lastUserText;
      autoGrow();
      saveDraft();
      if (sentImages.length) { pendingImages = sentImages; renderPendingImages(); }
      App.toast(turn.failure, true);
      return;
    }
    finalizeTurn(turn);
    if (turn.meta.title) conv.title = turn.meta.title;
    if (turn.meta.last_message_at) conv.last_message_at = turn.meta.last_message_at;
    els.chatTitle.textContent = conversationTitle(conv);
    renderSessions();
  }

  /* ---------- 重新生成：回滚上一轮后用同一原文重放，流式覆盖本次回答 ---------- */
  async function regenerate(aiNode) {
    if (streaming) return;
    if (inlineEdit) cancelInlineEdit();
    const conv = current();
    if (!conv) return;
    const allAi = els.messageList.querySelectorAll(".msg-row.assistant");
    if (allAi[allAi.length - 1] !== aiNode) { App.toast("只能重新生成最近一次回答"); return; }

    interruptedTurn = null;
    const oldActions = aiNode.querySelector(".msg-actions");
    if (oldActions) oldActions.remove();
    const bubble = aiNode.querySelector(".msg-bubble");
    bubble.innerHTML = '<div class="tool-trace"></div><div class="msg-blocks"></div>';
    bubble.classList.add("streaming");
    const turn = createTurn(aiNode);
    setStreamingUI(true);
    beginStreamView(previousQuestionRow(aiNode));

    const payload = withWebFlag({ client_msg_id: newClientMsgId() });
    if (els.chatModel.value) payload.model_name = els.chatModel.value;

    await runStream("/api/agent/conversations/" + conv.id + "/messages/regenerate", payload, turn);

    if (turn.stopped) { await settleStopped(turn); return; }
    setStreamingUI(false);

    if (turn.failure) {
      endStreamView();
      App.toast(turn.failure, true);
      // 后端已回滚上一轮，前端按持久化状态重拉对齐，避免新旧回答混杂
      await loadMessages(conv);
      return;
    }
    finalizeTurn(turn);
    if (turn.meta.title) conv.title = turn.meta.title;
    if (turn.meta.last_message_at) conv.last_message_at = turn.meta.last_message_at;
    els.chatTitle.textContent = conversationTitle(conv);
    renderSessions();
  }

  /* ---------- 提问就地编辑：气泡直接可改，确认后清除其后全部回答并重新生成 ---------- */
  function autoGrowInput(el) {
    el.style.height = "auto";
    el.style.height = el.scrollHeight + "px";
  }

  function startInlineEdit(node) {
    if (streaming || stopping) { App.toast("请等待当前回复完成"); return; }
    if (inlineEdit) {
      if (inlineEdit.node === node) { inlineEdit.input.focus(); return; }
      App.toast("请先完成当前编辑");
      return;
    }
    if (activeAsk) { App.toast("当前有等待回答的问题，请先回答或跳过"); return; }
    const bubble = node.querySelector(".msg-bubble");
    if (!bubble) return;
    const textEl = bubble.querySelector(".msg-text");
    const text = textEl ? textEl.textContent : bubble.textContent;
    const currentImages = normalizeImages(JSON.parse(node.dataset.images || "[]"));
    const input = document.createElement("textarea");
    input.className = "msg-bubble-input";
    input.rows = 1;
    input.value = text;
    input.setAttribute("aria-label", "编辑这条提问");
    input.addEventListener("input", () => autoGrowInput(input));
    input.addEventListener("keydown", e => {
      if (e.key === "Escape") { e.preventDefault(); cancelInlineEdit(); return; }
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); submitInlineEdit(node); }
    });
    bubble.innerHTML = "";
    bubble.classList.remove("is-image-only");
    bubble.appendChild(input);

    const imgBox = document.createElement("div");
    imgBox.className = "msg-edit-images";
    const fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.accept = CHAT_IMAGE_TYPES.join(",");
    fileInput.multiple = true;
    fileInput.hidden = true;
    bubble.appendChild(imgBox);
    bubble.appendChild(fileInput);

    const state = {
      node,
      messageId: node.dataset.messageId || "",
      text,
      originalImages: currentImages.slice(),
      images: currentImages.slice(),
      input,
      imgBox,
      fileInput,
      render: null,
    };

    function renderEditImages() {
      imgBox.innerHTML = state.images.map((img, i) =>
        '<span class="attach-item">' +
          '<img src="' + img.thumb + '" alt="图片 ' + (i + 1) + '">' +
          '<button type="button" class="attach-remove" data-act="edit-remove-image" data-index="' + i +
            '" aria-label="移除图片 ' + (i + 1) + '">✕</button>' +
        '</span>'
      ).join("") + (state.images.length < MAX_CHAT_IMAGES
        ? '<button type="button" class="attach-add" data-act="edit-add-image">＋ 图片</button>'
        : "");
      imgBox.hidden = false;
    }
    state.render = renderEditImages;

    async function addEditFiles(files) {
      const list = Array.from(files || []).filter(Boolean);
      if (!list.length) return;
      if (!modelSupportsVision()) {
        App.toast("当前模型不支持图片输入，请切换支持图片的模型", true);
        return;
      }
      for (const file of list) {
        if (state.images.length >= MAX_CHAT_IMAGES) {
          App.toast("最多附带 " + MAX_CHAT_IMAGES + " 张图片", true);
          break;
        }
        if (!checkImageFile(file)) continue;
        try {
          state.images.push(await uploadChatImage(file));
        } catch (err) {
          App.toast(err.message || "图片上传失败", true);
        }
      }
      renderEditImages();
      autoGrowInput(input);
    }
    fileInput.addEventListener("change", () => {
      addEditFiles(fileInput.files);
      fileInput.value = "";
    });
    imgBox.addEventListener("dragover", e => { e.preventDefault(); });
    imgBox.addEventListener("drop", e => {
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        e.preventDefault();
        addEditFiles(e.dataTransfer.files);
      }
    });

    const actions = node.querySelector(".msg-user-actions");
    if (actions) {
      actions.innerHTML =
        '<button type="button" class="msg-user-act is-primary" data-act="edit-ok">√发送</button>' +
        '<button type="button" class="msg-user-act" data-act="edit-cancel">取消</button>';
    }
    node.classList.add("is-editing");
    inlineEdit = state;
    renderEditImages();
    autoGrowInput(input);
    input.focus();
    input.setSelectionRange(text.length, text.length);
  }

  function removeEditImage(index) {
    if (!inlineEdit) return;
    inlineEdit.images.splice(index, 1);
    if (inlineEdit.render) inlineEdit.render();
  }

  function cancelInlineEdit() {
    if (!inlineEdit) return;
    const { node, text, originalImages } = inlineEdit;
    inlineEdit = null;
    node.classList.remove("is-editing");
    setUserBubble(node, text, originalImages);
    resetUserActions(node);
  }

  // 确认后：气泡留下新文案与图片，其后所有节点（后续轮次、问答卡片、占位）一并作废再重新生成
  async function submitInlineEdit(node) {
    if (!inlineEdit || inlineEdit.node !== node) return;
    const text = inlineEdit.input.value.trim();
    const images = inlineEdit.images.slice();
    const imageIds = images.map(img => img.id);
    const originalIds = inlineEdit.originalImages.map(img => img.id);
    if (!text && !images.length) { App.toast("内容不能为空"); return; }
    if (text === inlineEdit.text && JSON.stringify(imageIds) === JSON.stringify(originalIds)) {
      App.toast("内容没有变化，直接点「重新生成」即可");
      return;
    }
    if (images.length && !modelSupportsVision()) {
      App.toast("当前模型不支持图片输入，请切换支持图片的模型", true);
      return;
    }
    const conv = current();
    if (!conv) { cancelInlineEdit(); return; }
    const messageId = inlineEdit.messageId;

    inlineEdit = null;
    node.classList.remove("is-editing");
    setUserBubble(node, text, images);
    resetUserActions(node);
    scheduleQuestionRail();

    let cursor = node.nextElementSibling;
    while (cursor) {
      const next = cursor.nextElementSibling;
      cursor.remove();
      cursor = next;
    }
    activeAsk = null;
    interruptedTurn = null;
    askEdit = null;

    const turn = appendAssistantTurn(true, { scroll: false });
    setStreamingUI(true);
    beginStreamView(node);

    const payload = withWebFlag({ content: text, images: imageIds, client_msg_id: newClientMsgId() });
    if (messageId) payload.message_id = messageId;
    if (els.chatModel.value) payload.model_name = els.chatModel.value;

    await runStream("/api/agent/conversations/" + conv.id + "/messages/edit", payload, turn);

    if (turn.stopped) { await settleStopped(turn); return; }
    setStreamingUI(false);

    if (turn.failure) {
      endStreamView();
      App.toast(turn.failure, true);
      // 服务端可能已作废旧轮次，按持久化状态重拉对齐
      await loadMessages(conv);
      return;
    }
    finalizeTurn(turn);
    if (turn.meta.title) conv.title = turn.meta.title;
    if (turn.meta.last_message_at) conv.last_message_at = turn.meta.last_message_at;
    els.chatTitle.textContent = conversationTitle(conv);
    renderSessions();
  }

  /* ---------- 输入框自动增高 ---------- */
  function autoGrow() {
    const el = els.chatInput;
    const cs = getComputedStyle(el);
    const minH = parseFloat(cs.minHeight) || 0;
    const maxH = parseFloat(cs.maxHeight) || Infinity;
    el.style.height = "auto";
    el.style.height = Math.min(Math.max(el.scrollHeight, minH), maxH) + "px";
  }

  /* ---------- 斜杠技能建议 ---------- */
  function showSkillSuggest() {
    els.skillSuggest.hidden = false;
    skillPick.open = true;
    els.chatInput.setAttribute("aria-expanded", "true");
  }

  function closeSkillSuggest() {
    els.skillSuggest.hidden = true;
    skillPick.open = false;
    skillPick.items = [];
    skillPick.index = 0;
    els.chatInput.setAttribute("aria-expanded", "false");
  }

  // 光标前的斜杠 token：位于行首或空白之后，且 / 与光标之间没有空白
  function slashContext() {
    const el = els.chatInput;
    const caret = el.selectionStart != null ? el.selectionStart : el.value.length;
    const head = el.value.slice(0, caret);
    const match = head.match(/(^|\s)\/(\S*)$/);
    if (!match) return null;
    return {
      query: match[2].toLowerCase(),
      start: caret - match[2].length - 1,
      end: caret,
    };
  }

  function skillScore(s, query) {
    if (!query) return 0;
    const labels = [s.name, s.key, s.slash_alias].filter(Boolean).map(v => String(v).toLowerCase());
    let score = 9;
    labels.forEach(label => {
      if (label === query) score = Math.min(score, 0);
      else if (label.startsWith(query)) score = Math.min(score, 1);
      else if (label.includes(query)) score = Math.min(score, 2);
    });
    return score;
  }

  async function loadSkillOptions(force = false) {
    const conv = current();
    const personaId = conv && conv.persona_id ? Number(conv.persona_id) : null;
    if (force) {
      skillPick.loaded = false;
      skillPick.loading = false;
      skillPick.all = [];
    }
    if (skillPick.loading || (skillPick.loaded && skillPick.personaId === personaId)) return;
    skillPick.loading = true;
    try {
      const url = personaId
        ? "/api/agent/skills/available?persona_id=" + encodeURIComponent(personaId)
        : "/api/agent/skills/available";
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        skillPick.all = (data.list || []).filter(s => s.status === "active");
      }
    } catch (e) {
      // 技能列表不可用时静默降级为普通输入
    } finally {
      skillPick.personaId = personaId;
      skillPick.loaded = true;
      skillPick.loading = false;
      if (skillPick.open) refreshSkillSuggest();
    }
  }

  function renderSkillOptions() {
    els.suggestList.innerHTML = skillPick.items.map((s, i) => {
      const slash = s.slash_alias || s.name || s.key;
      const tag = s.kind === "prompt" ? "提示词" : s.scope === "system" ? "平台" : "数据";
      const initial = String(s.name || s.key || "技").trim().slice(0, 1);
      const desc = s.description
        ? '<span class="ss-desc">' + App.escapeHtml(s.description) + "</span>"
        : "";
      return '<button class="skill-option' + (i === skillPick.index ? " active" : "") +
        '" type="button" role="option" aria-selected="' + (i === skillPick.index) +
        '" data-index="' + i + '">' +
        '<span class="ss-mark">' + App.escapeHtml(initial) + "</span>" +
        '<span class="ss-text"><span class="ss-line">' +
          '<span class="ss-name">' + App.escapeHtml(s.name || s.key) + "</span>" +
          '<span class="ss-slash">/' + App.escapeHtml(slash) + "</span>" +
          '<span class="ss-tag">' + tag + "</span>" +
        "</span>" + desc + "</span></button>";
    }).join("");
    const active = els.suggestList.querySelector(".skill-option.active");
    if (active && active.scrollIntoView) active.scrollIntoView({ block: "nearest" });
  }

  function setActiveSkill(index) {
    if (!skillPick.items.length) return;
    const count = skillPick.items.length;
    skillPick.index = ((index % count) + count) % count;
    els.suggestList.querySelectorAll(".skill-option").forEach((node, i) => {
      node.classList.toggle("active", i === skillPick.index);
      node.setAttribute("aria-selected", i === skillPick.index ? "true" : "false");
    });
    const active = els.suggestList.querySelector(".skill-option.active");
    if (active && active.scrollIntoView) active.scrollIntoView({ block: "nearest" });
  }

  function refreshSkillSuggest(reset = true) {
    const ctx = slashContext();
    if (!ctx) { closeSkillSuggest(); return; }
    if (!skillPick.loaded) {
      els.suggestList.innerHTML = '<div class="suggest-empty">正在加载技能…</div>';
      showSkillSuggest();
      loadSkillOptions();
      return;
    }
    const matches = skillPick.all
      .map(s => ({ s, score: skillScore(s, ctx.query) }))
      .filter(item => item.score < 9)
      .sort((a, b) => a.score - b.score ||
        (a.s.scope === "system" ? 0 : 1) - (b.s.scope === "system" ? 0 : 1) ||
        String(a.s.name || "").localeCompare(String(b.s.name || ""), "zh-Hans-CN"))
      .slice(0, SKILL_SUGGEST_LIMIT)
      .map(item => item.s);
    if (!matches.length) { closeSkillSuggest(); return; }
    skillPick.items = matches;
    if (reset) skillPick.index = 0;
    renderSkillOptions();
    showSkillSuggest();
  }

  function chooseSkill(index) {
    const s = skillPick.items[index];
    if (!s) { closeSkillSuggest(); return; }
    const insert = "/" + (s.slash_alias || s.name || s.key) + " ";
    const el = els.chatInput;
    const ctx = slashContext();
    const caret = el.selectionStart != null ? el.selectionStart : el.value.length;
    const start = ctx ? ctx.start : caret;
    const end = ctx ? ctx.end : caret;
    el.value = el.value.slice(0, start) + insert + el.value.slice(end);
    el.focus();
    el.setSelectionRange(start + insert.length, start + insert.length);
    closeSkillSuggest();
    autoGrow();
    saveDraft();
  }


  function isNarrowSessions() {
    return window.matchMedia("(max-width: 768px)").matches;
  }

  function closeSessionsDrawer() {
    els.workbench.classList.remove("sessions-open");
  }

  function applySidebar(collapsed) {
    if (isNarrowSessions()) {
      // 窄屏用抽屉：清掉折叠态，避免留下 0 列网格
      els.workbench.classList.remove("sessions-collapsed");
      return;
    }
    els.workbench.classList.toggle("sessions-collapsed", collapsed);
  }

  /* ---------- 初始化 ---------- */
  function init() {
    const restored = restoreConversationId();
    currentId = restored;
    if (restored !== null) rememberConversation(restored);
    else if (new URL(window.location.href).searchParams.has("conversation_id")) {
      // URL 指向的会话已不存在（被删除/换账号）：清掉参数，回到新建态
      rememberConversation(null);
    }
    renderSessions();
    const c = current();
    els.chatTitle.textContent = c ? conversationTitle(c) : "";
    syncModelSelect(c);
    els.welcomeTitle.textContent = greeting() + "，我能帮什么忙吗？";
    restoreDraft();
    loadMessages(c);
    applySidebar(localStorage.getItem(SIDEBAR_KEY) === "1");
    autoGrow();
    setWebSearch(false);
    loadSkillOptions();

    els.btnNewChat.addEventListener("click", newChat);
    els.messageScroll.addEventListener("scroll", scheduleActiveQuestion, { passive: true });
    els.questionRail.addEventListener("click", e => {
      const item = e.target.closest("[data-question-index]");
      if (!item) return;
      scrollToQuestion(Number(item.dataset.questionIndex));
    });
    els.questionRail.addEventListener("mouseenter", openQuestionRail);
    els.questionRail.addEventListener("focusin", revealActiveQuestion);
    els.btnNewPersona.addEventListener("click", openPersonaModal);
    document.querySelectorAll("#personaModal [data-close]").forEach(btn => {
      btn.addEventListener("click", () => App.closeModal(btn.dataset.close));
    });
    document.getElementById("personaPickList").addEventListener("click", e => {
      const btn = e.target.closest(".persona-pick");
      if (!btn) return;
      App.closeModal("personaModal");
      newPersonaChat(Number(btn.dataset.personaId));
    });
    els.btnToggleSessions.addEventListener("click", () => {
      if (isNarrowSessions()) {
        els.workbench.classList.toggle("sessions-open");
        return;
      }
      const collapsed = els.workbench.classList.contains("sessions-collapsed");
      localStorage.setItem(SIDEBAR_KEY, collapsed ? "0" : "1");
      applySidebar(!collapsed);
    });
    // 窄屏抽屉：点遮罩、点会话、按 Esc、切到宽屏都关闭
    const sessionsScrim = document.getElementById("agentSessionsScrim");
    if (sessionsScrim) sessionsScrim.addEventListener("click", closeSessionsDrawer);
    const btnCloseSessions = document.getElementById("btnCloseSessions");
    if (btnCloseSessions) btnCloseSessions.addEventListener("click", closeSessionsDrawer);
    const sessionsAside = document.getElementById("agentSessions");
    if (sessionsAside) {
      sessionsAside.addEventListener("click", e => {
        if (isNarrowSessions() && e.target.closest("button, a")) closeSessionsDrawer();
      });
    }
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" || e.key === "Esc") closeSessionsDrawer();
    });
    window.matchMedia("(max-width: 768px)").addEventListener("change", e => {
      if (!e.matches) closeSessionsDrawer();
    });
    els.btnSend.addEventListener("click", () => {
      if (streaming) stopStream();
      else send();
    });
    els.btnWebSearch.addEventListener("click", () => setWebSearch(!webSearchOn));
    // 图片入口：点击选择 / 粘贴 / 拖拽，均先上传拿 file_id，发送时随消息带上 images
    if (els.btnPickImage && els.chatImageInput) {
      els.btnPickImage.addEventListener("click", () => els.chatImageInput.click());
      els.chatImageInput.addEventListener("change", () => {
        addPendingFiles(els.chatImageInput.files);
        els.chatImageInput.value = "";
      });
    }
    if (els.chatAttach) {
      els.chatAttach.addEventListener("click", e => {
        const btn = e.target.closest("[data-attach-index]");
        if (!btn) return;
        pendingImages.splice(Number(btn.dataset.attachIndex), 1);
        renderPendingImages();
      });
    }
    const composer = els.chatInput.closest(".chat-input");
    if (composer) {
      composer.addEventListener("dragover", e => {
        if (e.dataTransfer && Array.from(e.dataTransfer.types || []).indexOf("Files") >= 0) {
          e.preventDefault();
          composer.classList.add("is-dragging");
        }
      });
      composer.addEventListener("dragleave", e => {
        if (!composer.contains(e.relatedTarget)) composer.classList.remove("is-dragging");
      });
      composer.addEventListener("drop", e => {
        composer.classList.remove("is-dragging");
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
          e.preventDefault();
          addPendingFiles(e.dataTransfer.files);
        }
      });
    }
    els.chatInput.addEventListener("paste", e => {
      const files = Array.from((e.clipboardData && e.clipboardData.files) || []);
      if (!files.length) return;
      e.preventDefault();
      addPendingFiles(files);
    });
    if (els.chatModel) {
      els.chatModel.addEventListener("change", () => {
        if (pendingImages.length && !modelSupportsVision()) {
          App.toast("当前模型不支持图片输入，请切换支持图片的模型后再发送", true);
        }
      });
    }
    els.chatInput.addEventListener("input", () => {
      autoGrow();
      saveDraft();
      refreshSkillSuggest();
    });
    els.chatInput.addEventListener("click", () => refreshSkillSuggest());
    els.chatInput.addEventListener("keydown", e => {
      if (e.isComposing) return;
      if (skillPick.open) {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          setActiveSkill(skillPick.index + (e.key === "ArrowDown" ? 1 : -1));
          return;
        }
        if ((e.key === "Enter" && !e.shiftKey) || e.key === "Tab") {
          e.preventDefault();
          chooseSkill(skillPick.index);
          return;
        }
        if (e.key === "Escape") {
          e.preventDefault();
          closeSkillSuggest();
          return;
        }
      }
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        send();
      }
    });
    els.suggestList.addEventListener("mousedown", e => {
      const option = e.target.closest(".skill-option");
      if (!option) return;
      e.preventDefault();
      chooseSkill(Number(option.dataset.index));
    });
    els.suggestList.addEventListener("mousemove", e => {
      const option = e.target.closest(".skill-option");
      if (!option) return;
      const index = Number(option.dataset.index);
      if (index !== skillPick.index) setActiveSkill(index);
    });
    document.addEventListener("click", e => {
      if (!skillPick.open) return;
      if (e.target.closest("#skillSuggest") || e.target === els.chatInput) return;
      closeSkillSuggest();
    });
    els.sessionList.addEventListener("click", e => {
      const menuBtn = e.target.closest('[data-act="menu"]');
      if (menuBtn) {
        e.stopPropagation();
        const id = Number(menuBtn.closest(".session-item").dataset.id);
        openSessionMenu(id, menuBtn);
        return;
      }
      const actBtn = e.target.closest("[data-act]");
      if (actBtn) {
        e.stopPropagation();
        const id = Number(actBtn.closest(".session-item").dataset.id);
        closeMenus();
        if (actBtn.dataset.act === "rename") startRename(id);
        else if (actBtn.dataset.act === "delete") remove(id);
        return;
      }
      const item = e.target.closest(".session-item");
      if (item) { closeMenus(); selectConversation(Number(item.dataset.id)); }
    });
    document.addEventListener("click", e => {
      if (!e.target.closest("#sessionMenu")) closeMenus();
    });
    // 整页跳转前再落一次盘，覆盖程序化改值等没触发 input 的路径
    window.addEventListener("pagehide", saveDraft);

    els.messageList.addEventListener("click", e => {
      const actBtn = e.target.closest("[data-act]");
      if (!actBtn) return;
      const userRow = actBtn.closest(".msg-row.user");
      if (userRow) {
        const act = actBtn.dataset.act;
        if (act === "edit") startInlineEdit(userRow);
        else if (act === "copy-user") copyUserMessage(userRow);
        else if (act === "edit-ok") submitInlineEdit(userRow);
        else if (act === "edit-cancel") cancelInlineEdit();
        else if (act === "edit-remove-image") removeEditImage(Number(actBtn.dataset.index));
        else if (act === "edit-add-image") { if (inlineEdit) inlineEdit.fileInput.click(); }
        return;
      }
      const node = actBtn.closest(".msg-row.assistant");
      if (!node) return;
      if (actBtn.dataset.act === "copy") copyAnswer(node);
      else if (actBtn.dataset.act === "regen") regenerate(node);
      else if (actBtn.dataset.act === "continue") continueTurn(node.__turn);
      else if (actBtn.dataset.act === "note") saveAsNote(node, actBtn);
    });
  }

  init();
})();
