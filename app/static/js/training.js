/* 健身训练页：一个训练计划一张卡片、卡片内一行一个动作；练完点「完成训练」转训练记录（2026-11-03 移除计时记录模式/庆祝/心得）。
   2026-11 整改：一日可多个训练计划，按 id 定位；一个计划一张卡片（当日训练/当日训练2…），
   卡片内每个动作一行；卡片内「＋ 添加训练动作」=编辑该计划（追加动作行），顶部「＋ 新建计划」=新建整个计划。 */
(function () {
  const App = window.App;
  const todayStr = App.todayStr();
  let viewDate = window.INIT_DATE || todayStr;   // 当前选中日期（周视图选日 / 总览跳转）
  let defaultNewDate = viewDate;   // 顶部「新建」默认日期 = 当前选中日
  const qs = new URLSearchParams(location.search);
  const fromOv = qs.get('fromov') === '1';        // 是否从总览点日期格「＋ 计划」过来
  const isToday = window.INIT_IS_TODAY === true;    // 仅当日开放「完成训练」（后端强校验）
  const isMobileView = document.body.classList.contains('mobile-view');   // 手机端：入口收敛到周历下方，计划卡一键「完成训练」

  const state = {
    plans: window.INIT_PLANS || [],   // 当日计划列表（planned 在前、recorded 沉底）
    week: null,                       // 周视图数据（GET /api/training/week）
    editingPlanId: null,              // 计划编辑器：null=新建，否则编辑该 id
    completingPlanId: null,           // 待完成训练的计划 id
    editingPlanWasRecorded: false,    // 打开编辑器时该计划是否已是记录态（决定保存时是否顺带存心得）
    historyPage: 1,
  };
  let editNoteStars = null;           // 计划编辑器内心得星级取值器（编辑记录态才有）
  let planDurationManual = false;    // 记录编辑器：用户是否手改过时长（改过则起止时间不再覆盖）

  /* ---------- 工具 ---------- */
  function parseReps(reps) {
    if (reps == null || reps === '') return 0;
    const m = String(reps).match(/\d+/);
    return m ? parseInt(m[0], 10) : 0;
  }
  function sumSets(items) {
    return items.reduce(function (a, it) {
      return a + (it.groups || []).reduce(function (b, g) { return b + (g.sets || 0); }, 0);
    }, 0);
  }
  function partsSummary(items) {
    const names = items.map(i => i.exercise_name).filter(Boolean);
    return names.length ? names.slice(0, 3).join(' + ') + (names.length > 3 ? ' 等' : '') : '训练';
  }
  function fitTextarea(el) {
    if (!el || el.tagName !== 'TEXTAREA') return;
    el.style.height = 'auto';
    el.style.height = el.scrollHeight + 'px';
  }
  function fitTextareas(scope) {
    if (!scope) return;
    scope.querySelectorAll('textarea').forEach(fitTextarea);
  }
  function allItems() { return state.plans.reduce(function (a, p) { return a.concat(p.items || []); }, []); }
  function planById(id) {
    for (let i = 0; i < state.plans.length; i++) if (state.plans[i].id === id) return state.plans[i];
    return null;
  }

  /* ---------- 渲染日面板：一个计划一张卡片 ---------- */
  function renderDay() {
    const wrap = document.getElementById('planWrap');
    const summary = document.getElementById('daySummary');
    if (!wrap || !summary) return;

    // 排序：未记录（planned）在前、已记录沉底，组内按 id（创建顺序）
    const plans = state.plans.slice().sort(function (a, b) {
      const sa = a.status === 'recorded' ? 1 : 0;
      const sb = b.status === 'recorded' ? 1 : 0;
      return (sa - sb) || (a.id - b.id);
    });
    if (!plans.length) {
      summary.textContent = '当日暂无训练计划';
      wrap.innerHTML = '<div class="empty-state"><div class="icon">🏋️</div>这一天还没有训练计划，点击上方「＋ 新建计划」创建。</div>';
      return;
    }

    const items = allItems();
    const recordedCount = plans.filter(p => p.status === 'recorded').length;
    // 2026-12-24：手机端当日摘要只保留计数（计划/动作/组），不再前置动作名摘要；桌面端保持原样
    summary.innerHTML = (isMobileView ? '' : partsSummary(items) + ' · ') +
      '今日 <b>' + plans.length + '</b> 个计划 / <b>' + items.length + '</b> 个动作 / <b>' + sumSets(items) + '</b> 组' +
      (recordedCount ? ' · <b>' + recordedCount + '</b> 个已保存' : '');

    wrap.innerHTML = plans.map(planCardHtml).join('');
  }

  function planCardHtml(p, idx) {
    const recorded = p.status === 'recorded';
    const items = p.items || [];
    const unit = App.weightUnitLabel();
    // 已记录（recorded）训练：允许编辑明细、填写/编辑心得（2026-12-24）
    // 2026-11-04 起「完成训练」不限当日：任意日期的计划均可一键转记录
    // 2026-12-24 手机端训练入口收敛到周历下方，计划卡统一为「完成训练」一键完成；桌面端保持原样
    const hasNote = !!(p.note && (p.note.rating || (p.note.best_movement || '').trim() || (p.note.notes || '').trim() || (p.note.next_steps || '').trim()));
    const noteBtn = '<button type="button" class="btn btn-sm" data-act="note" data-id="' + p.id + '">' + (hasNote ? '编辑心得' : '写心得') + '</button>';
    const planBtn = '<button type="button" class="btn btn-sm btn-primary" data-act="complete" data-id="' + p.id + '">完成训练</button>';
    const actions = recorded
      ? noteBtn +
        '<button type="button" class="btn btn-sm" data-act="edit" data-id="' + p.id + '">编辑</button>' +
        '<button type="button" class="btn btn-sm btn-danger" data-act="del" data-id="' + p.id + '">删除</button>'
      : '<button type="button" class="btn btn-sm" data-act="edit" data-id="' + p.id + '">编辑</button>' +
        '<button type="button" class="btn btn-sm btn-danger" data-act="del" data-id="' + p.id + '">删除</button>' +
        planBtn;
    const rows = items.length
      ? items.map(itemRowHtml).join('')
      : '<tr><td colspan="4" class="pc-empty">' + (recorded ? '暂无动作数据' : '暂无动作，点击下方「＋ 添加训练动作」添加。') + '</td></tr>';
    return '<div class="plan-card' + (recorded ? ' is-recorded' : '') + '" data-pid="' + p.id + '">' +
      '<div class="plan-card-head">' +
        '<div class="plan-card-title">' + (idx === 0 ? '当日训练' : '当日训练' + (idx + 1)) +
          ' ' + App.statusTag(p.status, recorded ? '已记录' : '计划') +
          ' <span class="pc-meta num">' + (p.total_sets || 0) + ' 组 · ' + App.fmtVolume(p.total_volume || 0) + '</span>' +
        '</div>' +
        (actions ? '<div class="plan-card-actions"><div class="plan-actions">' + actions + '</div></div>' : '') +
      '</div>' +
      (p.warm_up ? '<div class="pc-warmup">热身：' + App.escapeHtml(p.warm_up) + '</div>' : '') +
      (p.remark ? '<div class="pc-remark">' + App.escapeHtml(p.remark) + '</div>' : '') +
      '<div class="pc-items-wrap"><table class="tbl training-tbl pc-items"><thead><tr>' +
        '<th class="num">#</th><th>动作</th><th class="num">重量 ' + unit + '</th><th class="num">组数 × 每组个数</th>' +
      '</tr></thead><tbody>' + rows + '</tbody></table></div>' +
      (recorded ? '' : '<div class="pc-add"><button type="button" class="btn btn-sm" data-act="append" data-id="' + p.id + '">＋ 添加训练动作</button></div>') +
      '</div>';
  }

  function itemRowHtml(it, i) {
    const unit = App.weightUnitLabel();
    const remark = it.remark
      ? '<div class="pc-item-remark">' + App.escapeHtml(it.remark) + '</div>'
      : '';
    // 2026-12-24：一个动作可有多行负荷（同一列内逐行对齐展示）
    const groups = it.groups || [];
    const weightHtml = groups.length
      ? groups.map(function (g) {
          return '<div class="pc-load-line">' + (g.weight_kg != null ? App.weightText(g.weight_kg) : '—') + '</div>';
        }).join('')
      : '—';
    const setsHtml = groups.length
      ? groups.map(function (g) {
          return '<div class="pc-load-line">' + (g.sets != null ? g.sets : '—') + ' × ' + App.escapeHtml(g.reps != null ? g.reps : '—') + '</div>';
        }).join('')
      : '—';
    return '<tr>' +
      '<td class="num pc-c-idx" data-label="">' + (i + 1) + '</td>' +
      '<td class="pc-c-name" data-label="动作">' + App.escapeHtml(it.exercise_name || '—') + remark + '</td>' +
      '<td class="num pc-c-weight" data-label="重量 ' + unit + '">' + weightHtml + '</td>' +
      '<td class="num pc-c-sets" data-label="组数 × 每组个数">' + setsHtml + '</td></tr>';
  }

  /* ---------- 周视图（常驻在上）：ISO 周七日条带，选中的日期在下方当日卡片展示 ---------- */
  const weekWrap = document.getElementById('weekPanel');
  let dayRequestSeq = 0;   // 快速连续选日时只渲染最后一次请求

  function weekItemInfo(p) {
    const recorded = p.status === 'recorded';
    let minutes = 0;
    if (recorded) {
      if (p.duration_s) minutes = Math.round(p.duration_s / 60);
      else if (p.start_time && p.end_time) {
        minutes = Math.max(0, Math.round((Date.parse(p.end_time) - Date.parse(p.start_time)) / 60000));
      }
    }
    const main = p.remark || p.warm_up || (recorded ? '训练记录' : '训练计划');
    let meta = (p.item_count || 0) + ' 动作 · ' + (p.total_sets || 0) + ' 组';
    if (minutes) meta += ' · ' + minutes + ' 分';
    else if (p.start_time) meta += ' · ' + String(p.start_time).slice(11, 16);
    return { main: main, meta: meta };
  }

  function renderWeek() {
    if (!weekWrap || !state.week) return;
    weekWrap.innerHTML =
      '<div class="sw-sum">' + SportWeek.summaryHtml(state.week.stats) + '</div>' +
      '<div class="sw-scroll"><div class="sw-strip">' +
      SportWeek.stripHtml(state.week, { today: todayStr, selected: viewDate, item: weekItemInfo }) +
      '</div></div>';
  }

  function loadWeek() {
    if (!weekWrap) return;
    App.api('/api/training/week?date=' + viewDate).then(function (res) {
      state.week = res;
      defaultNewDate = viewDate;
      renderWeek();
    }).catch(e => App.toast(e.message, true));
  }

  function selectDay(day) {
    if (!day || day === viewDate) return;
    viewDate = day;
    defaultNewDate = day;
    renderWeek();
    const dateLabel = document.getElementById('dayDateLabel');
    if (dateLabel) dateLabel.textContent = SportWeek.dayLabel(state.week, day);
    const badge = document.getElementById('dayTodayBadge');
    if (badge) badge.hidden = day !== todayStr;
    const painBtn = document.getElementById('trainingPainBtn');
    if (painBtn) {
      painBtn.dataset.date = day;
      if (window.QuickState) window.QuickState.sync(painBtn);
    }
    history.replaceState(null, '', location.pathname + '?date=' + day);
    const seq = ++dayRequestSeq;
    App.api('/api/training/daily?date=' + day).then(function (res) {
      if (seq !== dayRequestSeq) return;
      state.plans = res.list || [];
      renderDay();
    }).catch(e => App.toast(e.message, true));
  }

  if (weekWrap) {
    weekWrap.addEventListener('click', function (e) {
      const addBtn = e.target.closest('[data-add-day]');
      if (addBtn) { openPlan(null, false, false, addBtn.dataset.addDay); return; }
      const chip = e.target.closest('[data-wid]');
      if (!chip) return;
      const plan = SportWeek.findItem(state.week, chip.dataset.wid);
      if (plan) openPlan(plan);
    });
    SportWeek.bindDaySelect(weekWrap, selectDay);
  }

  /* ---------- 计划卡：行操作（卡内追加 / 编辑 / 删除 / 完成训练） ---------- */
  document.getElementById('planWrap').addEventListener('click', function (e) {
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    const plan = planById(parseInt(btn.dataset.id, 10));
    if (!plan) return;
    if (btn.dataset.act === 'append') { openPlan(plan, true); return; }   // 卡内「＋ 添加训练动作」=编辑该计划
    if (btn.dataset.act === 'edit') { openPlan(plan); return; }
    if (btn.dataset.act === 'del') {
      App.confirmDialog({ title: '删除训练计划', message: '确定删除该训练计划？其下的动作明细将一并删除。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/training/' + plan.id, { method: 'DELETE' })
            .then(function () { App.toast('计划已删除'); location.reload(); })
            .catch(err => App.toast(err.message, true));
        });
      return;
    }
    if (btn.dataset.act === 'note') {
      openTrainingNote(plan.id, plan.note || null);
      return;
    }
    if (btn.dataset.act === 'start') {
      if (window.TrainingMode) window.TrainingMode.startFromPlan(plan);
      return;
    }
    if (btn.dataset.act === 'complete') {
      state.completingPlanId = plan.id;
      App.openModal('modalComplete');
    }
  });

  /* ---------- 完成训练（二次确认 → planned → recorded，仅当日，后端强校验） ---------- */
  document.getElementById('btnConfirmComplete').addEventListener('click', function () {
    const id = state.completingPlanId;
    if (!id) return;
    App.api('/api/training/' + id + '/complete', { method: 'POST', body: {} })
      .then(function (resp) {
        App.closeModal('modalComplete');
        App.toast('已标记为完成训练');
        App.celebrate({
          showNote: true,
          onNote: function () { openTrainingNote(id, resp && resp.plan ? resp.plan.note : null); },
          onClose: function () { location.reload(); },
        });
      })
      .catch(err => App.toast(err.message, true));
  });

  /* ---------- 练后心得弹窗（2026-11） ---------- */
  let noteTargetId = null;
  let starGetRating = null;
  function openTrainingNote(planId, existing) {
    noteTargetId = planId;
    document.getElementById('trNoteBest').value = (existing && existing.best_movement) || '';
    document.getElementById('trNoteReflection').value = (existing && existing.notes) || '';
    document.getElementById('trNoteNext').value = (existing && existing.next_steps) || '';
    const starBox = document.getElementById('trNoteStars');
    starBox.innerHTML = App.starWidgetHtml(existing ? existing.rating : 0);
    starGetRating = App.bindStars(starBox, existing ? existing.rating || 0 : 0);
    App.openModal('modalTrainingNote');
  }
  document.getElementById('formTrainingNote').addEventListener('submit', function (e) {
    e.preventDefault();
    App.api('/api/training/' + noteTargetId + '/note', {
      method: 'PUT',
      body: {
        rating: (starGetRating && starGetRating() > 0) ? starGetRating() : null,
        best_movement: document.getElementById('trNoteBest').value.trim() || null,
        notes: document.getElementById('trNoteReflection').value.trim() || null,
        next_steps: document.getElementById('trNoteNext').value.trim() || null,
      },
    }).then(function () {
      App.closeModal('modalTrainingNote');
      App.toast('心得已保存');
      setTimeout(function () { location.reload(); }, 400);
    }).catch(err => App.toast(err.message, true));
  });
  // 心得弹窗「取消」也要刷新：庆祝链路刚新建了记录，列表需要看到新行
  document.querySelector('#modalTrainingNote [data-close]').addEventListener('click', function () {
    setTimeout(function () { location.reload(); }, 200);
  });

  /* ---------- 新建/编辑计划（顶部「＋ 新建计划」=新建整个计划，「＋ 新建记录」=直接补录一条训练记录；
     卡内「＋ 添加训练动作」=编辑该计划并追加动作行） ---------- */
  function openPlan(plan, appendMode, recordMode, dateOverride) {
    state.editingPlanId = plan ? plan.id : null;
    state.recordMode = !!recordMode && !plan;   // 仅新建记录场景生效
    document.getElementById('modalPlanTitle').textContent = plan
      ? (plan.status === 'recorded' ? '编辑记录' : (appendMode ? '添加训练动作' : '编辑计划'))
      : (recordMode ? '新建记录' : '新建计划');
    document.getElementById('modalPlanDesc').textContent = recordMode
      ? '补录训练记录：保存后直接进入训练历史，日期可任意填写。'
      : '计划由用户手动创建，暂无自动生成需求（TR-03）。';
    const form = document.getElementById('formPlan');
    form.reset();
    // 表头/标签跟随当前重量单位（kg / 磅）
    Array.prototype.forEach.call(document.querySelectorAll('.pf-weight-head'), function (el) {
      el.textContent = '重量 ' + App.weightUnitLabel();
    });
    const dateInput = form.elements.date;
    dateInput.value = plan ? plan.date : (dateOverride || viewDate);
    dateInput.max = '';
    // 2026-11-04 起放开日期锁定：计划可挪期、记录可补录/改期（planned 与 recorded 均可改）
    const rowsWrap = document.getElementById('planRows');
    rowsWrap.innerHTML = '';
    form.elements.remark.value = plan ? (plan.remark || '') : '';
    form.elements.warm_up.value = plan ? (plan.warm_up || '') : '';
    // 计划态与记录态均展示起止时间与训练时长（均可空，2026-11 统一口径）
    planDurationManual = false;
    document.getElementById('planStartDate').value = '';
    document.getElementById('planStartTime').value = '';
    document.getElementById('planEndDate').value = '';
    document.getElementById('planEndTime').value = '';
    document.getElementById('planDurationMin').value = '';
    if (plan && plan.start_time) {
      const t = String(plan.start_time).replace('T', ' ');
      document.getElementById('planStartDate').value = t.slice(0, 10);
      document.getElementById('planStartTime').value = t.slice(11, 16);
    }
    if (plan && plan.end_time) {
      const t = String(plan.end_time).replace('T', ' ');
      document.getElementById('planEndDate').value = t.slice(0, 10);
      document.getElementById('planEndTime').value = t.slice(11, 16);
    }
    if (plan && plan.duration_s != null) {
      document.getElementById('planDurationMin').value = Math.round(plan.duration_s / 60);
      planDurationManual = true;
    }
    const showMetrics = !!recordMode || !!(plan && plan.status === 'recorded');
    document.getElementById('planMetricsRow').style.display = showMetrics ? '' : 'none';
    // 手机端：计划（含新建/编辑/追加）隐藏训练时间与时长；新建记录/编辑记录正常展示。
    const timingRow = document.getElementById('planTimingRow');
    const mobileTiming = timingRow.dataset.mobileTiming === '1';
    timingRow.style.display = (!mobileTiming || showMetrics) ? '' : 'none';
    // 心率与热量只在记录编辑中显示；计划态保留原值但不在本表单提交。
    document.getElementById('planAvgHr').value = (showMetrics && plan && plan.avg_heart_rate != null) ? plan.avg_heart_rate : '';
    document.getElementById('planMaxHr').value = (showMetrics && plan && plan.max_heart_rate != null) ? plan.max_heart_rate : '';
    document.getElementById('planCalories').value = (showMetrics && plan && plan.calories != null) ? plan.calories : '';
    // 默认起止日期 = 计划日期
    if (!document.getElementById('planStartDate').value) document.getElementById('planStartDate').value = dateInput.value;
    if (!document.getElementById('planEndDate').value) document.getElementById('planEndDate').value = dateInput.value;
    const items = (plan && plan.items && plan.items.length) ? plan.items.slice() : [];
    items.forEach(function (it) { addPlanRow(it); });
    if (!items.length || appendMode) addPlanRow({});   // 新建留空行；追加模式额外补一个空行
    // 编辑「记录态」计划：编辑器内联展示心得区块（即使没填也显示）；计划态隐藏
    state.editingPlanWasRecorded = !!(plan && plan.status === 'recorded');
    const noteSec = document.getElementById('planEditNoteSection');
    noteSec.style.display = state.editingPlanWasRecorded ? '' : 'none';
    editNoteStars = null;
    if (state.editingPlanWasRecorded) {
      const n = plan.note || {};
      document.getElementById('trEditBest').value = n.best_movement || '';
      document.getElementById('trEditReflection').value = n.notes || '';
      document.getElementById('trEditNext').value = n.next_steps || '';
      const box = document.getElementById('trEditStars');
      box.innerHTML = App.starWidgetHtml(n.rating || 0);
      editNoteStars = App.bindStars(box, n.rating || 0);
    }
    fitTextareas(form);
    App.openModal('modalPlan');
    requestAnimationFrame(function () { fitTextareas(form); });
  }
  /* 单个负荷行（重量 / 组数 / 每组个数）；一行 = 同一重量下的若干组 */
  function planGroupRowHtml(g) {
    g = g || {};
    const unit = App.weightUnitLabel();
    return '<div class="pf-group">' +
      '<label class="pf-cell"><span class="pf-label">重量 ' + unit + '</span>' +
        '<input class="input num" type="number" step="0.01" min="0" name="weight_kg" placeholder="重量 ' + unit + '" value="' + App.escapeHtml(App.weightInputText(g.weight_kg)) + '"></label>' +
      '<label class="pf-cell"><span class="pf-label">组数</span>' +
        '<input class="input num" type="number" min="1" max="99" step="1" name="sets" placeholder="组数" value="' + (g.sets != null ? g.sets : '') + '"></label>' +
      '<label class="pf-cell"><span class="pf-label">每组个数</span>' +
        '<input class="input" name="reps" maxlength="32" placeholder="每组个数" value="' + App.escapeHtml(g.reps != null ? g.reps : '') + '"></label>' +
      '<button type="button" class="pf-gdel" title="删除这行" aria-label="删除这行">✕</button>' +
    '</div>';
  }
  function addPlanRow(it) {
    it = it || {};
    const wrap = document.getElementById('planRows');
    const div = document.createElement('div');
    div.className = 'plan-form-item';
    const groups = (it.groups && it.groups.length) ? it.groups : [{}];
    div.innerHTML =
      '<span class="drag-handle" draggable="true" title="拖动排序">' +
        '<svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true">' +
          '<circle cx="8" cy="6" r="1.4"/><circle cx="16" cy="6" r="1.4"/>' +
          '<circle cx="8" cy="12" r="1.4"/><circle cx="16" cy="12" r="1.4"/>' +
          '<circle cx="8" cy="18" r="1.4"/><circle cx="16" cy="18" r="1.4"/>' +
        '</svg></span>' +
      '<label class="pf-cell pf-name"><span class="pf-label">动作</span>' +
        '<input class="input" name="exercise_name" maxlength="128" placeholder="动作名称" value="' + App.escapeHtml(it.exercise_name || '') + '"></label>' +
      '<button type="button" class="btn btn-sm btn-danger pf-del" title="删除动作">✕</button>' +
      '<div class="pf-groups">' +
        groups.map(planGroupRowHtml).join('') +
        '<button type="button" class="pf-gadd">＋ 加一行</button>' +
      '</div>' +
      '<label class="pf-cell pf-remark"><span class="pf-label">备注</span>' +
        '<textarea class="input auto-textarea" name="item_remark" rows="2" maxlength="255" placeholder="动作备注（可换行）">' + App.escapeHtml(it.remark || '') + '</textarea></label>';
    // 删除整个动作
    div.querySelector('.pf-del').addEventListener('click', function () {
      App.confirmDialog({ title: '删除动作', message: '删除该动作及其全部负荷行？' })
        .then(function (ok) { if (ok) div.remove(); });
    });
    // 加一行负荷
    div.querySelector('.pf-gadd').addEventListener('click', function (e) {
      e.currentTarget.insertAdjacentHTML('beforebegin', planGroupRowHtml({}));
      fitTextareas(div);
    });
    // 删除负荷行：只剩一行时改为清空内容，保持至少一行可填
    div.querySelector('.pf-groups').addEventListener('click', function (e) {
      const del = e.target.closest('.pf-gdel');
      if (!del) return;
      const grp = del.closest('.pf-group');
      const all = div.querySelectorAll('.pf-group');
      if (all.length <= 1) {
        grp.querySelectorAll('input').forEach(function (inp) { inp.value = ''; });
      } else {
        grp.remove();
      }
    });
    // 拖拽排序：手柄拖动，dragover 定位插入点，drop 按新顺序重排 DOM（保存按 DOM 顺序提交）
    const handle = div.querySelector('.drag-handle');
    handle.addEventListener('dragstart', function (e) {
      e.dataTransfer.setData('text/plain', '');
      e.dataTransfer.effectAllowed = 'move';
      div.classList.add('dragging');
    });
    handle.addEventListener('dragend', function () {
      div.classList.remove('dragging');
      clearRowDragOver();
    });
    wrap.appendChild(div);
    fitTextareas(div);
  }
  const planRowsWrap = document.getElementById('planRows');
  function clearRowDragOver() {
    Array.prototype.forEach.call(planRowsWrap.querySelectorAll('.drag-over-before, .drag-over-after'), function (r) {
      r.classList.remove('drag-over-before', 'drag-over-after');
    });
    planRowsWrap._dropPos = null;
  }
  planRowsWrap.addEventListener('dragover', function (e) {
    const over = e.target.closest('.plan-form-item');
    if (!over) return;
    e.preventDefault();                 // 允许放置
    e.dataTransfer.dropEffect = 'move';
    if (over.classList.contains('dragging')) return;   // 源行自身不划线
    const rect = over.getBoundingClientRect();
    const after = e.clientY > rect.top + rect.height / 2;
    if (planRowsWrap._dropPos && planRowsWrap._dropPos.row === over && planRowsWrap._dropPos.after === after) return;
    clearRowDragOver();
    over.classList.add(after ? 'drag-over-after' : 'drag-over-before');
    planRowsWrap._dropPos = { row: over, after: after };
  });
  planRowsWrap.addEventListener('drop', function (e) {
    e.preventDefault();
    const src = planRowsWrap.querySelector('.plan-form-item.dragging');
    const pos = planRowsWrap._dropPos;
    clearRowDragOver();
    if (!src || !pos || pos.row === src) return;
    if (pos.after) pos.row.after(src); else pos.row.before(src);
    App.toast('动作顺序已调整，保存后生效');
  });
  document.getElementById('btnNewPlan').addEventListener('click', function () { openPlan(null, false, false, defaultNewDate); });
  document.getElementById('btnNewRecord').addEventListener('click', function () { openPlan(null, false, true, defaultNewDate); });
  document.getElementById('btnAddRow').addEventListener('click', function () { addPlanRow({}); });

  /* ---------- 起止时间与时长（计划/记录通用；只填日期不填时刻视为未填） ---------- */
  function timingIso(dateId, timeId) {
    const d = document.getElementById(dateId).value;
    const t = document.getElementById(timeId).value;
    if (!d || !t) return null;
    return d + 'T' + t + ':00';
  }
  function autoCalcDuration() {
    if (planDurationManual) return;
    const s = timingIso('planStartDate', 'planStartTime');
    const e = timingIso('planEndDate', 'planEndTime');
    if (s && e) {
      const sec = Math.round((Date.parse(e) - Date.parse(s)) / 1000);
      if (sec > 0) document.getElementById('planDurationMin').value = Math.round(sec / 60);
    }
  }
  ['planStartDate', 'planStartTime', 'planEndDate', 'planEndTime'].forEach(function (id) {
    document.getElementById(id).addEventListener('change', autoCalcDuration);
  });
  document.getElementById('planDurationMin').addEventListener('input', function () {
    planDurationManual = this.value !== '';
  });
  document.getElementById('formPlan').addEventListener('input', function (e) {
    if (e.target.tagName === 'TEXTAREA') fitTextarea(e.target);
  });
  document.getElementById('formPlan').addEventListener('submit', function (e) {
    e.preventDefault();
    const form = e.target;
    const items = [];
    Array.prototype.forEach.call(form.querySelectorAll('.plan-form-item'), function (row) {
      const name = row.querySelector('[name=exercise_name]').value.trim();
      if (!name) return;
      const itemRemark = row.querySelector('[name=item_remark]').value.trim();
      // 一个动作可有多行负荷；三项全空的行不提交，当前重量单位换算回 kg 落库
      const groups = [];
      Array.prototype.forEach.call(row.querySelectorAll('.pf-group'), function (grp) {
        const weightRaw = grp.querySelector('[name=weight_kg]').value;
        const setsRaw = grp.querySelector('[name=sets]').value;
        const repsRaw = grp.querySelector('[name=reps]').value.trim();
        const weight = App.weightInputToKg(weightRaw);
        const sets = setsRaw === '' ? null : parseInt(setsRaw, 10);
        if (weight == null && sets == null && repsRaw === '') return;
        groups.push({
          weight_kg: weight,
          sets: sets,
          reps: repsRaw === '' ? null : repsRaw,
        });
      });
      items.push({
        exercise_name: name,
        groups: groups,
        remark: itemRemark || null,
      });
    });
    if (!items.length) { App.toast('至少填写一条动作名称', true); return; }
    const editingId = state.editingPlanId;
    const remark = form.elements.remark.value.trim() || null;
    const warmUp = form.elements.warm_up.value.trim() || null;
    const body = {
      date: form.elements.date.value,
      items: items,
      remark: remark,
      warm_up: warmUp,
    };
    if (!editingId && state.recordMode) body.status = 'recorded';   // 「＋ 新建记录」直接落历史
    // 计划态/记录态均提交起止时间 + 训练时长（秒，均可空）；后端在未手填时长时自动按起止推导
    const recordEditor = state.editingPlanWasRecorded || (!editingId && state.recordMode);
    const mobileTiming = document.getElementById('planTimingRow').dataset.mobileTiming === '1';
    if (mobileTiming && !recordEditor) {
      // 手机端计划不再展示和填写训练时间与时长，保存计划时一并清空。
      body.start_time = null;
      body.end_time = null;
      body.duration_s = null;
    } else {
      body.start_time = timingIso('planStartDate', 'planStartTime');
      body.end_time = timingIso('planEndDate', 'planEndTime');
      const dmRaw = document.getElementById('planDurationMin').value;
      body.duration_s = dmRaw !== '' ? Math.round(parseFloat(dmRaw) * 60) : null;
    }
    // 心率与热量仅在记录编辑器提交；计划态不再填写并清空历史计划值。
    const avgHrRaw = recordEditor ? document.getElementById('planAvgHr').value.trim() : '';
    const maxHrRaw = recordEditor ? document.getElementById('planMaxHr').value.trim() : '';
    const calRaw = recordEditor ? document.getElementById('planCalories').value.trim() : '';
    body.avg_heart_rate = avgHrRaw === '' ? null : parseInt(avgHrRaw, 10);
    body.max_heart_rate = maxHrRaw === '' ? null : parseInt(maxHrRaw, 10);
    body.calories = calRaw === '' ? null : parseFloat(calRaw);
    App.api(editingId ? '/api/training/' + editingId : '/api/training', {
      method: editingId ? 'PUT' : 'POST',
      body: body,
    })
      .then(function (resp) {
        App.closeModal('modalPlan');
        // 「＋ 新建记录」直接落 recorded：算一次训练完成，弹庆祝 + 可写心得
        const freshRecorded = !editingId && state.recordMode;
        const editingNote = editingId && state.editingPlanWasRecorded;  // 编辑已有记录：顺带保存心得
        function after() {
          if (fromOv) {
            location.href = '/overview?date=' + viewDate + '&mode=week';
          } else {
            location.reload();
          }
        }
        function saveNoteThen(cb) {
          App.api('/api/training/' + editingId + '/note', {
            method: 'PUT',
            body: {
              rating: (editNoteStars && editNoteStars() > 0) ? editNoteStars() : null,
              best_movement: document.getElementById('trEditBest').value.trim() || null,
              notes: document.getElementById('trEditReflection').value.trim() || null,
              next_steps: document.getElementById('trEditNext').value.trim() || null,
            },
          }).then(cb).catch(function (err) { App.toast('心得保存失败：' + err.message, true); cb(); });
        }
        if (freshRecorded && resp && resp.id) {
          App.toast('训练记录已保存');
          App.celebrate({
            showNote: true,
            onNote: function () { openTrainingNote(resp.id, resp.note); },
            onClose: after,
          });
        } else if (editingNote) {
          App.toast('训练记录已保存');
          saveNoteThen(function () { setTimeout(after, 400); });
        } else {
          App.toast(state.recordMode ? '训练记录已保存' : '计划已保存');
          setTimeout(after, 500);
        }
      })
      .catch(err => App.toast(err.message, true));
  });

  /* ---------- 训练历史 ---------- */
  let historyPage = 1;
  const historyBatch = App.bindBatchDelete('historyBody', 'trainingSelectAll', 'trainingBatchDelete', '/api/training', () => loadHistory(historyPage));
  // 类型列标签：统一走 App.statusTag（计划=绿/记录=灰）
  function statusTag(r) { return App.statusTag(r.status); }
  function loadHistory(page) {
    historyPage = page;
    App.api('/api/training?page=' + page + '&page_size=10').then(function (res) {
      if (!res.list.length && res.page > 1 && res.total > 0) { loadHistory(res.page - 1); return; }
      const body = document.getElementById('historyBody');
      if (!res.list.length) {
        body.innerHTML = '<tr><td colspan="7"><div class="empty-state">暂无计划或记录</div></td></tr>';
      } else {
        body.innerHTML = res.list.map(function (p) {
          let dur = '—';
          if (p.duration_s) {
            dur = App.fmtDuration(p.duration_s);
          } else if (p.start_time && p.end_time) {
            const s = Math.max(0, Math.round((Date.parse(p.end_time) - Date.parse(p.start_time)) / 1000));
            dur = App.fmtDuration(s);
          }
          // 列表不展示心得字段：心得只在「查看详情」/「编辑」中查看与编辑（照搬游泳/舞蹈）
          return '<tr><td class="num cell-lead"><input type="checkbox" class="batch-row" value="' + p.id + '" aria-label="选择训练记录">' + p.date + '</td>' +
            '<td data-label="类型">' + statusTag(p) + '</td>' +
            '<td data-label="备注 / 热身">' + App.escapeHtml(p.remark || '—') + (p.warm_up ? '<div class="pc-warmup">热身：' + App.escapeHtml(p.warm_up) + '</div>' : '') + '</td>' +
            '<td class="num" data-label="时长">' + dur + '</td>' +
            '<td class="num" data-label="动作">' + p.item_count + ' 个</td>' +
            '<td class="num" data-label="容量" style="color:var(--color-text-secondary)">' + App.fmtVolume(p.total_volume || 0) + '</td>' +
            '<td data-label="操作"><div class="plan-actions">' +
              '<button type="button" class="btn btn-sm" data-hact="view" data-row=\'' + JSON.stringify(p).replace(/'/g, "&#39;") + '\'>查看详情</button>' +
              '<button type="button" class="btn btn-sm" data-hact="reuse" data-id="' + p.id + '">设为今日计划</button>' +
              '<button type="button" class="btn btn-sm" data-hact="edit" data-id="' + p.id + '" data-row=\'' + JSON.stringify(p).replace(/'/g, "&#39;") + '\'>编辑</button>' +
              '<button type="button" class="btn btn-sm btn-danger" data-hact="del" data-id="' + p.id + '">删除</button>' +
            '</div></td></tr>';
        }).join('');
      }
      historyBatch.reset();
      const wrap = document.getElementById('historyPagination');
      if (res.pages <= 1) { wrap.innerHTML = ''; }
      else {
        let html = '<div class="pagination"><span>共 ' + res.total + ' 条</span>';
        html += '<button class="btn btn-sm" data-pg="' + (res.page - 1) + '" ' + (res.page <= 1 ? 'disabled' : '') + '>上一页</button>';
        for (let p = 1; p <= res.pages; p++) html += '<button class="btn btn-sm ' + (p === res.page ? 'active' : '') + '" data-pg="' + p + '">' + p + '</button>';
        html += '<button class="btn btn-sm" data-pg="' + (res.page + 1) + '" ' + (res.page >= res.pages ? 'disabled' : '') + '>下一页</button></div>';
        wrap.innerHTML = html;
      }
    }).catch(e => App.toast(e.message, true));
  }
  document.getElementById('historyPagination').addEventListener('click', function (e) {
    const b = e.target.closest('button[data-pg]');
    if (b && !b.disabled) loadHistory(parseInt(b.dataset.pg, 10));
  });

  /* ---------- 训练历史行操作：设为今日计划 / 编辑 / 删除（2026-11-04） ---------- */
  document.getElementById('historyBody').addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-hact]');
    if (!btn) return;
    const id = parseInt(btn.dataset.id, 10);
    if (btn.dataset.hact === 'view') {
      App.openDetail('training', JSON.parse(btn.dataset.row));
      return;
    }
    if (btn.dataset.hact === 'reuse') {
      App.api('/api/training/' + id + '/copy-to-today', { method: 'POST', body: {} })
        .then(function () {
          App.toast('已复用为今日计划');
          setTimeout(function () { location.reload(); }, 400);
        })
        .catch(err => App.toast(err.message, true));
      return;
    }
    if (btn.dataset.hact === 'edit') {
      openPlan(JSON.parse(btn.dataset.row));
      return;
    }
    if (btn.dataset.hact === 'del') {
      App.confirmDialog({ title: '删除训练记录', message: '确定删除该训练记录？其下的动作明细将一并删除。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/training/' + id, { method: 'DELETE' })
            .then(function () { App.toast('记录已删除'); loadHistory(historyPage); })
            .catch(err => App.toast(err.message, true));
        });
    }
  });

  /* ---------- 关闭按钮 ---------- */
  document.querySelectorAll('[data-close]').forEach(function (el) {
    el.addEventListener('click', function () { App.closeModal(el.dataset.close); });
  });

  /* ---------- Excel / JSON / AI 导入（2026-11-04 两个入口；2026-11-10 增加 AI 导入） ---------- */
  const importExcelBtn = document.getElementById('btnImportExcel');
  const importJsonBtn = document.getElementById('btnImportJson');
  const importAiBtn = document.getElementById('btnImportAi');
  const importForm = document.getElementById('formImport');
  const importFile = document.getElementById('importFile');
  const importJsonText = document.getElementById('importJsonText');
  const importExcelPane = document.getElementById('importExcelPane');
  const importJsonPane = document.getElementById('importJsonPane');
  const importAiPane = document.getElementById('importAiPane');
  const aiPromptText = document.getElementById('aiPromptText');
  const aiImages = document.getElementById('aiImages');
  const aiThumbs = document.getElementById('aiThumbs');
  const importSubmit = document.getElementById('importSubmit');
  const importCancel = document.getElementById('importCancel');
  const importDone = document.getElementById('importDone');
  const importResult = document.getElementById('importResult');
  let importMode = 'excel';   // 'excel' | 'json' | 'ai'
  let importCreated = 0;   // 本次导入新建的计划数（决定关闭时是否刷新）

  // 打开导入弹窗：重置状态，按入口按钮切换面板（Excel 文件 / JSON 文本 / AI）
  function openImport(mode) {
    importMode = mode;
    importForm.reset();
    importJsonText.value = '';
    aiPromptText.value = '';
    aiThumbs.innerHTML = '';
    importResult.style.display = 'none';
    importResult.innerHTML = '';
    importSubmit.disabled = false;
    importSubmit.textContent = '开始导入';
    importCancel.style.display = '';
    importDone.style.display = 'none';
    importCreated = 0;
    importExcelPane.style.display = mode === 'excel' ? '' : 'none';
    importJsonPane.style.display = mode === 'json' ? '' : 'none';
    importAiPane.style.display = mode === 'ai' ? '' : 'none';
    App.openModal('modalImport');
  }
  importExcelBtn.addEventListener('click', function () { openImport('excel'); });
  importJsonBtn.addEventListener('click', function () { openImport('json'); });
  importAiBtn.addEventListener('click', function () { openImport('ai'); });

  // AI 图片选择：前端先拦张数与体积，缩略图只做预览
  aiImages.addEventListener('change', function () {
    const files = Array.from(aiImages.files || []);
    if (files.length > 3) { App.toast('最多选择 3 张图片', true); aiImages.value = ''; aiThumbs.innerHTML = ''; return; }
    const tooBig = files.find(function (f) { return f.size > 2 * 1024 * 1024; });
    if (tooBig) { App.toast('单张图片不能超过 2MB：' + tooBig.name, true); aiImages.value = ''; aiThumbs.innerHTML = ''; return; }
    aiThumbs.innerHTML = files.map(function (f) {
      return '<div class="ai-thumb"><img src="' + URL.createObjectURL(f) + '" alt=""></div>';
    }).join('');
  });

  // 失败时改用 JSON 面板：把识别结果原样填进去，用户可手改后重新导入
  function useJsonFallback(payload) {
    importMode = 'json';
    importJsonText.value = JSON.stringify(payload, null, 2);
    importAiPane.style.display = 'none';
    importJsonPane.style.display = '';
    importResult.style.display = 'none';
    importResult.innerHTML = '';
    importSubmit.disabled = false;
    importSubmit.textContent = '开始导入';
    importCancel.style.display = '';
    importDone.style.display = 'none';
    App.toast('已填入识别结果，可直接修改后导入');
  }

  // 导入：Excel 与 AI 走 multipart 上传；JSON 走 App.api
  importForm.addEventListener('submit', function (e) {
    e.preventDefault();
    if (importMode === 'ai') {
      const text = aiPromptText.value.trim();
      const files = Array.from(aiImages.files || []);
      if (!text && !files.length) { App.toast('请先描述这次训练，或选择至少一张图片', true); return; }
      const fd = new FormData();
      fd.append('prompt', text);
      files.forEach(function (f) { fd.append('images', f); });
      importSubmit.disabled = true;
      importSubmit.textContent = 'AI 识别中…';
      App.postMultipart('/api/training/ai-import', fd)
        .then(function (data) { showImportResult(data); })
        .catch(function (err) {
          App.toast(err.message, true);
          importSubmit.disabled = false;
          importSubmit.textContent = '开始导入';
        });
      return;
    }
    if (importMode === 'json') {
      let body;
      try { body = JSON.parse(importJsonText.value); }
      catch (err) { App.toast('JSON 格式不正确：' + err.message, true); return; }
      if (!body || !Array.isArray(body.plans) || !body.plans.length) { App.toast('需包含非空 plans 数组', true); return; }
      importSubmit.disabled = true;
      importSubmit.textContent = '导入中…';
      App.api('/api/training/import-json', { method: 'POST', body: body })
        .then(function (data) { showImportResult(data); })
        .catch(function (err) {
          App.toast(err.message, true);
          importSubmit.disabled = false;
          importSubmit.textContent = '开始导入';
        });
      return;
    }
    const file = importFile.files[0];
    if (!file) { App.toast('请先选择 .xlsx 文件', true); return; }
    const fd = new FormData();
    fd.append('file', file);
    importSubmit.disabled = true;
    importSubmit.textContent = '导入中…';
    App.postMultipart('/api/training/import', fd)
      .then(function (data) { showImportResult(data); })
      .catch(function (err) {
        App.toast(err.message, true);
        importSubmit.disabled = false;
        importSubmit.textContent = '开始导入';
      });
  });

  // 导入结果：Excel/JSON 全部成功 → 关闭并刷新；AI 成功 → 就地展示结果（可撤销）；
  // 存在失败 → 弹窗内展示明细，由「完成」按钮关闭并刷新
  function showImportResult(data) {
    const failed = data.failed || [];
    const isAi = !!data.ai;
    importCreated = data.imported || 0;
    const items = data.items_imported || 0;
    const ok = importCreated > 0;
    let html = '<div class="summary">';
    if (!failed.length) {
      html += '<span class="ok">' + (isAi ? 'AI 识别并导入：' : '导入成功：') + importCreated + ' 条训练记录已导入（共 ' + items + ' 个动作）</span>';
    } else {
      html += '<span class="fail">' + (isAi ? 'AI 识别完成：' : '导入完成：') + importCreated + ' 条记录成功，' + failed.length + ' 行失败已跳过</span>';
    }
    html += '</div>';
    if (failed.length) {
      html += '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>工作表</th><th>行</th><th>列</th><th>原因</th></tr></thead><tbody>';
      failed.forEach(function (f) {
        html += '<tr><td>' + App.escapeHtml(f.sheet) + '</td><td class="num">' + f.row + '</td>' +
          '<td>' + App.escapeHtml(f.column || '—') + '</td><td>' + App.escapeHtml(f.reason) + '</td></tr>';
      });
      html += '</tbody></table></div>';
    }
    if (isAi) {
      html += App.aiResultHtml(data);
      html += App.aiActionsHtml(data);
    }
    importResult.innerHTML = html;
    importResult.style.display = 'block';

    if (isAi) {
      importCancel.style.display = 'none';
      importDone.style.display = '';
      importSubmit.disabled = true;
      importSubmit.textContent = '开始导入';
      App.bindAiActions(importResult, data, {
        undoEndpoint: '/api/training/batch-delete',
        onFallback: useJsonFallback,
        onUndone: function () { App.closeModal('modalImport'); setTimeout(function () { location.reload(); }, 200); },
      });
      if (ok) App.toast('已导入 ' + importCreated + ' 条训练记录');
      else if (failed.length) App.toast('识别结果未通过校验，未写入任何记录', true);
      else App.toast(data.message || '没有识别到可导入的记录', true);
      return;
    }

    if (!failed.length) {
      // 导入全部成功：弹庆祝；恰好 1 条 → 可顺手写心得；多条 → 只庆祝
      const pids = data.training_ids || data.created_ids || [];
      App.toast('已导入 ' + importCreated + ' 条训练记录');
      App.closeModal('modalImport');
      App.celebrate({
        showNote: importCreated === 1 && pids.length === 1,
        onNote: function () { openTrainingNote(pids[0], null); },
        onClose: function () { location.reload(); },
      });
    } else {
      importSubmit.disabled = true;
      importSubmit.textContent = '开始导入';
      importCancel.style.display = 'none';
      importDone.style.display = '';
      if (ok) App.toast('已导入 ' + importCreated + ' 条记录，另有 ' + failed.length + ' 行失败');
      else App.toast('导入失败 ' + failed.length + ' 行，请修正后重试', true);
    }
  }

  // 「完成」：关闭弹窗；本次有成功写入则刷新
  importDone.addEventListener('click', function () {
    App.closeModal('modalImport');
    if (importCreated > 0) setTimeout(function () { location.reload(); }, 200);
  });

  // 手机端训练模式结束时复用练后心得弹窗（training_mode.js 在手机端模板单独加载）
  window.TrainingPage = { openTrainingNote: openTrainingNote };

  /* ---------- 重量单位切换（kg / 磅，2026-12-24）：仅前端偏好，数据始终以 kg 存储 ---------- */
  function syncUnitSwitch() {
    const cur = App.weightUnit();
    document.querySelectorAll('.weight-unit-switch [data-unit]').forEach(function (b) {
      const on = b.dataset.unit === cur;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  document.querySelectorAll('.weight-unit-switch').forEach(function (box) {
    box.addEventListener('click', function (e) {
      const b = e.target.closest('[data-unit]');
      if (!b || b.dataset.unit === App.weightUnit()) return;
      App.setWeightUnit(b.dataset.unit);
      syncUnitSwitch();
      renderDay();
      loadWeek();
      loadHistory(historyPage);
    });
  });
  syncUnitSwitch();

  /* ---------- 初始化：周视图常驻 + 当日详情 ---------- */
  loadWeek();
  renderDay();
  loadHistory(1);
  /* 从总览点日期格「＋ 计划」过来（?newplan=1）：自动弹出新建计划表单，日期已由 ?date= 带入 */
  if (qs.get('newplan') === '1') {
    openPlan(null);
    history.replaceState(null, '', location.pathname + '?date=' + viewDate);
  }
})();
