/* 状态记录页：月历（阶段三档圆点 + 有记录标记）、当日各记录项就地填写、全部记录分页列表、
   类型筛选、勾选批量删除；列表行内编辑走弹窗，详情复用 base.html 通用弹窗 #modalDetail。
   评分按类型区分：食欲为五档单选（level），情绪为四象限多选（state），肌肉疼痛 / 炎症 / 恢复为 0~5 星级（star）。 */
(function () {
  const App = window.App;

  const TYPES = window.STATE_TYPES || [];
  // 手机端把食欲 / 心情 / 肌肉疼痛入口迁到饮食、首页与健身训练页，状态记录页只保留炎症与恢复。
  const MOBILE_EXTERNAL_TYPES = ['appetite', 'mood', 'myalgia'];
  function detailTypes() {
    return document.body.classList.contains('mobile-view')
      ? TYPES.filter(function (t) { return MOBILE_EXTERNAL_TYPES.indexOf(t) === -1; })
      : TYPES;
  }
  const TYPE_LABELS = window.STATE_TYPE_LABELS || {};
  const MOOD_TYPE = 'mood';
  const APPETITE_TYPE = 'appetite';
  const APPETITE_LIST = window.APPETITE_LEVELS || [];
  const APPETITE_LABEL = {};
  APPETITE_LIST.forEach(function (s) { APPETITE_LABEL[s.key] = s.label; });
  const MOOD_LIST = window.MOOD_STATES || [];
  const MOOD_LABEL = {};
  const MOOD_HINT = {};
  MOOD_LIST.forEach(function (s) { MOOD_LABEL[s.key] = s.label; MOOD_HINT[s.key] = s.hint; });
  const TYPE_TAG = {
    appetite: 'tag-appetite', myalgia: 'tag-gray', inflammation: 'tag-inflam',
    mood: 'tag-mood', recovery: 'tag-recovery',
  };
  const BLOCK_PLACEHOLDER = {
    appetite: '如：午餐量偏少 / 有点不想吃',
    myalgia: '如：大腿前侧酸胀，上下楼明显',
    inflammation: '如：膝盖轻微发热',
    mood: '【可多选】',
    recovery: '如：睡眠充足、精力恢复 / 仍感疲惫',
  };
  const PHASE_SHORT = {
    menstrual: '经期', follicular: '卵泡期', follicular_pre: '排卵前期', ovulation_day: '排卵日',
    follicular_post: '排卵后期', luteal_early: '黄体期', luteal_mid: '黄体期', luteal_late: '黄体期',
  };
  const PHASE_GROUP_TAG = { menses: 'tag-phase-menses', foll: 'tag-phase-foll', luteal: 'tag-phase-luteal' };

  const state = {
    cal: window.INIT_CAL,
    daily: window.INIT_DAILY || {},
    selected: window.INIT_DATE || window.TODAY_STR,
    renderedDay: window.INIT_DATE || window.TODAY_STR, // 当前 DOM 中「当日状态」对应的日期，防止换日瞬间把旧输入写到新日期
    page: 1,
    filterType: '',
    checked: {},   // key = id:type → {id, type}
    editingId: null,
    formStar: null,  // 弹窗表单当前星级：null=未评，0=最低分，1~5
    formState: [],   // 弹窗表单情绪多选：已选键数组
    formLevel: null, // 弹窗表单食欲档位：null=未评或档位键
    starCur: {},     // 内联星级：type → null | 0 | 1~5
    moodCur: [],     // 内联情绪多选：已选键数组
    appetiteCur: {}, // 内联食欲档位：type → null | 档位键
  };

  function monthStr(year, month) { return year + '-' + String(month).padStart(2, '0'); }
  function dateOf(s) { const p = s.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function addMonths(s, n) { const d = dateOf(s + '-01'); d.setMonth(d.getMonth() + n); return monthStr(d.getFullYear(), d.getMonth() + 1); }
  function esc(s) { return App.escapeHtml(s == null ? '' : s); }
  function isMood(type) { return type === MOOD_TYPE; }
  function isAppetite(type) { return type === APPETITE_TYPE; }
  function moodClass(key) { return 'mood-' + key.replace(/_/g, '-'); }

  /* ---------- 食欲五档单选 chip ---------- */
  function appetiteChipsHtml(selected) {
    return APPETITE_LIST.map(function (l) {
      const on = selected === l.key;
      return '<button type="button" class="appetite-chip' + (on ? ' on' : '') +
        '" data-appetite="' + l.key + '" aria-pressed="' + on + '">' + esc(l.label) + '</button>';
    }).join('');
  }
  function appetiteTagHtml(level, label) {
    const text = label || APPETITE_LABEL[level];
    if (!text) return '<span class="dd-empty">—</span>';
    return '<span class="appetite-tag">' + esc(text) + '</span>';
  }

  /* ---------- 情绪四象限多选 chip ---------- */
  function moodChipsHtml(selected) {
    const set = new Set(selected || []);
    return MOOD_LIST.map(function (s) {
      const on = set.has(s.key);
      return '<button type="button" class="mood-chip ' + moodClass(s.key) + (on ? ' on' : '') +
        '" data-mood="' + s.key + '" aria-pressed="' + on + '">' +
        '<span class="mc-label">' + esc(s.label) + '</span>' +
        '<span class="mc-hint">' + esc(s.hint) + '</span></button>';
    }).join('');
  }

  function moodTagsHtml(keys) {
    if (!keys || !keys.length) return '<span class="dd-empty">—</span>';
    return '<span class="mood-tag-list">' + keys.map(function (k) {
      return '<span class="tag no-dot mood-tag ' + moodClass(k) + '" title="' + esc(MOOD_HINT[k] || '') + '">' +
        esc(MOOD_LABEL[k] || k) + '</span>';
    }).join('') + '</span>';
  }

  /* ---------- 星级展示（静态；null=未评显示 —，0=最低分标注 0 分） ---------- */
  function starHtml(star) {
    if (star == null) return '<span class="dd-empty">—</span>';
    let html = '';
    for (let i = 1; i <= 5; i++) {
      html += '<span class="' + (i <= star ? 'on' : 'off') + '">' + (i <= star ? '★' : '☆') + '</span>';
    }
    const zeroTag = star === 0 ? '<span class="star-zero-tag">0 分</span>' : '';
    return '<span class="dd-stars">' + html + '</span>' + zeroTag;
  }

  /* 列表 / 详情通用评分展示：食欲走五档标签，情绪走状态标签，其余走星级 */
  function scoreHtml(r) {
    if (isMood(r.type)) return moodTagsHtml(r.state);
    if (isAppetite(r.type)) return appetiteTagHtml(r.level, r.level_label);
    return starHtml(r.star);
  }

  /* 内联描述框：高度随内容自适应，不出现滚动条（删字后缩回） */
  function fitRemark(el) {
    if (!el || el.tagName !== 'TEXTAREA') return;
    el.style.height = 'auto';
    el.style.height = el.scrollHeight + 'px';
  }

  /* ---------- 月历 ---------- */
  function renderCalendar() {
    const cal = state.cal;
    const firstDay = dateOf(cal.year + '-' + String(cal.month).padStart(2, '0') + '-01');
    const offset = (firstDay.getDay() + 6) % 7; // 周一开头
    document.getElementById('calTitle').textContent = cal.year + ' 年 ' + cal.month + ' 月';

    let html = '';
    for (let i = 0; i < offset; i++) html += '<div class="cal-day cal-empty" aria-hidden="true"></div>';
    cal.days.forEach(function (d) {
      const dd = dateOf(d.date);
      const isToday = d.date === window.TODAY_STR;
      const isSel = d.date === state.selected;
      const phaseTxt = d.phase_key ? (PHASE_SHORT[d.phase_key] || d.phase_label || '') : '';
      html += '<button type="button" class="cal-day' + (d.phase_group ? ' ph-' + d.phase_group : '') +
        (isSel ? ' selected' : '') + (isToday ? ' today-cell' : '') + '" data-date="' + d.date + '"' +
        ' aria-label="' + d.date + ' ' + esc(phaseTxt) + '" aria-pressed="' + isSel + '">' +
        '<div class="cd-num num">' + dd.getDate() + '</div>' +
        (phaseTxt ? '<div class="cd-phase">' + esc(phaseTxt) + '</div>' : '') +
        (d.has_record ? '<span class="cd-dot"></span>' : '') + '</button>';
    });
    document.getElementById('calGrid').innerHTML = html;
  }

  function loadMonth(ym) {
    App.api('/api/state-record/calendar?month=' + ym).then(function (cal) {
      state.cal = cal;
      if (!cal.days.some(d => d.date === state.selected)) {
        state.selected = cal.days[0] ? cal.days[0].date : state.selected;
      }
      renderCalendar();
      loadDaily(state.selected);
    }).catch(e => App.toast(e.message, true));
  }

  /* ---------- 右栏当日详情（各记录项就地填写） ---------- */
  function blockTitle(type) {
    const label = TYPE_LABELS[type] || '';
    return document.body.classList.contains('mobile-view') ? label + '状况' : '今日' + label + '状况';
  }

  function renderDetail(dayStr) {
    dayStr = dayStr || state.selected;
    const day = dateOf(dayStr);
    const weekday = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][(day.getDay() + 6) % 7];
    const dayInfo = (state.cal.days.find(d => d.date === dayStr) || {});
    const phaseTag = dayInfo.phase_group
      ? '<span class="tag no-dot ' + PHASE_GROUP_TAG[dayInfo.phase_group] + '">' + esc(PHASE_SHORT[dayInfo.phase_key] || dayInfo.phase_label) + '</span>'
      : '<span class="tag tag-gray no-dot">未推算</span>';

    let html = '<div class="dd-head"><span class="dd-date num">' + (day.getMonth() + 1) + '月' + day.getDate() + '日</span>' + phaseTag + '</div>' +
      '<div class="dd-meta">' + weekday + (dayStr === window.TODAY_STR ? ' · 今天' : '') + '</div>';

    let blocks = '';
    const visibleTypes = detailTypes();
    visibleTypes.forEach(function (type) {
      const rec = state.daily[type];
      const scoreInput = isMood(type)
        ? '<div class="dd-mood-row" data-state-box="' + type + '">' + moodChipsHtml(rec ? rec.state : []) + '</div>'
        : isAppetite(type)
          ? '<div class="dd-appetite-row" data-appetite-box="' + type + '"></div>'
          : '<div class="dd-star-row" data-star-box="' + type + '"></div>';
      blocks += '<div class="dd-block" data-type="' + type + '">' +
        '<div class="dd-title"><span class="left">' + esc(blockTitle(type)) + '</span>' +
          '<span class="dd-tools">' +
            '<span class="dd-status" data-status="' + type + '"></span>' +
            '<button class="btn btn-sm dd-del" data-del="' + type + '"' + (rec ? '' : ' hidden') + '>删除</button>' +
          '</span>' +
        '</div>' +
        '<div class="dd-inline">' +
          scoreInput +
          '<textarea class="input dd-remark" data-remark="' + type + '" rows="2" maxlength="255" placeholder="' + esc(BLOCK_PLACEHOLDER[type]) + '"></textarea>' +
        '</div></div>';
    });
    html += '<div class="dd-grid">' + blocks + '</div>';

    document.getElementById('dayDetail').innerHTML = html;
    if (document.body.classList.contains('mobile-view')) {
      const grid = document.querySelector('#dayDetail .dd-grid');
      const groups = [
        { title: '饮食与情绪', types: ['appetite', 'mood'] },
        { title: '身体感受', types: ['inflammation', 'myalgia', 'recovery'] },
      ].map(function (group) {
        return { title: group.title, types: group.types.filter(function (t) { return visibleTypes.indexOf(t) >= 0; }) };
      }).filter(function (group) { return group.types.length > 0; });
      const grouped = document.createElement('div');
      grouped.className = 'state-groups';
      groups.forEach(function (group) {
        const section = document.createElement('section');
        section.className = 'state-group';
        const title = document.createElement('h2');
        title.textContent = group.title;
        section.appendChild(title);
        const content = document.createElement('div');
        content.className = 'state-group-list';
        group.types.forEach(function (type) {
          const block = grid.querySelector('.dd-block[data-type="' + type + '"]');
          if (block) content.appendChild(block);
        });
        section.appendChild(content);
        grouped.appendChild(section);
      });
      grid.replaceWith(grouped);
    }
    state.renderedDay = dayStr;

    // 回填当日已有记录；星级三态：null=未评，0=最低分，1~5；情绪为多选键数组；食欲为五档单选键
    state.starCur = {};
    state.moodCur = [];
    state.appetiteCur = {};
    visibleTypes.forEach(function (type) {
      const rec = state.daily[type];
      const s = ensureSave(type);
      clearTimeout(s.timer);
      clearTimeout(s.slowTimer);
      clearTimeout(s.hintTimer);
      s.timer = null;
      if (isMood(type)) {
        const cur = rec && Array.isArray(rec.state) ? rec.state.slice() : [];
        state.moodCur = cur;
        // 以服务端当前值作为「上次已保存」基线，避免补存时重复提交未改动的块
        s.last = rec ? { date: dayStr, score: cur.join(','), remark: rec.remark || null } : null;
      } else if (isAppetite(type)) {
        const cur = rec ? (rec.level || null) : null;
        state.appetiteCur[type] = cur;
        s.last = rec ? { date: dayStr, score: cur || '', remark: rec.remark || null } : null;
        const box = document.querySelector('[data-appetite-box="' + type + '"]');
        box.innerHTML = appetiteChipsHtml(cur);
      } else {
        const cur = rec ? rec.star : null;
        state.starCur[type] = cur;
        s.last = rec ? { date: dayStr, score: cur, remark: rec.remark || null } : null;
        const box = document.querySelector('[data-star-box="' + type + '"]');
        box.innerHTML = App.starWidgetHtml(cur || 0) +
          '<button type="button" class="star-zero" data-zero="' + type + '" title="记为最低分">0</button>' +
          '<span class="star-value" data-star-value="' + type + '"></span>';
      }
      paintInline(type);
      const remarkEl = document.querySelector('[data-remark="' + type + '"]');
      remarkEl.value = rec ? (rec.remark || '') : '';
      fitRemark(remarkEl);
    });
  }

  /* 内联块评分绘制：星级高亮 / 0 按钮激活 / 分值标签；情绪为 chip 选中态 */
  function paintInline(type) {
    if (isMood(type)) {
      const box = document.querySelector('[data-state-box="' + type + '"]');
      if (!box) return;
      const set = new Set(state.moodCur);
      box.querySelectorAll('[data-mood]').forEach(function (b) {
        const on = set.has(b.dataset.mood);
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', String(on));
      });
      return;
    }
    if (isAppetite(type)) {
      const box = document.querySelector('[data-appetite-box="' + type + '"]');
      if (!box) return;
      const cur = state.appetiteCur[type];
      box.querySelectorAll('[data-appetite]').forEach(function (b) {
        const on = cur === b.dataset.appetite;
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', String(on));
      });
      return;
    }
    const cur = state.starCur[type];
    const box = document.querySelector('[data-star-box="' + type + '"]');
    if (!box) return;
    box.querySelectorAll('.sw-star').forEach(function (s) {
      s.classList.toggle('on', cur != null && parseInt(s.dataset.v, 10) <= cur);
    });
    const zeroBtn = box.querySelector('[data-zero]');
    if (zeroBtn) zeroBtn.classList.toggle('active', cur === 0);
    const val = box.querySelector('[data-star-value]');
    if (val) val.textContent = cur === 0 ? '0 分' : '';
  }

  /* 情绪 chip 多选切换（保持点选顺序，去重） */
  function toggleMood(list, key) {
    const i = list.indexOf(key);
    if (i >= 0) list.splice(i, 1);
    else list.push(key);
    return list;
  }

  /* ---------- 自动保存 ----------
     停顿 800ms 落库；切换日期 / 失焦 / 离开页面前立即补存。
     保存成功后只回写本块状态，不重绘「当日状态」——整块重绘会把其他还没保存的输入一起清空。 */
  const SAVE_DELAY = 800;
  const HINT_MS = 1600;
  const saveState = {}; // type → {timer, hintTimer, busy, pending, last, promise}

  function ensureSave(type) {
    return saveState[type] || (saveState[type] = {
      timer: null, slowTimer: null, hintTimer: null, busy: false, pending: false, last: null, promise: null,
    });
  }

  function readPayload(type) {
    const el = document.querySelector('[data-remark="' + type + '"]');
    const payload = {
      // 以 DOM 实际对应的日期为准：换日加载中旧块仍可编辑时，写回的仍是旧日期
      date: state.renderedDay,
      type: type,
      remark: el ? ((el.value || '').trim() || null) : null,
    };
    if (isMood(type)) payload.state = state.moodCur.slice();
    else if (isAppetite(type)) payload.level = state.appetiteCur[type] || null;
    else payload.star = state.starCur[type];
    return payload;
  }

  /* 块内极小状态提示：保存中… / 已保存（1.6s 自动消失）/ 保存失败可点击重试 */
  function setHint(type, kind, text) {
    const el = document.querySelector('[data-status="' + type + '"]');
    if (!el) return;
    const s = ensureSave(type);
    clearTimeout(s.hintTimer);
    el.className = 'dd-status' + (kind ? ' ' + kind : '');
    el.textContent = text || '';
    if (kind === 'saved') {
      s.hintTimer = setTimeout(function () {
        el.className = 'dd-status';
        el.textContent = '';
      }, HINT_MS);
    }
  }

  function applySaved(type, row, day) {
    if (day === state.renderedDay) {
      state.daily[type] = row;
      const del = document.querySelector('[data-del="' + type + '"]');
      if (del) del.hidden = false;
    }
    // 月历圆点就地补上，不重拉整月
    const cell = (state.cal.days || []).find(function (d) { return d.date === day; });
    if (cell && !cell.has_record) {
      cell.has_record = true;
      renderCalendar();
    }
  }

  /* 有记录走 PUT，无记录走 POST；同类型串行，输入期间的改动排队补存 */
  function doSave(type, keepalive) {
    const s = ensureSave(type);
    clearTimeout(s.timer);
    s.timer = null;
    if (s.busy) { s.pending = true; return s.promise || Promise.resolve(); }

    const payload = readPayload(type);
    const rec = state.daily[type];
    const hasScore = isMood(type)
      ? (payload.state || []).length > 0
      : isAppetite(type) ? !!payload.level : payload.star != null;
    if (!rec && !hasScore && !payload.remark) { setHint(type, '', ''); return Promise.resolve(); }
    const scoreKey = isMood(type)
      ? (payload.state || []).join(',')
      : isAppetite(type) ? (payload.level || '') : payload.star;
    if (s.last && s.last.date === payload.date && s.last.score === scoreKey && s.last.remark === payload.remark) {
      return Promise.resolve();
    }

    s.busy = true;
    // 快请求不闪烁提示，超过 300ms 才显示「保存中…」
    clearTimeout(s.slowTimer);
    s.slowTimer = setTimeout(function () {
      if (s.busy) setHint(type, 'saving', '保存中…');
    }, 300);
    const opts = rec
      ? { method: 'PUT', body: payload }
      : { method: 'POST', body: payload };
    if (keepalive) opts.keepalive = true;

    s.promise = App.api('/api/state-record' + (rec ? '/' + rec.id : ''), opts)
      .then(function (row) {
        clearTimeout(s.slowTimer);
        s.last = { date: payload.date, score: scoreKey, remark: payload.remark };
        applySaved(type, row, payload.date);
        if (payload.date === state.renderedDay) {
          setHint(type, 'saved', '已保存');
          loadList(state.page);
        }
      })
      .catch(function (err) {
        clearTimeout(s.slowTimer);
        if (payload.date === state.renderedDay) setHint(type, 'error', '保存失败，点此重试');
        App.toast(err.message, true);
      })
      .then(function () {
        s.busy = false;
        s.promise = null;
        if (s.pending) { s.pending = false; return doSave(type); }
      });
    return s.promise;
  }

  function scheduleSave(type, delay) {
    const s = ensureSave(type);
    clearTimeout(s.timer);
    s.timer = setTimeout(function () { doSave(type); }, delay == null ? SAVE_DELAY : delay);
  }

  /* 切日、删除、离开页面前补存全部改动；返回 Promise 供需要「先存后删」的流程等待 */
  function flushAll(keepalive) {
    return Promise.all(TYPES.map(function (type) { return doSave(type, keepalive); }));
  }

  function delInline(type) {
    const rec = state.daily[type];
    if (!rec) return;
    App.confirmDialog({ title: '删除记录', message: '确定删除这条记录吗？删除后不可恢复。' })
      .then(function (ok) {
        if (!ok) return;
        flushAll().then(function () {
          App.api('/api/state-record/' + rec.id + '?type=' + type, { method: 'DELETE' })
            .then(function () { App.toast('已删除'); reloadAll(); })
            .catch(err => App.toast(err.message, true));
        });
      });
  }

  function loadDaily(day) {
    App.api('/api/state-record/daily?date=' + day).then(function (res) {
      if (day !== state.selected) return; // 快速切换日期时丢弃过期响应，避免渲染错日数据
      state.daily = res.records || {};
      renderDetail(day);
    }).catch(e => App.toast(e.message, true));
  }

  /* ---------- 全部记录列表 ---------- */
  function loadList(page) {
    state.page = page || 1;
    const qs = 'page=' + state.page + '&page_size=10' + (state.filterType ? '&type=' + state.filterType : '') +
      (document.body.classList.contains('mobile-view') ? '&exclude=' + MOBILE_EXTERNAL_TYPES.join(',') : '');
    App.api('/api/state-record?' + qs).then(function (res) {
      if (!res.list.length && res.page > 1 && res.total > 0) { loadList(res.page - 1); return; }
      const tbody = document.getElementById('recordBody');
      if (!res.list.length) {
        tbody.innerHTML = '<tr><td colspan="6"><div class="empty-state">暂无记录，可在右侧「当日状态」直接填写</div></td></tr>';
      } else {
        tbody.innerHTML = res.list.map(function (r) {
          const key = r.id + ':' + r.type;
          const checked = state.checked[key] ? 'checked' : '';
          return '<tr>' +
            '<td class="cell-check"><input type="checkbox" class="batch-row" value="' + esc(key) + '" ' + checked + ' aria-label="选择记录"></td>' +
            '<td class="num cell-lead" data-label="">' + esc(r.date) + '</td>' +
            '<td data-label="类型"><span class="tag ' + (TYPE_TAG[r.type] || 'tag-gray') + '">' + esc(r.type_label) + '</span></td>' +
            '<td data-label="状态 / 程度">' + scoreHtml(r) + '</td>' +
            '<td class="desc-cell" data-label="描述" title="' + esc(r.remark || '') + '">' + esc(r.remark || '—') + '</td>' +
            '<td class="row-actions" data-label="操作">' +
              '<button class="btn btn-sm" data-act="view" data-row=\'' + JSON.stringify(r).replace(/'/g, "&#39;") + '\'>查看详情</button>' +
              '<button class="btn btn-sm" data-act="edit" data-row=\'' + JSON.stringify(r).replace(/'/g, "&#39;") + '\'>编辑</button>' +
              '<button class="btn btn-sm btn-danger" data-act="del" data-id="' + r.id + '" data-type="' + r.type + '">删除</button>' +
            '</td></tr>';
        }).join('');
      }
      syncBatchBtn();
      renderPagination(res);
    }).catch(e => App.toast(e.message, true));
  }

  function renderPagination(res) {
    const wrap = document.getElementById('recordPagination');
    if (res.pages <= 1) { wrap.innerHTML = '<div class="pagination"><span>共 ' + res.total + ' 条 · 每页 ' + res.page_size + ' 条</span></div>'; return; }
    let html = '<div class="pagination"><span>共 ' + res.total + ' 条 · 每页 ' + res.page_size + ' 条</span>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page - 1) + '" ' + (res.page <= 1 ? 'disabled' : '') + '>上一页</button>';
    for (let p = 1; p <= res.pages; p++) html += '<button class="btn btn-sm ' + (p === res.page ? 'active' : '') + '" data-pg="' + p + '">' + p + '</button>';
    html += '<button class="btn btn-sm" data-pg="' + (res.page + 1) + '" ' + (res.page >= res.pages ? 'disabled' : '') + '>下一页</button></div>';
    wrap.innerHTML = html;
  }

  /* ---------- 勾选 / 批量删除 ---------- */
  function selectedItems() { return Object.values(state.checked); }
  function syncBatchBtn() {
    const n = selectedItems().length;
    const btn = document.getElementById('btnBatchDelete');
    btn.disabled = n === 0;
    btn.textContent = n ? '删除所选 (' + n + ')' : '删除所选';
    const all = document.getElementById('selectAll');
    const rows = document.querySelectorAll('#recordBody .batch-row');
    all.checked = rows.length > 0 && selectedItems().length === rows.length;
    all.indeterminate = selectedItems().length > 0 && selectedItems().length < rows.length;
  }

  document.getElementById('recordBody').addEventListener('change', function (e) {
    const cb = e.target.closest('.batch-row');
    if (!cb) return;
    const [id, type] = cb.value.split(':');
    if (cb.checked) state.checked[cb.value] = { id: Number(id), type };
    else delete state.checked[cb.value];
    syncBatchBtn();
  });

  document.getElementById('selectAll').addEventListener('change', function () {
    document.querySelectorAll('#recordBody .batch-row').forEach(function (cb) {
      const [id, type] = cb.value.split(':');
      cb.checked = document.getElementById('selectAll').checked;
      if (cb.checked) state.checked[cb.value] = { id: Number(id), type };
      else delete state.checked[cb.value];
    });
    syncBatchBtn();
  });

  document.getElementById('btnBatchDelete').addEventListener('click', function () {
    const items = selectedItems();
    if (!items.length) return;
    App.confirmDialog({ title: '删除所选', message: '确定删除选中的 ' + items.length + ' 条记录？删除后不可恢复。' })
      .then(function (ok) {
        if (!ok) return;
        flushAll().then(function () {
          return App.api('/api/state-record/batch-delete', { method: 'POST', body: { items } });
        }).then(function (res) {
          App.toast('已删除 ' + (res.deleted || []).length + ' 条');
          state.checked = {};
          reloadAll();
        }).catch(err => App.toast(err.message, true));
      });
  });

  /* ---------- 行操作：查看 / 编辑 / 删除 ---------- */
  document.getElementById('recordBody').addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-act]');
    if (!btn) return;
    if (btn.dataset.act === 'view') {
      openDetail(JSON.parse(btn.dataset.row));
      return;
    }
    if (btn.dataset.act === 'del') {
      const id = Number(btn.dataset.id), type = btn.dataset.type;
      App.confirmDialog({ title: '删除记录', message: '确定删除这条记录吗？删除后不可恢复。' })
        .then(function (ok) {
          if (!ok) return;
          flushAll().then(function () {
            App.api('/api/state-record/' + id + '?type=' + type, { method: 'DELETE' })
              .then(function () { App.toast('已删除'); reloadAll(); })
              .catch(err => App.toast(err.message, true));
          });
        });
      return;
    }
    openForm(JSON.parse(btn.dataset.row));
  });

  /* 内联评分：情绪 chip 多选 / 星级点击（失败重试）/ 删除 */
  document.getElementById('dayDetail').addEventListener('click', function (e) {
    const moodEl = e.target.closest('[data-mood]');
    if (moodEl) {
      const type = moodEl.closest('.dd-block').dataset.type;
      toggleMood(state.moodCur, moodEl.dataset.mood);
      paintInline(type);
      scheduleSave(type, 0);
      return;
    }
    const appEl = e.target.closest('[data-appetite]');
    if (appEl) {
      const type = appEl.closest('.dd-block').dataset.type;
      const key = appEl.dataset.appetite;
      // 单选：再次点击已选项取消，回到未评
      state.appetiteCur[type] = state.appetiteCur[type] === key ? null : key;
      paintInline(type);
      scheduleSave(type, 0);
      return;
    }
    const starEl = e.target.closest('.sw-star');
    if (starEl) {
      const type = starEl.closest('.dd-block').dataset.type;
      state.starCur[type] = parseInt(starEl.dataset.v, 10);
      paintInline(type);
      scheduleSave(type, 0);
      return;
    }
    const zeroBtn = e.target.closest('[data-zero]');
    if (zeroBtn) {
      state.starCur[zeroBtn.dataset.zero] = 0;
      paintInline(zeroBtn.dataset.zero);
      scheduleSave(zeroBtn.dataset.zero, 0);
      return;
    }
    const retry = e.target.closest('.dd-status.error');
    if (retry) { doSave(retry.dataset.status); return; }
    const delBtn = e.target.closest('[data-del]');
    if (delBtn) delInline(delBtn.dataset.del);
  });

  /* 描述框输入时随内容自适应增高 + 防抖自动保存；中文输入法组字中不落库，组字结束再排一次 */
  document.getElementById('dayDetail').addEventListener('input', function (e) {
    const el = e.target.closest('.dd-remark');
    if (!el) return;
    fitRemark(el);
    if (!e.isComposing) scheduleSave(el.dataset.remark);
  });
  document.getElementById('dayDetail').addEventListener('compositionend', function (e) {
    const el = e.target.closest('.dd-remark');
    if (!el) return;
    fitRemark(el);
    scheduleSave(el.dataset.remark);
  });
  /* 失焦立即补存，不等防抖计时 */
  document.getElementById('dayDetail').addEventListener('focusout', function (e) {
    const el = e.target.closest('.dd-remark');
    if (el) doSave(el.dataset.remark);
  });

  /* 关页/切后台前补存（keepalive 让请求在页面卸载后仍能发出） */
  window.addEventListener('pagehide', function () { flushAll(true); });
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') flushAll(true);
  });

  /* ---------- 详情弹窗（复用 base.html 通用 #modalDetail） ---------- */
  function openDetail(r) {
    const scoreLabel = isMood(r.type) ? '情绪状态' : isAppetite(r.type) ? '食欲状况' : '星级';
    const scoreValue = isMood(r.type)
      ? (r.state && r.state.length
        ? r.state.map(function (k) {
          return '<span class="tag no-dot mood-tag ' + moodClass(k) + '">' + esc(MOOD_LABEL[k] || k) +
            '（' + esc(MOOD_HINT[k] || '') + '）</span>';
        }).join('')
        : '—')
      : isAppetite(r.type)
        ? (r.level_label || APPETITE_LABEL[r.level] || '—')
        : (r.star == null ? '—' : (r.star === 0 ? '☆☆☆☆☆ 0 分' : '★'.repeat(r.star) + '☆'.repeat(5 - r.star)));
    document.getElementById('detailTitle').textContent = '记录详情';
    document.getElementById('detailSub').innerHTML =
      '<span class="dl-sub">' + esc(r.date) + ' · <span class="tag ' + (TYPE_TAG[r.type] || 'tag-gray') + '">' + esc(r.type_label) + '</span></span>';
    document.getElementById('detailBody').innerHTML =
      '<div class="dl-grid">' +
      '<div class="dl-item"><span class="dl-label">日期</span><span class="dl-value num">' + esc(r.date) + '</span></div>' +
      '<div class="dl-item"><span class="dl-label">类型</span><span class="dl-value">' + esc(r.type_label) + '</span></div>' +
      '<div class="dl-item"><span class="dl-label">' + scoreLabel + '</span><span class="dl-value mood-tag-list">' + scoreValue + '</span></div>' +
      '</div>' +
      '<div class="dl-remark">' + esc(r.remark || '—') + '</div>';
    App.openModal('modalDetail');
  }

  /* 弹窗表单星级绘制：null=未评，0=最低分，1~5 */
  function paintFormStars() {
    const cur = state.formStar;
    const box = document.getElementById('formScore');
    box.querySelectorAll('.sw-star').forEach(function (s) {
      s.classList.toggle('on', cur != null && parseInt(s.dataset.v, 10) <= cur);
    });
    const zeroBtn = box.querySelector('[data-form-zero]');
    if (zeroBtn) zeroBtn.classList.toggle('active', cur === 0);
    const val = box.querySelector('#formStarValue');
    if (val) val.textContent = cur === 0 ? '0 分' : '';
  }

  /* 弹窗评分区按类型切换：情绪四象限多选 / 其余星级 */
  function renderFormScore(type) {
    const label = document.getElementById('formScoreLabel');
    const box = document.getElementById('formScore');
    const remark = document.querySelector('#formRecord textarea[name="remark"]');
    if (isMood(type)) {
      label.textContent = '情绪状态';
      if (remark) remark.placeholder = '【可多选】';
      box.innerHTML = '<div class="mood-chips">' + moodChipsHtml(state.formState) + '</div>' +
        '<div class="star-hint">可多选，可空</div>';
      return;
    }
    if (isAppetite(type)) {
      label.textContent = '食欲状况';
      if (remark) remark.placeholder = BLOCK_PLACEHOLDER.appetite;
      box.innerHTML = '<div class="appetite-chips">' + appetiteChipsHtml(state.formLevel) + '</div>' +
        '<div class="star-hint">单选，可空，再次点击取消</div>';
      return;
    }
    label.textContent = '星级';
    if (remark) remark.placeholder = '如：大腿前侧酸胀 / 膝盖轻微发热 / 睡眠充足、仍感疲惫';
    box.innerHTML = '<div class="dd-star-row">' + App.starWidgetHtml(state.formStar || 0) +
      '<button type="button" class="star-zero" data-form-zero title="记为最低分">0</button>' +
      '<span class="star-value" id="formStarValue"></span><span class="star-hint">可空</span></div>';
    paintFormStars();
  }

  /* ---------- 新增 / 编辑弹窗 ---------- */
  function openForm(row) {
    state.editingId = row ? row.id : null;
    const form = document.getElementById('formRecord');
    form.reset();
    form.elements.id.value = row ? row.id : '';
    form.elements.date.value = row ? row.date : state.selected;
    form.elements.type.value = row ? row.type : (TYPES[0] || '');
    // 编辑时类型不可改：类型决定落在哪张表，改类型请删除后重建
    form.elements.type.disabled = !!row;
    form.elements.remark.value = row ? (row.remark || '') : '';
    document.getElementById('recordModalTitle').textContent = row ? '编辑状态记录' : '新增状态记录';
    const type = form.elements.type.value;
    state.formStar = row && !isMood(row.type) && !isAppetite(row.type) ? row.star : null;
    state.formState = row && isMood(row.type) && Array.isArray(row.state) ? row.state.slice() : [];
    state.formLevel = row && isAppetite(row.type) ? (row.level || null) : null;
    renderFormScore(type);
    App.openModal('modalRecord');
  }

  document.getElementById('formScore').addEventListener('click', function (e) {
    const moodEl = e.target.closest('[data-mood]');
    if (moodEl) {
      toggleMood(state.formState, moodEl.dataset.mood);
      renderFormScore(MOOD_TYPE);
      return;
    }
    const appEl = e.target.closest('[data-appetite]');
    if (appEl) {
      const key = appEl.dataset.appetite;
      state.formLevel = state.formLevel === key ? null : key;
      renderFormScore(APPETITE_TYPE);
      return;
    }
    const s = e.target.closest('.sw-star');
    if (s) { state.formStar = parseInt(s.dataset.v, 10); paintFormStars(); return; }
    if (e.target.closest('[data-form-zero]')) { state.formStar = 0; paintFormStars(); }
  });

  // 新增时切换记录类型，评分区跟着切换
  document.querySelector('#formRecord select[name="type"]').addEventListener('change', function (e) {
    renderFormScore(e.target.value);
  });

  document.getElementById('formRecord').addEventListener('submit', function (e) {
    e.preventDefault();
    const form = e.target;
    const type = form.elements.type.value;
    const payload = {
      date: form.elements.date.value,
      type: type,
      remark: form.elements.remark.value.trim() || null,
    };
    if (isMood(type)) payload.state = state.formState.slice();
    else if (isAppetite(type)) payload.level = state.formLevel || null;
    else payload.star = state.formStar;  // null=未评，0=最低分，1~5
    const req = state.editingId
      ? flushAll().then(function () {
          return App.api('/api/state-record/' + state.editingId, { method: 'PUT', body: payload });
        })
      : flushAll().then(function () {
          return App.api('/api/state-record', { method: 'POST', body: payload });
        });
    req.then(function () {
      App.closeModal('modalRecord');
      App.toast(state.editingId ? '记录已保存' : '记录已新增');
      reloadAll();
    }).catch(err => App.toast(err.message, true));
  });

  /* ---------- 月历交互 ---------- */
  document.getElementById('calGrid').addEventListener('click', function (e) {
    const cell = e.target.closest('.cal-day[data-date]');
    if (!cell || cell.dataset.date === state.selected) return;
    const target = cell.dataset.date;
    // 先把当前日期的输入补存完再换日，换日会重绘当日块
    flushAll().then(function () {
      state.selected = target;
      renderCalendar();
      loadDaily(target);
    });
  });

  document.getElementById('btnPrevMonth').addEventListener('click', function () {
    flushAll().then(function () { loadMonth(addMonths(monthStr(state.cal.year, state.cal.month), -1)); });
  });
  document.getElementById('btnNextMonth').addEventListener('click', function () {
    flushAll().then(function () { loadMonth(addMonths(monthStr(state.cal.year, state.cal.month), 1)); });
  });
  document.getElementById('btnGoToday').addEventListener('click', function () {
    flushAll().then(function () {
      state.selected = window.TODAY_STR;
      loadMonth(window.TODAY_STR.slice(0, 7));
    });
  });

  /* ---------- 类型筛选 ---------- */
  document.getElementById('typeSeg').addEventListener('click', function (e) {
    const btn = e.target.closest('button[data-type]');
    if (!btn) return;
    state.filterType = btn.dataset.type;
    document.querySelectorAll('#typeSeg button').forEach(function (b) { b.classList.toggle('active', b === btn); });
    loadList(1);
  });

  document.getElementById('recordPagination').addEventListener('click', function (e) {
    const b = e.target.closest('button[data-pg]');
    if (b && !b.disabled) loadList(parseInt(b.dataset.pg, 10));
  });

  document.querySelectorAll('[data-close]').forEach(function (el) {
    el.addEventListener('click', function () { App.closeModal(el.dataset.close); });
  });

  function reloadAll() {
    state.checked = {};
    loadMonth(monthStr(state.cal.year, state.cal.month));
    loadList(state.page);
  }

  /* ---------- 初始化 ---------- */
  renderCalendar();
  renderDetail();
  loadList(1);
})();
