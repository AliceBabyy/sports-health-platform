/* 运动训练/计划 总览页：日/周/月三视图（2026-11）。
   数据源：GET /api/overview?granularity=day|week|month&date=；单日详情 GET /api/overview/day?date=。
   2026-11-03 布局：日=训练计划卡(顶)→三运动卡→当日运动情况(底)；周/月=每日卡(最上)→运动情况卡(次数+时长+每日时长图)。
   月图表粒度：按月内每日（labels=日号）。
   2026-11-08 周期切换：顶部 ‹ › 按视图步进（日±1天 / 周±7天 / 月±1月，跨月夹日号），
   标签显示当前区间，非当期显示「回到今天」；周每日卡周几旁加灰色「月/日」。 */
(function () {
  const App = window.App;
  // 「今天」以浏览器本地日期为准：服务端 app.state.today 在启动时固定，服务长时间不重启会过期
  const todayStr = App.todayStr() || window.INIT_TODAY;
  const qs = new URLSearchParams(location.search);
  const state = {
    mode: ['day', 'week', 'month'].indexOf(qs.get('mode')) >= 0 ? qs.get('mode') : 'week',
    anchor: qs.get('date') || todayStr,   // ?date= 指定锚定日（总览跳回时定位到添加计划的那天）
    pickDay: null,
    charts: {},
    openDay: null,     // 弹窗当前日期（保存 remark 后刷新用）
    detail: null,      // 弹窗当前 detail 快照（保存 remark 回传完整 body 用）
    item: null,        // 单条详情弹窗当前对象 {sport, id, day, row}
  };

  const SPORT_META = {
    fitness: { label: '健身', cls: 'fit', kind: 'training', url: '/training', api: '/api/training' },
    swim: { label: '游泳', cls: 'swim', kind: 'swim', url: '/swim', api: '/api/swim-records' },
    dance: { label: '舞蹈', cls: 'dance', kind: 'dance', url: '/dance', api: '/api/dance-records' },
  };
  const WEEKDAY_CN = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  // 单一来源：运行时从 tokens.css 读 --ov-*（改令牌即生效）；fallback 仅防 CSS 未加载导致图表无色
  const COLORS = {
    fitness: App.cssVar('--ov-fit', '#6b7280'),
    swim: App.cssVar('--ov-swim', '#3d8fd1'),
    dance: App.cssVar('--ov-dance', '#e8558c'),
  };

  function fmtClock(sec) {
    sec = Math.max(0, Math.round(sec || 0));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h ? h + ':' + String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0')
      : m + ':' + String(s).padStart(2, '0');
  }
  function esc(s) { return App.escapeHtml(s); }
  function weekdayOf(iso) {
    const d = new Date(iso + 'T00:00:00');
    return WEEKDAY_CN[d.getDay() === 0 ? 6 : d.getDay() - 1];
  }

  /* ---------- 周期切换（2026-11-08）：日=前后天、周=前后周、月=前后月 ---------- */
  function pad2(n) { return String(n).padStart(2, '0'); }
  function isoOf(d) { return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); }
  function mdText(iso) { return Number(iso.slice(5, 7)) + '月' + Number(iso.slice(8, 10)) + '日'; }
  function mdShort(iso) { return Number(iso.slice(5, 7)) + '/' + Number(iso.slice(8, 10)); }
  const PERIOD_DAYS = { day: 1, week: 7 };

  /* 按当前视图步进锚点日：跨月时把日号夹到目标月最后一天（1/31 → 2/28） */
  function stepAnchor(iso, step) {
    const d = new Date(iso + 'T00:00:00');
    if (state.mode === 'month') {
      const first = new Date(d.getFullYear(), d.getMonth() + step, 1);
      const lastDay = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
      first.setDate(Math.min(d.getDate(), lastDay));
      return isoOf(first);
    }
    d.setDate(d.getDate() + PERIOD_DAYS[state.mode] * step);
    return isoOf(d);
  }

  /* 顶部周期标签：日=某月某日 周X、周=起止区间、月=某年某月；并同步切换按钮提示与「回到今天」显隐 */
  function setPeriod(res) {
    const label = document.getElementById('ovDateLabel');
    const curYear = todayStr.slice(0, 4);
    if (state.mode === 'day') {
      label.textContent = (res.date.slice(0, 4) === curYear ? '' : res.date.slice(0, 4) + '年') +
        mdText(res.date) + ' ' + weekdayOf(res.date);
    } else if (state.mode === 'week') {
      const s = res.start, e = res.end;
      label.textContent = (s.slice(0, 4) === curYear ? '' : s.slice(0, 4) + '年') + mdText(s) + ' – ' +
        (e.slice(0, 4) === s.slice(0, 4) ? '' : e.slice(0, 4) + '年') + mdText(e);
    } else {
      label.textContent = res.date.slice(0, 4) + '年' + Number(res.date.slice(5, 7)) + '月';
    }
    const tip = { day: ['前一天', '后一天'], week: ['上一周', '下一周'], month: ['上个月', '下个月'] }[state.mode];
    document.querySelectorAll('#ovPeriodNav .dn-btn').forEach(function (b, i) {
      b.title = tip[i];
      b.setAttribute('aria-label', tip[i]);
    });
    document.getElementById('ovTodayBtn').hidden = (todayStr >= res.start && todayStr <= res.end);
  }

  /* ---------- 统计块（通用） ---------- */
  function summaryGridHtml(stats) {
    const per = stats.per_sport;
    return '<div class="sum-item"><div class="sum-label">运动次数</div><div class="sum-value num">' + stats.records +
      '<small> 次</small></div><div class="sum-sub">健身 ' + per.fitness.records + ' · 游泳 ' + per.swim.records + ' · 舞蹈 ' + per.dance.records + '</div></div>' +
      '<div class="sum-item"><div class="sum-label">运动时长</div><div class="sum-value num">' + stats.minutes +
      '<small> 分钟</small></div><div class="sum-sub">健身 ' + per.fitness.minutes + ' · 游泳 ' + per.swim.minutes + ' · 舞蹈 ' + per.dance.minutes + '</div></div>';
  }

  function dayPlanStatHtml(stats) {
    const per = stats.per_sport;
    return '<div class="stat-card"><div class="label">训练计划</div><div class="value num">' + stats.plans +
      '<small> 项</small></div><div class="sub">健身 ' + per.fitness.plans + ' · 游泳 ' + per.swim.plans + ' · 舞蹈 ' + per.dance.plans + '</div></div>';
  }

  /* 运动标签 chip（周/月共用）：每条计划/记录一个独立标签，点击打开该条详情弹窗；
     结构：.ov-chip > .oc-line(圆点+运动名+计/记+main) + .oc-remark（可无）；
     2026-12-24：健身 main 已改为「备注 · 时长」，不再单独重复渲染 oc-remark。 */
  function chipHtml(k, it, day) {
    const m = SPORT_META[k];
    const cls = it.status === 'recorded' ? 'rec' : 'plan';
    const rm = (it.remark && k !== 'fitness') ? '<em class="oc-remark">' + esc(it.remark) + '</em>' : '';
    return '<span class="ov-chip ' + m.cls + '" data-open-item="' + k + ':' + it.id + '" data-day="' + day + '" title="查看该条详情">' +
      '<span class="oc-line"><span class="oc-dot ' + cls + '"></span>' +
      '<span class="oc-main">' + m.label + it.tag + ' · ' + esc(it.main) + '</span></span>' + rm + '</span>';
  }

  /* ---------- 总览加载 ---------- */
  function load() {
    App.api('/api/overview?granularity=' + state.mode + '&date=' + state.anchor).then(function (res) {
      const views = { day: 'ovDayView', week: 'ovWeekView', month: 'ovMonthView' };
      Object.keys(views).forEach(v => document.getElementById(views[v]).style.display = v === state.mode ? '' : 'none');
      history.replaceState(null, '', '?mode=' + state.mode + '&date=' + state.anchor);
      setPeriod(res);
      if (state.mode === 'day') { renderDayCards(res); return; }
      if (state.mode === 'week') { renderWeek(res); return; }
      renderMonth(res);
    }).catch(e => App.toast(e.message, true));
  }

  /* ---------- 日视图：训练计划卡(顶) + 三运动当日卡 + 当日运动情况(底) ---------- */
  /* 单条计划/记录完整展示（日视图空间大，不再简略截断） */
  function dayItemHtml(k, e) {
    const rec = e.status === 'recorded';
    const cls = rec ? 'rec' : 'plan';
    const dot = '<span class="oi-dot ' + cls + '"></span>';
    if (k === 'fitness') {
      const title = rec ? '训练记录' : '训练计划';
      const exs = (e.items || []).map(function (it) {
        // 2026-12-24：一个动作可有多行负荷，多行用「 / 」连接
        const specs = (it.groups || []).map(function (g) {
          const w = g.weight_kg != null ? App.weightText(g.weight_kg) + App.weightUnitLabel() + ' × ' : '';
          const s = g.sets != null ? g.sets + '组 × ' : '';
          const r = g.reps != null ? (/^\d+$/.test(String(g.reps)) ? g.reps + '次' : g.reps) : '';
          return (w + s + r).replace(/ × $/, '');
        }).filter(Boolean);
        const spec = specs.join(' / ');
        return '<div class="oi-ex">' + esc(it.exercise_name) +
          (spec ? '<em class="oi-w">' + esc(spec) + '</em>' : '') +
          (it.remark ? '<span class="oi-ex-remark">' + esc(it.remark) + '</span>' : '') + '</div>';
      }).join('');
      let meta = e.total_sets + ' 组 · ' + App.fmtVolume(e.total_volume) + ' · ' + e.item_count + ' 动作';
      if (rec && e.duration_s) {
        meta += ' · ' + fmtClock(e.duration_s);
      } else if (rec && e.start_time && e.end_time) {
        meta += ' · ' + fmtClock((Date.parse(e.end_time) - Date.parse(e.start_time)) / 1000);
      }
      return '<div class="osc-item" data-open-item="' + k + ':' + e.id + '" data-day="' + (e.date || state.anchor) + '" title="查看该条详情">' +
        '<div class="oi-title">' + dot + esc(title) + '</div>' +
        '<div class="oi-exs">' + exs + '</div>' +
        '<div class="oi-meta">' + esc(meta) + '</div>' +
        (e.warm_up ? '<div class="oi-warmup">热身：' + esc(e.warm_up) + '</div>' : '') +
        (e.remark ? '<div class="oi-remark">' + esc(e.remark) + '</div>' : '') + '</div>';
    }
    if (k === 'swim') {
      const title = (rec ? '游泳记录' : '游泳计划') + ' · ' +
        (e.distance_m != null ? e.distance_m + ' m' : '—') +
        (rec && e.duration_s ? ' · ' + fmtClock(e.duration_s) : '');
      let meta = rec ? '' : (e.main_stroke_label || '');
      if (rec) {
        if (e.pace != null) meta += '配速 ' + e.pace + ' min/100m · ';
        if (e.main_stroke_label) meta += e.main_stroke_label + ' · ';
        if (e.calories != null) meta += e.calories + ' kcal · ';
        if (e.avg_heart_rate != null) meta += '心率 ' + e.avg_heart_rate + ' · ';
        meta = meta.replace(/ · $/, '');
      }
      return '<div class="osc-item" data-open-item="' + k + ':' + e.id + '" data-day="' + (e.date || state.anchor) + '" title="查看该条详情">' +
        '<div class="oi-title">' + dot + esc(title) + '</div>' +
        (meta ? '<div class="oi-meta">' + esc(meta) + '</div>' : '') +
        (e.practice_plan ? '<div class="oi-plan">练习计划：' + esc(App.previewText(e.practice_plan, 15)) + '</div>' : '') +
        (e.remark ? '<div class="oi-remark">' + esc(e.remark) + '</div>' : '') + '</div>';
    }
    const title = (rec ? '舞蹈记录' : '舞蹈计划') + ' · ' + (e.dance_type || '舞蹈') +
      ' ★' + (e.stars != null ? e.stars : '—') + (rec && e.duration_s ? ' · ' + fmtClock(e.duration_s) : '');
    let meta = e.style || '';
    if (rec) {
      if (e.calories != null) meta += (meta ? ' · ' : '') + e.calories + ' kcal';
      if (e.max_heart_rate != null) meta += (meta ? ' · ' : '') + '心率 ' + e.max_heart_rate;
    }
    return '<div class="osc-item" data-open-item="' + k + ':' + e.id + '" data-day="' + (e.date || state.anchor) + '" title="查看该条详情">' +
      '<div class="oi-title">' + dot + esc(title) + '</div>' +
      (meta ? '<div class="oi-meta">' + esc(meta) + '</div>' : '') +
      (e.remark ? '<div class="oi-remark">' + esc(e.remark) + '</div>' : '') + '</div>';
  }

  function renderDayCards(res) {
    document.getElementById('ovDayStats').innerHTML = dayPlanStatHtml(res.stats);
    document.getElementById('ovDaySummaryGrid').innerHTML = summaryGridHtml(res.stats);
    App.api('/api/overview/day?date=' + state.anchor).then(function (detail) {
      const wrap = document.getElementById('ovDayCards');
      wrap.innerHTML = ['fitness', 'swim', 'dance'].map(function (k) {
        const m = SPORT_META[k];
        const c = res.days[0].sports[k];
        const entries = detail[k] || [];
        const listHtml = entries.length
          ? entries.map(function (e) { return dayItemHtml(k, e); }).join('')
          : '<div class="osc-empty">当日无' + m.label + '数据</div>';
        return '<div class="card ov-sport-card">' +
          '<div class="osc-head"><span class="osc-rail ' + m.cls + '"></span>' +
          '<span class="osc-title">' + m.label + '</span>' +
          '<button type="button" class="btn btn-sm osc-newplan" data-newplan="' + k + '" title="为这一天新建' + m.label + '计划">＋ 计划</button>' +
          '<span class="osc-count num">记录 ' + c.records + ' · 计划 ' + c.plans + '</span></div>' +
          '<div class="osc-list">' + listHtml + '</div></div>';
      }).join('');
    }).catch(e => App.toast(e.message, true));
  }

  /* ---------- 周视图：本周每日运动条带（最上）+ 本周运动情况（次数/时长 + 每日时长图） ---------- */
  function renderWeek(res) {
    const strip = document.getElementById('ovWeekStrip');
    const todayIdx = res.days.findIndex(d => d.date === todayStr);
    strip.innerHTML = res.days.map(function (d, i) {
      const wd = weekdayOf(d.date);
      const marks = [];
      ['fitness', 'swim', 'dance'].forEach(function (k) {
        const c = d.sports[k];
        (c.items || []).forEach(function (it) { marks.push(chipHtml(k, it, d.date)); });
      });
      return '<div class="ws-day' + (i === todayIdx ? ' is-today' : '') + '" data-add-day="' + d.date + '" title="为这一天添加计划">' +
        '<div class="wd-top"><span class="wd-week" data-open-day="' + d.date + '" title="查看当日详情">' + wd + '<em class="wd-date">' + mdShort(d.date) + '</em></span>' +
        '<button type="button" class="wd-add" title="为这一天添加计划">＋</button></div>' +
        '<div class="wd-sports">' + (marks.length ? marks.join('') : '<span class="wd-empty">—</span>') + '</div></div>';
    }).join('');
    document.getElementById('ovWeekSummaryGrid').innerHTML = summaryGridHtml(res.stats);
    renderChart('chartOvWeek', 'chartOvWeekFallback', res.chart);
  }

  /* ---------- 月视图：本月日历（最上）+ 本月运动情况（次数/时长 + 每日时长图） ---------- */
  function renderMonth(res) {
    const d0 = new Date(res.date + 'T00:00:00');
    const year = d0.getFullYear(), month = d0.getMonth() + 1;
    const first = new Date(year, month - 1, 1);
    const offset = (first.getDay() + 6) % 7;   // 周一起始
    const lastDay = new Date(year, month, 0).getDate();
    const dayMap = {};
    res.days.forEach(d => { dayMap[d.date] = d; });

    let cells = '';
    for (let i = 0; i < offset; i++) cells += '<div class="ov-cal-cell blank"></div>';
    for (let day = 1; day <= lastDay; day++) {
      const iso = year + '-' + String(month).padStart(2, '0') + '-' + String(day).padStart(2, '0');
      const d = dayMap[iso];
      let marks = '<span class="cd-empty">—</span>';
      if (d) {
        const mk = [];
        ['fitness', 'swim', 'dance'].forEach(function (k) {
          const c = d.sports[k];
          (c.items || []).forEach(function (it) { mk.push(chipHtml(k, it, iso)); });
        });
        marks = mk.length ? mk.join('') : '<span class="cd-empty">—</span>';
      }
      cells += '<div class="ov-cal-cell' + (iso === todayStr ? ' is-today' : '') + '" data-add-day="' + iso + '" title="为这一天添加计划">' +
        '<div class="cd-num num" data-open-day="' + iso + '" title="查看当日详情">' + day + '</div><div class="cd-marks" data-open-day="' + iso + '">' + marks + '</div></div>';
    }

    const grid = document.getElementById('ovCalGrid');
    grid.innerHTML = '<div class="ov-cal"><div class="ov-cal-head">' +
      ['一', '二', '三', '四', '五', '六', '日'].map(w => '<span>' + w + '</span>').join('') + '</div>' +
      '<div class="ov-cal-grid">' + cells + '</div></div>';
    document.getElementById('ovMonthSummaryGrid').innerHTML = summaryGridHtml(res.stats);
    renderChart('chartOvMonth', 'chartOvMonthFallback', res.chart);
  }

  /* ---------- 图表（堆叠柱，周/月共用） ---------- */
  function renderChart(elId, fallbackId, chart) {
    const fallback = document.getElementById(fallbackId);
    if (!chart || !window.echarts) {
      fallback.style.display = 'block';
      if (state.charts[elId]) { state.charts[elId].dispose(); delete state.charts[elId]; }
      return;
    }
    fallback.style.display = 'none';
    if (!state.charts[elId]) state.charts[elId] = window.echarts.init(document.getElementById(elId));
    state.charts[elId].setOption({
      tooltip: { trigger: 'axis', confine: true, axisPointer: { type: 'shadow' } },
      legend: { data: ['健身', '游泳', '舞蹈'], top: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: App.cssVar('--color-text-secondary', '#6b7280'), fontSize: 12 } },
      grid: { left: 8, right: 8, top: 30, bottom: 4, containLabel: true },
      xAxis: { type: 'category', data: chart.labels, axisLine: { lineStyle: { color: App.cssVar('--color-chart-axis', '#d7dce3') } }, axisTick: { show: false }, axisLabel: { color: App.cssVar('--color-text-secondary', '#6b7280'), fontSize: 11 } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: App.cssVar('--color-chart-grid', '#eeeeee') } }, axisLabel: { color: App.cssVar('--color-text-secondary', '#6b7280'), fontSize: 11 } },
      series: [
        { name: '健身', type: 'bar', stack: 't', data: chart.fitness, itemStyle: { color: COLORS.fitness }, barWidth: '46%' },
        { name: '游泳', type: 'bar', stack: 't', data: chart.swim, itemStyle: { color: COLORS.swim } },
        { name: '舞蹈', type: 'bar', stack: 't', data: chart.dance, itemStyle: { color: COLORS.dance } },
      ],
    });
  }

  /* ---------- 单日详情弹窗 ---------- */
  /* 弹窗条目：完整标题/信息 + remark 内联编辑（可保存，改完联动刷新视图） */
  function detailItemHtml(k, e, day) {
    const m = SPORT_META[k];
    const rec = e.status === 'recorded';
    const cls = rec ? 'rec' : 'plan';
    const dot = '<span class="oi-dot ' + cls + '"></span>';
    let title, meta = '';
    if (k === 'fitness') {
      title = rec ? '训练记录' : '训练计划';
      meta = e.item_count + ' 个动作 · ' + e.total_sets + ' 组 · ' + App.fmtVolume(e.total_volume);
      if (rec && e.duration_s) {
        meta += ' · ' + fmtClock(e.duration_s);
      } else if (rec && e.start_time && e.end_time) {
        meta += ' · ' + fmtClock((Date.parse(e.end_time) - Date.parse(e.start_time)) / 1000);
      }
    } else if (k === 'swim') {
      title = (rec ? '游泳记录' : '游泳计划') + ' · ' + (e.distance_m != null ? e.distance_m + ' m' : '—') +
        (rec && e.duration_s ? ' · ' + fmtClock(e.duration_s) : '');
      if (rec) {
        if (e.pace != null) meta += '配速 ' + e.pace + ' min/100m · ';
        if (e.main_stroke_label) meta += e.main_stroke_label + ' · ';
        if (e.calories != null) meta += e.calories + ' kcal · ';
        if (e.avg_heart_rate != null) meta += '心率 ' + e.avg_heart_rate + ' · ';
        if (e.max_heart_rate != null) meta += '最高心率 ' + e.max_heart_rate + ' · ';
        meta = meta.replace(/ · $/, '');
      } else if (e.main_stroke_label) {
        meta = e.main_stroke_label;
      }
    } else {
      title = (rec ? '舞蹈记录' : '舞蹈计划') + ' · ' + (e.dance_type || '舞蹈') +
        ' ★' + (e.stars != null ? e.stars : '—') + (rec && e.duration_s ? ' · ' + fmtClock(e.duration_s) : '');
      if (e.style) meta += e.style;
      if (rec && e.calories != null) meta += (meta ? ' · ' : '') + e.calories + ' kcal';
      if (rec && e.max_heart_rate != null) meta += (meta ? ' · ' : '') + '心率 ' + e.max_heart_rate;
    }
    return '<div class="ov-detail-item" data-sport="' + k + '" data-id="' + e.id + '">' +
      '<div class="di-main"><div class="di-title">' + dot + esc(title) + '</div>' +
      (meta ? '<div class="di-meta">' + esc(meta) + '</div>' : '') +
      /* 2026-12-24：健身当日详情弹窗不再展示热身内容 */
      (k === 'swim' && e.practice_plan ? '<div class="di-plan">练习计划：' + esc(App.previewText(e.practice_plan, 15)) + '</div>' : '') + '</div>' +
      '<div class="di-rm"><textarea class="di-rm-input" rows="1" placeholder="备注（可编辑保存）">' + esc(e.remark || '') + '</textarea>' +
      '<button type="button" class="btn btn-sm di-rm-save" data-save-rm="' + k + ':' + e.id + '">保存</button></div>' +
      '<div class="di-go"><a class="btn btn-sm" href="' + m.url + '?date=' + day + '">去' + m.label + '页 ›</a></div></div>';
  }

  function openModal(day) {
    state.openDay = day;
    App.api('/api/overview/day?date=' + day).then(function (detail) {
      state.detail = detail;
      document.getElementById('ovModalTitle').textContent = '当日详情';
      document.getElementById('ovModalDate').textContent = day + '（' + weekdayOf(day) + '） · 点击「去该运动页」查看 / 操作当日全部数据';
      const body = document.getElementById('ovModalBody');
      body.innerHTML = ['fitness', 'swim', 'dance'].map(function (k) {
        const m = SPORT_META[k];
        const entries = detail[k] || [];
        const items = entries.length
          ? entries.map(function (e) { return detailItemHtml(k, e, day); }).join('')
          : '<div class="ov-detail-empty">当日无' + m.label + '数据</div>';
        return '<div class="ov-detail-block">' +
          '<div class="ov-detail-head"><span class="osc-rail ' + m.cls + '"></span><span class="od-title">' + m.label + '</span>' +
          '<span class="od-count num">' + (entries.length ? entries.length + ' 条' : '') + '</span></div>' + items + '</div>';
      }).join('');
      App.openModal('modalOvDay');
    }).catch(e => App.toast(e.message, true));
  }

  /* 弹窗内保存 remark：PUT 对应条目（回传完整 body），成功后刷新弹窗 + 视图 */
  document.getElementById('ovModalBody').addEventListener('click', function (e) {
    const b = e.target.closest('[data-save-rm]');
    if (!b) return;
    const itemEl = b.closest('.ov-detail-item');
    const val = (itemEl.querySelector('.di-rm-input').value || '').trim() || null;
    const key = b.dataset.saveRm;                 // sport:id
    const sport = key.slice(0, key.indexOf(':'));
    const id = key.slice(key.indexOf(':') + 1);
    const detail = state.detail || {};
    const entry = (detail[sport] || []).find(function (x) { return String(x.id) === id; });
    if (!entry) { App.toast('未找到该条目', true); return; }
    let url, body;
    if (sport === 'fitness') {
      url = '/api/training/' + id;
      body = {
        date: entry.date,
        items: entry.items.map(function (it) {
          return {
            exercise_name: it.exercise_name,
            groups: (it.groups || []).map(function (g) {
              return { weight_kg: g.weight_kg, sets: g.sets, reps: g.reps };
            }),
            remark: it.remark,
          };
        }),
        remark: val,
        warm_up: entry.warm_up,
        start_time: entry.start_time,
        end_time: entry.end_time,
        duration_s: entry.duration_s,
        avg_heart_rate: entry.avg_heart_rate,
        max_heart_rate: entry.max_heart_rate,
        calories: entry.calories,
      };
    } else if (sport === 'swim') {
      url = '/api/swim-records/' + id;
      body = {
        date: entry.date,
        status: entry.status,
        start_time: entry.start_time,
        end_time: entry.end_time,
        distance_m: entry.distance_m,
        duration_s: entry.duration_s,
        main_stroke: entry.main_stroke,
        remark: val,
        practice_plan: entry.practice_plan,
        avg_heart_rate: entry.avg_heart_rate,
        max_heart_rate: entry.max_heart_rate,
        total_strokes: entry.total_strokes,
        laps: entry.laps,
        calories: entry.calories,
        avg_stroke_rate: entry.avg_stroke_rate,
      };
    } else {
      url = '/api/dance-records/' + id;
      body = {
        date: entry.date,
        status: entry.status,
        start_time: entry.start_time,
        end_time: entry.end_time,
        dance_type: entry.dance_type,
        stars: entry.stars,
        teacher: entry.teacher,
        remark: val,
        style: entry.style,
        duration_s: entry.duration_s,
        avg_heart_rate: entry.avg_heart_rate,
        max_heart_rate: entry.max_heart_rate,
        calories: entry.calories,
      };
    }
    App.api(url, { method: 'PUT', body: body })
      .then(function () {
        App.toast('备注已保存');
        openModal(state.openDay);
        load();
      })
      .catch(err => App.toast(err.message, true));
  });

  /* ---------- 单条详情弹窗（2026-12-10）：查看 ↔ 编辑在同一弹窗内切换 ----------
     点周/月每日卡的标签或日视图条目 → 直接看这一条计划/记录的完整详情，页面不跳走；
     「编辑」原地切成表单，保存走各运动原有 PUT（/api/training、/api/swim-records、/api/dance-records），
     保存后回到查看态并刷新当前视图；「删除」走各自的 DELETE。 */
  const SWIM_STROKES = [['', '未填写'], ['freestyle', '自由泳'], ['breaststroke', '蛙泳'],
    ['backstroke', '仰泳'], ['butterfly', '蝶泳'], ['mixed', '混合']];
  const DANCE_TYPES = ['爵士', '街舞', '中国舞', '拉丁', '芭蕾'];

  function numOrNull(v) {
    const s = String(v == null ? '' : v).trim();
    if (s === '') return null;
    const n = Number(s);
    return isNaN(n) ? null : n;
  }
  function intOrNull(v) { const n = numOrNull(v); return n == null ? null : Math.round(n); }
  function fitTextarea(el) {
    if (!el || el.tagName !== 'TEXTAREA') return;
    el.style.height = 'auto';
    el.style.height = el.scrollHeight + 'px';
  }
  function fitTextareas(scope) {
    if (scope) scope.querySelectorAll('textarea').forEach(fitTextarea);
  }
  function minToSec(v) { const n = numOrNull(v); return n == null ? null : Math.round(n * 60); }

  /* 起止时间 → 可比较的 ISO：健身用 datetime-local（自带日期）；舞蹈只有 HH:MM，补占位日期 */
  function toIso(v) {
    if (!v) return '';
    return v.indexOf('T') >= 0 ? v : '2000-01-01T' + String(v).slice(0, 5);
  }

  /* 填了起止时间、且时长还没手填时，自动算时长（分钟；舞蹈可带一位小数） */
  function bindAutoDuration(form, startName, endName, durName, decimal) {
    const dur = form.elements[durName];
    function auto() {
      if (String(dur.value).trim() !== '') return;
      const s = toIso(form.elements[startName].value);
      const e = toIso(form.elements[endName].value);
      if (!s || !e) return;
      const sec = Math.round((Date.parse(e) - Date.parse(s)) / 1000);
      if (sec > 0) dur.value = decimal ? Math.round(sec / 60 * 10) / 10 : Math.round(sec / 60);
    }
    form.elements[startName].addEventListener('change', auto);
    form.elements[endName].addEventListener('change', auto);
  }

  /* ---------- 三运动编辑表单（字段与各运动页一致，均提交原有 PUT 契约） ---------- */
  /* 单行负荷（2026-12-24 一个动作可多行） */
  function fitnessGroupHtml(g) {
    g = g || {};
    return '<div class="ove-group">' +
      '<input class="input num" type="number" step="0.01" min="0" name="weight_kg" placeholder="重量kg" value="' + (g.weight_kg != null ? g.weight_kg : '') + '">' +
      '<input class="input num" type="number" min="1" max="99" name="sets" placeholder="组数" value="' + (g.sets != null ? g.sets : '') + '">' +
      '<input class="input" name="reps" maxlength="32" placeholder="每组个数" value="' + esc(g.reps != null ? g.reps : '') + '">' +
      '<button type="button" class="btn btn-sm btn-danger" data-ove-delgroup title="删除这行">✕</button>' +
      '</div>';
  }
  function fitnessRowHtml(it) {
    it = it || {};
    const groups = (it.groups && it.groups.length) ? it.groups : [{}];
    return '<div class="ove-row">' +
      '<input class="input" name="exercise_name" maxlength="128" placeholder="动作名称" value="' + esc(it.exercise_name || '') + '">' +
      '<button type="button" class="btn btn-sm btn-danger" data-ove-delrow title="删除该动作">✕</button>' +
      '<div class="ove-groups">' + groups.map(fitnessGroupHtml).join('') +
        '<button type="button" class="btn btn-sm" data-ove-addgroup>＋ 加一行</button>' +
      '</div>' +
      '<textarea class="input auto-textarea" name="item_remark" rows="2" maxlength="255" placeholder="动作备注（可换行）">' + esc(it.remark || '') + '</textarea>' +
      '</div>';
  }
  function addFitnessRow(it) {
    const wrap = document.getElementById('oveRows');
    if (wrap) {
      wrap.insertAdjacentHTML('beforeend', fitnessRowHtml(it));
      fitTextareas(wrap.lastElementChild);
    }
  }
  function fillFitnessRows(items) {
    const wrap = document.getElementById('oveRows');
    if (!wrap) return;
    wrap.innerHTML = '';
    (items && items.length ? items : [{}]).forEach(function (it) { addFitnessRow(it); });
  }

  function fitnessFormHtml(row) {
    const rec = row.status === 'recorded';
    let html = '<div class="ove-grid">' +
      '<div class="form-item"><label class="field-label">日期</label>' +
      '<input class="input" type="date" name="date" value="' + row.date + '" required></div>' +
      '<div class="form-item"><label class="field-label">时长（分，可空）</label>' +
      '<input class="input num" type="number" min="0" step="1" name="duration_min" placeholder="按起止时间自动算" value="' +
      (row.duration_s != null ? Math.round(row.duration_s / 60) : '') + '"></div>' +
      '<div class="form-item"><label class="field-label">开始时间</label>' +
      '<input class="input" type="datetime-local" name="start_time" value="' + (row.start_time ? String(row.start_time).slice(0, 16) : '') + '"></div>' +
      '<div class="form-item"><label class="field-label">结束时间</label>' +
      '<input class="input" type="datetime-local" name="end_time" value="' + (row.end_time ? String(row.end_time).slice(0, 16) : '') + '"></div>';
    if (rec) {
      html +=
        '<div class="form-item"><label class="field-label">平均心率 (bpm)</label>' +
        '<input class="input num" type="number" min="1" max="300" name="avg_heart_rate" value="' + (row.avg_heart_rate != null ? row.avg_heart_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">最大心率 (bpm)</label>' +
        '<input class="input num" type="number" min="1" max="300" name="max_heart_rate" value="' + (row.max_heart_rate != null ? row.max_heart_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">热量 (kcal)</label>' +
        '<input class="input num" type="number" min="0" step="0.01" name="calories" value="' + (row.calories != null ? row.calories : '') + '"></div>';
    }
    html +=
      '<div class="form-item full"><label class="field-label">备注</label>' +
      '<textarea class="input auto-textarea" name="remark" rows="2" maxlength="255">' + esc(row.remark || '') + '</textarea></div>' +
      '<div class="form-item full"><label class="field-label">热身动作</label>' +
      '<textarea class="input auto-textarea" name="warm_up" rows="2" maxlength="255">' + esc(row.warm_up || '') + '</textarea></div>' +
      '</div>' +
      '<div class="ove-rows-head">动作明细</div>' +
      '<div class="ove-rows" id="oveRows"></div>' +
      '<button type="button" class="btn btn-sm" data-ove-addrow>＋ 添加一行</button>';
    return html;
  }

  function swimFormHtml(row) {
    const rec = row.status === 'recorded';
    const dur = row.duration_s != null ? row.duration_s : null;
    const stroke = row.main_stroke || '';
    let opts = SWIM_STROKES.map(function (o) {
      return '<option value="' + o[0] + '"' + (stroke === o[0] ? ' selected' : '') + '>' + o[1] + '</option>';
    }).join('');
    // 历史值不在标准泳姿里时补一项，避免编辑时被清空
    if (stroke && !SWIM_STROKES.some(function (o) { return o[0] === stroke; })) {
      opts += '<option value="' + esc(stroke) + '" selected>' + esc(row.main_stroke_label || stroke) + '</option>';
    }
    let html = '<div class="ove-grid">' +
      '<div class="form-item"><label class="field-label">日期</label>' +
      '<input class="input" type="date" name="date" value="' + row.date + '" required></div>' +
      '<div class="form-item"><label class="field-label">距离 (m)</label>' +
      '<input class="input num" type="number" min="1" name="distance_m" value="' + (row.distance_m != null ? row.distance_m : '') + '"></div>' +
      '<div class="form-item"><label class="field-label">主泳姿</label><select class="select" name="main_stroke">' + opts + '</select></div>' +
      '<div class="form-item"><label class="field-label">时长（分）</label>' +
      '<input class="input num" type="number" min="0" step="1" name="duration_min" value="' + (dur != null ? Math.floor(dur / 60) : '') + '"></div>' +
      '<div class="form-item"><label class="field-label">时长（秒）</label>' +
      '<input class="input num" type="number" min="0" max="59" step="1" name="duration_sec" value="' + (dur != null ? dur % 60 : '') + '"></div>';
    if (rec) {
      html +=
        '<div class="form-item"><label class="field-label">平均心率 (bpm)</label>' +
        '<input class="input num" type="number" min="1" max="300" name="avg_heart_rate" value="' + (row.avg_heart_rate != null ? row.avg_heart_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">最高心率 (bpm)</label>' +
        '<input class="input num" type="number" min="1" max="300" name="max_heart_rate" value="' + (row.max_heart_rate != null ? row.max_heart_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">总划水次数</label>' +
        '<input class="input num" type="number" min="0" name="total_strokes" value="' + (row.total_strokes != null ? row.total_strokes : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">趟数</label>' +
        '<input class="input num" type="number" min="0" name="laps" value="' + (row.laps != null ? row.laps : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">平均划频 (次/分)</label>' +
        '<input class="input num" type="number" min="0" step="0.1" name="avg_stroke_rate" placeholder="留空自动估算" value="' + (row.avg_stroke_rate != null ? row.avg_stroke_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">活动卡路里 (kcal)</label>' +
        '<input class="input num" type="number" step="0.1" name="calories" value="' + (row.calories != null ? row.calories : '') + '"></div>';
    }
    html +=
      '<div class="form-item full"><label class="field-label">备注</label>' +
      '<input class="input" name="remark" maxlength="255" value="' + esc(row.remark || '') + '"></div>' +
      '<div class="form-item full"><label class="field-label">练习计划</label>' +
      '<textarea class="input" name="practice_plan" rows="3" maxlength="2000">' + esc(row.practice_plan || '') + '</textarea></div>' +
      '</div>';
    return html;
  }

  function danceFormHtml(row) {
    const rec = row.status === 'recorded';
    const stars = row.stars != null ? row.stars : 4;
    let starOpts = '';
    for (let i = 5; i >= 1; i--) {
      starOpts += '<option value="' + i + '"' + (stars === i ? ' selected' : '') + '>' + '★'.repeat(i) + '</option>';
    }
    let html = '<div class="ove-grid">' +
      '<div class="form-item"><label class="field-label">日期</label>' +
      '<input class="input" type="date" name="date" value="' + row.date + '" required></div>' +
      '<div class="form-item"><label class="field-label">舞种</label>' +
      '<input class="input" name="dance_type" list="oveDanceTypes" placeholder="如 爵士 / 中国舞" value="' + esc(row.dance_type || '') + '">' +
      '<datalist id="oveDanceTypes">' + DANCE_TYPES.map(function (t) { return '<option value="' + t + '"></option>'; }).join('') + '</datalist></div>' +
      '<div class="form-item"><label class="field-label">开始时间</label>' +
      '<input class="input" type="time" name="start_tm" value="' + (row.start_time ? String(row.start_time).slice(11, 16) : '') + '"></div>' +
      '<div class="form-item"><label class="field-label">结束时间</label>' +
      '<input class="input" type="time" name="end_tm" value="' + (row.end_time ? String(row.end_time).slice(11, 16) : '') + '"></div>' +
      '<div class="form-item"><label class="field-label">星级</label><select class="select" name="stars">' + starOpts + '</select></div>' +
      '<div class="form-item"><label class="field-label">舞蹈老师</label>' +
      '<input class="input" name="teacher" maxlength="64" value="' + esc(row.teacher || '') + '"></div>' +
      '<div class="form-item"><label class="field-label">时长（分，可空）</label>' +
      '<input class="input num" type="number" min="0" step="0.1" name="duration_min" placeholder="按起止时间自动算" value="' +
      (row.duration_s != null ? Math.round(row.duration_s / 60 * 10) / 10 : '') + '"></div>';
    if (rec) {
      html +=
        '<div class="form-item"><label class="field-label">舞蹈风格</label>' +
        '<input class="input" name="style" value="' + esc(row.style || '') + '"></div>' +
        '<div class="form-item"><label class="field-label">平均心率 (bpm)</label>' +
        '<input class="input num" type="number" min="1" max="300" name="avg_heart_rate" value="' + (row.avg_heart_rate != null ? row.avg_heart_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">最大心率 (bpm)</label>' +
        '<input class="input num" type="number" min="1" max="300" name="max_heart_rate" value="' + (row.max_heart_rate != null ? row.max_heart_rate : '') + '"></div>' +
        '<div class="form-item"><label class="field-label">总卡路里 (kcal)</label>' +
        '<input class="input num" type="number" step="0.1" name="calories" value="' + (row.calories != null ? row.calories : '') + '"></div>';
    }
    html +=
      '<div class="form-item full"><label class="field-label">备注</label>' +
      '<input class="input" name="remark" maxlength="255" value="' + esc(row.remark || '') + '"></div>' +
      '</div>';
    return html;
  }

  function formShellHtml(sport, row) {
    const fields = sport === 'fitness' ? fitnessFormHtml(row)
      : sport === 'swim' ? swimFormHtml(row) : danceFormHtml(row);
    return '<form id="oveForm" novalidate>' + fields +
      '<div class="modal-actions">' +
      '<button type="button" class="btn" data-ove-cancel>取消</button>' +
      '<button type="submit" class="btn btn-primary">保存</button>' +
      '</div></form>';
  }

  /* ---------- 保存载荷（与各运动页提交字段一一对应） ---------- */
  function buildPayload(sport, row, form) {
    const dayVal = form.elements.date.value;
    if (!dayVal) throw new Error('请选择日期');
    if (sport === 'fitness') {
      const items = [];
      Array.prototype.forEach.call(form.querySelectorAll('.ove-row'), function (r) {
        const name = r.querySelector('[name=exercise_name]').value.trim();
        if (!name) return;
        const groups = [];
        Array.prototype.forEach.call(r.querySelectorAll('.ove-group'), function (g) {
          const weight = numOrNull(g.querySelector('[name=weight_kg]').value);
          const sets = intOrNull(g.querySelector('[name=sets]').value);
          const reps = g.querySelector('[name=reps]').value.trim() || null;
          if (weight == null && sets == null && reps == null) return;
          groups.push({ weight_kg: weight, sets: sets, reps: reps });
        });
        items.push({
          exercise_name: name,
          groups: groups,
          remark: r.querySelector('[name=item_remark]').value.trim() || null,
        });
      });
      if (!items.length) throw new Error('至少填写一条动作名称');
      const s = form.elements.start_time.value;
      const e = form.elements.end_time.value;
      return {
        date: form.elements.date.value,
        items: items,
        remark: form.elements.remark.value.trim() || null,
        warm_up: form.elements.warm_up.value.trim() || null,
        start_time: s ? s + ':00' : null,
        end_time: e ? e + ':00' : null,
        duration_s: minToSec(form.elements.duration_min.value),
        avg_heart_rate: row.status === 'recorded' ? intOrNull(form.elements.avg_heart_rate.value) : null,
        max_heart_rate: row.status === 'recorded' ? intOrNull(form.elements.max_heart_rate.value) : null,
        calories: row.status === 'recorded' ? numOrNull(form.elements.calories.value) : null,
      };
    }
    if (sport === 'swim') {
      const rec = row.status === 'recorded';
      const distRaw = String(form.elements.distance_m.value || '').trim();
      if (distRaw === '') throw new Error(rec ? '记录态需填写距离' : '计划态需填写目标距离');
      const minRaw = String(form.elements.duration_min.value || '').trim();
      const secRaw = String(form.elements.duration_sec.value || '').trim();
      const durMin = minRaw === '' ? null : parseInt(minRaw, 10);
      const durSec = secRaw === '' ? null : parseInt(secRaw, 10);
      if (durMin != null && (isNaN(durMin) || durMin < 0)) throw new Error('分钟需为不小于 0 的整数');
      if (durSec != null && (isNaN(durSec) || durSec < 0 || durSec > 59)) throw new Error('秒需为 0~59 的整数');
      if (rec && (durMin || 0) * 60 + (durSec || 0) <= 0) throw new Error('记录态需填写时长（分/秒至少填一项）');
      return {
        date: form.elements.date.value,
        status: row.status,
        distance_m: parseInt(distRaw, 10),
        duration_min: durMin,
        duration_sec: durSec,
        main_stroke: form.elements.main_stroke.value || null,
        remark: form.elements.remark.value.trim() || null,
        practice_plan: form.elements.practice_plan.value.trim() || null,
        avg_heart_rate: rec ? intOrNull(form.elements.avg_heart_rate.value) : null,
        max_heart_rate: rec ? intOrNull(form.elements.max_heart_rate.value) : null,
        total_strokes: rec ? intOrNull(form.elements.total_strokes.value) : null,
        laps: rec ? intOrNull(form.elements.laps.value) : null,
        calories: rec ? numOrNull(form.elements.calories.value) : null,
        avg_stroke_rate: rec ? numOrNull(form.elements.avg_stroke_rate.value) : null,
        // 起止时间不在总览编辑：保留历史值，避免被清空
        start_time: row.start_time || null,
        end_time: row.end_time || null,
      };
    }
    const rec = row.status === 'recorded';
    const dateStr = form.elements.date.value;
    const sTm = form.elements.start_tm.value;
    const eTm = form.elements.end_tm.value;
    const dtype = form.elements.dance_type.value.trim();
    if (!dtype) throw new Error('请填写舞种');
    return {
      date: dateStr,
      start_time: (dateStr && sTm) ? dateStr + 'T' + sTm + ':00' : null,
      end_time: (dateStr && eTm) ? dateStr + 'T' + eTm + ':00' : null,
      status: row.status,
      dance_type: dtype,
      stars: intOrNull(form.elements.stars.value),
      teacher: form.elements.teacher.value.trim() || null,
      remark: form.elements.remark.value.trim() || null,
      style: rec ? (form.elements.style.value.trim() || null) : null,
      duration_s: minToSec(form.elements.duration_min.value),
      avg_heart_rate: rec ? intOrNull(form.elements.avg_heart_rate.value) : null,
      max_heart_rate: rec ? intOrNull(form.elements.max_heart_rate.value) : null,
      calories: rec ? numOrNull(form.elements.calories.value) : null,
    };
  }

  /* ---------- 弹窗：打开 / 查看态 / 编辑态 / 保存 / 删除 ---------- */
  function openItem(sport, id, day) {
    App.api('/api/overview/day?date=' + day).then(function (detail) {
      const row = (detail[sport] || []).find(function (x) { return String(x.id) === String(id); });
      if (!row) { App.toast('该条数据已不存在', true); load(); return; }
      state.item = { sport: sport, id: id, day: day, row: row };
      showItemView();
      App.openModal('modalOvItem');
    }).catch(e => App.toast(e.message, true));
  }

  function showItemView() {
    const it = state.item;
    const d = App.detailHtml(SPORT_META[it.sport].kind, it.row);
    document.getElementById('oveTitle').textContent = d.title;
    document.getElementById('oveSub').innerHTML = d.sub + ' · ' + weekdayOf(it.row.date);
    document.getElementById('oveView').innerHTML = d.html;
    document.getElementById('oveView').hidden = false;
    const box = document.getElementById('oveEdit');
    box.innerHTML = '';
    box.hidden = true;
    document.getElementById('oveActions').style.display = '';
  }

  function showItemEdit() {
    const it = state.item;
    document.getElementById('oveTitle').textContent = '编辑' + SPORT_META[it.sport].label +
      (it.row.status === 'recorded' ? '记录' : '计划');
    document.getElementById('oveSub').textContent =
      it.row.date + '（' + weekdayOf(it.row.date) + '） · 保存后立即生效，页面不会跳走';
    document.getElementById('oveView').hidden = true;
    const box = document.getElementById('oveEdit');
    box.innerHTML = formShellHtml(it.sport, it.row);
    box.hidden = false;
    document.getElementById('oveActions').style.display = 'none';
    const form = document.getElementById('oveForm');
    if (it.sport === 'fitness') {
      fillFitnessRows(it.row.items);
      bindAutoDuration(form, 'start_time', 'end_time', 'duration_min', false);
    } else if (it.sport === 'dance') {
      bindAutoDuration(form, 'start_tm', 'end_tm', 'duration_min', true);
    }
    fitTextareas(form);
    form.addEventListener('input', function (e) {
      if (e.target.tagName === 'TEXTAREA') fitTextarea(e.target);
    });
    requestAnimationFrame(function () { fitTextareas(form); });
    form.addEventListener('submit', submitItemEdit);
  }

  function submitItemEdit(e) {
    e.preventDefault();
    const it = state.item;
    if (!it) return;
    let body;
    try {
      body = buildPayload(it.sport, it.row, e.target);
    } catch (err) {
      App.toast(err.message, true);
      return;
    }
    App.api(SPORT_META[it.sport].api + '/' + it.id, { method: 'PUT', body: body })
      .then(function (saved) {
        if (saved && saved.id != null) it.row = saved;
        it.day = it.row.date;
        App.toast('已保存');
        showItemView();
        load();
      })
      .catch(err => App.toast(err.message, true));
  }

  function deleteItem() {
    const it = state.item;
    if (!it) return;
    const label = SPORT_META[it.sport].label;
    App.confirmDialog({
      title: '删除' + label + '数据',
      message: '确定删除这条' + label + (it.row.status === 'recorded' ? '记录' : '计划') + '吗？删除后不可恢复。',
    }).then(function (ok) {
      if (!ok) return;
      App.api(SPORT_META[it.sport].api + '/' + it.id, { method: 'DELETE' })
        .then(function () {
          App.closeModal('modalOvItem');
          state.item = null;
          App.toast('已删除');
          load();
        })
        .catch(err => App.toast(err.message, true));
    });
  }

  document.getElementById('modalOvItem').addEventListener('click', function (e) {
    if (e.target.closest('[data-ove-edit]')) { showItemEdit(); return; }
    if (e.target.closest('[data-ove-cancel]')) { showItemView(); return; }
    if (e.target.closest('[data-ove-del]')) { deleteItem(); return; }
    if (e.target.closest('[data-ove-addrow]')) { addFitnessRow({}); return; }
    const addGroup = e.target.closest('[data-ove-addgroup]');
    if (addGroup) {
      addGroup.insertAdjacentHTML('beforebegin', fitnessGroupHtml({}));
      fitTextareas(addGroup.closest('.ove-rows'));
      return;
    }
    const delGroup = e.target.closest('[data-ove-delgroup]');
    if (delGroup) {
      const rowEl = delGroup.closest('.ove-row');
      const groupEl = delGroup.closest('.ove-group');
      if (rowEl && rowEl.querySelectorAll('.ove-group').length > 1) groupEl.remove();
      else if (groupEl) groupEl.querySelectorAll('input').forEach(function (inp) { inp.value = ''; });
      return;
    }
    const delRow = e.target.closest('[data-ove-delrow]');
    if (delRow) delRow.closest('.ove-row').remove();
  });

  /* ---------- 为某天添加计划：选运动弹窗 → 跳对应运动页自动开新建计划表单 ---------- */
  function sportUrl(sport, day) {
    return SPORT_META[sport].url + '?date=' + day + '&newplan=1&fromov=1';
  }
  function openPicker(day) {
    state.pickDay = day;
    document.getElementById('ovPickDate').textContent = day + '（' + weekdayOf(day) + '） · 选择要添加哪类运动计划？';
    App.openModal('modalOvPick');
  }

  /* ---------- 事件 ---------- */
  function syncSeg() {
    document.querySelectorAll('#ovModeSeg button[data-mode]').forEach(function (b) {
      b.classList.toggle('active', b.dataset.mode === state.mode);
    });
  }
  document.getElementById('ovModeSeg').addEventListener('click', function (e) {
    const b = e.target.closest('button[data-mode]');
    if (!b || b.dataset.mode === state.mode) return;
    state.mode = b.dataset.mode;
    syncSeg();
    load();
  });

  /* 周期切换：‹ › 按当前视图步进锚点日；「回到今天」直接归位 */
  document.getElementById('ovPeriodNav').addEventListener('click', function (e) {
    const stepBtn = e.target.closest('[data-step]');
    if (stepBtn) {
      state.anchor = stepAnchor(state.anchor, Number(stepBtn.dataset.step));
      load();
      return;
    }
    if (e.target.closest('#ovTodayBtn')) {
      if (state.anchor === todayStr) return;
      state.anchor = todayStr;
      load();
    }
  });

  /* 点击优先级：单条标签/条目 → 该条详情；日期（周几 / 日号）→ 当日全部；其余空白 → 新建计划 */
  function bindDayArea(root) {
    root.addEventListener('click', function (e) {
      const item = e.target.closest('[data-open-item]');
      if (item) {
        const key = item.dataset.openItem;
        const i = key.indexOf(':');
        openItem(key.slice(0, i), key.slice(i + 1), item.dataset.day);
        return;
      }
      const dayLabel = e.target.closest('[data-open-day]');
      if (dayLabel) { openModal(dayLabel.dataset.openDay); return; }
      const add = e.target.closest('[data-add-day]');
      if (add) openPicker(add.dataset.addDay);
    });
  }
  bindDayArea(document.getElementById('ovDayCards'));
  bindDayArea(document.getElementById('ovWeekStrip'));
  bindDayArea(document.getElementById('ovCalGrid'));

  /* 日视图：每运动卡头部「＋ 计划」→ 直接跳该运动页新建 */
  document.getElementById('ovDayCards').addEventListener('click', function (e) {
    const b = e.target.closest('[data-newplan]');
    if (b) location.href = sportUrl(b.dataset.newplan, state.anchor);
  });

  /* 选运动弹窗 */
  document.getElementById('modalOvPick').addEventListener('click', function (e) {
    const b = e.target.closest('[data-pick]');
    if (!b) return;
    location.href = sportUrl(b.dataset.pick, state.pickDay);
  });

  document.querySelectorAll('[data-close]').forEach(function (el) {
    el.addEventListener('click', function () { App.closeModal(el.dataset.close); });
  });

  /* ---------- 初始化 ---------- */
  syncSeg();
  load();
  window.addEventListener('resize', function () {
    Object.keys(state.charts).forEach(function (k) { state.charts[k].resize(); });
  });
})();
