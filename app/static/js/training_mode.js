/* 手机端健身「训练模式」（2026-12-23）：仅手机端生效，桌面端不加载。
   两种入口：自由训练（从空白开始、开始即计时、动作边练边填）、按计划训练（预填已有计划，全部字段可改）。
   计时 / 草稿存本机 localStorage（key: sh_training_session_v1）；暂离不清空，回来继续。
   结束时调用现有 POST /api/training（status=recorded）另存一条当日训练记录，原计划保持不动；后端零改动。 */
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
      items: mode === 'plan'
        ? (plan.items || []).map(function (it) {
            return {
              exercise_name: str(it.exercise_name),
              weight_kg: str(it.weight_kg),
              sets: str(it.sets),
              reps: str(it.reps),
              remark: str(it.remark),
              orig: { weight_kg: str(it.weight_kg), sets: str(it.sets), reps: str(it.reps), remark: str(it.remark) },
            };
          })
        : [emptyItem()],
      warm_up: mode === 'plan' ? str(plan.warm_up) : '',
      remark: mode === 'plan' ? str(plan.remark) : '',
    };
  }
  function emptyItem() { return { exercise_name: '', weight_kg: '', sets: '', reps: '', remark: '' }; }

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
      ? '来源「' + App.escapeHtml(session.planName) + '」<br>内容可直接修改'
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

  function fieldEdited(it, f) {
    if (session.mode !== 'plan' || !it.orig) return false;
    if (f === 'weight_kg') {
      const cur = str(it.weight_kg).trim();
      const old = str(it.orig.weight_kg).trim();
      if (cur === '' && old === '') return false;
      if (cur === '' || old === '') return true;
      const a = parseFloat(cur), b = parseFloat(old);
      return !(isFinite(a) && isFinite(b) && Math.abs(a - b) < 0.05);   // 磅↔kg 往返允许极小舍入误差
    }
    if (f === 'sets') {
      const cur = str(it.sets).trim(), old = str(it.orig.sets).trim();
      if (cur === '' && old === '') return false;
      if (cur === '' || old === '') return true;
      const a = parseFloat(cur), b = parseFloat(old);
      return !(isFinite(a) && isFinite(b) && a === b);
    }
    return str(it[f]).trim() !== str(it.orig[f]).trim();
  }

  function itemCardHtml(it, i) {
    const edCls = function (f) { return fieldEdited(it, f) ? ' edited' : ''; };
    return '<div class="tm-card" data-i="' + i + '">' +
      '<div class="tm-no">' + (i + 1) + '</div>' +
      '<input class="tm-name" type="text" maxlength="128" autocomplete="off" data-f="exercise_name" placeholder="动作名称" value="' + App.escapeHtml(it.exercise_name) + '">' +
      '<button type="button" class="tm-del" data-del="' + i + '" aria-label="删除动作">✕</button>' +
      '<div class="tm-flds">' +
        '<label class="tm-fld"><span>重量 ' + App.weightUnitLabel() + '</span>' +
          '<input class="tm-box num' + edCls('weight_kg') + '" type="number" step="0.01" min="0" inputmode="decimal" data-f="weight_kg" placeholder="—" value="' + App.escapeHtml(App.weightInputText(it.weight_kg)) + '"></label>' +
        '<label class="tm-fld"><span>组数</span>' +
          '<input class="tm-box num' + edCls('sets') + '" type="number" min="1" max="99" step="1" inputmode="numeric" data-f="sets" placeholder="—" value="' + App.escapeHtml(it.sets) + '"></label>' +
        '<label class="tm-fld tm-fld-reps"><span>每组个数</span>' +
          '<input class="tm-box' + edCls('reps') + '" type="text" maxlength="32" inputmode="numeric" data-f="reps" placeholder="如 10" value="' + App.escapeHtml(it.reps) + '"></label>' +
      '</div>' +
      '<textarea class="tm-note' + edCls('remark') + '" rows="1" maxlength="255" data-f="remark" placeholder="动作备注（可选）">' + App.escapeHtml(it.remark) + '</textarea>' +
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
    ['weight_kg', 'sets', 'reps', 'remark'].forEach(function (f) {
      const input = card.querySelector('[data-f="' + f + '"]');
      if (input) input.classList.toggle('edited', fieldEdited(it, f));
    });
  }

  // 动作卡输入：只改内存模型 + 当前卡的标绿，不重绘，避免输入中丢焦点
  // 重量输入框按当前单位显示，写入模型时统一换算回 kg（数据始终以 kg 存储）
  el('tmItems').addEventListener('input', function (e) {
    const input = e.target.closest('[data-f]');
    if (!input || !session) return;
    const card = input.closest('.tm-card');
    const i = card ? parseInt(card.dataset.i, 10) : -1;
    const it = session.items[i];
    if (!it) return;
    if (input.dataset.f === 'weight_kg') {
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
    const del = e.target.closest('.tm-del');
    if (!del || !session) return;
    const i = parseInt(del.dataset.del, 10);
    const it = session.items[i];
    if (!it) return;
    const remove = function () {
      session.items.splice(i, 1);
      persist();
      renderItems();
    };
    const hasContent = (it.exercise_name || '').trim() || (it.remark || '').trim() || str(it.weight_kg) || str(it.sets) || str(it.reps);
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
      const wRaw = str(it.weight_kg).trim();
      const sRaw = str(it.sets).trim();
      let weight = null, sets = null;
      if (wRaw !== '') {
        const w = parseFloat(wRaw);
        if (!isFinite(w) || w < 0) return { error: '第 ' + (i + 1) + ' 个动作「' + name + '」的重量不是有效数字' };
        weight = Math.round(w * 100) / 100;
      }
      if (sRaw !== '') {
        if (!/^\d+$/.test(sRaw) || parseInt(sRaw, 10) < 1 || parseInt(sRaw, 10) > 99) {
          return { error: '第 ' + (i + 1) + ' 个动作「' + name + '」的组数需为 1~99 的整数' };
        }
        sets = parseInt(sRaw, 10);
      }
      const reps = str(it.reps).trim();
      const remark = str(it.remark).trim();
      out.push({
        exercise_name: name,
        weight_kg: weight,
        sets: sets,
        reps: reps === '' ? null : reps,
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
    const totalSets = items.reduce(function (a, it) { return a + (it.sets || 0); }, 0);
    const volume = items.reduce(function (a, it) { return a + (it.weight_kg || 0) * (it.sets || 0) * parseReps(it.reps); }, 0);
    const now = Date.now();
    const unit = App.weightUnit();
    el('tmfDuration').textContent = fmtClock(elapsedMs());
    el('tmfActs').textContent = items.length;
    el('tmfSets').textContent = totalSets;
    el('tmfVol').textContent = Math.round(App.kgToUnit(volume, unit) || 0).toLocaleString('en-US');
    const volUnit = el('tmfVolUnit');
    if (volUnit) volUnit.textContent = App.weightUnitLabel(unit);
    el('tmfRange').textContent = hhmm(session.startedAt) + ' — ' + hhmm(now);
    el('tmfSaveTo').textContent = shortDate(session.date) + ' · 训练记录';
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

  el('tmfConfirm').addEventListener('click', function () {
    if (!session || saving) return;
    const built = buildPayload();
    if (built.error) { App.toast(built.error, true); return; }
    saving = true;
    const okBtn = el('tmfConfirm');
    okBtn.disabled = true;
    okBtn.textContent = '保存中…';
    App.api('/api/training', { method: 'POST', body: built.body }).then(function (resp) {
      const savedId = resp && resp.id;
      const savedNote = resp ? resp.note : null;
      session = null;
      stopTick();
      persist();
      overlay.hidden = true;
      document.body.classList.remove('tm-open');
      App.closeModal('modalFinishTraining');
      refreshChrome();
      App.toast('训练记录已保存');
      if (savedId && window.TrainingPage && window.TrainingPage.openTrainingNote) {
        App.celebrate({
          showNote: true,
          onNote: function () { window.TrainingPage.openTrainingNote(savedId, savedNote || null); },
          onClose: function () { location.reload(); },
        });
      } else {
        setTimeout(function () { location.reload(); }, 500);
      }
    }).catch(function (err) {
      saving = false;
      okBtn.disabled = false;
      okBtn.textContent = '完成并保存';
      App.toast(err.message, true);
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

  // 周历下方入口：自由训练（直接开练）/ 按计划训练（弹出计划选择）
  function startFreeTraining() {
    if (session) { openWorkspace(); return; }
    session = makeSession('free', null);
    persist();
    openWorkspace();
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
    stopTick();
    session = makeSession('plan', plan);
    persist();
    App.closeModal('modalStartTraining');
    openWorkspace();
  }

  // 供 training.js 的计划卡「开始训练」按钮调用
  window.TrainingMode = { startFromPlan: startFromPlan };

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