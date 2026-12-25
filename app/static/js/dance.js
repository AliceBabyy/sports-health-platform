/* 舞蹈记录页：当日视图 + 分页表格、舞种筛选、新增/编辑弹窗、Excel/JSON 导入
   2026-11-04 整改：起止时间（datetime）+ 舞蹈老师；时长自动由起止时间推导；聚合舞蹈档案卡片。 */
(function () {
  const App = window.App;
  let currentPage = 1, editingId = null, filterType = null, formMode = 'recorded';
  let editingWasRecorded = false;   // 打开编辑弹窗时原行是否已是记录态（决定保存后是否弹庆祝）
  let noteTargetId = null;          // 心得弹窗当前编辑的舞蹈记录 id
  let starGetRating = null, starGetVideo = null;  // 心得弹窗两个星级取值器
  let editNoteStars = null, editNoteVideo = null; // 编辑弹窗内心得星级取值器（编辑记录态才有）
  let durationManual = false;   // 用户是否手动改过运动时长（改过则不再自动覆盖）
  let viewDate = window.INIT_DATE || App.todayStr();
  let defaultNewDate = viewDate;   // 顶部「新建」默认日期 = 当前选中日
  let dailySeq = 0;                // 快速连续选日时只渲染最后一次请求
  const qs = new URLSearchParams(location.search);
  const fromOv = qs.get('fromov') === '1';
  const dailyWrap = document.getElementById('danceDaily');
  const mobileView = document.body.classList.contains('mobile-view');
  const historyBatch = App.bindBatchDelete('danceBody', 'danceSelectAll', 'danceBatchDelete', '/api/dance-records', () => load(currentPage));

  const STAR_TEXT = ['', '★', '★★', '★★★', '★★★★', '★★★★★'];

  function fmtDur(sec) { return sec != null ? App.fmtClock(sec) : '—'; }
  function statusTag(r) { return App.statusTag(r.status); }
  // ISO datetime → "HH:MM"
  function toTimeStr(iso) {
    if (!iso) return '';
    return iso.substring(11, 16);
  }
  // 行的时间区间展示
  function timeRange(r) {
    const s = toTimeStr(r.start_time), e = toTimeStr(r.end_time);
    if (s && e) return s + '–' + e;
    if (s) return s;
    return '—';
  }

  /* ---------- 当日视图（桌面表格 + 手机端卡片；手机端不再横向滚动） ---------- */
  function danceDailyActionButtons(r) {
    const rowAttr = 'data-row=\'' + JSON.stringify(r).replace(/'/g, "&#39;") + '\'';
    const del = '<button class="btn btn-sm btn-danger" data-daily="del" data-id="' + r.id + '">删除</button>';
    const edit = '<button class="btn btn-sm" data-daily="edit" data-id="' + r.id + '" ' + rowAttr + '>编辑</button>';
    if (r.status === 'planned') {
      return '<button class="btn btn-sm btn-primary" data-daily="todo" data-id="' + r.id + '" ' + rowAttr + '>去记录</button>' + edit + del;
    }
    return edit + del;
  }
  function danceDailyButtons(r) {
    return '<td class="row-actions">' + danceDailyActionButtons(r) + '</td>';
  }
  function danceMetric(label, value) {
    if (value == null || value === '') return '';
    return '<span class="di-metric"><span class="di-k">' + label + '</span><span class="di-v num">' + value + '</span></span>';
  }
  function danceDayCard(r) {
    const isPlan = r.status === 'planned';
    const title = '<span class="di-title is-text">' + App.escapeHtml(r.dance_type || (isPlan ? '舞蹈计划' : '舞蹈记录')) + '</span>';
    const stars = r.stars != null ? '<span class="di-stars" title="' + r.stars + ' 星">' + STAR_TEXT[r.stars] + '</span>' : '';
    let metrics = '';
    if (r.start_time) metrics += danceMetric('上课时间', timeRange(r));
    if (!isPlan) {
      if (r.duration_s != null) metrics += danceMetric('时长', fmtDur(r.duration_s));
      if (r.style) metrics += danceMetric('风格', App.escapeHtml(r.style));
      if (r.calories != null) metrics += danceMetric('热量', r.calories + ' kcal');
    }
    const notes = r.remark
      ? '<div class="di-notes"><div class="di-note"><span class="di-k">备注</span><div class="di-note-v di-note-remark">' + App.escapeHtml(r.remark) + '</div></div></div>'
      : '';
    return '<div class="daily-mcard dance-mcard">' +
      '<div class="di-head">' +
        '<div class="di-title-wrap">' + title + '</div>' + stars + '</div>' +
      (metrics ? '<div class="di-metrics">' + metrics + '</div>' : '') +
      notes +
      '<div class="di-actions">' + danceDailyActionButtons(r) + '</div>' +
      '</div>';
  }
  function starsHtml(r) {
    return r.stars != null ? '<span class="stars" title="' + r.stars + ' 星">' + STAR_TEXT[r.stars] + '</span>' : '—';
  }
  function loadDaily(day) {
    const target = day || viewDate;
    const seq = ++dailySeq;
    App.api('/api/dance-records/daily?date=' + target).then(function (res) {
      if (seq !== dailySeq) return;
      const plans = res.list.filter(r => r.status === 'planned');
      const records = res.list.filter(r => r.status !== 'planned');
      let html = '';
      if (!res.list.length) {
        html = '<div class="empty-state" style="padding:14px 0"><div class="icon">💃</div>这一天还没有舞蹈数据，可新建计划或记录。</div>';
      } else {
        if (plans.length) {
          html += '<div class="daily-block"><div class="daily-block-title">计划 <span class="num">' + plans.length + '</span></div>' +
            '<div class="table-wrap daily-tables"><table class="tbl"><thead><tr><th>舞种</th><th>星级</th><th>上课时间</th><th>备注</th><th></th></tr></thead><tbody>' +
            plans.map(function (r) {
              return '<tr>' +
                '<td>' + App.escapeHtml(r.dance_type || '舞蹈计划') + '</td>' +
                '<td>' + starsHtml(r) + '</td>' +
                '<td class="num">' + (r.start_time ? timeRange(r) : '—') + '</td>' +
                '<td class="cell-remark">' + (r.remark ? '<span class="row-remark">' + App.escapeHtml(r.remark) + '</span>' : '—') + '</td>' +
                danceDailyButtons(r) + '</tr>';
            }).join('') + '</tbody></table></div>' +
            (mobileView ? '<div class="daily-mcards dance-mcards">' + plans.map(danceDayCard).join('') + '</div>' : '') + '</div>';
        }
        if (records.length) {
          html += '<div class="daily-block"><div class="daily-block-title">记录 <span class="num">' + records.length + '</span></div>' +
            '<div class="table-wrap daily-tables"><table class="tbl"><thead><tr><th>舞种</th><th>星级</th><th>上课时间</th><th class="num">时长</th><th>风格</th><th class="num">热量</th><th>备注</th><th></th></tr></thead><tbody>' +
            records.map(function (r) {
              return '<tr>' +
                '<td>' + App.escapeHtml(r.dance_type || '—') + '</td>' +
                '<td>' + starsHtml(r) + '</td>' +
                '<td class="num">' + timeRange(r) + '</td>' +
                '<td class="num">' + fmtDur(r.duration_s) + '</td>' +
                '<td>' + App.escapeHtml(r.style || '—') + '</td>' +
                '<td class="num">' + (r.calories != null ? r.calories + ' kcal' : '—') + '</td>' +
                '<td class="cell-remark">' + (r.remark ? '<span class="row-remark">' + App.escapeHtml(r.remark) + '</span>' : '—') + '</td>' +
                danceDailyButtons(r) + '</tr>';
            }).join('') + '</tbody></table></div>' +
            (mobileView ? '<div class="daily-mcards dance-mcards">' + records.map(danceDayCard).join('') + '</div>' : '') + '</div>';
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
      App.confirmDialog({ title: '删除', message: '确定删除这条舞蹈数据？删除后不可恢复。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/dance-records/' + id, { method: 'DELETE' })
            .then(function () { App.toast('已删除'); setTimeout(function () { location.reload(); }, 400); })
            .catch(err => App.toast(err.message, true));
        });
      return;
    }
    const row = JSON.parse(btn.dataset.row);
    if (btn.dataset.daily === 'todo') openForm(row, 'recorded');
    else openForm(row, row.status === 'planned' ? 'planned' : 'recorded');
  });

  /* ---------- 周视图（2026-12-05）：ISO 周七日条带，每条计划/记录点开编辑 ---------- */
  const weekWrap = document.getElementById('weekPanel');
  let weekData = null;

  function weekItemInfo(r) {
    const recorded = r.status === 'recorded';
    let main = (r.dance_type || '舞蹈') + (r.stars != null ? ' ★' + r.stars : '');
    let meta = '';
    if (r.start_time || r.end_time) meta = timeRange(r);
    if (recorded && r.duration_s) meta += (meta ? ' · ' : '') + Math.round(r.duration_s / 60) + ' 分';
    else if (!recorded && !meta) meta = '计划';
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
    App.api('/api/dance-records/week?date=' + viewDate).then(function (res) {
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

  /* ---------- 全部记录分页表格 ---------- */
  function load(page) {
    currentPage = page || 1;
    let url = '/api/dance-records?page=' + currentPage + '&page_size=10';
    if (filterType) url += '&dance_type=' + encodeURIComponent(filterType);
    App.api(url).then(function (res) {
      if (!res.list.length && res.page > 1 && res.total > 0) { load(res.page - 1); return; }
      const tbody = document.getElementById('danceBody');
      if (!res.list.length) {
        tbody.innerHTML = '<tr><td colspan="12"><div class="empty-state"><div class="icon">💃</div>暂无舞蹈数据，点击右上角「新增记录 / 新建计划」开始</div></td></tr>';
      } else {
        tbody.innerHTML = res.list.map(function (r) {
          return '<tr>' +
            '<td class="num cell-lead"><input type="checkbox" class="batch-row" value="' + r.id + '" aria-label="选择舞蹈记录">' + r.date + '</td>' +
            '<td data-label="类型">' + statusTag(r) + '</td>' +
            '<td class="num" data-label="上课时间">' + timeRange(r) + '</td>' +
            '<td data-label="舞种">' + App.escapeHtml(r.dance_type || '—') + '</td>' +
            '<td data-label="老师">' + App.escapeHtml(r.teacher || '—') + '</td>' +
            '<td class="stars" data-label="星级" title="' + (r.stars != null ? r.stars : 0) + ' 星">' + (r.stars != null ? STAR_TEXT[r.stars] : '—') + '</td>' +
            '<td data-label="风格">' + App.escapeHtml(r.style || '—') + '</td>' +
            '<td class="num" data-label="时长">' + fmtDur(r.duration_s) + '</td>' +
            '<td class="num" data-label="平均心率">' + (r.avg_heart_rate != null ? r.avg_heart_rate : '—') + '</td>' +
            '<td class="num" data-label="最大心率">' + (r.max_heart_rate != null ? r.max_heart_rate : '—') + '</td>' +
            '<td class="num" data-label="卡路里">' + (r.calories != null ? r.calories + ' kcal' : '—') + '</td>' +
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
    const wrap = document.getElementById('dancePagination');
    if (res.pages <= 1) { wrap.innerHTML = ''; return; }
    let html = '<div class="pagination"><span>共 ' + res.total + ' 条 · 每页 ' + res.page_size + ' 条</span>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page - 1) + '" ' + (res.page <= 1 ? 'disabled' : '') + '>上一页</button>';
    for (let p = 1; p <= res.pages; p++) html += '<button class="btn btn-sm ' + (p === res.page ? 'active' : '') + '" data-pg="' + p + '">' + p + '</button>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page + 1) + '" ' + (res.page >= res.pages ? 'disabled' : '') + '>下一页</button></div>';
    wrap.innerHTML = html;
  }

  function renderFilters(types) {
    const wrap = document.getElementById('danceFilters');
    const chips = types.map(t => '<span class="chip" data-type="' + App.escapeHtml(t[0]) + '">' + App.escapeHtml(t[0]) + '</span>').join('');
    wrap.innerHTML = '<span class="chip ' + (filterType === null ? 'active' : '') + '" data-type="">全部</span>' + chips;
  }

  /* ---------- 弹窗 ---------- */
  function applyFormMode(mode) {
    formMode = mode;
    const f = document.getElementById('formDance');
    f.elements.dance_type.required = true;
    f.elements.stars.required = true;
    document.body.classList.toggle('dance-mode-recorded', mode === 'recorded');
    document.getElementById('modalDanceDesc').textContent = mode === 'planned'
      ? '计划 = 日期/上课时间/舞种/星级/老师/备注，完成后可一键「去记录」补全实测数据。'
      : '记下这节课的舞种、老师与强度，星级用于自评完成度。';
  }

  // 起止时间变化 → 自动计算运动时长（分钟），用户手动改过则不覆盖
  function autoCalcDuration() {
    if (durationManual) return;
    const f = document.getElementById('formDance');
    const s = f.elements.start_tm.value, e = f.elements.end_tm.value;
    if (s && e) {
      const [sh, sm] = s.split(':').map(Number);
      const [eh, em] = e.split(':').map(Number);
      const diffMin = (eh * 60 + em) - (sh * 60 + sm);
      if (diffMin > 0) f.elements.duration_min.value = Math.round(diffMin * 10) / 10;
    }
  }

  function openForm(row, mode, dateOverride) {
    editingId = row ? row.id : null;
    editingWasRecorded = row ? row.status === 'recorded' : false;
    const m = mode || (row && row.status) || 'recorded';
    document.getElementById('modalDanceTitle').textContent = row
      ? (m === 'planned' ? '编辑舞蹈计划' : '编辑舞蹈记录')
      : (m === 'planned' ? '新建舞蹈计划' : '新增舞蹈记录');
    const form = document.getElementById('formDance');
    form.reset();
    durationManual = false;
    form.date.value = row ? row.date : (dateOverride || viewDate);
    applyFormMode(m);
    if (row) {
      form.elements.remark.value = row.remark || '';
      form.elements.dance_type.value = row.dance_type || '';
      form.elements.stars.value = row.stars != null ? row.stars : 4;
      form.elements.teacher.value = row.teacher || '';
      form.elements.style.value = row.style || '';
      form.elements.start_tm.value = toTimeStr(row.start_time);
      form.elements.end_tm.value = toTimeStr(row.end_time);
      form.elements.duration_min.value = row.duration_s != null ? row.duration_s / 60 : '';
      form.elements.avg_heart_rate.value = row.avg_heart_rate != null ? row.avg_heart_rate : '';
      form.elements.max_heart_rate.value = row.max_heart_rate != null ? row.max_heart_rate : '';
      form.elements.calories.value = row.calories != null ? row.calories : '';
    }
    // 编辑「记录态」时：编辑弹窗内联展示心得区块（即使没填也显示）；计划态隐藏
    const noteSec = document.getElementById('danceEditNoteSection');
    const showNoteSec = !!row && m === 'recorded';
    noteSec.style.display = showNoteSec ? '' : 'none';
    editNoteStars = null; editNoteVideo = null;
    if (showNoteSec) {
      const n = row.note || {};
      document.getElementById('danceEditInsight').value = n.notes || '';
      const sb = document.getElementById('danceEditStars');
      const vb = document.getElementById('danceEditVideo');
      sb.innerHTML = App.starWidgetHtml(n.rating || 0);
      vb.innerHTML = App.starWidgetHtml(n.video_effect || 0);
      editNoteStars = App.bindStars(sb, n.rating || 0);
      editNoteVideo = App.bindStars(vb, n.video_effect || 0);
    }
    App.openModal('modalDance');
  }

  document.getElementById('btnAddDance').addEventListener('click', function () { openForm(null, 'recorded', defaultNewDate); });
  document.getElementById('btnAddDancePlan').addEventListener('click', function () { openForm(null, 'planned', defaultNewDate); });

  // 起止时间联动自动算时长
  document.getElementById('formDance').elements.start_tm.addEventListener('change', autoCalcDuration);
  document.getElementById('formDance').elements.end_tm.addEventListener('change', autoCalcDuration);
  document.getElementById('formDance').elements.duration_min.addEventListener('input', function () {
    durationManual = this.value !== '';
  });

  document.getElementById('danceFilters').addEventListener('click', function (e) {
    const c = e.target.closest('.chip');
    if (!c) return;
    filterType = c.dataset.type || null;
    Array.prototype.forEach.call(this.children, el => el.classList.remove('active'));
    c.classList.add('active');
    load(1);
  });

  document.getElementById('danceBody').addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-act]');
    if (!btn) return;
    const id = parseInt(btn.dataset.id, 10);
    if (btn.dataset.act === 'view') {
      App.openDetail('dance', JSON.parse(btn.dataset.row));
      return;
    }
    if (btn.dataset.act === 'del') {
      App.confirmDialog({ title: '删除舞蹈数据', message: '确定删除这条舞蹈数据吗？删除后不可恢复。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/dance-records/' + id, { method: 'DELETE' })
            .then(function () { App.toast('已删除'); setTimeout(function () { location.reload(); }, 400); })
            .catch(err => App.toast(err.message, true));
        });
    } else {
      const row = JSON.parse(btn.dataset.row);
      openForm(row, row.status === 'planned' ? 'planned' : 'recorded');
    }
  });

  document.getElementById('dancePagination').addEventListener('click', function (e) {
    const b = e.target.closest('button[data-pg]');
    if (b && !b.disabled) load(parseInt(b.dataset.pg, 10));
  });

  document.getElementById('formDance').addEventListener('submit', function (e) {
    e.preventDefault();
    const form = e.target;
    const planned = formMode === 'planned';
    const dateStr = form.date.value;
    const sTm = form.elements.start_tm.value;
    const eTm = form.elements.end_tm.value;
    const payload = {
      date: dateStr,
      start_time: (dateStr && sTm) ? (dateStr + 'T' + sTm + ':00') : null,
      end_time: (dateStr && eTm) ? (dateStr + 'T' + eTm + ':00') : null,
      status: planned ? 'planned' : 'recorded',
      dance_type: form.elements.dance_type.value.trim() || null,
      stars: form.elements.stars.value !== '' ? parseInt(form.elements.stars.value, 10) : null,
      teacher: form.elements.teacher.value.trim() || null,
      remark: form.elements.remark.value.trim() || null,
      style: planned ? null : (form.elements.style.value.trim() || null),
      duration_s: form.elements.duration_min.value !== '' ? Math.round(parseFloat(form.elements.duration_min.value) * 60) : null,
      avg_heart_rate: planned ? null : (form.elements.avg_heart_rate.value !== '' ? parseInt(form.elements.avg_heart_rate.value, 10) : null),
      max_heart_rate: planned ? null : (form.elements.max_heart_rate.value !== '' ? parseInt(form.elements.max_heart_rate.value, 10) : null),
      calories: planned ? null : (form.elements.calories.value !== '' ? parseFloat(form.elements.calories.value) : null),
    };
    const req = editingId
      ? App.api('/api/dance-records/' + editingId, { method: 'PUT', body: payload })
      : App.api('/api/dance-records', { method: 'POST', body: payload });
    req.then(function (saved) {
      App.closeModal('modalDance');
      const freshRecorded = !planned && !editingWasRecorded;  // 新建记录 / 计划→记录：算一次训练完成
      // 记录态编辑与「去记录」（计划→记录）都会展示内联心得区块，必须一并保存，否则填了会被丢弃
      const inlineNote = !!editingId && !planned;
      const noteBody = {
        rating: (editNoteStars && editNoteStars() > 0) ? editNoteStars() : null,
        video_effect: (editNoteVideo && editNoteVideo() > 0) ? editNoteVideo() : null,
        notes: (document.getElementById('danceEditInsight').value || '').trim() || null,
      };
      const noteHasContent = noteBody.rating != null || noteBody.video_effect != null || noteBody.notes;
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
            onNote: function () { openDanceNote(saved.id, saved.note); },
            onClose: after,
          });
        } else {
          App.toast(planned ? '计划已保存' : '记录已保存');
          setTimeout(after, 400);
        }
      }
      if (!shouldSaveNote) { done(false); return; }
      App.api('/api/dance-records/' + editingId + '/note', { method: 'PUT', body: noteBody })
        .then(function () { done(true); })
        .catch(function (err) { App.toast('心得保存失败：' + err.message, true); done(false); });
    }).catch(err => App.toast(err.message, true));
  });

  /* ---------- 练后心得弹窗（2026-11） ---------- */
  function openDanceNote(recordId, existing) {
    noteTargetId = recordId;
    document.getElementById('danceNoteInsight').value = (existing && existing.notes) || '';
    const starBox = document.getElementById('danceNoteStars');
    const videoBox = document.getElementById('danceNoteVideo');
    starBox.innerHTML = App.starWidgetHtml(existing ? existing.rating : 0);
    videoBox.innerHTML = App.starWidgetHtml(existing ? existing.video_effect : 0);
    starGetRating = App.bindStars(starBox, existing ? existing.rating || 0 : 0);
    starGetVideo = App.bindStars(videoBox, existing ? existing.video_effect || 0 : 0);
    App.openModal('modalDanceNote');
  }
  document.getElementById('formDanceNote').addEventListener('submit', function (e) {
    e.preventDefault();
    App.api('/api/dance-records/' + noteTargetId + '/note', {
      method: 'PUT',
      body: {
        rating: (starGetRating && starGetRating() > 0) ? starGetRating() : null,
        video_effect: (starGetVideo && starGetVideo() > 0) ? starGetVideo() : null,
        notes: document.getElementById('danceNoteInsight').value.trim() || null,
      },
    }).then(function () {
      App.closeModal('modalDanceNote');
      App.toast('心得已保存');
      setTimeout(function () { location.reload(); }, 400);
    }).catch(err => App.toast(err.message, true));
  });
  // 心得弹窗「取消」也要刷新：庆祝链路刚新建了记录，列表需要看到新行
  document.querySelector('#modalDanceNote [data-close]').addEventListener('click', function () {
    setTimeout(function () { location.reload(); }, 200);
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

  importForm.addEventListener('submit', function (e) {
    e.preventDefault();
    if (importMode === 'ai') {
      const text = aiPromptText.value.trim();
      const files = Array.from(aiImages.files || []);
      if (!text && !files.length) { App.toast('请先描述这次上课，或选择至少一张图片', true); return; }
      const fd = new FormData();
      fd.append('prompt', text);
      files.forEach(function (f) { fd.append('images', f); });
      importSubmit.disabled = true;
      importSubmit.textContent = 'AI 识别中…';
      App.postMultipart('/api/dance-records/ai-import', fd)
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
      catch (err) { App.toast('JSON 格式错误：' + err.message, true); return; }
      importSubmit.disabled = true;
      importSubmit.textContent = '导入中…';
      App.api('/api/dance-records/import-json', { method: 'POST', body: body })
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
    App.postMultipart('/api/dance-records/import', fd)
      .then(function (data) { showImportResult(data); })
      .catch(function (err) {
        App.toast(err.message, true);
        importSubmit.disabled = false;
        importSubmit.textContent = '开始导入';
      });
  });

  function showImportResult(data) {
    importCreated = data.imported || 0;
    const failed = data.failed || [];
    const isAi = !!data.ai;
    const ok = importCreated > 0;
    let html = '';
    if (ok && !failed.length) {
      html += '<div class="ok">' + (isAi ? 'AI 识别并导入：' : '导入成功：') + importCreated + ' 条舞蹈记录已导入</div>';
    } else {
      html += '<div class="fail">' + (isAi ? 'AI 识别完成：' : '导入完成：') + importCreated + ' 条成功，' + failed.length + ' 行失败已跳过</div>';
    }
    if (failed.length) {
      html += '<ul class="fail-list">';
      failed.slice(0, 50).forEach(function (f) {
        html += '<li>第 ' + f.row + ' 行 · ' + App.escapeHtml(f.column || '') + '：' + App.escapeHtml(f.reason || '') + '</li>';
      });
      if (failed.length > 50) html += '<li>…其余 ' + (failed.length - 50) + ' 条省略</li>';
      html += '</ul>';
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
        undoEndpoint: '/api/dance-records/batch-delete',
        onFallback: useJsonFallback,
        onUndone: function () { App.closeModal('modalImport'); setTimeout(function () { location.reload(); }, 200); },
      });
      if (ok) App.toast('已导入 ' + importCreated + ' 条记录');
      else if (failed.length) App.toast('识别结果未通过校验，未写入任何记录', true);
      else App.toast(data.message || '没有识别到可导入的记录', true);
      return;
    }

    if (ok && !failed.length) {
      // 导入全部成功：弹庆祝；恰好 1 条 → 可顺手写心得；多条 → 只庆祝
      const ids = data.created_ids || [];
      App.toast('已导入 ' + importCreated + ' 条记录');
      App.closeModal('modalImport');
      App.celebrate({
        showNote: importCreated === 1 && ids.length === 1,
        onNote: function () { openDanceNote(ids[0], null); },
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

  importDone.addEventListener('click', function () {
    App.closeModal('modalImport');
    if (importCreated > 0) setTimeout(function () { location.reload(); }, 200);
  });

  document.querySelectorAll('[data-close]').forEach(function (el) {
    el.addEventListener('click', function () { App.closeModal(el.dataset.close); });
  });

  /* ---------- 初始化：周视图常驻 + 当日详情 ---------- */
  fetch('/api/dance-records/stats').then(r => r.json()).then(function (s) {
    renderFilters(s.dance_types || []);
  }).catch(function () {});
  loadWeek();
  loadDaily(viewDate);
  load(1);
  if (qs.get('newplan') === '1') {
    openForm(null, 'planned');
    history.replaceState(null, '', location.pathname + '?date=' + viewDate);
  }
})();
