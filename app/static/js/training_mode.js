/* 手机端健身「训练模式」（2026-12-23）：仅手机端生效，桌面端不加载。
   两种入口：自由训练（从空白开始、开始即计时、动作边练边填）、按计划训练（预填已有计划，全部字段可改）。
   计时 / 草稿存本机 localStorage（key: sh_training_session_v1）；暂离不清空，回来继续。
   自由训练结束时 POST /api/training（status=recorded）新建记录；按计划训练结束时 PUT /api/training/{planId}
   把原计划随内容一并更新为 recorded（2026-12-25，原计划不再保留为 planned）。训练中可随时重置计时。 */
(function () {
  const App = window.App;
  if (!App || !document.body.classList.contains('mobile-view')) return;

  const STORAGE_KEY = 'sh_training_session_v1';
  const el = function (id) { return document.getElementById(id); };
  const overlay = el('tmOverlay');
  if (!overlay) return;
  const freeEntryBtn = el('btnFreeTraining');
  const planEntryBtn = el('btnPlanTraining');

  const INIT_DATE = window.INIT_DATE || App.todayStr();
  const INIT_PLANS = Array.isArray(window.INIT_PLANS) ? window.INIT_PLANS : [];
  const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const PAUSE_SVG = '<svg width="11" height="12" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><rect x="2" y="1.5" width="2.8" height="9" rx="1"/><rect x="7.2" y="1.5" width="2.8" height="9" rx="1"/></svg>';
  const PLAY_SVG = '<svg width="10" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><path d="M2.5 1.6v8.8c0 .5.55.8 1 .55l7-4.4a.65.65 0 0 0 0-1.1l-7-4.4c-.45-.25-1 .05-1 .55z"/></svg>';

  let session = null;
  let tickTimer = null;
  let saving = false;
  let planMap = {};          // 开始抽屉里的计划 id → 计划对象（今日 + 其他日期）
  let otherPlansLoaded = false;
  let introRunning = false;  // 训练开始过渡（准备 → 开始）进行中
  let introTimers = [];
  let introOnStart = null;
  let introMode = null;
  let introPlan = null;

  /* ---------- 小工具 ---------- */
  function pad(n) { return String(n).padStart(2, '0'); }
  function fmtClock(ms) {
    ms = Math.max(0, ms || 0);
    const total = Math.floor(ms / 1000);
    return pad(Math.floor(total / 3600)) + ':' + pad(Math.floor((total % 3600) / 60)) + ':' + pad(total % 60);
  }
  function fmtClockShort(ms) {
    ms = Math.max(0, ms || 0);
    const total = Math.floor(ms / 1000);
    const h = Math.floor(total / 3600);
    return (h > 0 ? h + ':' + pad(Math.floor((total % 3600) / 60)) : pad(Math.floor(total / 60))) + ':' + pad(total % 60);
  }
  function localIso(ms) {
    const d = new Date(ms);
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + 'T' +
      pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
  }
  function hhmm(ms) { const d = new Date(ms); return pad(d.getHours()) + ':' + pad(d.getMinutes()); }
  function dateLabel(iso) {
    const p = String(iso).split('-');
    const d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    return Number(p[1]) + '月' + Number(p[2]) + '日 · ' + WEEKDAYS[d.getDay()];
  }
  function shortDate(iso) {
    const p = String(iso).split('-');
    return Number(p[1]) + '月' + Number(p[2]) + '日';
  }
  function parseReps(reps) {
    if (reps == null || reps === '') return 0;
    const m = String(reps).match(/\d+/);
    return m ? parseInt(m[0], 10) : 0;
  }
  function str(v) { return v == null ? '' : String(v); }

  /* ---------- 会话存取 ---------- */
  function loadSession() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const s = JSON.parse(raw);
      if (!s || s.version !== 1 || !Array.isArray(s.items) || !s.startedAt) return null;
      s.items = s.items.map(normalizeDraftItem);
      if (!s.running && s.pausedSince == null) s.pausedSince = Date.now();
      if (s.running && s.runningSince == null) s.runningSince = Date.now();
      return s;
    } catch (e) { return null; }
  }
  function persist() {
    try {
      if (session) localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
      else localStorage.removeItem(STORAGE_KEY);
    } catch (e) { /* 无痕模式或配额不足：本次会话仍可继续，只是不落草稿 */ }
  }
  function elapsedMs() {
    if (!session) return 0;
    return (session.accumulatedMs || 0) + (session.running && session.runningSince ? Date.now() - session.runningSince : 0);
  }
  function pausedMs() {
    if (!session) return 0;
    return (session.pausedAccumMs || 0) + (!session.running && session.pausedSince ? Date.now() - session.pausedSince : 0);
  }

  function makeSession(mode, plan) {
    const now = Date.now();
    return {
      version: 1,
      mode: mode,                                  // 'free' | 'plan'
      planId: plan ? plan.id : null,
      planName: plan ? (plan.remark || '未命名计划') : '',
      startedAt: now,
      date: localIso(now).slice(0, 10),
      accumulatedMs: 0,
      running: true,
      runningSince: now,
      pausedAccumMs: 0,
      pausedSince: null,
      items: mode === 'plan' ? (plan.items || []).map(makePlanItem) : [emptyItem()],
      warm_up: mode === 'plan' ? str(plan.warm_up) : '',
      remark: mode === 'plan' ? str(plan.remark) : '',
    };
  }
  /* 2026-12-24：一个动作可有多行负荷（groups）；每行带 orig 记录计划原值用于标绿对比 */
  function emptyGroup() { return { weight_kg: '', sets: '', reps: '', orig: null }; }
  function emptyItem() { return { exercise_name: '', remark: '', remarkOrig: '', groups: [emptyGroup()] }; }
  function makePlanItem(it) {
    const rawGroups = (Array.isArray(it.groups) && it.groups.length)
      ? it.groups
      : [{ weight_kg: it.weight_kg, sets: it.sets, reps: it.reps }];   // 兼容无 groups 的旧数据
    const groups = rawGroups.map(function (g) {
      const base = { weight_kg: str(g && g.weight_kg), sets: str(g && g.sets), reps: str(g && g.reps) };
      return {
        weight_kg: base.weight_kg, sets: base.sets, reps: base.reps,
        orig: { weight_kg: base.weight_kg, sets: base.sets, reps: base.reps },
      };
    });
    return {
      exercise_name: str(it.exercise_name),
      remark: str(it.remark),
      remarkOrig: str(it.remark),
      groups: groups.length ? groups : [emptyGroup()],
    };
  }
  /* 旧草稿（平铺 weight_kg/sets/reps）读入时折叠为一行负荷，避免升级后草稿失效 */
  function normalizeDraftItem(it) {
    it = it || {};
    if (!Array.isArray(it.groups) || !it.groups.length) {
      const flat = { weight_kg: str(it.weight_kg), sets: str(it.sets), reps: str(it.reps) };
      const orig = it.orig
        ? { weight_kg: str(it.orig.weight_kg), sets: str(it.orig.sets), reps: str(it.orig.reps) }
        : null;
      it.groups = [Object.assign({}, flat, { orig: orig })];
      it.remarkOrig = (it.orig && it.orig.remark != null) ? str(it.orig.remark) : str(it.remarkOrig);
      delete it.weight_kg; delete it.sets; delete it.reps; delete it.orig;
    }
    it.groups = it.groups.map(function (g) {
      g = g || {};
      return { weight_kg: str(g.weight_kg), sets: str(g.sets), reps: str(g.reps), orig: g.orig || null };
    });
    it.exercise_name = str(it.exercise_name);
    it.remark = str(it.remark);
    if (it.remarkOrig == null) it.remarkOrig = '';
    return it;
  }

  /* ---------- 计时 ---------- */
  function startTick() {
    if (tickTimer) return;
    tickTimer = setInterval(function () {
      if (!session) { stopTick(); return; }
      updateTimerUi();
      updateDockTimer();
    }, 500);
  }
  function stopTick() { if (tickTimer) { clearInterval(tickTimer); tickTimer = null; } }

  function updateTimerUi() {
    if (!session) return;
    const timer = el('tmTimer');
    const dot = el('tmDot');
    const status = el('tmStatus');
    const pauseBtn = el('tmPause');
    if (timer) {
      timer.textContent = fmtClock(elapsedMs());
      timer.classList.toggle('paused', !session.running);
    }
    if (dot) dot.className = 'tm-dot' + (session.running ? '' : ' amber');
    if (status) {
      status.textContent = session.running
        ? '进行中'
        : '已暂停 ' + fmtClockShort(pausedMs()) + ' · ' + hhmm(session.startedAt) + ' 开始';
    }
    if (pauseBtn) {
      pauseBtn.classList.toggle('fill', !session.running);
      const html = session.running ? PAUSE_SVG + '暂停' : PLAY_SVG + '继续训练';
      if (pauseBtn.dataset.html !== html) { pauseBtn.dataset.html = html; pauseBtn.innerHTML = html; }
    }
  }

  /* ---------- 主页面外壳与顶部停靠条（2026-12-24：从页面底部移到最上方） ---------- */
  function refreshChrome() {
    const dock = el('trainingDock');
    document.body.classList.toggle('tm-active', !!session);
    if (!dock) return;
    dock.hidden = !session;
    if (!session) return;
    const tx = el('tmDockTx');
    if (tx) {
      tx.innerHTML = '<b>训练中</b> · ' + (session.mode === 'plan'
        ? '按计划「' + App.escapeHtml(session.planName) + '」'
        : '自由训练');
    }
    updateDockTimer();
  }
  function updateDockTimer() {
    const dockTimer = el('tmDockTimer');
    const dockDot = el('tmDockDot');
    if (dockTimer && session) dockTimer.textContent = fmtClock(elapsedMs());
    if (dockDot && session) dockDot.className = 'tm-dot' + (session.running ? '' : ' amber');
  }

  /* ---------- 训练工作台 ---------- */
  function openWorkspace() {
    if (!session) return;
    overlay.hidden = false;
    document.body.classList.add('tm-open');
    el('tmTitle').textContent = session.mode === 'plan' ? '按计划训练' : '自由训练';
    el('tmMeta').innerHTML = session.mode === 'plan'
      ? '来源「' + App.escapeHtml(session.planName) + '」<br>完成后转为训练记录'
      : dateLabel(session.date).replace(' · ', ' ') + '<br>' + hhmm(session.startedAt) + ' 开始';
    // 热身 / 备注常驻输入框（2026-12-24 起不再折叠）
    const warmInput = el('tmWarmInput');
    const remarkInput = el('tmRemarkInput');
    if (warmInput) { warmInput.value = session.warm_up || ''; }
    if (remarkInput) { remarkInput.value = session.remark || ''; }
    syncUnitSwitch();
    renderItems();
    updateTimerUi();
    startTick();
    requestAnimationFrame(function () {
      autoGrow(warmInput); autoGrow(remarkInput);
      Array.prototype.forEach.call(overlay.querySelectorAll('.tm-note'), autoGrow);
    });
  }

  function leaveWorkspace() {
    persist();
    overlay.hidden = true;
    document.body.classList.remove('tm-open');
    refreshChrome();
  }

  function groupEdited(g, f) {
    if (session.mode !== 'plan') return false;
    if (!g.orig) return str(g[f]).trim() !== '';   // 计划训练中新增的行 / 新增动作：填了内容就标绿
    if (f === 'weight_kg') {
      const cur = str(g.weight_kg).trim();
      const old = str(g.orig.weight_kg).trim();
      if (cur === '' && old === '') return false;
      if (cur === '' || old === '') return true;
      const a = parseFloat(cur), b = parseFloat(old);
      return !(isFinite(a) && isFinite(b) && Math.abs(a - b) < 0.05);   // 磅↔kg 往返允许极小舍入误差
    }
    if (f === 'sets') {
      const cur = str(g.sets).trim(), old = str(g.orig.sets).trim();
      if (cur === '' && old === '') return false;
      if (cur === '' || old === '') return true;
      const a = parseFloat(cur), b = parseFloat(old);
      return !(isFinite(a) && isFinite(b) && a === b);
    }
    return str(g[f]).trim() !== str(g.orig[f]).trim();
  }

  function remarkEdited(it) {
    if (session.mode !== 'plan') return false;
    return str(it.remark).trim() !== str(it.remarkOrig).trim();
  }

  function itemCardHtml(it, i) {
    const multiple = it.groups.length > 1;
    const groupsHtml = it.groups.map(function (g, j) {
      const edCls = function (f) { return groupEdited(g, f) ? ' edited' : ''; };
      return '<div class="tm-grp' + (multiple ? ' has-del' : '') + '" data-g="' + j + '">' +
        '<label class="tm-fld"><span>重量 ' + App.weightUnitLabel() + '</span>' +
          '<input class="tm-box num' + edCls('weight_kg') + '" type="number" step="0.01" min="0" inputmode="decimal" data-gf="weight_kg" placeholder="—" value="' + App.escapeHtml(App.weightInputText(g.weight_kg)) + '"></label>' +
        '<label class="tm-fld"><span>组数</span>' +
          '<input class="tm-box num' + edCls('sets') + '" type="number" min="1" max="99" step="1" inputmode="numeric" data-gf="sets" placeholder="—" value="' + App.escapeHtml(str(g.sets)) + '"></label>' +
        '<label class="tm-fld tm-fld-reps"><span>每组个数</span>' +
          '<input class="tm-box' + edCls('reps') + '" type="text" maxlength="32" inputmode="numeric" data-gf="reps" placeholder="如 10" value="' + App.escapeHtml(str(g.reps)) + '"></label>' +
        (multiple ? '<button type="button" class="tm-gdel" data-gdel="' + j + '" aria-label="删除这行">✕</button>' : '') +
      '</div>';
    }).join('');
    return '<div class="tm-card" data-i="' + i + '">' +
      '<div class="tm-no">' + (i + 1) + '</div>' +
      '<input class="tm-name" type="text" maxlength="128" autocomplete="off" data-f="exercise_name" placeholder="动作名称" value="' + App.escapeHtml(it.exercise_name) + '">' +
      '<button type="button" class="tm-del" data-del="' + i + '" aria-label="删除动作">✕</button>' +
      '<div class="tm-grps">' + groupsHtml +
        '<button type="button" class="tm-gadd" data-gadd="' + i + '">＋ 加一行</button>' +
      '</div>' +
      '<textarea class="tm-note' + (remarkEdited(it) ? ' edited' : '') + '" rows="1" maxlength="255" data-f="remark" placeholder="动作备注（可选）">' + App.escapeHtml(it.remark) + '</textarea>' +
    '</div>';
  }

  function renderItems() {
    const wrap = el('tmItems');
    if (!wrap || !session) return;
    const items = session.items;
    wrap.innerHTML = items.length
      ? items.map(itemCardHtml).join('')
      : '<div class="tm-empty-line">还没有动作，点下方「＋ 添加训练动作」记第一个。</div>';
    const meta = el('tmSecMeta');
    if (meta) meta.textContent = items.length + ' 个 · 已自动保存';
    Array.prototype.forEach.call(wrap.querySelectorAll('.tm-note'), autoGrow);
  }

  function autoGrow(ta) {
    if (!ta || ta.tagName !== 'TEXTAREA') return;
    ta.style.height = 'auto';
    ta.style.height = Math.max(ta.scrollHeight, 32) + 'px';
  }

  function refreshCardEdited(card, it) {
    if (!card || !it) return;
    Array.prototype.forEach.call(card.querySelectorAll('.tm-grp'), function (grpEl) {
      const g = it.groups[parseInt(grpEl.dataset.g, 10)];
      if (!g) return;
      Array.prototype.forEach.call(grpEl.querySelectorAll('[data-gf]'), function (input) {
        input.classList.toggle('edited', groupEdited(g, input.dataset.gf));
      });
    });
    const note = card.querySelector('[data-f="remark"]');
    if (note) note.classList.toggle('edited', remarkEdited(it));
  }

  // 动作卡输入：只改内存模型 + 当前卡的标绿，不重绘，避免输入中丢焦点
  // 重量输入框按当前单位显示，写入模型时统一换算回 kg（数据始终以 kg 存储）
  el('tmItems').addEventListener('input', function (e) {
    const input = e.target.closest('[data-gf], [data-f]');
    if (!input || !session) return;
    const card = input.closest('.tm-card');
    const i = card ? parseInt(card.dataset.i, 10) : -1;
    const it = session.items[i];
    if (!it) return;
    if (input.dataset.gf) {
      const grpEl = input.closest('.tm-grp');
      const g = grpEl ? it.groups[parseInt(grpEl.dataset.g, 10)] : null;
      if (!g) return;
      if (input.dataset.gf === 'weight_kg') {
        g.weight_kg = App.weightInputToKg(input.value) == null ? '' : String(App.weightInputToKg(input.value));
      } else {
        g[input.dataset.gf] = input.value;
      }
    } else if (input.dataset.f === 'weight_kg') {   // 兜底旧草稿残留字段
      it.weight_kg = App.weightInputToKg(input.value) == null ? '' : String(App.weightInputToKg(input.value));
    } else {
      it[input.dataset.f] = input.value;
    }
    if (input.tagName === 'TEXTAREA') autoGrow(input);
    refreshCardEdited(card, it);
    persist();
    updateTimerUi();
  });

  el('tmItems').addEventListener('click', function (e) {
    if (!session) return;
    // 加一行负荷
    const gadd = e.target.closest('.tm-gadd');
    if (gadd) {
      const i = parseInt(gadd.dataset.gadd, 10);
      const it = session.items[i];
      if (!it) return;
      it.groups.push(emptyGroup());
      persist();
      renderItems();
      const card = el('tmItems').querySelector('.tm-card[data-i="' + i + '"]');
      const rows = card ? card.querySelectorAll('.tm-grp') : [];
      const last = rows[rows.length - 1];
      if (last) {
        const w = last.querySelector('[data-gf="weight_kg"]');
        if (w) w.focus();
      }
      return;
    }
    // 删除一行负荷（仅多于一行时显示按钮）
    const gdel = e.target.closest('.tm-gdel');
    if (gdel) {
      const card = gdel.closest('.tm-card');
      const i = card ? parseInt(card.dataset.i, 10) : -1;
      const it = session.items[i];
      if (!it || it.groups.length <= 1) return;
      it.groups.splice(parseInt(gdel.dataset.gdel, 10), 1);
      persist();
      renderItems();
      return;
    }
    const del = e.target.closest('.tm-del');
    if (!del) return;
    const i = parseInt(del.dataset.del, 10);
    const it = session.items[i];
    if (!it) return;
    const remove = function () {
      session.items.splice(i, 1);
      persist();
      renderItems();
    };
    const hasContent = (it.exercise_name || '').trim() || (it.remark || '').trim() ||
      (it.groups || []).some(function (g) { return str(g.weight_kg) || str(g.sets) || str(g.reps); });
    if (!hasContent) { remove(); return; }
    App.confirmDialog({ title: '删除动作', message: '删除「' + ((it.exercise_name || '').trim() || '未命名动作') + '」？', confirmText: '删除' })
      .then(function (ok) { if (ok) remove(); });
  });

  el('tmAddItem').addEventListener('click', function () {
    if (!session) return;
    session.items.push(emptyItem());
    persist();
    renderItems();
    const cards = el('tmItems').querySelectorAll('.tm-card');
    const last = cards[cards.length - 1];
    if (last) {
      last.scrollIntoView({ block: 'nearest' });
      const name = last.querySelector('.tm-name');
      if (name) name.focus();
    }
  });

  // 热身动作 / 训练备注：常驻文本框，输入即存草稿（2026-12-24 不再折叠）
  function bindNoteInput(id, field) {
    const ta = el(id);
    if (!ta) return;
    ta.addEventListener('input', function () {
      if (!session) return;
      session[field] = ta.value;
      autoGrow(ta);
      persist();
    });
  }
  bindNoteInput('tmWarmInput', 'warm_up');
  bindNoteInput('tmRemarkInput', 'remark');

  // 暂停 / 继续
  el('tmPause').addEventListener('click', function () {
    if (!session) return;
    const now = Date.now();
    if (session.running) {
      session.accumulatedMs = (session.accumulatedMs || 0) + (now - (session.runningSince || now));
      session.running = false;
      session.runningSince = null;
      session.pausedSince = now;
    } else {
      session.pausedAccumMs = (session.pausedAccumMs || 0) + (now - (session.pausedSince || now));
      session.pausedSince = null;
      session.runningSince = now;
      session.running = true;
    }
    persist();
    updateTimerUi();
    updateDockTimer();
  });

  // 重置时间（2026-12-25）：计时归零并从当前时刻重新开始，保留已填内容与当前运行/暂停状态
  el('tmReset').addEventListener('click', function () {
    if (!session) return;
    App.confirmDialog({
      title: '重置训练时间？',
      message: '计时将归零并从现在重新开始，已填写的动作和备注不会丢失。',
      confirmText: '重置',
      cancelText: '取消',
      danger: false,
    }).then(function (ok) {
      if (!ok || !session) return;
      const now = Date.now();
      session.accumulatedMs = 0;
      session.pausedAccumMs = 0;
      session.startedAt = now;
      if (session.running) {
        session.runningSince = now;
        session.pausedSince = null;
      } else {
        session.runningSince = null;
        session.pausedSince = now;
      }
      persist();
      updateTimerUi();
      updateDockTimer();
      const meta = el('tmMeta');
      if (meta && session.mode !== 'plan') {
        meta.innerHTML = dateLabel(session.date).replace(' · ', ' ') + '<br>' + hhmm(session.startedAt) + ' 开始';
      }
      App.toast('训练时间已重置');
    });
  });

  // 暂离（2026-12-24 加二次确认）/ 放弃
  el('tmLeave').addEventListener('click', function () {
    if (!session) return;
    App.confirmDialog({
      title: '暂离训练？',
      message: '已填内容自动保存在本机，计时继续；回到健身页后可从顶部「训练中」条随时返回。',
      confirmText: '暂离',
      cancelText: '继续训练',
      danger: false,
    }).then(function (ok) { if (ok) leaveWorkspace(); });
  });
  el('tmAbandon').addEventListener('click', function () {
    if (!session) return;
    App.confirmDialog({ title: '放弃本次训练', message: '放弃后，本次训练的计时和已填写的内容都不会保存。', confirmText: '放弃训练' })
      .then(function (ok) {
        if (!ok) return;
        session = null;
        stopTick();
        persist();
        overlay.hidden = true;
        document.body.classList.remove('tm-open');
        refreshChrome();
        location.reload();
      });
  });

  /* ---------- 结束训练：校验 → 小结确认 → 新建当日记录 ---------- */
  function buildPayload() {
    if (!session) return null;
    const out = [];
    for (let i = 0; i < session.items.length; i++) {
      const it = session.items[i];
      const name = (it.exercise_name || '').trim();
      if (!name) continue;
      const groups = [];
      const rawGroups = Array.isArray(it.groups) ? it.groups : [];
      for (let j = 0; j < rawGroups.length; j++) {
        const g = rawGroups[j] || {};
        const wRaw = str(g.weight_kg).trim();
        const sRaw = str(g.sets).trim();
        const rRaw = str(g.reps).trim();
        if (wRaw === '' && sRaw === '' && rRaw === '') continue;   // 空行不提交
        let weight = null, sets = null;
        if (wRaw !== '') {
          const w = parseFloat(wRaw);
          if (!isFinite(w) || w < 0) return { error: '第 ' + (i + 1) + ' 个动作「' + name + '」第 ' + (j + 1) + ' 行的重量不是有效数字' };
          weight = Math.round(w * 100) / 100;
        }
        if (sRaw !== '') {
          if (!/^\d+$/.test(sRaw) || parseInt(sRaw, 10) < 1 || parseInt(sRaw, 10) > 99) {
            return { error: '第 ' + (i + 1) + ' 个动作「' + name + '」第 ' + (j + 1) + ' 行的组数需为 1~99 的整数' };
          }
          sets = parseInt(sRaw, 10);
        }
        groups.push({ weight_kg: weight, sets: sets, reps: rRaw === '' ? null : rRaw });
      }
      const remark = str(it.remark).trim();
      out.push({
        exercise_name: name,
        groups: groups,
        remark: remark === '' ? null : remark,
      });
    }
    if (!out.length) return { error: '至少填写一个训练动作' };
    const durationS = Math.min(24 * 3600, Math.max(0, Math.round(elapsedMs() / 1000)));
    return {
      items: out,
      body: {
        date: session.date,
        status: 'recorded',
        start_time: localIso(session.startedAt),
        end_time: localIso(Date.now()),
        duration_s: durationS,
        items: out,
        remark: (session.remark || '').trim() || null,
        warm_up: (session.warm_up || '').trim() || null,
        avg_heart_rate: null,
        max_heart_rate: null,
        calories: null,
      },
    };
  }

  function openFinishModal() {
    if (!session) return;
    const built = buildPayload();
    if (built.error) { App.toast(built.error, true); return; }
    const items = built.items;
    const totalSets = items.reduce(function (a, it) {
      return a + (it.groups || []).reduce(function (b, g) { return b + (g.sets || 0); }, 0);
    }, 0);
    const volume = items.reduce(function (a, it) {
      return a + (it.groups || []).reduce(function (b, g) {
        return b + (g.weight_kg || 0) * (g.sets || 0) * parseReps(g.reps);
      }, 0);
    }, 0);
    const now = Date.now();
    const unit = App.weightUnit();
    el('tmfDuration').textContent = fmtClock(elapsedMs());
    el('tmfActs').textContent = items.length;
    el('tmfSets').textContent = totalSets;
    el('tmfVol').textContent = Math.round(App.kgToUnit(volume, unit) || 0).toLocaleString('en-US');
    const volUnit = el('tmfVolUnit');
    if (volUnit) volUnit.textContent = App.weightUnitLabel(unit);
    el('tmfRange').textContent = hhmm(session.startedAt) + ' — ' + hhmm(now);
    el('tmfSaveTo').textContent = (session.mode === 'plan' && session.planId)
      ? shortDate(session.date) + ' · 原计划更新为训练记录'
      : shortDate(session.date) + ' · 训练记录';
    const p = pausedMs();
    el('tmfPaused').textContent = p >= 1000 ? fmtClockShort(p) + '（不计入时长）' : '无';
    const okBtn = el('tmfConfirm');
    okBtn.disabled = false;
    okBtn.textContent = '完成并保存';
    saving = false;
    App.openModal('modalFinishTraining');
  }

  el('tmFinish').addEventListener('click', openFinishModal);
  el('tmfCancel').addEventListener('click', function () { App.closeModal('modalFinishTraining'); });

  function finishTrainingSaved(resp, toastText) {
    const savedId = resp && resp.id;
    const savedNote = resp ? resp.note : null;
    session = null;
    stopTick();
    persist();
    overlay.hidden = true;
    document.body.classList.remove('tm-open');
    App.closeModal('modalFinishTraining');
    refreshChrome();
    App.toast(toastText);
    if (savedId && window.TrainingPage && window.TrainingPage.openTrainingNote) {
      App.celebrate({
        showNote: true,
        onNote: function () { window.TrainingPage.openTrainingNote(savedId, savedNote || null); },
        onClose: function () { location.reload(); },
      });
    } else {
      setTimeout(function () { location.reload(); }, 500);
    }
  }

  el('tmfConfirm').addEventListener('click', function () {
    if (!session || saving) return;
    const built = buildPayload();
    if (built.error) { App.toast(built.error, true); return; }
    saving = true;
    const okBtn = el('tmfConfirm');
    okBtn.disabled = true;
    okBtn.textContent = '保存中…';
    function failed(err) {
      saving = false;
      okBtn.disabled = false;
      okBtn.textContent = '完成并保存';
      App.toast(err.message, true);
    }
    // 按计划训练：随内容编辑原计划并转为记录态；自由训练：新建一条记录
    const updatePlan = session.mode === 'plan' && session.planId;
    const saveReq = updatePlan
      ? App.api('/api/training/' + session.planId, { method: 'PUT', body: built.body })
      : App.api('/api/training', { method: 'POST', body: built.body });
    saveReq.then(function (resp) {
      finishTrainingSaved(resp, updatePlan ? '计划已更新为训练记录' : '训练记录已保存');
    }).catch(function (err) {
      // 原计划在训练期间被删除：不丢失本次内容，自动另存为新的训练记录
      if (updatePlan && err && err.status === 404) {
        App.api('/api/training', { method: 'POST', body: built.body }).then(function (resp) {
          finishTrainingSaved(resp, '原计划不存在，已另存为训练记录');
        }).catch(failed);
        return;
      }
      failed(err);
    });
  });

  /* ---------- 按计划训练 · 选择计划抽屉（2026-12-24：入口改为周历下方两个按钮，抽屉只列计划） ---------- */
  function planRowHtml(p) {
    const items = p.items || [];
    const names = items.map(function (i) { return i.exercise_name; }).filter(Boolean);
    const sub = items.length + ' 个动作 · ' + (p.total_sets != null ? p.total_sets : 0) + ' 组' +
      (names.length ? ' · ' + names.slice(0, 2).join('、') + (names.length > 2 ? ' 等' : '') : '');
    return '<div class="tm-pl-row"><div class="info"><b>' + App.escapeHtml(p.remark || '未命名计划') + '</b><span>' + App.escapeHtml(sub) + '</span></div>' +
      '<button type="button" class="go" data-start-plan="' + p.id + '">开始</button></div>';
  }

  function resetStartSheet() {
    planMap = {};
    otherPlansLoaded = false;
    const other = el('tmOtherPlans');
    const list = el('tmTodayPlans');
    const label = el('tmPlanGroupLabel');
    if (other) { other.hidden = true; other.innerHTML = ''; }
    const todayPlans = INIT_PLANS.filter(function (p) { return p.status === 'planned'; });
    todayPlans.forEach(function (p) { planMap[p.id] = p; });
    if (label) label.textContent = dateLabel(INIT_DATE) + ' 计划';
    if (list) {
      list.innerHTML = todayPlans.length
        ? todayPlans.map(planRowHtml).join('')
        : '<div class="tm-empty-line">这一天没有待训练的计划，可到其他日期里选。</div>';
    }
  }

  function openStartSheet() {
    resetStartSheet();
    App.openModal('modalStartTraining');
  }

  // 周历下方入口：自由训练（准备 → 开始后开练）/ 按计划训练（弹出计划选择）
  function startFreeTraining() {
    if (session) { openWorkspace(); return; }
    if (introRunning) return;
    runTrainingIntro('free', null, function () {
      session = makeSession('free', null);
      persist();
      openWorkspace();
    });
  }
  if (freeEntryBtn) freeEntryBtn.addEventListener('click', startFreeTraining);
  if (planEntryBtn) planEntryBtn.addEventListener('click', openStartSheet);

  el('tmMorePlans').addEventListener('click', function () {
    const other = el('tmOtherPlans');
    if (otherPlansLoaded) { other.hidden = !other.hidden; return; }
    otherPlansLoaded = true;
    other.innerHTML = '<div class="tm-empty-line">加载中…</div>';
    other.hidden = false;
    App.api('/api/training?page=1&page_size=100').then(function (res) {
      const todayIds = {};
      INIT_PLANS.forEach(function (p) { todayIds[p.id] = true; });
      const others = (res.list || []).filter(function (p) { return p.status === 'planned' && !todayIds[p.id] && p.date !== INIT_DATE; });
      others.forEach(function (p) { planMap[p.id] = p; });
      if (!others.length) { other.innerHTML = '<div class="tm-empty-line">其他日期暂无待训练的计划</div>'; return; }
      // 按日期倒序，每行前标出日期，方便区分
      other.innerHTML = others.map(function (p) {
        const row = planRowHtml(p);
        return row.replace('<div class="info"><b>', '<div class="info"><b>' + shortDate(p.date) + ' · ');
      }).join('');
    }).catch(function (err) {
      otherPlansLoaded = false;
      other.innerHTML = '<div class="tm-empty-line">加载失败，点此重试</div>';
      App.toast(err.message, true);
    });
  });

  el('modalStartTraining').addEventListener('click', function (e) {
    const btn = e.target.closest('[data-start-plan]');
    if (!btn) return;
    const plan = planMap[parseInt(btn.dataset.startPlan, 10)];
    startFromPlan(plan);
  });

  function startFromPlan(plan) {
    if (!plan) return;
    if (!plan.items || !plan.items.length) { App.toast('这条计划还没有训练动作', true); return; }
    if (session) {
      App.confirmDialog({
        title: '有正在进行的训练',
        message: '放弃当前这次训练，并开始「' + (plan.remark || '未命名计划') + '」？',
        confirmText: '放弃并开始',
      }).then(function (ok) {
        if (!ok) return;
        startPlanNow(plan);
      });
      return;
    }
    startPlanNow(plan);
  }
  function startPlanNow(plan) {
    if (!plan || introRunning) return;
    stopTick();
    if (session) { session = null; persist(); refreshChrome(); }
    App.closeModal('modalStartTraining');
    runTrainingIntro('plan', plan, function () {
      session = makeSession('plan', plan);
      persist();
      openWorkspace();
    });
  }

  // 供 training.js 的计划卡「开始训练」按钮调用
  window.TrainingMode = { startFromPlan: startFromPlan };

  /* ---------- 训练开始过渡（2026-12-25）：准备（3 秒倒计时，可跳过）→ 开始 → 创建会话进入工作台 ---------- */
  function prepDescHtml(mode, plan) {
    if (mode === 'plan' && plan) {
      const items = Array.isArray(plan.items) ? plan.items : [];
      let count = 0, sets = 0;
      items.forEach(function (it) {
        if (str(it && it.exercise_name).trim()) count += 1;
        (Array.isArray(it && it.groups) ? it.groups : []).forEach(function (g) {
          const n = parseInt(str(g && g.sets), 10);
          if (isFinite(n) && n > 0) sets += n;
        });
      });
      return (count || items.length) + ' 个动作' + (sets > 0 ? ' · ' + sets + ' 组' : '') +
        '<br>训练内容可在工作台中随时调整';
    }
    return '自由训练 · 边练边记<br>开始后计时，动作与重量可随时添加';
  }
  function clearIntroTimers() {
    introTimers.forEach(function (t) { clearTimeout(t); clearInterval(t); });
    introTimers = [];
  }
  function setIntroDots(isStart) {
    const d1 = el('tmPrepDot1'), d2 = el('tmPrepDot2');
    if (d1) d1.classList.toggle('on', !isStart);
    if (d2) d2.classList.toggle('on', isStart);
  }
  function showIntroStart() {
    clearIntroTimers();
    const node = el('tmPrep');
    if (!node) { finishTrainingIntro(); return; }
    node.classList.remove('is-prepare');
    node.classList.add('is-start');
    el('tmPrepKicker').textContent = '准备就绪';
    el('tmPrepWord').textContent = '开始';
    el('tmPrepIna').textContent = '进入训练';
    el('tmPrepTitle').textContent = '开始今天的训练';
    el('tmPrepDesc').innerHTML = prepDescHtml(introMode, introPlan);
    el('tmPrepFootMain').textContent = '开始训练';
    el('tmPrepFootExtra').textContent = ' · 即将进入训练工作台';
    setIntroDots(true);
    introTimers.push(setTimeout(finishTrainingIntro, 900));
  }
  function finishTrainingIntro() {
    clearIntroTimers();
    const node = el('tmPrep');
    if (node) {
      node.hidden = true;
      node.classList.remove('is-prepare', 'is-start');
    }
    document.body.classList.remove('tm-prep-open');
    introRunning = false;
    const cb = introOnStart;
    introOnStart = null;
    introMode = null;
    introPlan = null;
    if (typeof cb === 'function') cb();
  }
  function runTrainingIntro(mode, plan, onStart) {
    if (introRunning) return;
    const node = el('tmPrep');
    if (!node) { if (typeof onStart === 'function') onStart(); return; }
    introRunning = true;
    introOnStart = onStart;
    introMode = mode;
    introPlan = plan;
    clearIntroTimers();
    node.hidden = false;
    node.classList.remove('is-start');
    node.classList.remove('is-prepare');
    void node.offsetWidth;   // 重启倒计时圆环动画
    node.classList.add('is-prepare');
    document.body.classList.add('tm-prep-open');
    el('tmPrepCtx').textContent = mode === 'plan'
      ? '按计划 · ' + ((plan && plan.remark) || '未命名计划')
      : '自由训练';
    el('tmPrepKicker').textContent = '训练准备';
    el('tmPrepWord').textContent = '准备';
    el('tmPrepIna').textContent = '调整呼吸';
    el('tmPrepTitle').textContent = '准备进入训练状态';
    el('tmPrepDesc').innerHTML = '放松肩颈，活动关节，调整呼吸<br>跟随节奏慢慢进入状态';
    el('tmPrepFootMain').textContent = '3 秒后自动开始';
    el('tmPrepFootExtra').textContent = ' · 可点击右上角跳过';
    setIntroDots(false);
    let remain = 3;
    introTimers.push(setTimeout(showIntroStart, 3000));
    introTimers.push(setInterval(function () {
      remain -= 1;
      const main = el('tmPrepFootMain');
      if (remain > 0 && main) main.textContent = remain + ' 秒后自动开始';
    }, 1000));
  }
  const introSkip = el('tmPrepSkip');
  if (introSkip) introSkip.addEventListener('click', function () {
    if (!introRunning) return;
    const node = el('tmPrep');
    if (node && node.classList.contains('is-prepare')) showIntroStart();
  });

  // 停靠条「返回 ›」：回到训练工作台
  const dockGo = el('tmDockGo');
  if (dockGo) dockGo.addEventListener('click', function () { if (session) openWorkspace(); });

  /* ---------- 训练工作台重量单位切换（kg / 磅，2026-12-24）：模型始终存 kg，仅输入/展示换算 ---------- */
  function syncUnitSwitch() {
    const cur = App.weightUnit();
    Array.prototype.forEach.call(overlay.querySelectorAll('.tm-unit-switch [data-unit]'), function (b) {
      const on = b.dataset.unit === cur;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  Array.prototype.forEach.call(overlay.querySelectorAll('.tm-unit-switch [data-unit]'), function (b) {
    b.addEventListener('click', function () {
      if (!session || b.dataset.unit === App.weightUnit()) return;
      App.setWeightUnit(b.dataset.unit);
      syncUnitSwitch();
      renderItems();   // 按新单位重绘动作卡输入值（模型里的 kg 不变）
    });
  });

  /* ---------- 初始化 ---------- */
  session = loadSession();
  refreshChrome();
  if (session) startTick();
})();