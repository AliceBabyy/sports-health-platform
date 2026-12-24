/* 身材数据页（4 表拆分）：趋势折线、基础数据 / 围度 两段记录表格、4 组添加弹窗（基础/期望/围度/目标围度）。
   全部记录按表分段查看：基础数据只列基础表、围度只列围度表，两段各自独立分页；
   某日只记了一组时，另一组列表不会出现该日期。新记录未填字段由服务端沿用该维度最近一次非空值；同日重复保存=覆盖当日该组。 */
(function () {
  const App = window.App;
  const chartEl = document.getElementById('trendChart');
  let chart = null;
  const LABELS = window.BODY_LABELS || {};
  const UNITS = window.BODY_UNITS || {};
  const GROUPS = window.BODY_GROUPS || {};
  const GROUP_LABELS = window.GROUP_LABELS || {};

  /* ---------- 趋势图 ---------- */
  let trendSeq = 0;       // 请求序号：翻页/切档后丢弃过期响应
  let trendAnchor = null; // 当前窗口末日；null = 最新窗口

  // 翻页状态由服务端给（label 与前后锚点），前端不重复推月份
  function updateTrendNav(data) {
    document.getElementById('trendWindowLabel').textContent = data.label || '';
    const prev = document.getElementById('trendPrev');
    const next = document.getElementById('trendNext');
    prev.dataset.anchor = data.prev_anchor || '';
    next.dataset.anchor = data.next_anchor || '';
    prev.disabled = !data.prev_anchor;
    next.disabled = !data.next_anchor;
  }

  function renderTrend(data) {
    const dates = data.points.map(p => p.date.slice(5));
    const values = data.points.map(p => (p.value == null ? null : p.value));
    const nonNull = values.filter(v => v != null);
    const current = nonNull.length ? nonNull[nonNull.length - 1] : null;
    const avg = nonNull.length ? +(nonNull.reduce((a, b) => a + b, 0) / nonNull.length).toFixed(2) : null;
    document.getElementById('lgCurrent').textContent = current != null ? current : '—';
    document.getElementById('lgAvg').textContent = avg != null ? avg : '—';
    document.getElementById('lgCount').textContent = nonNull.length + ' / ' + values.length;
    const metric = document.getElementById('metricSelect').value;
    const label = LABELS[metric] || metric;
    if (!chart) chart = echarts.init(chartEl);
    chart.setOption({
      animation: false,
      grid: { left: 48, right: 18, top: 34, bottom: 28 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: App.cssVar('--bg-card', '#ffffff'),
        borderColor: App.cssVar('--color-border', 'rgba(27, 36, 52, 0.05)'),
        textStyle: { color: App.cssVar('--color-text', '#1f2430'), fontSize: 12 },
        formatter: function (ps) {
          const p = ps[0];
          return p.name + '<br/>' + label + '：' + (p.value == null ? '无记录' : p.value);
        }
      },
      xAxis: {
        type: 'category', data: dates, boundaryGap: false,
        axisLine: { lineStyle: { color: App.cssVar('--color-border', 'rgba(27, 36, 52, 0.05)') } },
        axisTick: { show: false },
        axisLabel: { color: App.cssVar('--color-text-secondary', '#6b7280'), fontSize: 11 }
      },
      yAxis: {
        type: 'value', scale: true,
        splitLine: { lineStyle: { color: App.cssVar('--color-chart-grid-light', 'rgba(27, 36, 52, 0.026)') } },
        axisLabel: { color: App.cssVar('--color-text-secondary', '#6b7280'), fontSize: 11 }
      },
      series: [{
        type: 'line',
        data: values,
        connectNulls: true,           // 无记录点跳过、曲线连续不中断
        symbol: 'circle',
        symbolSize: 5,
        showSymbol: true,
        lineStyle: { width: 2.5, color: App.cssVar('--color-accent', '#17b3a6') },
        itemStyle: { color: App.cssVar('--color-accent', '#17b3a6') },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: App.cssVar('--color-accent-area', 'rgba(23, 179, 166, 0.26)') },
            { offset: 1, color: 'transparent' }
          ])
        },
        label: {
          show: true,
          position: 'top',
          color: App.cssVar('--color-text-secondary', '#6b7280'),
          fontSize: 10
        },
        // 五档共用同一套点/标签样式；点位变密时由 ECharts 统一避让重叠标签，不为某一档单独改样式
        labelLayout: { hideOverlap: true },
        emphasis: { focus: 'series' }
      }]
    });
  }

  function loadTrend(metric, range) {
    const seq = ++trendSeq;
    let url = '/api/body-metrics/trend?metric=' + metric + '&range=' + range;
    if (trendAnchor) url += '&anchor=' + trendAnchor;
    App.api(url)
      .then(function (data) {
        if (seq !== trendSeq) return;      // 已翻页/切档，丢弃过期响应
        trendAnchor = data.anchor || null;
        updateTrendNav(data);
        renderTrend(data);
      })
      .catch(e => App.toast(e.message, true));
  }

  /* ---------- 相对变化率趋势：多指标叠加，X 轴与颗粒度跟随左侧趋势折线 ----------
     每条线以自己区间内首个非空记录为 0%，值为 (v / v0 - 1) × 100%，
     把 kg / cm / % 压到同一量纲，只比较涨跌步调，不比较绝对幅度。 */
  const cmpEl = document.getElementById('compareChart');
  const cmpEmptyEl = document.getElementById('cmpEmpty');
  const cmpEmptyTextEl = document.getElementById('cmpEmptyText');
  const cmpPickerEl = document.getElementById('cmpPicker');
  const cmpHintEl = document.getElementById('cmpHint');
  const TREND_KEYS = window.TREND_KEYS || [];
  let cmpChart = null;
  let cmpSelected = ['weight', 'waist'];   // 默认对比体重与腰围
  let cmpSeq = 0;                           // 请求序号：切区间/改勾选后丢弃过期响应

  function currentRange() {
    return document.querySelector('#rangeSeg button.active').dataset.range;
  }

  function cmpColor(key) {
    return App.cssVar('--chart-series-' + (TREND_KEYS.indexOf(key) + 1), '#17b3a6');
  }

  function renderCompare(results) {
    const shown = results.filter(function (r) {
      return r.points.some(function (p) { return p.value != null; });
    });
    if (!shown.length) {
      if (cmpChart) cmpChart.clear();
      cmpEmptyTextEl.textContent = cmpSelected.length ? '所选指标在该区间暂无记录' : '勾选下方指标查看相对变化率趋势';
      cmpEmptyEl.hidden = false;
      return;
    }
    cmpEmptyEl.hidden = true;

    const dates = shown[0].points.map(p => p.date);
    const series = [];
    const rawByKey = {};
    shown.forEach(function (r) {
      const first = r.points.find(p => p.value != null);
      if (!first || !first.value) return;         // 首值为 0 无法计算变化率，跳过该线
      const base = first.value;
      const raw = {};
      const data = r.points.map(function (p) {
        if (p.value == null) return null;
        raw[p.date] = p.value;
        return +((p.value / base - 1) * 100).toFixed(2);
      });
      rawByKey[r.key] = raw;
      series.push({
        name: LABELS[r.key] || r.key,
        key: r.key,
        type: 'line',
        data: data,
        connectNulls: true,                        // 无记录点跳过、相邻有值点连线，与左侧趋势图一致
        symbol: 'circle',
        symbolSize: 4,
        showSymbol: true,
        lineStyle: { width: 2, color: cmpColor(r.key) },
        itemStyle: { color: cmpColor(r.key) },
        emphasis: { focus: 'series' }
      });
    });
    if (!series.length) {
      if (cmpChart) cmpChart.clear();
      cmpEmptyTextEl.textContent = '所选指标在该区间暂无记录';
      cmpEmptyEl.hidden = false;
      return;
    }

    // Y 轴对称包含 0 基线；最小可视范围 ±2%，避免把日间噪声放大成锯齿
    let peak = 0;
    series.forEach(function (s) {
      s.data.forEach(function (v) { if (v != null) peak = Math.max(peak, Math.abs(v)); });
    });
    const bound = Math.max(2, Math.ceil(peak + 1));

    series[0].markLine = {
      silent: true, symbol: 'none', label: { show: false },
      lineStyle: { type: 'dashed', color: App.cssVar('--color-border-strong', 'rgba(27, 36, 52, 0.09)'), width: 1 },
      data: [{ yAxis: 0 }]
    };

    const borderColor = App.cssVar('--color-border', 'rgba(27, 36, 52, 0.05)');
    if (!cmpChart) cmpChart = echarts.init(cmpEl);
    cmpChart.setOption({
      animation: false,
      grid: { left: 48, right: 18, top: 34, bottom: 28 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: App.cssVar('--bg-card', '#ffffff'),
        borderColor: borderColor,
        textStyle: { color: App.cssVar('--color-text', '#1f2430'), fontSize: 12 },
        formatter: function (ps) {
          const day = dates[ps[0].dataIndex];
          let html = day;
          ps.forEach(function (p) {
            if (p.value == null) return;
            const key = series[p.seriesIndex].key;
            const raw = rawByKey[key] ? rawByKey[key][day] : null;
            const unit = UNITS[key] || '';
            html += '<br/>' + p.marker + p.seriesName + '：' +
              (raw != null ? raw + ' ' + unit + ' · ' : '') +
              (p.value > 0 ? '+' : '') + p.value.toFixed(1) + '%';
          });
          return html;
        }
      },
      xAxis: {
        type: 'category', data: dates.map(d => d.slice(5)), boundaryGap: false,
        axisLine: { lineStyle: { color: borderColor } },
        axisTick: { show: false },
        axisLabel: { color: App.cssVar('--color-text-secondary', '#6b7280'), fontSize: 11 }
      },
      yAxis: {
        type: 'value', min: -bound, max: bound,
        splitLine: { lineStyle: { color: App.cssVar('--color-chart-grid-light', 'rgba(27, 36, 52, 0.026)') } },
        axisLabel: {
          color: App.cssVar('--color-text-secondary', '#6b7280'),
          fontSize: 11,
          formatter: function (v) { return (v > 0 ? '+' : '') + v + '%'; }
        }
      },
      series: series
    }, true);
  }

  function loadCompare() {
    if (!cmpEl) return;
    const range = currentRange();
    if (!cmpSelected.length) {
      cmpSeq++;                    // 使在途请求失效，避免晚到的结果把空态覆盖回折线
      if (cmpChart) cmpChart.clear();
      cmpEmptyEl.hidden = false;
      cmpEmptyTextEl.textContent = '勾选下方指标查看相对变化率趋势';
      return;
    }
    const seq = ++cmpSeq;
    const anchor = trendAnchor;          // 两张图共用当前窗口
    const suffix = anchor ? '&anchor=' + anchor : '';
    Promise.all(cmpSelected.map(function (key) {
      // 每个指标单独取数：接口仍为单指标，最多 8 个并发请求
      return App.api('/api/body-metrics/trend?metric=' + key + '&range=' + range + suffix)
        .then(function (d) { return { key: key, points: d.points || [] }; })
        .catch(function () { return { key: key, points: [] }; });
    })).then(function (results) {
      if (seq !== cmpSeq) return;
      renderCompare(results);
    });
  }

  function syncChips() {
    if (!cmpPickerEl || !cmpHintEl) return;
    Array.prototype.forEach.call(cmpPickerEl.querySelectorAll('.cmp-chip'), function (chip) {
      const on = cmpSelected.indexOf(chip.dataset.metric) >= 0;
      chip.classList.toggle('active', on);
      chip.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    cmpHintEl.textContent = cmpSelected.length ? '已选 ' + cmpSelected.length + ' 项' : '未选指标';
  }

  /* ---------- 全部记录（基础数据 / 围度 两段切换，各自独立分页） ---------- */
  // 视图 → 列：基础表 3 项、围度表 6 项（与添加/编辑弹窗字段一致）；标签与单位取自服务端常量
  const VIEWS = {
    basic: { cols: ['height', 'weight', 'body_fat'], empty: '暂无基础数据，点击上方「＋ 基础记录」添加' },
    girth: { cols: ['arm', 'chest', 'waist', 'hip', 'thigh', 'calf'], empty: '暂无围度记录，点击上方「＋ 围度记录」添加' },
  };
  const viewPages = { basic: 1, girth: 1 };     // 各段独立页码
  const viewRows = { basic: {}, girth: {} };    // 各段当前页：record_date → values（编辑弹窗预填用）
  let activeView = 'basic';
  let editState = null;                         // 编辑模式：{ group, record_date }；null = 添加模式

  // 当前段与页码写入 hash（#basic/2），刷新或保存后仍停在原段原页
  function readHash() {
    const parts = (location.hash || '').replace('#', '').split('/');
    return {
      view: VIEWS[parts[0]] ? parts[0] : 'basic',
      page: Math.max(1, parseInt(parts[1], 10) || 1),
    };
  }
  function syncHash() {
    history.replaceState(null, '', '#' + activeView + '/' + viewPages[activeView]);
  }

  function renderHead() {
    const cols = VIEWS[activeView].cols;
    const head = ['<th>日期</th>'].concat(cols.map(function (k) {
      const unit = UNITS[k] ? ' (' + UNITS[k] + ')' : '';
      return '<th>' + (LABELS[k] || k) + unit + '</th>';
    })).concat(['<th>操作</th>']);
    document.getElementById('recHead').innerHTML = '<tr>' + head.join('') + '</tr>';
  }

  function setActiveView(view) {
    activeView = view;
    document.querySelectorAll('#recSeg button').forEach(function (b) {
      b.classList.toggle('active', b.dataset.view === view);
    });
    renderHead();
  }

  function loadRecords(page) {
    const view = activeView;
    viewPages[view] = Math.max(1, page || 1);
    viewRows[view] = {};
    App.api('/api/body-metrics?group=' + view + '&page=' + viewPages[view] + '&page_size=10').then(function (res) {
      if (view !== activeView) return;   // 已切换视图，丢弃过期响应
      if (!res.list.length && res.page > 1 && res.total > 0) { loadRecords(res.page - 1); return; }
      viewPages[view] = res.page;
      document.getElementById('recTotal').textContent = res.total;
      const cols = VIEWS[view].cols;
      const tbody = document.getElementById('recBody');
      if (!res.list.length) {
        tbody.innerHTML = '<tr><td colspan="' + (cols.length + 2) + '"><div class="empty-state"><div class="icon">📭</div>' + VIEWS[view].empty + '</div></td></tr>';
      } else {
        tbody.innerHTML = res.list.map(function (r) {
          const vals = r.values || {};
          viewRows[view][r.record_date] = vals;
          const cells = cols.map(k => '<td class="num">' + (vals[k] != null ? vals[k] : '—') + '</td>').join('');
          return '<tr><td class="num">' + r.record_date + '</td>' + cells +
            '<td class="row-actions">' +
            '<button class="btn btn-sm" data-act="edit" data-date="' + r.record_date + '">编辑</button>' +
            '<button class="btn btn-sm btn-danger" data-act="del" data-date="' + r.record_date + '">删除</button>' +
            '</td></tr>';
        }).join('');
      }
      renderPagination(res);
      syncHash();
    }).catch(e => App.toast(e.message, true));
  }

  function focusList(group) {
    // 新增成功后回到该段第一页（新记录按日期倒序在最前）
    activeView = group;
    viewPages[group] = 1;
    syncHash();
  }

  function renderPagination(res) {
    const wrap = document.getElementById('recPagination');
    if (res.pages <= 1) { wrap.innerHTML = ''; return; }
    let html = '<div class="pagination"><span>共 ' + res.total + ' 条 · 每页 ' + res.page_size + ' 条</span>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page - 1) + '" ' + (res.page <= 1 ? 'disabled' : '') + '>上一页</button>';
    for (let p = 1; p <= res.pages; p++) {
      html += '<button class="btn btn-sm ' + (p === res.page ? 'active' : '') + '" data-pg="' + p + '">' + p + '</button>';
    }
    html += '<button class="btn btn-sm" data-pg="' + (res.page + 1) + '" ' + (res.page >= res.pages ? 'disabled' : '') + '>下一页</button></div>';
    wrap.innerHTML = html;
  }

  /* ---------- 编辑（复用基础/围度弹窗，单条更新） ---------- */
  const EDIT_GROUPS = { basic: '基础', girth: '围度' };
  // 添加态弹窗原始文案（编辑后恢复）
  const ADD_MODAL_TEXT = {
    basic: {
      title: '添加基础记录',
      desc: '身高 · 体重 · 体脂率；留空的项自动沿用该维度最近一次记录的数据。',
      note: '同日重复保存会覆盖当日已填的基础数据；BMI 由身高体重实时计算。',
    },
    girth: {
      title: '添加围度记录',
      desc: '臂围 · 胸围 · 腰围 · 臀围 · 大腿围 · 小腿围；留空的项自动沿用该维度最近一次记录的数据。',
      note: '同日重复保存会覆盖当日已填的围度数据。',
    },
  };

  function setModalText(group, title, desc, note) {
    const modal = document.getElementById(GROUP_MODALS[group]);
    modal.querySelector('.modal-title').textContent = title;
    modal.querySelector('.modal-desc').textContent = desc;
    modal.querySelector('.modal-note').textContent = note;
  }

  function openEdit(group, recordDate) {
    const form = document.getElementById(GROUP_FORMS[group]);
    const vals = (viewRows[group] || {})[recordDate] || {};
    form.reset();
    form.record_date.value = recordDate;
    form.record_date.max = App.todayStr();
    form.record_date.disabled = true; // 编辑锁定日期（单条更新）
    (GROUPS[group] || []).forEach(function (k) {
      const el = form.elements[k];
      if (el) el.value = vals[k] != null ? vals[k] : '';
    });
    const name = EDIT_GROUPS[group] || group;
    setModalText(group, '编辑' + name + '记录', '修改 ' + recordDate + ' 的' + name + '数据；留空的项保持原值不变。', '保存后仅更新当日该组已填写的字段，未填写的字段保留原值。');
    editState = { group: group, record_date: recordDate };
    App.openModal(GROUP_MODALS[group]);
  }

  /* ---------- 4 组添加弹窗 ---------- */
  const GROUP_OPENERS = {
    basic: 'btnAddBasic',
    goal: 'btnAddGoal',
    girth: 'btnAddGirth',
    target: 'btnAddTarget',
  };
  const GROUP_FORMS = {
    basic: 'formBasic',
    goal: 'formGoal',
    girth: 'formGirth',
    target: 'formTarget',
  };
  const GROUP_MODALS = {
    basic: 'modalBasic',
    goal: 'modalGoal',
    girth: 'modalGirth',
    target: 'modalTarget',
  };

  Object.keys(GROUP_OPENERS).forEach(function (group) {
    const opener = document.getElementById(GROUP_OPENERS[group]);
    if (!opener) return;
    opener.addEventListener('click', function () {
      editState = null;
      const form = document.getElementById(GROUP_FORMS[group]);
      form.reset();
      form.record_date.disabled = false;
      form.record_date.value = App.todayStr();
      form.record_date.max = App.todayStr();
      if (ADD_MODAL_TEXT[group]) {
        setModalText(group, ADD_MODAL_TEXT[group].title, ADD_MODAL_TEXT[group].desc, ADD_MODAL_TEXT[group].note);
      }
      // 占位提示：当前该维度最新值（服务端继承兜底，此处仅提示）
      App.api('/api/body-metrics/latest').then(function (snap) {
        (GROUPS[group] || []).forEach(function (key) {
          const el = form.elements[key];
          if (!el) return;
          const cur = snap[key] ? snap[key].value : null;
          el.placeholder = cur != null ? ('沿用 ' + cur) : '新增';
        });
        App.openModal(GROUP_MODALS[group]);
      }).catch(function (e) {
        App.toast(e.message, true);
        App.openModal(GROUP_MODALS[group]);
      });
    });
  });

  Object.keys(GROUP_FORMS).forEach(function (group) {
    const groupForm = document.getElementById(GROUP_FORMS[group]);
    if (!groupForm) return;
    groupForm.addEventListener('submit', function (e) {
      e.preventDefault();
      const form = e.target;
      const values = {};
      (GROUPS[group] || []).forEach(function (k) {
        const el = form.elements[k];
        if (el && el.value !== '') values[k] = parseFloat(el.value);
      });
      if (!Object.keys(values).length) { App.toast('至少填写一个指标', true); return; }
      const editing = editState && editState.group === group;
      if (editing) {
        const date = editState.record_date;
        App.api('/api/body-metrics/' + group + '/' + date, { method: 'PUT', body: { values: values } })
          .then(function () {
            App.closeModal(GROUP_MODALS[group]);
            editState = null;
            App.toast('已更新 ' + date + ' 的记录');
            setTimeout(function () { location.reload(); }, 400);
          })
          .catch(err => App.toast(err.message, true));
      } else {
        const payload = { record_date: form.record_date.value, values: values };
        App.api('/api/body-metrics/' + group, { method: 'POST', body: payload })
          .then(function () {
            App.closeModal(GROUP_MODALS[group]);
            App.toast('已保存（留空项已沿用最近数据）');
            focusList(group);
            setTimeout(function () { location.reload(); }, 400);
          })
          .catch(err => App.toast(err.message, true));
      }
    });
  });

  /* ---------- 操作列：编辑 / 删除（只作用于当前段所属表） ---------- */
  const recBodyEl = document.getElementById('recBody');
  const recSegEl = document.getElementById('recSeg');
  const recPaginationEl = document.getElementById('recPagination');
  if (recBodyEl) recBodyEl.addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-act]');
    if (!btn) return;
    const date = btn.dataset.date;
    const group = activeView;
    if (btn.dataset.act === 'del') {
      const name = EDIT_GROUPS[group];
      App.confirmDialog({ title: '删除' + name + '记录', message: '确定删除 ' + date + ' 的' + name + '记录吗？删除后不可恢复。' })
        .then(function (ok) {
          if (!ok) return;
          App.api('/api/body-metrics/' + group + '/' + date, { method: 'DELETE' })
            .then(function () { App.toast('已删除'); setTimeout(function () { location.reload(); }, 400); })
            .catch(err => App.toast(err.message, true));
        });
      return;
    }
    if (btn.dataset.act === 'edit') openEdit(group, date);
  });

  /* ---------- 分段切换：基础数据 / 围度 ---------- */
  if (recSegEl) recSegEl.addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-view]');
    if (!btn || btn.dataset.view === activeView) return;
    setActiveView(btn.dataset.view);
    loadRecords(viewPages[activeView]);
  });

  if (recPaginationEl) recPaginationEl.addEventListener('click', function (e) {
    const b = e.target.closest('button[data-pg]');
    if (b && !b.disabled) loadRecords(parseInt(b.dataset.pg, 10));
  });

  /* ---------- 指标/档位切换 ---------- */
  const metricSelectEl = document.getElementById('metricSelect');
  const rangeSegEl = document.getElementById('rangeSeg');
  const trendPrevEl = document.getElementById('trendPrev');
  const trendNextEl = document.getElementById('trendNext');
  if (metricSelectEl) metricSelectEl.addEventListener('change', function () {
    loadTrend(this.value, currentRange());
  });
  if (rangeSegEl) rangeSegEl.addEventListener('click', function (e) {
    const b = e.target.closest('button'); if (!b) return;
    Array.prototype.forEach.call(this.children, c => c.classList.remove('active'));
    b.classList.add('active');
    trendAnchor = null;            // 换档位回到最新窗口，长度不同不沿用旧锚点
    loadTrend(document.getElementById('metricSelect').value, b.dataset.range);
    loadCompare();                 // 相对变化率图共用同一区间，随档位一起刷新
  });
  function stepTrend(btn) {
    if (btn.disabled || !btn.dataset.anchor) return;
    trendAnchor = btn.dataset.anchor;
    loadTrend(document.getElementById('metricSelect').value, currentRange());
    loadCompare();
  }
  if (trendPrevEl) trendPrevEl.addEventListener('click', function () { stepTrend(this); });
  if (trendNextEl) trendNextEl.addEventListener('click', function () { stepTrend(this); });
  if (cmpPickerEl) cmpPickerEl.addEventListener('click', function (e) {
    const chip = e.target.closest('button[data-metric]');
    if (!chip) return;
    const key = chip.dataset.metric;
    const i = cmpSelected.indexOf(key);
    if (i >= 0) cmpSelected.splice(i, 1); else cmpSelected.push(key);
    syncChips();
    loadCompare();
  });

  /* 关闭按钮 */
  document.querySelectorAll('[data-close]').forEach(function (el) {
    el.addEventListener('click', function () { App.closeModal(el.dataset.close); });
  });

  /* ---------- Excel 导入 / 导出 ---------- */
  const importBtn = document.getElementById('btnImportExcel');
  const exportBtn = document.getElementById('btnExportExcel');
  const importForm = document.getElementById('formImport');
  const importFile = document.getElementById('importFile');
  const importSubmit = document.getElementById('importSubmit');
  const importCancel = document.getElementById('importCancel');
  const importDone = document.getElementById('importDone');
  const importResult = document.getElementById('importResult');
  let importImported = 0;   // 本次导入成功行数（决定关闭时是否刷新）

  if (importBtn && exportBtn && importForm && importFile && importSubmit && importCancel && importDone && importResult) {
  // 打开导入弹窗：重置状态
  importBtn.addEventListener('click', function () {
    importForm.reset();
    importResult.style.display = 'none';
    importResult.innerHTML = '';
    importSubmit.disabled = false;
    importSubmit.textContent = '开始导入';
    importCancel.style.display = '';
    importDone.style.display = 'none';
    importImported = 0;
    App.openModal('modalImport');
  });

  // 导出：直接触发下载（同站 GET 自动携带会话）
  exportBtn.addEventListener('click', function () {
    window.location.href = '/api/body-metrics/export';
  });

  // 导入：multipart 上传（App.api 仅支持 JSON，此处原生 fetch，错误处理口径一致）
  importForm.addEventListener('submit', function (e) {
    e.preventDefault();
    const file = importFile.files[0];
    if (!file) { App.toast('请先选择 .xlsx 文件', true); return; }
    const fd = new FormData();
    fd.append('file', file);
    importSubmit.disabled = true;
    importSubmit.textContent = '导入中…';
    fetch('/api/body-metrics/import', { method: 'POST', body: fd })
      .then(function (res) {
        return res.json().catch(function () { return null; }).then(function (body) {
          if (res.status === 401) { location.href = '/login'; throw new Error('未登录'); }
          if (!res.ok) throw new Error((body && body.error) ? body.error : ('请求失败（' + res.status + '）'));
          return body;
        });
      })
      .then(function (data) { showImportResult(data); })
      .catch(function (err) {
        App.toast(err.message, true);
        importSubmit.disabled = false;
        importSubmit.textContent = '开始导入';
      });
  });

  // 导入结果：全部成功 → 关闭并刷新；存在失败 → 弹窗内展示明细，由「完成」按钮关闭并刷新
  function showImportResult(data) {
    const failed = data.failed || [];
    importImported = data.imported || 0;
    const ok = importImported > 0;
    let html = '<div class="summary">';
    if (!failed.length) {
      html += '<span class="ok">导入成功：' + importImported + ' 条记录已写入（留空列已沿用最近数据）</span>';
    } else {
      html += '<span class="fail">导入完成：' + importImported + ' 条成功，' + failed.length + ' 条失败已跳过</span>';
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
    importResult.innerHTML = html;
    importResult.style.display = 'block';

    if (!failed.length) {
      App.toast('已导入 ' + importImported + ' 条记录');
      setTimeout(function () { location.reload(); }, 500);
    } else {
      importSubmit.disabled = true;
      importSubmit.textContent = '开始导入';
      importCancel.style.display = 'none';
      importDone.style.display = '';
      if (ok) App.toast('已导入 ' + importImported + ' 条，另有 ' + failed.length + ' 条失败');
      else App.toast('导入失败 ' + failed.length + ' 条，请修正后重试', true);
    }
  }

  // 「完成」：关闭弹窗；本次有成功写入则刷新记录列表
  importDone.addEventListener('click', function () {
    App.closeModal('modalImport');
    if (importImported > 0) setTimeout(function () { location.reload(); }, 200);
  });
  }

  /* ---------- 初始化 ---------- */
  if (chartEl && window.INIT_TREND) {
    trendAnchor = window.INIT_TREND.anchor || null;
    updateTrendNav(window.INIT_TREND);
    renderTrend(window.INIT_TREND);
    syncChips();
    loadCompare();
  }
  if (recBodyEl) {
    const initial = readHash();
    setActiveView(initial.view);
    loadRecords(initial.page);
  }
  window.addEventListener('resize', function () {
    if (chart) chart.resize();
    if (cmpChart) cmpChart.resize();
  });
})();
