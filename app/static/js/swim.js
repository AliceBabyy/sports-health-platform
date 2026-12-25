/* 游泳记录页：当日视图（计划/记录两态 + 前后翻页）+ 分页表格、泳姿筛选、新增/编辑弹窗
   2026-11 计划态字段化：弹窗入口即定状态（新增记录 / 新建计划），弹窗内无计划/记录切换；
   计划 = 目标距离/时长/主泳姿/练习计划/备注，完成后一键「去记录」补全实测。 */
(function () {
  const App = window.App;
  let currentPage = 1, editingId = null, formMode = 'recorded';
  let editingRow = null;
  let editingWasRecorded = false;   // 打开编辑弹窗时原行是否已是记录态（决定保存后是否弹庆祝）
  let noteTargetId = null;         // 心得弹窗当前编辑的游泳记录 id
  let starGetRating = null;        // 心得弹窗星级取值器
  let editNoteStars = null;        // 编辑弹窗内心得星级取值器（编辑记录态才有）
  let viewDate = window.INIT_DATE || App.todayStr();   // 当前选中日期（周视图选日 / 总览跳转）
  let defaultNewDate = viewDate;   // 顶部「新建」默认日期 = 当前选中日
  let dailySeq = 0;                // 快速连续选日时只渲染最后一次请求
  const qs = new URLSearchParams(location.search);
  const fromOv = qs.get('fromov') === '1';               // 是否从总览点日期格「＋ 计划」过来
  const dailyWrap = document.getElementById('swimDaily');
  const mobileView = document.body.classList.contains('mobile-view');
  const historyBatch = App.bindBatchDelete('swimBody', 'swimSelectAll', 'swimBatchDelete', '/api/swim-records', () => load(currentPage));

  function fmtDur(sec) { return sec != null ? App.fmtClock(sec) : '—'; }
  function statusTag(r) { return App.statusTag(r.status); }
  function planCell(r) {
    return '<td class="cell-plan">' + (r.practice_plan
      ? '<span class="row-plan">' + App.escapeHtml(App.previewText(r.practice_plan, 15)) + '</span>'
      : '—') + '</td>';
  }

  /* ---------- 当日视图（桌面表格 + 手机端卡片；同一批 data-daily 操作，手机端不再横向滚动） ---------- */
  function swimDailyActionButtons(r) {
    const rowAttr = 'data-row=\'' + JSON.stringify(r).replace(/'/g, "&#39;") + '\'';
    const del = '<button class="btn btn-sm btn-danger" data-daily="del" data-id="' + r.id + '">删除</button>';
    const edit = '<button class="btn btn-sm" data-daily="edit" data-id="' + r.id + '" ' + rowAttr + '>编辑</button>';
    if (r.status === 'planned') {
      return '<button class="btn btn-sm btn-primary" data-daily="todo" data-id="' + r.id + '" ' + rowAttr + '>去记录</button>' + edit + del;
    }
    return edit + del;
  }
  function swimDailyButtons(r) {
    return '<td class="row-actions">' + swimDailyActionButtons(r) + '</td>';
  }
  function swimMetric(label, value) {
    if (value == null || value === '') return '';
    return '<span class="di-metric"><span class="di-k">' + label + '</span><span class="di-v num">' + value + '</span></span>';
  }
  function swimDayCard(r) {
    const isPlan = r.status === 'planned';
    const title = r.distance_m != null
      ? '<span class="di-title num">' + r.distance_m + '<small> m</small></span>'
      : '<span class="di-title is-text">' + (isPlan ? '游泳计划' : '游泳记录') + '</span>';
    const chip = r.main_stroke_label ? '<span class="di-chip">' + App.escapeHtml(r.main_stroke_label) + '</span>' : '';
    let metrics = '';
    if (r.duration_s != null) metrics += swimMetric('时长', fmtDur(r.duration_s));
    if (!isPlan) {
      if (r.pace != null) metrics += swimMetric('配速', r.pace + ' min/100m');
      if (r.max_heart_rate != null) metrics += swimMetric('最高心率', r.max_heart_rate);
      if (r.calories != null) metrics += swimMetric('热量', r.calories + ' kcal');
    }
    let notes = '';
    if (r.practice_plan) notes += '<div class="di-note"><span class="di-k">练习计划</span><div class="di-note-v di-note-plan">' + App.escapeHtml(App.previewText(r.practice_plan, 15)) + '</div></div>';
    if (r.remark) notes += '<div class="di-note"><span class="di-k">备注</span><div class="di-note-v di-note-remark">' + App.escapeHtml(r.remark) + '</div></div>';
    return '<div class="daily-mcard swim-mcard">' +
      '<div class="di-head"><div class="di-title-wrap">' + title + chip + '</div></div>' +
      (metrics ? '<div class="di-metrics">' + metrics + '</div>' : '') +
      (notes ? '<div class="di-notes">' + notes + '</div>' : '') +
      '<div class="di-actions">' + swimDailyActionButtons(r) + '</div>' +
      '</div>';
  }
  function loadDaily(day) {
    const target = day || viewDate;
    const seq = ++dailySeq;
    App.api('/api/swim-records/daily?date=' + target).then(function (res) {
      if (seq !== dailySeq) return;
      const plans = res.list.filter(r => r.status === 'planned');
      const records = res.list.filter(r => r.status !== 'planned');
      let html = '';
      if (!res.list.length) {
        html = '<div class="empty-state" style="padding:14px 0"><div class="icon">🏊</div>这一天还没有游泳数据，可新建计划或记录。</div>';
      } else {
        if (plans.length) {
          html += '<div class="daily-block"><div class="daily-block-title">计划 <span class="num">' + plans.length + '</span></div>' +
            '<div class="table-wrap daily-tables"><table class="tbl"><thead><tr><th>距离</th><th class="num">时长</th><th>主泳姿</th><th>练习计划</th><th>备注</th><th></th></tr></thead><tbody>' +
            plans.map(function (r) {
              return '<tr>' +
                '<td class="num">' + (r.distance_m != null ? r.distance_m + ' m' : '—') + '</td>' +
                '<td class="num">' + fmtDur(r.duration_s) + '</td>' +
                '<td>' + App.escapeHtml(r.main_stroke_label || '—') + '</td>' +
                planCell(r) +
                '<td class="cell-remark">' + (r.remark ? '<span class="row-remark">' + App.escapeHtml(r.remark) + '</span>' : '—') + '</td>' +
                swimDailyButtons(r) + '</tr>';
            }).join('') + '</tbody></table></div>' +
            (mobileView ? '<div class="daily-mcards swim-mcards">' + plans.map(swimDayCard).join('') + '</div>' : '') + '</div>';
        }
        if (records.length) {
          html += '<div class="daily-block"><div class="daily-block-title">记录 <span class="num">' + records.length + '</span></div>' +
            '<div class="table-wrap daily-tables"><table class="tbl"><thead><tr><th>距离</th><th class="num">时长</th><th class="num">配速</th><th>主泳姿</th><th class="num">最高心率</th><th class="num">热量</th><th>练习计划</th><th>备注</th><th></th></tr></thead><tbody>' +
            records.map(function (r) {
              return '<tr>' +
                '<td class="num">' + (r.distance_m != null ? r.distance_m + ' m' : '—') + '</td>' +
                '<td class="num">' + fmtDur(r.duration_s) + '</td>' +
                '<td class="num">' + (r.pace != null ? r.pace + ' min/100m' : '—') + '</td>' +
                '<td>' + App.escapeHtml(r.main_stroke_label || '—') + '</td>' +
                '<td class="num">' + (r.max_heart_rate != null ? r.max_heart_rate : '—') + '</td>' +
                '<td class="num">' + (r.calories != null ? r.calories + ' kcal' : '—') + '</td>' +
                planCell(r) +
                '<td class="cell-remark">' + (r.remark ? '<span class="row-remark">' + App.escapeHtml(r.remark) + '</span>' : '—') + '</td>' +
                swimDailyButtons(r) + '</tr>';
            }).join('') + '</tbody></table></div>' +
            (mobileView ? '<div class="daily-mcards swim-mcards">' + records.map(swimDayCard).join('') + '</div>' : '') + '</div>';
        }
      }
      dailyWrap.innerHTML = html;
    }).catch(e => App.toast(e.message, true));
  }

  dailyWrap.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-daily]');
    if (!btn) return;
    const id = parseInt(btn.dataset.id, 10);
    if (btn.dataset.daily === 'del') {
      App.confirmDialog({ title: '删除', message: '确定删除这条游泳数据？删除后不可恢复。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/swim-records/' + id, { method: 'DELETE' })
            .then(function () { App.toast('已删除'); setTimeout(function () { location.reload(); }, 400); })
            .catch(err => App.toast(err.message, true));
        });
      return;
    }
    const row = JSON.parse(btn.dataset.row);
    if (btn.dataset.daily === 'todo') openForm(row, 'recorded');   // 计划 → 去记录（同一 id 转记录态）
    else openForm(row, row.status === 'planned' ? 'planned' : 'recorded');
  });

  /* ---------- 周视图（2026-12-05）：ISO 周七日条带，每条计划/记录点开编辑 ---------- */
  const weekWrap = document.getElementById('weekPanel');
  let weekData = null;

  function weekItemInfo(r) {
    const recorded = r.status === 'recorded';
    let main = r.distance_m != null ? r.distance_m + ' m' : '游泳';
    if (r.main_stroke_label) main += ' · ' + r.main_stroke_label;
    let meta = '';
    if (recorded) {
      if (r.duration_s) meta = fmtDur(r.duration_s);
      if (r.pace != null) meta += (meta ? ' · ' : '') + '配速 ' + r.pace;
      if (r.max_heart_rate != null) meta += (meta ? ' · ' : '') + '最高心率 ' + r.max_heart_rate;
    } else {
      meta = r.duration_s ? '目标 ' + fmtDur(r.duration_s) : '计划';
    }
    return { main: main, meta: meta };
  }

  function renderWeek() {
    if (!weekWrap || !weekData) return;
    weekWrap.innerHTML =
      '<div class="sw-sum">' + SportWeek.summaryHtml(weekData.stats) + '</div>' +
      '<div class="sw-scroll"><div class="sw-strip">' +
      SportWeek.stripHtml(weekData, { today: App.todayStr(), selected: viewDate, item: weekItemInfo }) +
      '</div></div>';
  }

  function loadWeek() {
    if (!weekWrap) return;
    App.api('/api/swim-records/week?date=' + viewDate).then(function (res) {
      weekData = res;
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
    if (dateLabel) dateLabel.textContent = SportWeek.dayLabel(weekData, day);
    const badge = document.getElementById('dayTodayBadge');
    if (badge) badge.hidden = day !== App.todayStr();
    history.replaceState(null, '', location.pathname + '?date=' + day);
    loadDaily(day);
  }

  if (weekWrap) {
    weekWrap.addEventListener('click', function (e) {
      const addBtn = e.target.closest('[data-add-day]');
      if (addBtn) { openForm(null, 'planned', addBtn.dataset.addDay); return; }
      const chip = e.target.closest('[data-wid]');
      if (!chip) return;
      const row = SportWeek.findItem(weekData, chip.dataset.wid);
      if (row) openForm(row, row.status === 'planned' ? 'planned' : 'recorded');
    });
    SportWeek.bindDaySelect(weekWrap, selectDay);
  }

  /* ---------- 全部记录分页表格（计划行展示目标值） ---------- */
  function load(page) {
    currentPage = page || 1;
    App.api('/api/swim-records?page=' + currentPage + '&page_size=10').then(function (res) {
      if (!res.list.length && res.page > 1 && res.total > 0) { load(res.page - 1); return; }
      const tbody = document.getElementById('swimBody');
      if (!res.list.length) {
        tbody.innerHTML = '<tr><td colspan="14"><div class="empty-state"><div class="icon">🏊</div>暂无游泳数据，点击右上角「新增记录 / 新建计划」开始</div></td></tr>';
      } else {
        tbody.innerHTML = res.list.map(function (r) {
          return '<tr>' +
            '<td class="num cell-lead"><input type="checkbox" class="batch-row" value="' + r.id + '" aria-label="选择游泳记录">' + r.date + '</td>' +
            '<td data-label="类型">' + statusTag(r) + '</td>' +
            '<td class="num" data-label="距离">' + (r.distance_m != null ? r.distance_m + ' m' : '—') + '</td>' +
            '<td class="num" data-label="时长">' + fmtDur(r.duration_s) + '</td>' +
            '<td class="num" data-label="配速">' + (r.pace != null ? r.pace : '—') + '</td>' +
            '<td class="num" data-label="平均心率">' + (r.avg_heart_rate != null ? r.avg_heart_rate : '—') + '</td>' +
            '<td class="num" data-label="最高心率">' + (r.max_heart_rate != null ? r.max_heart_rate : '—') + '</td>' +
            '<td class="num" data-label="总划水">' + (r.total_strokes != null ? r.total_strokes : '—') + '</td>' +
            '<td data-label="主泳姿">' + App.escapeHtml(r.main_stroke_label || '—') + '</td>' +
            '<td class="num" data-label="趟数">' + (r.laps != null ? r.laps : '—') + '</td>' +
            '<td class="num" data-label="平均划频">' + (r.avg_stroke_rate != null ? r.avg_stroke_rate : '—') + '</td>' +
            '<td class="num" data-label="活动卡路里">' + (r.calories != null ? r.calories + ' kcal' : '—') + '</td>' +
            planCell(r) +
            '<td class="row-actions" data-label="操作"><button class="btn btn-sm" data-act="view" data-id="' + r.id + '" data-row=\'' + JSON.stringify(r).replace(/'/g, "&#39;") + '\'>查看详情</button>' +
            '<button class="btn btn-sm" data-act="edit" data-id="' + r.id + '" data-row=\'' + JSON.stringify(r).replace(/'/g, "&#39;") + '\'>编辑</button>' +
            '<button class="btn btn-sm btn-danger" data-act="del" data-id="' + r.id + '">删除</button></td></tr>';
        }).join('');
      }
      historyBatch.reset();
      renderPagination(res);
    }).catch(e => App.toast(e.message, true));
  }

  function renderPagination(res) {
    const wrap = document.getElementById('swimPagination');
    if (res.pages <= 1) { wrap.innerHTML = ''; return; }
    let html = '<div class="pagination"><span>共 ' + res.total + ' 条 · 每页 ' + res.page_size + ' 条</span>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page - 1) + '" ' + (res.page <= 1 ? 'disabled' : '') + '>上一页</button>';
    for (let p = 1; p <= res.pages; p++) html += '<button class="btn btn-sm ' + (p === res.page ? 'active' : '') + '" data-pg="' + p + '">' + p + '</button>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page + 1) + '" ' + (res.page >= res.pages ? 'disabled' : '') + '>下一页</button></div>';
    wrap.innerHTML = html;
  }

  /* ---------- 弹窗：入口即定状态（无弹窗内切换） ---------- */
  function applyFormMode(mode) {
    formMode = mode;
    const f = document.getElementById('formSwim');
    f.elements.distance_m.required = true;                  // 计划/记录都需要距离
    f.elements.duration_min.required = false;               // 分/秒合计由提交与后端共同校验
    f.elements.duration_sec.required = false;
    f.elements.main_stroke.required = false;                 // 主泳姿均非必填
    // 计划态隐藏：平均心率 / 总划水 / 趟数 / 平均划频 / 活动卡路里
    document.querySelectorAll('#formSwim .only-record').forEach(function (el) {
      el.style.display = mode === 'planned' ? 'none' : '';
    });
    document.getElementById('modalSwimDesc').textContent = mode === 'planned'
      ? '计划 = 目标距离（必填）；目标时长（分 + 秒）、主泳姿、练习计划选填，完成后可一键「去记录」补全实测。'
      : '时长按分钟 + 秒填写，落库自动换算为秒；配速按距离与总时长自动计算；练习计划支持多行。';
  }

  function openForm(row, mode, dateOverride) {
    editingId = row ? row.id : null;
    editingRow = row || null;
    editingWasRecorded = row ? row.status === 'recorded' : false;
    const m = mode || (row && row.status) || 'recorded';
    document.getElementById('modalSwimTitle').textContent = row
      ? (m === 'planned' ? '编辑游泳计划' : '编辑游泳记录')
      : (m === 'planned' ? '新建游泳计划' : '新增游泳记录');
    const form = document.getElementById('formSwim');
    form.reset();
    form.date.value = row ? row.date : (dateOverride || viewDate);
    form.date.max = '';
    applyFormMode(m);
    if (row) {
      form.elements.remark.value = row.remark || '';
      form.elements.practice_plan.value = row.practice_plan || '';
      form.elements.distance_m.value = row.distance_m != null ? row.distance_m : '';
      form.elements.duration_min.value = row.duration_s != null ? Math.floor(row.duration_s / 60) : '';
      form.elements.duration_sec.value = row.duration_s != null ? row.duration_s % 60 : '';
      form.elements.main_stroke.value = row.main_stroke || '';
      form.elements.avg_heart_rate.value = row.avg_heart_rate != null ? row.avg_heart_rate : '';
      form.elements.max_heart_rate.value = row.max_heart_rate != null ? row.max_heart_rate : '';
      form.elements.total_strokes.value = row.total_strokes != null ? row.total_strokes : '';
      form.elements.laps.value = row.laps != null ? row.laps : '';
      form.elements.calories.value = row.calories != null ? row.calories : '';
      form.elements.avg_stroke_rate.value = row.avg_stroke_rate != null ? row.avg_stroke_rate : '';
    }
    // 编辑「记录态」时：编辑弹窗内联展示心得区块（即使没填也显示）；计划态隐藏
    const noteSec = document.getElementById('swimEditNoteSection');
    const showNoteSec = !!row && m === 'recorded';
    noteSec.style.display = showNoteSec ? '' : 'none';
    editNoteStars = null;
    if (showNoteSec) {
      const n = row.note || {};
      document.getElementById('swimEditStrokeInsight').value = n.stroke_insight || '';
      document.getElementById('swimEditOther').value = n.notes || '';
      const box = document.getElementById('swimEditStars');
      box.innerHTML = App.starWidgetHtml(n.rating || 0);
      editNoteStars = App.bindStars(box, n.rating || 0);
    }
    App.openModal('modalSwim');
  }

  document.getElementById('btnAddSwim').addEventListener('click', function () { openForm(null, 'recorded', defaultNewDate); });
  document.getElementById('btnAddSwimPlan').addEventListener('click', function () { openForm(null, 'planned', defaultNewDate); });

  document.getElementById('swimBody').addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-act]');
    if (!btn) return;
    const id = parseInt(btn.dataset.id, 10);
    if (btn.dataset.act === 'view') {
      App.openDetail('swim', JSON.parse(btn.dataset.row));
      return;
    }
    if (btn.dataset.act === 'del') {
      App.confirmDialog({ title: '删除游泳数据', message: '确定删除这条游泳数据吗？删除后不可恢复。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/swim-records/' + id, { method: 'DELETE' })
            .then(function () { App.toast('已删除'); setTimeout(function () { location.reload(); }, 400); })
            .catch(err => App.toast(err.message, true));
        });
    } else {
      const row = JSON.parse(btn.dataset.row);
      openForm(row, row.status === 'planned' ? 'planned' : 'recorded');
    }
  });

  document.getElementById('swimPagination').addEventListener('click', function (e) {
    const b = e.target.closest('button[data-pg]');
    if (b && !b.disabled) load(parseInt(b.dataset.pg, 10));
  });

  document.getElementById('formSwim').addEventListener('submit', function (e) {
    e.preventDefault();
    const form = e.target;
    const planned = formMode === 'planned';
    const minRaw = String(form.elements.duration_min.value || '').trim();
    const secRaw = String(form.elements.duration_sec.value || '').trim();
    const durationMin = minRaw !== '' ? parseInt(minRaw, 10) : null;
    const durationSec = secRaw !== '' ? parseInt(secRaw, 10) : null;
    if (durationMin != null && (isNaN(durationMin) || durationMin < 0)) { App.toast('分钟需为不小于 0 的整数', true); return; }
    if (durationSec != null && (isNaN(durationSec) || durationSec < 0 || durationSec > 59)) { App.toast('秒需为 0~59 的整数', true); return; }
    const totalDuration = (durationMin || 0) * 60 + (durationSec || 0);
    if (!planned && totalDuration <= 0) { App.toast('记录态需填写时长（分/秒至少填一项）', true); return; }
    const payload = {
      date: form.date.value,
      status: planned ? 'planned' : 'recorded',
      distance_m: form.elements.distance_m.value !== '' ? parseInt(form.elements.distance_m.value, 10) : null,
      // 分 + 秒交给后端换算 duration_s（2026-12-05）
      duration_min: durationMin,
      duration_sec: durationSec,
      main_stroke: form.elements.main_stroke.value || null,
      remark: form.elements.remark.value.trim() || null,
      practice_plan: form.elements.practice_plan.value.trim() || null,
      avg_heart_rate: planned ? null : (form.elements.avg_heart_rate.value !== '' ? parseInt(form.elements.avg_heart_rate.value, 10) : null),
      max_heart_rate: planned ? null : (form.elements.max_heart_rate.value !== '' ? parseInt(form.elements.max_heart_rate.value, 10) : null),
      total_strokes: planned ? null : (form.elements.total_strokes.value !== '' ? parseInt(form.elements.total_strokes.value, 10) : null),
      laps: planned ? null : (form.elements.laps.value !== '' ? parseInt(form.elements.laps.value, 10) : null),
      calories: planned ? null : (form.elements.calories.value !== '' ? parseFloat(form.elements.calories.value) : null),
      avg_stroke_rate: planned ? null : (form.elements.avg_stroke_rate.value !== '' ? parseFloat(form.elements.avg_stroke_rate.value) : null),
      // 起止时间保留历史值、不再展示，避免编辑时把旧数据清空
      start_time: editingRow ? editingRow.start_time : null,
      end_time: editingRow ? editingRow.end_time : null,
    };
    const req = editingId
      ? App.api('/api/swim-records/' + editingId, { method: 'PUT', body: payload })
      : App.api('/api/swim-records', { method: 'POST', body: payload });
    req.then(function (saved) {
      App.closeModal('modalSwim');
      const freshRecorded = !planned && !editingWasRecorded;  // 新建记录 / 计划→记录：算一次训练完成
      // 记录态编辑与「去记录」（计划→记录）都会展示内联心得区块，必须一并保存，否则填了会被丢弃
      const inlineNote = !!editingId && !planned;
      const noteBody = {
        rating: (editNoteStars && editNoteStars() > 0) ? editNoteStars() : null,
        stroke_insight: (document.getElementById('swimEditStrokeInsight').value || '').trim() || null,
        notes: (document.getElementById('swimEditOther').value || '').trim() || null,
      };
      const noteHasContent = noteBody.rating != null || noteBody.stroke_insight || noteBody.notes;
      // 编辑已有记录：始终保存（允许清空）；计划→记录：仅有内容时保存
      const shouldSaveNote = inlineNote && (editingWasRecorded || noteHasContent);
      function after() {
        if (fromOv) location.href = '/overview?date=' + viewDate + '&mode=week';
        else location.reload();
      }
      function done(noteSaved) {
        if (freshRecorded && saved && saved.id) {
          App.toast('记录已保存');
          App.celebrate({
            showNote: !noteSaved,   // 内联心得已存下时不再重复弹写入入口
            onNote: function () { openSwimNote(saved.id, saved.note); },
            onClose: after,
          });
        } else {
          App.toast(planned ? '计划已保存' : '记录已保存');
          setTimeout(after, 400);
        }
      }
      if (!shouldSaveNote) { done(false); return; }
      App.api('/api/swim-records/' + editingId + '/note', { method: 'PUT', body: noteBody })
        .then(function () { done(true); })
        .catch(function (err) { App.toast('心得保存失败：' + err.message, true); done(false); });
    }).catch(err => App.toast(err.message, true));
  });

  /* ---------- 练后心得弹窗（2026-11） ---------- */
  function openSwimNote(recordId, existing) {
    noteTargetId = recordId;
    document.getElementById('swimNoteStrokeInsight').value = (existing && existing.stroke_insight) || '';
    document.getElementById('swimNoteOther').value = (existing && existing.notes) || '';
    const starBox = document.getElementById('swimNoteStars');
    starBox.innerHTML = App.starWidgetHtml(existing ? existing.rating : 0);
    starGetRating = App.bindStars(starBox, existing ? existing.rating || 0 : 0);
    App.openModal('modalSwimNote');
  }
  document.getElementById('formSwimNote').addEventListener('submit', function (e) {
    e.preventDefault();
    App.api('/api/swim-records/' + noteTargetId + '/note', {
      method: 'PUT',
      body: {
        rating: (starGetRating && starGetRating() > 0) ? starGetRating() : null,
        stroke_insight: document.getElementById('swimNoteStrokeInsight').value.trim() || null,
        notes: document.getElementById('swimNoteOther').value.trim() || null,
      },
    }).then(function () {
      App.closeModal('modalSwimNote');
      App.toast('心得已保存');
      setTimeout(function () { location.reload(); }, 400);
    }).catch(err => App.toast(err.message, true));
  });
  // 心得弹窗「取消」也要刷新：庆祝链路刚新建了记录，列表需要看到新行
  document.querySelector('#modalSwimNote [data-close]').addEventListener('click', function () {
    setTimeout(function () { location.reload(); }, 200);
  });

  document.querySelectorAll('[data-close]').forEach(function (el) {
    el.addEventListener('click', function () { App.closeModal(el.dataset.close); });
  });

  /* ---------- 导入（Excel / JSON / AI，2026-11-10 增加 AI） ---------- */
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
  let importCreated = 0;

  function resetImport() {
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
  }
  function openImport(mode) {
    resetImport();
    importMode = mode;
    importExcelPane.style.display = mode === 'excel' ? '' : 'none';
    importJsonPane.style.display = mode === 'json' ? '' : 'none';
    importAiPane.style.display = mode === 'ai' ? '' : 'none';
    App.openModal('modalImport');
  }
  importExcelBtn.addEventListener('click', function () { openImport('excel'); });
  importJsonBtn.addEventListener('click', function () { openImport('json'); });
  importAiBtn.addEventListener('click', function () { openImport('ai'); });

  aiImages.addEventListener('change', function () {
    const files = Array.from(aiImages.files || []);
    if (files.length > 3) { App.toast('最多选择 3 张图片', true); aiImages.value = ''; aiThumbs.innerHTML = ''; return; }
    const tooBig = files.find(function (f) { return f.size > 2 * 1024 * 1024; });
    if (tooBig) { App.toast('单张图片不能超过 2MB：' + tooBig.name, true); aiImages.value = ''; aiThumbs.innerHTML = ''; return; }
    aiThumbs.innerHTML = files.map(function (f) {
      return '<div class="ai-thumb"><img src="' + URL.createObjectURL(f) + '" alt=""></div>';
    }).join('');
  });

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

  function showImportResult(data) {
    const failed = data.failed || [];
    const isAi = !!data.ai;
    importCreated = data.imported || 0;
    let html = '<div class="summary">';
    if (!failed.length) {
      html += '<span class="ok">' + (isAi ? 'AI 识别并导入：' : '导入成功：') + importCreated + ' 条游泳记录已导入</span>';
    } else {
      html += '<span class="fail">' + (isAi ? 'AI 识别完成：' : '导入完成：') + importCreated + ' 条成功，' + failed.length + ' 行失败已跳过</span>';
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
        undoEndpoint: '/api/swim-records/batch-delete',
        onFallback: useJsonFallback,
        onUndone: function () { App.closeModal('modalImport'); setTimeout(function () { location.reload(); }, 200); },
      });
      if (importCreated > 0) App.toast('已导入 ' + importCreated + ' 条游泳记录');
      else if (failed.length) App.toast('识别结果未通过校验，未写入任何记录', true);
      else App.toast(data.message || '没有识别到可导入的记录', true);
      return;
    }

    if (!failed.length) {
      // 导入全部成功：弹庆祝；恰好 1 条 → 可顺手写心得；多条 → 只庆祝
      const ids = data.created_ids || [];
      App.toast('已导入 ' + importCreated + ' 条游泳记录');
      App.closeModal('modalImport');
      App.celebrate({
        showNote: importCreated === 1 && ids.length === 1,
        onNote: function () { openSwimNote(ids[0], null); },
        onClose: function () { location.reload(); },
      });
    } else {
      importSubmit.disabled = true;
      importSubmit.textContent = '开始导入';
      importCancel.style.display = 'none';
      importDone.style.display = '';
      if (importCreated > 0) App.toast('已导入 ' + importCreated + ' 条，另有 ' + failed.length + ' 行失败');
      else App.toast('导入失败 ' + failed.length + ' 行，请修正后重试', true);
    }
  }

  importForm.addEventListener('submit', function (e) {
    e.preventDefault();
    if (importMode === 'ai') {
      const text = aiPromptText.value.trim();
      const files = Array.from(aiImages.files || []);
      if (!text && !files.length) { App.toast('请先描述这次游泳，或选择至少一张图片', true); return; }
      const fd = new FormData();
      fd.append('prompt', text);
      files.forEach(function (f) { fd.append('images', f); });
      importSubmit.disabled = true;
      importSubmit.textContent = 'AI 识别中…';
      App.postMultipart('/api/swim-records/ai-import', fd)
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
      if (!body || !Array.isArray(body.records) || !body.records.length) { App.toast('需包含非空 records 数组', true); return; }
      importSubmit.disabled = true;
      importSubmit.textContent = '导入中…';
      App.api('/api/swim-records/import-json', { method: 'POST', body: body })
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
    App.postMultipart('/api/swim-records/import', fd)
      .then(function (data) { showImportResult(data); })
      .catch(function (err) {
        App.toast(err.message, true);
        importSubmit.disabled = false;
        importSubmit.textContent = '开始导入';
      });
  });

  importDone.addEventListener('click', function () {
    App.closeModal('modalImport');
    if (importCreated > 0) setTimeout(function () { location.reload(); }, 200);
  });

  /* ---------- 初始化：周视图常驻 + 当日详情 ---------- */
  loadWeek();
  loadDaily(viewDate);
  load(1);
  /* 从总览点日期格「＋ 计划」过来（?newplan=1）：自动弹出新建计划表单，日期已由 ?date= 带入 */
  if (qs.get('newplan') === '1') {
    openForm(null, 'planned');
    history.replaceState(null, '', location.pathname + '?date=' + viewDate);
  }
})();
