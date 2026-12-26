/* 手机端状态快捷记录：食欲（饮食页）/ 心情（首页）/ 肌肉疼痛（健身训练页）
   与状态记录页共用 /api/state-record 接口和五类数据结构，只负责单个记录项的弹窗填写与回显。 */
(function () {
  const App = window.App;
  if (!App) return;

  const APPETITE_LEVELS = [
    ['none', '无食欲'],
    ['low', '食欲冷淡'],
    ['normal', '食欲正常'],
    ['slightly_high', '食欲略高'],
    ['high', '食欲亢奋'],
  ];
  const MOOD_STATES = [
    ['positive_high', '积极高唤醒', '兴奋、愉悦'],
    ['positive_low', '积极低唤醒', '放松、冷静'],
    ['negative_high', '消极高唤醒', '焦虑、易怒、敏感'],
    ['negative_low', '消极低唤醒', '无聊、疲惫、低落'],
  ];
  const STAR_TEXT = ['无痛', '很轻', '轻度', '中度', '明显', '严重'];

  const CFG = {
    appetite: {
      type: 'appetite',
      title: '食欲状况',
      prompt: '记录一下今天的食欲吧~',
      noun: '食欲状况',
      placeholder: '简单描述一下今天的食欲（可选）',
      saved: '食欲状况已记录',
      updated: '食欲状况已更新',
    },
    mood: {
      type: 'mood',
      title: '心情记录',
      prompt: '记录一下今天的心情吧~',
      noun: '心情',
      placeholder: '想补充点什么（可选）',
      saved: '心情已记录',
      updated: '心情已更新',
    },
    myalgia: {
      type: 'myalgia',
      title: '肌肉疼痛',
      prompt: '记录一下今天的肌肉疼痛状况吧~',
      noun: '肌肉疼痛程度',
      placeholder: '哪里疼痛、持续多久等（可选）',
      saved: '肌肉疼痛已记录',
      updated: '肌肉疼痛已更新',
    },
  };

  const PROMPT_LABELS = {
    appetite: '食欲状况',
    mood: '心情记录',
    myalgia: '肌肉疼痛状况',
  };

  function syncPrompt(btn) {
    if (!btn) return;
    const type = btn.dataset.quickState;
    const today = App.todayStr();
    const date = btn.dataset.date || today;
    const show = btn.dataset.quickPrompt === '1' && date === today;
    let dot = btn.querySelector('.quick-state-dot');
    if (show) {
      btn.classList.add('has-unread');
      if (!dot) {
        dot = document.createElement('span');
        dot.className = 'quick-state-dot';
        dot.setAttribute('aria-hidden', 'true');
        btn.appendChild(dot);
      }
      btn.setAttribute('aria-label', (PROMPT_LABELS[type] || '') + '（今日未记录）');
    } else {
      btn.classList.remove('has-unread');
      if (dot) dot.remove();
      btn.removeAttribute('aria-label');
    }
  }

  function syncAllPrompts() {
    document.querySelectorAll('[data-quick-state]').forEach(syncPrompt);
  }

  let mask = null;
  let current = null;
  let activeBtn = null;
  let recordId = null;
  let recordDate = '';
  let openSeq = 0;
  let saving = false;
  let level = null;
  let states = [];
  let star = null;

  function dateText(iso) {
    const parts = String(iso || '').split('-');
    if (parts.length !== 3) return iso || '';
    const today = App.todayStr();
    const year = parseInt(parts[0], 10);
    const month = parseInt(parts[1], 10);
    const day = parseInt(parts[2], 10);
    const base = (parts[0] === today.slice(0, 4) ? '' : year + '年') + month + '月' + day + '日';
    return iso === today ? base + ' · 今天' : base;
  }

  function setDateUI(iso) {
    if (!mask) return;
    const sub = mask.querySelector('#qsSub');
    const input = mask.querySelector('#qsDate');
    if (sub) sub.textContent = dateText(iso);
    if (input) input.value = iso;
  }

  function markTodayViewed() {
    const btn = activeBtn;
    if (!btn || !current || btn.dataset.quickPrompt !== '1') return;
    // 点开即视为看过：当天未填提示立即清除（不依赖是否保存），并落库供跨页面/跨设备生效
    btn.dataset.quickPrompt = '0';
    syncPrompt(btn);
    App.api('/api/state-record/quick-viewed', {
      method: 'POST',
      body: { type: current.type, date: App.todayStr() },
    }).catch(function () {});
  }

  function buildModal() {
    mask = document.createElement('div');
    mask.id = 'quickStateMask';
    mask.className = 'modal-mask quick-state-mask';
    mask.innerHTML =
      '<div class="modal quick-state-modal" role="dialog" aria-modal="true" aria-labelledby="qsTitle">' +
        '<div class="qs-head">' +
          '<div class="qs-head-main">' +
            '<div class="modal-title" id="qsTitle"></div>' +
            '<div class="qs-prompt" id="qsPrompt"></div>' +
          '</div>' +
          '<button type="button" class="qs-close" id="qsClose" aria-label="关闭">×</button>' +
        '</div>' +
        '<label class="qs-date-pick" for="qsDate">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="5.5" width="16" height="14" rx="3"/><path d="M8 3.5v4M16 3.5v4M4 10h16"/></svg>' +
          '<span id="qsSub"></span>' +
          '<svg class="qs-date-caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg>' +
          '<input class="qs-date-input" id="qsDate" type="date" aria-label="选择记录日期">' +
        '</label>' +
        '<form id="qsForm" novalidate>' +
          '<div class="qs-body" id="qsBody"></div>' +
          '<label class="qs-remark-wrap">' +
            '<span>备注（可选）</span>' +
            '<textarea class="input qs-remark" id="qsRemark" rows="2" maxlength="255"></textarea>' +
          '</label>' +
          '<div class="modal-actions qs-actions">' +
            '<button type="button" class="btn" id="qsCancel">取消</button>' +
            '<button type="submit" class="btn btn-primary" id="qsSave">保存</button>' +
          '</div>' +
        '</form>' +
      '</div>';
    document.body.appendChild(mask);

    mask.querySelector('#qsClose').addEventListener('click', close);
    mask.querySelector('#qsCancel').addEventListener('click', close);
    mask.querySelector('#qsForm').addEventListener('submit', submit);
    mask.querySelector('#qsDate').addEventListener('change', onDateChange);
    mask.querySelector('#qsBody').addEventListener('click', function (e) {
      const b = e.target.closest('button');
      if (!b || !current) return;
      if (current.type === 'appetite' && b.dataset.level) {
        level = b.dataset.level;
        paint();
      } else if (current.type === 'mood' && b.dataset.mood) {
        const i = states.indexOf(b.dataset.mood);
        if (i >= 0) states.splice(i, 1); else states.push(b.dataset.mood);
        paint();
      } else if (current.type === 'myalgia' && b.dataset.star != null) {
        star = parseInt(b.dataset.star, 10);
        paint();
      }
    });
  }

  function close() {
    if (mask) App.closeModal('quickStateMask');
  }

  function paint() {
    if (!mask || !current) return;
    if (current.type === 'appetite') {
      mask.querySelectorAll('[data-level]').forEach(function (b) {
        const on = b.dataset.level === level;
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', String(on));
      });
    } else if (current.type === 'mood') {
      mask.querySelectorAll('[data-mood]').forEach(function (b) {
        const on = states.indexOf(b.dataset.mood) >= 0;
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', String(on));
      });
    } else if (current.type === 'myalgia') {
      mask.querySelectorAll('[data-star]').forEach(function (b) {
        const v = parseInt(b.dataset.star, 10);
        b.classList.toggle('on', star != null && (v === 0 ? star === 0 : v <= star));
      });
      const txt = mask.querySelector('#qsStarText');
      if (txt) txt.textContent = star == null ? '' : (star + ' 分' + (star === 0 ? ' · 无痛' : ' · ' + STAR_TEXT[star]));
    }
  }

  function renderField(cfg) {
    const body = mask.querySelector('#qsBody');
    if (cfg.type === 'appetite') {
      body.innerHTML = '<div class="qs-label">选择当天的食欲状况</div><div class="qs-chips qs-chips-appetite" role="group">' +
        APPETITE_LEVELS.map(function (it) {
          return '<button type="button" class="qs-chip" data-level="' + it[0] + '" aria-pressed="false">' + it[1] + '</button>';
        }).join('') + '</div>';
    } else if (cfg.type === 'mood') {
      body.innerHTML = '<div class="qs-label">此刻的心情 <span>可多选</span></div><div class="qs-chips qs-mood-grid" role="group">' +
        MOOD_STATES.map(function (it) {
          return '<button type="button" class="qs-chip qs-mood-chip" data-mood="' + it[0] + '" aria-pressed="false"><b>' + it[1] + '</b><small>' + it[2] + '</small></button>';
        }).join('') + '</div>';
    } else {
      body.innerHTML = '<div class="qs-label">肌肉疼痛程度</div>' +
        '<div class="qs-stars" role="group">' +
          ['1', '2', '3', '4', '5'].map(function (v) {
            return '<button type="button" class="qs-star" data-star="' + v + '" aria-label="' + v + ' 分">★</button>';
          }).join('') +
          '<button type="button" class="qs-zero" data-star="0">无痛</button>' +
        '</div><div class="qs-star-hint" id="qsStarText"></div>';
    }
    paint();
  }

  function resetAndLoad(seq) {
    saving = false;
    recordId = null;
    level = null;
    states = [];
    star = null;

    const dateInput = mask.querySelector('#qsDate');
    const remark = mask.querySelector('#qsRemark');
    const saveBtn = mask.querySelector('#qsSave');
    const body = mask.querySelector('#qsBody');
    if (dateInput) dateInput.disabled = false;
    if (remark) {
      remark.value = '';
      remark.placeholder = current.placeholder;
    }
    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.textContent = '加载中…';
    }
    if (body) body.innerHTML = '<div class="qs-loading">正在读取当前记录…</div>';

    App.api('/api/state-record/daily?date=' + encodeURIComponent(recordDate)).then(function (res) {
      if (seq !== openSeq || !mask.classList.contains('open')) return;
      const rec = res && res.records ? res.records[current.type] : null;
      if (rec) {
        recordId = rec.id || null;
        if (current.type === 'appetite') level = rec.level || null;
        else if (current.type === 'mood') states = Array.isArray(rec.state) ? rec.state.slice() : [];
        else star = rec.star == null ? null : rec.star;
        mask.querySelector('#qsRemark').value = rec.remark || '';
      }
      renderField(current);
      const btn = mask.querySelector('#qsSave');
      btn.disabled = false;
      btn.textContent = '保存';
    }).catch(function (err) {
      if (seq !== openSeq) return;
      App.toast(err.message || '读取记录失败', true);
      close();
    });
  }

  function onDateChange(e) {
    if (!current) return;
    const iso = e.target.value;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(iso || '')) {
      e.target.value = recordDate;
      return;
    }
    if (iso === recordDate) return;
    if (saving) {
      e.target.value = recordDate;
      App.toast('保存中，请稍候', true);
      return;
    }
    recordDate = iso;
    setDateUI(recordDate);
    if (recordDate === App.todayStr()) markTodayViewed();
    const seq = ++openSeq;
    resetAndLoad(seq);
  }

  function open(btn) {
    const cfg = CFG[btn.dataset.quickState];
    if (!cfg) return;
    if (!mask) buildModal();
    current = cfg;
    activeBtn = btn;
    recordId = null;
    level = null;
    states = [];
    star = null;
    recordDate = btn.dataset.date || '';
    if (!recordDate && typeof window.getDietSelectedDate === 'function') {
      recordDate = window.getDietSelectedDate();
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(recordDate || '')) recordDate = App.todayStr();

    mask.querySelector('#qsTitle').textContent = cfg.title;
    mask.querySelector('#qsPrompt').textContent = cfg.prompt;
    setDateUI(recordDate);
    if (recordDate === App.todayStr()) markTodayViewed();

    const seq = ++openSeq;
    App.openModal('quickStateMask');
    resetAndLoad(seq);
  }

  function submit(e) {
    e.preventDefault();
    if (!current || saving) return;
    if (current.type === 'appetite' && !level) { App.toast('请选择食欲状况', true); return; }
    if (current.type === 'mood' && !states.length) { App.toast('请至少选择一种心情', true); return; }
    if (current.type === 'myalgia' && star == null) { App.toast('请选择疼痛程度', true); return; }

    const payload = {
      date: recordDate,
      type: current.type,
      remark: mask.querySelector('#qsRemark').value.trim() || null,
    };
    if (current.type === 'appetite') payload.level = level;
    else if (current.type === 'mood') payload.state = states.slice();
    else payload.star = star;

    const editing = !!recordId;
    const saveBtn = mask.querySelector('#qsSave');
    const dateInput = mask.querySelector('#qsDate');
    saving = true;
    saveBtn.disabled = true;
    saveBtn.textContent = '保存中…';
    if (dateInput) dateInput.disabled = true;
    App.api(editing ? '/api/state-record/' + recordId : '/api/state-record', {
      method: editing ? 'PUT' : 'POST',
      body: payload,
    }).then(function () {
      saving = false;
      close();
      App.toast(editing ? current.updated : current.saved);
    }).catch(function (err) {
      saving = false;
      saveBtn.disabled = false;
      saveBtn.textContent = '保存';
      if (dateInput) dateInput.disabled = false;
      App.toast(err.message || '保存失败', true);
    });
  }

  document.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-quick-state]');
    if (!btn) return;
    e.preventDefault();
    open(btn);
  });

  window.QuickState = { sync: syncPrompt };
  syncAllPrompts();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', syncAllPrompts);
})();