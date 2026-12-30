/* 昨日饮食报告（AI）页面脚本：桌面/手机共用；数据走 /api/diet/report，动态内容一律转义。 */
(function () {
  'use strict';

  const app = document.getElementById('dietReportApp');
  if (!app) return;

  const esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };
  const el = function (id) { return document.getElementById(id); };
  const body = el('drBody');
  const regenBtn = el('drRegenBtn');
  const staleEl = el('drStale');
  const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const CONFIDENCE_LABEL = { high: '高', medium: '中', low: '低' };

  const state = {
    date: app.dataset.date || '',
    yesterday: app.dataset.yesterday || '',
    data: null,
    loading: false,
    polling: null,
  };

  function pad(n) { return n < 10 ? '0' + n : String(n); }

  function parseISO(iso) {
    const parts = (iso || '').split('-');
    return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  }

  function toISO(d) {
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }

  function shiftDate(iso, delta) {
    const d = parseISO(iso);
    d.setDate(d.getDate() + delta);
    return toISO(d);
  }

  function fmtDate(iso) {
    const d = parseISO(iso);
    return (d.getMonth() + 1) + '月' + d.getDate() + '日';
  }

  function fmtWeekday(iso) {
    return WEEKDAYS[parseISO(iso).getDay()];
  }

  function fmtDateTime(raw) {
    if (!raw) return '';
    const d = new Date(raw);
    if (isNaN(d.getTime())) return '';
    return (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  function fmtNum(value, key) {
    if (value == null) return '—';
    const num = Number(value);
    if (!isFinite(num)) return '—';
    if (key === 'energy_kcal' || Math.abs(num - Math.round(num)) < 0.05) {
      return Math.round(num).toLocaleString('en-US');
    }
    return (Math.round(num * 10) / 10).toLocaleString('en-US', { maximumFractionDigits: 1 });
  }

  function toneClass(tone) {
    if (tone === 'good') return 'dr-tone-good';
    if (tone === 'warn') return 'dr-tone-warn';
    return 'dr-tone-gray';
  }

  function tag(text, tone) {
    if (!text) return '';
    return '<span class="dr-tag ' + toneClass(tone) + '">' + esc(text) + '</span>';
  }

  function isYesterday() { return state.date === state.yesterday; }

  function updateHeader() {
    el('drDateLabel').textContent = fmtDate(state.date);
    el('drWeekday').textContent = fmtWeekday(state.date);
    const sub = el('drSub');
    if (sub) {
      sub.textContent = isYesterday()
        ? 'AI 根据昨天的饮食记录估算营养素，并给出简短点评'
        : 'AI 根据 ' + fmtDate(state.date) + ' 的饮食记录估算营养素，并给出简短点评';
    }
    const nextBtn = el('drNextBtn');
    if (nextBtn) {
      nextBtn.disabled = state.date >= state.yesterday;
    }
    const backBtn = el('drBackYesterday');
    if (backBtn) {
      backBtn.hidden = isYesterday();
    }
    const meta = el('drGenMeta');
    const data = state.data;
    if (meta) {
      if (data && data.generated_at && data.status === 'ready') {
        meta.innerHTML = '<span class="dr-tag dr-tone-good">AI 生成</span><span class="num">' + esc(fmtDateTime(data.generated_at)) + ' 生成</span>';
      } else {
        meta.innerHTML = '';
      }
    }
  }

  function updateRegenButton() {
    if (!regenBtn) return;
    const data = state.data;
    const hasRecord = !!(data && data.facts_summary && data.facts_summary.has_record);
    const busy = state.loading || (data && data.status === 'generating');
    regenBtn.hidden = !hasRecord;
    regenBtn.disabled = busy || !hasRecord;
    regenBtn.setAttribute('aria-busy', busy ? 'true' : 'false');
    if (busy) {
      regenBtn.innerHTML = '<span class="dr-spin" aria-hidden="true"></span>生成中…';
    } else if (data && data.status === 'ready') {
      regenBtn.textContent = '重新生成';
    } else {
      regenBtn.textContent = '生成报告';
    }
  }

  function setStale(data) {
    if (!staleEl) return;
    if (data && data.status === 'ready' && data.stale) {
      staleEl.hidden = false;
      staleEl.textContent = '当天记录有更新，本报告基于旧记录生成，可点击「重新生成」刷新。';
    } else {
      staleEl.hidden = true;
      staleEl.textContent = '';
    }
  }

  function renderState(title, desc, actionHtml) {
    return '<section class="card dr-state-card">' +
      '<div class="dr-state-title">' + esc(title) + '</div>' +
      (desc ? '<div class="dr-state-desc">' + esc(desc) + '</div>' : '') +
      (actionHtml ? '<div class="dr-state-actions">' + actionHtml + '</div>' : '') +
      '</section>';
  }

  function renderSummary(report) {
    return '<section class="dr-summary-block" aria-label="AI 总结">' +
      '<div class="dr-eyebrow"><i></i>AI 总结</div>' +
      '<p class="dr-summary-text">' + esc(report.summary || '') + '</p>' +
      '</section>';
  }

  function renderMacro(report) {
    const items = (report.macro && report.macro.items) || [];
    if (!items.length) return '';
    const tiles = items.map(function (item) {
      const targetText = item.target == null
        ? '<span>未设目标</span>'
        : '<span>/ ' + esc(fmtNum(item.target, item.key)) + ' ' + esc(item.unit || '') + '</span>';
      return '<div class="dr-mtile">' +
        '<div class="dr-mtile-head"><span class="dr-mtile-name">' + esc(item.label || '') + '</span>' + tag(item.level, item.level_tone) + '</div>' +
        '<div class="dr-mtile-val num"><b>' + esc(fmtNum(item.intake, item.key)) + '</b>' + targetText + '</div>' +
        (item.comment ? '<div class="dr-mtile-cmt">' + esc(item.comment) + '</div>' : '') +
        '</div>';
    }).join('');
    return '<section class="card dr-macro-card" aria-label="热量与三大营养素">' +
      '<div class="dr-mtiles">' + tiles + '</div>' +
      '</section>';
  }

  function sourceHtml(item) {
    const source = item.source || 'ai';
    if (source === 'library') {
      return '<span class="dr-src dr-src-lib">食物库核算</span>';
    }
    if (source === 'supplement') {
      return '<span class="dr-src dr-src-sup">补剂</span>';
    }
    if (source === 'mixed') {
      return '<span class="dr-src dr-src-sup">食物库 + 补剂</span>';
    }
    const conf = CONFIDENCE_LABEL[item.confidence] || '';
    return '<span class="dr-src dr-src-ai">AI 估算' + (conf ? ' · 置信度' + conf : '') + '</span>';
  }

  function renderNutrientItem(item) {
    return '<div class="dr-nrow">' +
      '<div class="dr-nr-top"><span class="dr-nr-name">' + esc(item.name || '') + '</span>' + tag(item.level, item.level_tone) + '</div>' +
      (item.amount_text ? '<div class="dr-nr-val num">' + esc(item.amount_text) + '</div>' : '') +
      (item.ref_text ? '<div class="dr-nr-ref">' + esc(item.ref_text) + '</div>' : '') +
      (item.role ? '<div class="dr-nr-role">' + esc(item.role) + '</div>' : '') +
      (item.note ? '<div class="dr-nr-note">' + esc(item.note) + '</div>' : '') +
      '<div class="dr-nr-src">' + sourceHtml(item) + '</div>' +
      '</div>';
  }

  function renderGroups(report) {
    const groups = report.groups || [];
    return groups.map(function (group) {
      const items = group.items || [];
      const isOther = group.key === 'other';
      if (!items.length && !group.summary && !group.verdict && !isOther) return '';
      const verdictTone = items.length && items.every(function (it) { return it.level_tone === 'warn'; })
        ? 'warn'
        : (items.some(function (it) { return it.level_tone === 'good'; }) ? 'good' : 'gray');
      let inner = '';
      if (items.length) {
        inner = '<div class="dr-nlist">' + items.map(renderNutrientItem).join('') + '</div>';
      } else if (isOther) {
        inner = '<div class="dr-other-empty">未记录酒精摄入</div>';
      }
      return '<section class="card dr-group">' +
        '<div class="dr-group-head">' +
          '<div class="dr-group-ttl"><h2>' + esc(group.label || '') + '</h2>' +
          (group.desc ? '<span class="dr-group-desc">' + esc(group.desc) + '</span>' : '') + '</div>' +
          tag(group.verdict, verdictTone) +
        '</div>' +
        (group.summary ? '<p class="dr-gsum">' + esc(group.summary) + '</p>' : '') +
        inner +
        '</section>';
    }).join('');
  }

  function renderTakeaways(report) {
    const highlights = report.highlights || [];
    const suggestions = report.suggestions || [];
    if (!highlights.length && !suggestions.length) return '';
    let left = '';
    if (highlights.length) {
      left = '<div class="dr-tk-col"><div class="dr-subh">值得肯定</div><div class="dr-tk-list">' +
        highlights.map(function (text) {
          return '<div class="dr-tk"><span class="dr-tk-ic">✓</span><span>' + esc(text) + '</span></div>';
        }).join('') + '</div></div>';
    }
    let right = '';
    if (suggestions.length) {
      right = '<div class="dr-tk-col"><div class="dr-subh">可以试试</div><div class="dr-sg-list">' +
        suggestions.map(function (item, idx) {
          return '<div class="dr-sg"><span class="dr-sg-no num">' + (idx + 1) + '</span><div>' +
            '<div class="dr-sg-tt">' + esc(item.title || '') + '</div>' +
            (item.detail ? '<div class="dr-sg-dd">' + esc(item.detail) + '</div>' : '') +
            '</div></div>';
        }).join('') + '</div></div>';
    }
    return '<section class="card dr-takeaways">' +
      '<div class="dr-card-head"><h2>点评与建议</h2><span class="dr-card-note">仅基于当天记录，不构成医疗建议</span></div>' +
      '<div class="dr-two">' + left + right + '</div>' +
      '</section>';
  }

  function renderNotes(report) {
    const caveats = report.caveats || [];
    const fixed = '数值来自食物库核算（中国食物成分表等）与 AI 估算（依据食物名称和份量）。营养参考值取自《中国居民膳食营养素参考摄入量（2023）》成年人数据，仅用于判断大致多少。本报告仅作饮食参考，不构成医疗或营养诊断建议。';
    const parts = caveats.concat([fixed]);
    return '<div class="dr-notes"><b>数据说明</b> ' + parts.map(esc).join(' ') + '</div>';
  }

  function renderReady(data) {
    const report = data.report || {};
    return renderSummary(report) + renderMacro(report) + renderGroups(report) + renderTakeaways(report) + renderNotes(report);
  }

  function render() {
    const data = state.data;
    updateHeader();
    updateRegenButton();
    if (!data) {
      body.innerHTML = '<div class="dr-state">加载失败</div>';
      return;
    }
    setStale(data);
    const fs = data.facts_summary || {};
    const isYest = isYesterday();
    if (!fs.has_record) {
      body.innerHTML = renderState(
        isYest ? '昨天没有饮食记录' : '当天没有饮食记录',
        '有饮食记录后，每天凌晨 1:00 会自动生成前一天的饮食报告。',
        '<a class="btn btn-primary" href="/diet">去记录饮食</a>'
      );
      return;
    }
    if (data.status === 'generating') {
      body.innerHTML = renderState('正在生成饮食报告…', '稍等片刻，页面会自动刷新。', '');
      return;
    }
    if (data.status === 'failed') {
      const msg = (data.error && data.error.message) ? data.error.message : '生成失败，请稍后重试。';
      body.innerHTML = renderState('饮食报告生成失败', msg, '<button type="button" class="btn btn-primary" id="drRetryBtn">重试</button>');
      const retry = el('drRetryBtn');
      if (retry) retry.addEventListener('click', regenerate);
      return;
    }
    if (data.status === 'none') {
      body.innerHTML = renderState(
        '尚未生成饮食报告',
        '有饮食记录时，每天凌晨 1:00 会自动生成；也可以现在手动生成。',
        '<button type="button" class="btn btn-primary" id="drEmptyGenBtn">生成报告</button>'
      );
      const emptyGen = el('drEmptyGenBtn');
      if (emptyGen) emptyGen.addEventListener('click', regenerate);
      return;
    }
    if (data.status === 'ready') {
      body.innerHTML = renderReady(data);
      if (data.unread) markViewed();
      return;
    }
    body.innerHTML = '<div class="dr-state">暂无内容</div>';
  }

  function stopPolling() {
    if (state.polling) {
      clearTimeout(state.polling);
      state.polling = null;
    }
  }

  function schedulePoll() {
    stopPolling();
    state.polling = setTimeout(function () {
      if (state.data && state.data.status === 'generating') load();
    }, 3000);
  }

  function markViewed() {
    App.api('/api/diet/report/viewed', { method: 'POST', body: { date: state.date } })
      .then(function () {
        if (state.data) state.data.unread = false;
      })
      .catch(function () { /* 未读标记失败不影响阅读 */ });
  }

  function load() {
    state.loading = true;
    updateRegenButton();
    App.api('/api/diet/report?date=' + encodeURIComponent(state.date))
      .then(function (data) {
        state.loading = false;
        state.data = data;
        render();
        if (data.status === 'generating') schedulePoll();
        else stopPolling();
      })
      .catch(function (err) {
        state.loading = false;
        App.toast(err.message || '加载失败', true);
        if (!state.data) {
          body.innerHTML = '<div class="dr-state">加载失败，请稍后重试</div>';
        }
        updateRegenButton();
      });
  }

  function regenerate() {
    if (state.loading) return;
    state.loading = true;
    updateRegenButton();
    Array.prototype.forEach.call(document.querySelectorAll('#drEmptyGenBtn, #drRetryBtn'), function (btn) {
      btn.disabled = true;
      btn.innerHTML = '<span class="dr-spin" aria-hidden="true"></span>生成中…';
    });
    App.api('/api/diet/report/regenerate', { method: 'POST', body: { date: state.date } })
      .then(function () {
        state.loading = false;
        load();
      })
      .catch(function (err) {
        state.loading = false;
        App.toast(err.message || '生成失败', true);
        load();
      });
  }

  function setDate(iso) {
    if (!iso || iso === state.date) return;
    stopPolling();
    state.date = iso;
    state.data = null;
    try {
      const url = new URL(location.href);
      url.searchParams.set('date', iso);
      history.replaceState(null, '', url.toString());
    } catch (e) { /* URL 更新失败不影响切换 */ }
    body.innerHTML = '<div class="dr-state">加载中…</div>';
    updateHeader();
    updateRegenButton();
    load();
  }

  function bind() {
    if (regenBtn) regenBtn.addEventListener('click', regenerate);
    const prevBtn = el('drPrevBtn');
    if (prevBtn) prevBtn.addEventListener('click', function () { setDate(shiftDate(state.date, -1)); });
    const nextBtn = el('drNextBtn');
    if (nextBtn) nextBtn.addEventListener('click', function () {
      const next = shiftDate(state.date, 1);
      if (next <= state.yesterday) setDate(next);
    });
    const backBtn = el('drBackYesterday');
    if (backBtn) backBtn.addEventListener('click', function () { setDate(state.yesterday); });
  }

  bind();
  updateHeader();
  load();
})();