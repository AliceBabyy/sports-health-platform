/* 手机端壳层公共脚本（app/static/mobile/js/app.js，独立于桌面 common.js）：通用 fetch/弹窗/Excel 等工具 + 底部抽屉 + 视口同步。
   业务页面交互脚本暂共用 /static/js/*.js；手机端页面可自由改布局，不影响桌面 common.js。 */
(function () {
  /* 详情弹窗 kv 网格行（值允许少量受控 HTML，用户文本须先 escapeHtml） */
  function kvRows(pairs) {
    return '<div class="dl-grid">' + pairs.map(function (p) {
      return '<div class="dl-item"><span class="dl-label">' + p[0] + '</span><span class="dl-value">' + p[1] + '</span></div>';
    }).join('') + '</div>';
  }

  const App = {
    /** 计划/记录状态标签：计划=绿色(tag-mint)、记录=灰色(tag-gray)，三模块唯一口径（2026-11-04 抽出）；text 可覆盖默认文案 */
    statusTag: function (status, text) {
      const planned = status === 'planned';
      return '<span class="tag ' + (planned ? 'tag-mint' : 'tag-gray') + ' no-dot">' + (text || (planned ? '计划' : '记录')) + '</span>';
    },
    /** 列表类位置单行摘要：折叠换行与连续空白，按字符数截断后加省略号；填写弹窗仍展示原文 */
    previewText: function (text, limit) {
      const max = limit || 15;
      const s = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
      const chars = Array.from(s);
      return chars.length > max ? chars.slice(0, max).join('') + '…' : s;
    },
    /** 读 tokens.css 的设计令牌：ECharts 等读不到 CSS 变量的地方统一走这里，令牌仍是唯一来源（fallback 仅防样式未加载） */
    cssVar: function (name, fallback) {
      const v = getComputedStyle(document.documentElement).getPropertyValue(name);
      return v ? v.trim() : (fallback || '');
    },
    bindBatchDelete: function (bodyId, allId, buttonId, endpoint, reload) {
      const body = document.getElementById(bodyId);
      const all = document.getElementById(allId);
      const button = document.getElementById(buttonId);
      const selected = () => Array.from(body.querySelectorAll('.batch-row:checked')).map(el => Number(el.value));
      const update = () => {
        const rows = body.querySelectorAll('.batch-row');
        const count = selected().length;
        button.disabled = count === 0;
        button.textContent = count ? '删除所选 (' + count + ')' : '删除所选';
        all.checked = rows.length > 0 && count === rows.length;
        all.indeterminate = count > 0 && count < rows.length;
      };
      body.addEventListener('change', e => { if (e.target.matches('.batch-row')) update(); });
      all.addEventListener('change', () => {
        body.querySelectorAll('.batch-row').forEach(el => { el.checked = all.checked; });
        update();
      });
      button.addEventListener('click', () => {
        const ids = selected();
        if (!ids.length) return;
        this.confirmDialog({ title: '删除所选', message: '确定删除选中的 ' + ids.length + ' 条计划或记录？删除后不可恢复。' })
          .then(ok => {
            if (!ok) return;
            button.disabled = true;
            this.api(endpoint + '/batch-delete', { method: 'POST', body: { ids } })
              .then(result => {
                this.toast('已删除 ' + result.deleted.length + ' 条');
                reload();
              })
              .catch(err => { this.toast(err.message, true); update(); });
          });
      });
      return { reset: () => { all.checked = false; all.indeterminate = false; update(); } };
    },
    api: async function (path, opts = {}) {
      const options = { headers: { 'Content-Type': 'application/json' }, ...opts };
      if (options.body && typeof options.body === 'object') options.body = JSON.stringify(options.body);
      const res = await fetch(path, options);
      if (res.status === 401) { location.href = '/login'; throw new Error('未登录'); }
      let data = null;
      try { data = await res.json(); } catch (e) { /* 非 JSON 响应 */ }
      if (!res.ok) {
        const msg = (data && data.error) ? data.error : ('请求失败（' + res.status + '）');
        const err = new Error(msg); err.status = res.status;
        if (data && data.errors) err.errors = data.errors;
        if (data && data.warnings) err.warnings = data.warnings;
        throw err;
      }
      return data;
    },

    /* multipart 上传（AI 导入等）：不带 Content-Type，交给浏览器生成 boundary */
    postMultipart: async function (path, formData) {
      const res = await fetch(path, { method: 'POST', body: formData });
      if (res.status === 401) { location.href = '/login'; throw new Error('未登录'); }
      let data = null;
      try { data = await res.json(); } catch (e) { /* 非 JSON 响应 */ }
      if (!res.ok) {
        const msg = (data && data.error) ? data.error : ('请求失败（' + res.status + '）');
        const err = new Error(msg); err.status = res.status; throw err;
      }
      return data;
    },

    /* AI 导入结果附加信息：warnings / 识别内容 / 模型耗时 */
    aiResultHtml: function (data) {
      const ai = data.ai || {};
      let html = '';
      if (ai.warnings && ai.warnings.length) {
        html += '<div class="ai-warnings"><div class="ai-block-title">识别提示</div><ul>';
        ai.warnings.forEach(function (w) { html += '<li>' + App.escapeHtml(w) + '</li>'; });
        html += '</ul></div>';
      }
      if (data.payload) {
        html += '<details class="ai-payload"><summary>查看 AI 识别结果（可用于手动修正）</summary><pre>' +
          App.escapeHtml(JSON.stringify(data.payload, null, 2)) + '</pre></details>';
      }
      if (ai.model) {
        html += '<div class="ai-meta">模型 ' + App.escapeHtml(ai.model) + ' · ' + (ai.elapsed_ms || 0) + ' ms</div>';
      }
      return html;
    },

    /* AI 导入结果下方的操作按钮（撤销 / 改用手动 JSON） */
    aiActionsHtml: function (data) {
      const ids = data.created_ids || [];
      const failed = (data.failed || []).length > 0;
      if (!ids.length && !failed) return '';
      let html = '<div class="ai-actions">';
      if (failed) html += '<button type="button" class="btn btn-sm" data-ai-action="fallback">改用手动 JSON 导入</button>';
      if (ids.length) html += '<button type="button" class="btn btn-sm btn-danger" data-ai-action="undo">撤销本次导入</button>';
      return html + '</div>';
    },

    /* 绑定 AI 结果区按钮：撤销 = 批量删除本次新建记录；回退 = 把识别结果填进 JSON 面板 */
    bindAiActions: function (box, data, opts) {
      if (!box) return;
      const undo = box.querySelector('[data-ai-action="undo"]');
      const fallback = box.querySelector('[data-ai-action="fallback"]');
      if (undo) {
        undo.addEventListener('click', function () {
          App.confirmDialog({
            title: '撤销本次导入',
            message: '将删除本次 AI 导入新建的 ' + (data.created_ids || []).length + ' 条记录，删除后不可恢复。',
            confirmText: '撤销',
          }).then(function (ok) {
            if (!ok) return null;
            return App.api(opts.undoEndpoint, { method: 'POST', body: { ids: data.created_ids } });
          }).then(function (res) {
            if (!res) return;
            App.toast('已撤销本次导入');
            if (opts.onUndone) opts.onUndone();
          }).catch(function (err) { App.toast(err.message, true); });
        });
      }
      if (fallback) {
        fallback.addEventListener('click', function () {
          if (opts.onFallback) opts.onFallback(data.payload || {});
        });
      }
    },

    toast: function (msg, isError = false) {
      const wrap = document.getElementById('toastWrap') || (() => {
        const w = document.createElement('div'); w.id = 'toastWrap'; w.className = 'toast-wrap';
        document.body.appendChild(w); return w;
      })();
      const el = document.createElement('div');
      el.className = 'toast' + (isError ? ' error' : '');
      el.textContent = msg;
      wrap.appendChild(el);
      requestAnimationFrame(() => el.classList.add('show'));
      setTimeout(() => { el.classList.remove('show'); setTimeout(() => el.remove(), 220); }, 2600);
    },

    openModal(id) { const m = document.getElementById(id); if (m) { m.classList.add('open'); this.syncModalScroll(); } },
    closeModal(id) { const m = document.getElementById(id); if (m) { m.classList.remove('open'); this.syncModalScroll(); } },
    /* 有弹窗打开时锁住背景滚动（移动端底部抽屉拖动时不带动页面） */
    syncModalScroll() {
      const anyOpen = !!document.querySelector('.modal-mask.open');
      document.documentElement.classList.toggle('modal-open', anyOpen);
    },

    /* ---------- 统一「查看详情」内容（健身/游泳/舞蹈；记录列表与总览单条弹窗共用，2026-12-10） ----------
       返回 { title, sub, html }，由调用方决定填进哪个弹窗；用户文本一律先 escapeHtml。 */
    detailHtml(kind, row) {
      const esc = this.escapeHtml.bind(this);
      // 心得区块：仅记录态且确实有内容才展示（空心得不占位）
      const hasNote = (n, keys) => !!n && keys.some(k => n[k] != null && String(n[k]).trim() !== '');
      const subOf = (r) => '<span class="dl-sub">' + App.statusTag(r.status) + esc(r.date) + '</span>';
      if (kind === 'training') {
        const rec = row.status === 'recorded';
        let dur = '—';
        if (row.duration_s) {
          dur = this.fmtDuration(row.duration_s);
        } else if (row.start_time && row.end_time) {
          dur = this.fmtDuration(Math.max(0, Math.round((Date.parse(row.end_time) - Date.parse(row.start_time)) / 1000)));
        }
        const kv = [
          ['训练内容', (row.items || []).map(it => it.exercise_name).filter(Boolean).slice(0, 4).join(' + ') || '—'],
          ['起止时间', (row.start_time || row.end_time)
            ? ((row.start_time ? row.start_time.replace('T', ' ').slice(0, 16) : '—') + ' ~ ' + (row.end_time ? row.end_time.replace('T', ' ').slice(0, 16) : '—'))
            : '—'],
          ['时长', dur],
          ['平均心率', row.avg_heart_rate != null ? row.avg_heart_rate + ' bpm' : '—'],
          ['最大心率', row.max_heart_rate != null ? row.max_heart_rate + ' bpm' : '—'],
          ['热量', row.calories != null ? row.calories + ' kcal' : '—'],
          ['热身动作', row.warm_up
            ? '<span class="dl-warmup">' + esc(row.warm_up) + '</span>'
            : '—'],
        ];
        kv.push(
          ['容量', this.fmtVolume(row.total_volume || 0)],
          ['组数', (row.total_sets != null ? row.total_sets : 0) + ' 组'],
          ['动作数', row.item_count + ' 个'],
        );
        const self = this;
        const items = (row.items || []).map(function (it) {
          // 2026-12-24：一个动作可有多行负荷，单元格内逐行对齐展示
          const groups = it.groups || [];
          const cell = function (fn) {
            if (!groups.length) return '—';
            return groups.map(function (g) { return '<div class="dl-load-line">' + esc(fn(g)) + '</div>'; }).join('');
          };
          const w = cell(function (g) { return g.weight_kg != null ? self.weightText(g.weight_kg) : '—'; });
          const s = cell(function (g) { return g.sets != null ? String(g.sets) : '—'; });
          const r = cell(function (g) { return g.reps != null ? g.reps : '—'; });
          const rm = it.remark ? '<div class="dl-item-remark">' + esc(it.remark) + '</div>' : '';
          return '<tr><td>' + esc(it.exercise_name) + rm + '</td>' +
            '<td class="num">' + w + '</td><td class="num">' + s + '</td><td class="num">' + r + '</td></tr>';
        }).join('');
        let html = kvRows(kv);
        if (row.remark) html += '<div class="dl-remark">' + esc(row.remark) + '</div>';
        html += '<div class="dl-block"><div class="dl-block-title">动作明细（' + row.item_count + '）</div>' +
          '<div class="table-wrap"><table class="tbl dl-tbl"><thead><tr><th>动作</th><th>重量 ' + this.weightUnitLabel() + '</th><th>组数</th><th>每组个数</th></tr></thead><tbody>' + items + '</tbody></table></div></div>';
        if (rec && hasNote(row.note, ['rating', 'best_movement', 'notes', 'next_steps'])) {
          const n = row.note;
          html += '<div class="dl-block"><div class="dl-block-title">练后心得</div>' + kvRows([
            ['自我评估', n.rating ? '★'.repeat(n.rating) : '—'],
            ['最佳动作', n.best_movement ? esc(n.best_movement) : '—'],
            ['复盘反思', n.notes ? esc(n.notes) : '—'],
            ['下一步想法', n.next_steps ? esc(n.next_steps) : '—'],
          ]) + '</div>';
        }
        return { title: rec ? '训练记录详情' : '训练计划详情', sub: subOf(row), html: html };
      } else if (kind === 'swim') {
        const rec = row.status === 'recorded';
        let html = kvRows([
          ['距离', row.distance_m != null ? row.distance_m + ' m' : '—'],
          ['时长', this.fmtClock(row.duration_s)],
          ['配速', row.pace != null ? row.pace + ' min/100m' : '—'],
          ['主泳姿', row.main_stroke_label || '—'],
          ['平均心率', row.avg_heart_rate != null ? row.avg_heart_rate + ' bpm' : '—'],
          ['最高心率', row.max_heart_rate != null ? row.max_heart_rate + ' bpm' : '—'],
          ['总划水', row.total_strokes != null ? row.total_strokes + ' 次' : '—'],
          ['趟数', row.laps != null ? row.laps + ' 趟' : '—'],
          ['平均划频', row.avg_stroke_rate != null ? row.avg_stroke_rate + ' 次/分' : '—'],
          ['活动卡路里', row.calories != null ? row.calories + ' kcal' : '—'],
          ['练习计划', row.practice_plan
            ? '<span class="dl-plan">' + esc(App.previewText(row.practice_plan, 15)) + '</span>'
            : '—'],
          ['备注', esc(row.remark || '—')],
        ]);
        if (rec && hasNote(row.note, ['rating', 'stroke_insight', 'notes'])) {
          const n = row.note;
          html += '<div class="dl-block"><div class="dl-block-title">练后心得</div>' + kvRows([
            ['自我评估', n.rating ? '★'.repeat(n.rating) : '—'],
            ['泳姿感悟', n.stroke_insight ? esc(n.stroke_insight) : '—'],
            ['其他', n.notes ? esc(n.notes) : '—'],
          ]) + '</div>';
        }
        return { title: rec ? '游泳记录详情' : '游泳计划详情', sub: subOf(row), html: html };
      } else if (kind === 'dance') {
        const rec = row.status === 'recorded';
        let html = kvRows([
          ['舞种', row.dance_type || '—'],
          ['星级', row.stars != null ? '★'.repeat(row.stars) : '—'],
          ['上课时间', row.start_time || row.end_time ? (row.start_time ? row.start_time.substring(11, 16) : '') + (row.start_time && row.end_time ? '–' : '') + (row.end_time ? row.end_time.substring(11, 16) : '') : '—'],
          ['舞蹈老师', row.teacher || '—'],
          ['风格', row.style || '—'],
          ['时长', this.fmtClock(row.duration_s)],
          ['平均心率', row.avg_heart_rate != null ? row.avg_heart_rate + ' bpm' : '—'],
          ['最大心率', row.max_heart_rate != null ? row.max_heart_rate + ' bpm' : '—'],
          ['总卡路里', row.calories != null ? row.calories + ' kcal' : '—'],
          ['备注', esc(row.remark || '—')],
        ]);
        if (rec && hasNote(row.note, ['rating', 'video_effect', 'notes'])) {
          const n = row.note;
          html += '<div class="dl-block"><div class="dl-block-title">练后心得</div>' + kvRows([
            ['自我评估', n.rating ? '★'.repeat(n.rating) : '—'],
            ['视频效果', n.video_effect ? '★'.repeat(n.video_effect) : '—'],
            ['感悟', n.notes ? esc(n.notes) : '—'],
          ]) + '</div>';
        }
        return { title: rec ? '舞蹈记录详情' : '舞蹈计划详情', sub: subOf(row), html: html };
      }
      return { title: '查看详情', sub: '', html: '' };
    },

    /* 查看详情弹窗（健身/游泳/舞蹈记录操作列共用）：内容统一由 detailHtml 生成 */
    openDetail(kind, row) {
      if (!row) return;
      const d = this.detailHtml(kind, row);
      document.getElementById('detailTitle').textContent = d.title;
      document.getElementById('detailSub').innerHTML = d.sub;
      document.getElementById('detailBody').innerHTML = d.html;
      this.openModal('modalDetail');
    },

    /* 时长：秒 → 展示文本 */
    fmtClock(s) {
      if (s == null) return '—';
      const m = Math.floor(s / 60), ss = s % 60;
      return m + 'm ' + String(ss).padStart(2, '0') + 's';
    },
    fmtMin(s) { return s == null ? '—' : Math.round(s / 60) + '分钟'; },
    /* 配速 min/100m → "2'12\"/100m" */
    fmtPace(pace) {
      if (pace == null) return '—';
      const total = Math.round(pace * 60);
      const m = Math.floor(total / 60), ss = total % 60;
      return m + "'" + String(ss).padStart(2, '0') + '"/100m';
    },
    fmtDuration(s) {
      if (s == null) return '—';
      const h = Math.floor(s / 3600);
      if (h > 0) return h + ' 小时';
      return Math.round(s / 60) + ' 分钟';
    },
    /* ---------- 重量单位（2026-12-24 整改）：手机端取消单位换算，统一 kg 展示与落库 ---------- */
    weightUnit() { return 'kg'; },
    weightUnitLabel() { return 'kg'; },
    setWeightUnit() { /* 手机端统一 kg，不再支持切换 */ },
    kgToUnit(kg) {
      const n = Number(kg);
      return (kg === '' || kg == null || !isFinite(n)) ? null : n;
    },
    /* kg → 展示数值文本（保留最多 2 位小数） */
    weightText(kg) {
      const v = this.kgToUnit(kg);
      if (v == null) return '—';
      return String(Math.round(v * 100) / 100);
    },
    fmtWeight(kg) {
      const t = this.weightText(kg);
      return t === '—' ? t : t + ' kg';
    },
    /* 总容量（kg·次数）→ 整数 + kg */
    fmtVolume(kg) {
      const n = Number(kg);
      const v = isFinite(n) ? Math.max(0, n) : 0;
      return Math.round(v).toLocaleString('en-US') + ' kg';
    },
    /* 输入框文本 → kg 落库值（保留 2 位小数），非法/为空返回 null */
    weightInputToKg(text) {
      const s = String(text == null ? '' : text).trim();
      if (s === '') return null;
      const n = parseFloat(s);
      if (!isFinite(n)) return null;
      return Math.round(n * 100) / 100;
    },
    /* kg 落库值 → 输入框展示文本 */
    weightInputText(kg) {
      if (kg == null || String(kg).trim() === '') return '';
      const t = this.weightText(kg);
      return t === '—' ? '' : t;
    },
    todayStr() {
      const d = new Date();
      return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    },
    fmtDate(s) { return s ? s.slice(0, 10) : '—'; },
    escapeHtml(s) {
      return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    },
    confirm(msg) { return window.confirm(msg); },

    /* ---------- 练后庆祝弹窗（彩带特效；纯展示弹窗，点遮罩/👏 均可关闭） ----------
       opts: { showNote: 是否显示「记录心得」按钮, onNote: 点「记录心得」回调, onClose: 弹窗关闭回调 } */
    celebrate(opts = {}) {
      const showNote = opts.showNote !== false;
      let mask = document.getElementById('celebrateMask');
      if (!mask) {
        mask = document.createElement('div');
        mask.id = 'celebrateMask';
        mask.className = 'modal-mask celebrate-mask';
        mask.innerHTML =
          '<div class="celebrate-stage"></div>' +
          '<div class="modal celebrate-modal">' +
          '<div class="celebrate-emoji">🎉</div>' +
          '<div class="celebrate-title">恭喜完成训练，又是自律的一天！</div>' +
          '<div class="modal-actions celebrate-actions">' +
          '<button type="button" class="btn" id="celebrateNote">记录心得</button>' +
          '<button type="button" class="btn btn-primary" id="celebrateClap">完成👏</button>' +
          '</div></div>';
        document.body.appendChild(mask);
        const self = this;
        mask.addEventListener('click', function (e) {
          if (e.target === mask) { close(); return; }
          const b = e.target.closest('button');
          if (!b) return;
          if (b.id === 'celebrateClap') close();
          else if (b.id === 'celebrateNote') { const cb = mask._onNote; mask._noteOpened = true; close(); if (cb) cb(); }
        });
      }
      function close() {
        App.closeModal('celebrateMask');
        // 彩带下次重画
        setTimeout(function () { const s = mask.querySelector('.celebrate-stage'); if (s) s.innerHTML = ''; }, 400);
        // 走了「记录心得」分支：等心得弹窗关闭后再由 onNote 链路触发收尾；否则直接 onClose
        if (!mask._noteOpened && mask._onClose) { const cb = mask._onClose; mask._onClose = null; cb(); }
      }
      mask._onNote = opts.onNote || null;
      mask._onClose = opts.onClose || null;
      mask._noteOpened = false;
      mask.querySelector('#celebrateNote').style.display = showNote ? '' : 'none';
      mask.classList.add('open');
      // 彩带：80 片，随机颜色/水平位置/下落时长/延迟
      const stage = mask.querySelector('.celebrate-stage');
      stage.innerHTML = '';
      const colors = ['#2dd4bf', '#f59e0b', '#f472b6', '#818cf8', '#38bdf8', '#a3e635'];
      for (let i = 0; i < 80; i++) {
        const p = document.createElement('i');
        p.className = 'confetti';
        p.style.left = Math.random() * 100 + '%';
        p.style.background = colors[i % colors.length];
        p.style.animationDuration = (2.2 + Math.random() * 1.8) + 's';
        p.style.animationDelay = (Math.random() * 0.6) + 's';
        p.style.transform = 'rotate(' + (Math.random() * 360) + 'deg)';
        stage.appendChild(p);
      }
    },

    /* 星级评分小部件 HTML（5 颗可点星星；用法：容器 innerHTML = App.starWidget(3)，监听 .star 的 click） */
    starWidgetHtml(value) {
      let html = '<span class="star-widget">';
      for (let i = 1; i <= 5; i++) {
        html += '<i class="sw-star' + (i <= (value || 0) ? ' on' : '') + '" data-v="' + i + '">★</i>';
      }
      return html + '</span>';
    },
    /* 给容器绑定星级点击：写入隐藏值并刷新高亮。返回当前分值 getter */
    bindStars(containerEl, initial, onSet) {
      function paint(v) {
        containerEl.querySelectorAll('.sw-star').forEach(function (s) {
          s.classList.toggle('on', parseInt(s.dataset.v, 10) <= v);
        });
      }
      let cur = initial || 0;
      paint(cur);
      containerEl.addEventListener('click', function (e) {
        const s = e.target.closest('.sw-star');
        if (!s) return;
        cur = parseInt(s.dataset.v, 10);
        paint(cur);
        if (onSet) onSet(cur);
      });
      return function () { return cur; };
    },

    /* 统一二次确认弹窗（删除等危险操作）→ Promise<boolean>（确认 true / 取消或遮罩点击 false） */
    confirmDialog(opts = {}) {      const o = {
        title: opts.title || '确认操作',
        message: opts.message || '',
        confirmText: opts.confirmText || '确认',
        cancelText: opts.cancelText || '取消',
        danger: opts.danger !== false,
      };
      return new Promise(function (resolve) {
        let mask = document.getElementById('confirmMask');
        const finish = function (ok) {
          const r = mask._resolve;
          mask._resolve = null;
          App.closeModal(mask.id);
          if (r) r(ok);
        };
        if (!mask) {
          mask = document.createElement('div');
          mask.id = 'confirmMask';
          mask.className = 'modal-mask confirm-mask';
          mask.innerHTML =
            '<div class="modal confirm-modal">' +
            '<div class="modal-title confirm-title"></div>' +
            '<div class="modal-desc confirm-msg"></div>' +
            '<div class="modal-actions">' +
            '<button type="button" class="btn confirm-cancel"></button>' +
            '<button type="button" class="btn confirm-ok"></button>' +
            '</div></div>';
          document.body.appendChild(mask);
          mask.addEventListener('click', function (e) {
            if (e.target === mask) { finish(false); return; }
            const b = e.target.closest('button');
            if (!b) return;
            if (b.classList.contains('confirm-ok')) finish(true);
            else if (b.classList.contains('confirm-cancel')) finish(false);
          });
        }
        mask.querySelector('.confirm-title').textContent = o.title;
        mask.querySelector('.confirm-msg').textContent = o.message;
        const ok = mask.querySelector('.confirm-ok');
        ok.textContent = o.confirmText;
        ok.className = 'btn confirm-ok' + (o.danger ? ' danger' : '');
        mask.querySelector('.confirm-cancel').textContent = o.cancelText;
        mask._resolve = resolve;
        mask.classList.add('open');
      });
    },

    /* 统一结果提示弹窗（保存并生效等成功结果居中弹出，替代底部 toast）→ Promise<void> */
    alertDialog(opts = {}) {
      const o = {
        title: opts.title || '操作成功',
        message: opts.message || '',
        confirmText: opts.confirmText || '知道了',
        ok: opts.ok !== false,
      };
      return new Promise(function (resolve) {
        let mask = document.getElementById('alertMask');
        const finish = function () {
          const r = mask._resolve;
          mask._resolve = null;
          App.closeModal(mask.id);
          if (r) r();
        };
        if (!mask) {
          mask = document.createElement('div');
          mask.id = 'alertMask';
          mask.className = 'modal-mask confirm-mask alert-mask';
          mask.innerHTML =
            '<div class="modal confirm-modal alert-modal" role="alertdialog" aria-modal="true">' +
            '<div class="alert-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></div>' +
            '<div class="modal-title confirm-title"></div>' +
            '<div class="modal-desc confirm-msg"></div>' +
            '<div class="modal-actions">' +
            '<button type="button" class="btn btn-primary alert-ok"></button>' +
            '</div></div>';
          document.body.appendChild(mask);
          mask.addEventListener('click', function (e) {
            if (e.target === mask) { finish(); return; }
            if (e.target.closest('.alert-ok')) finish();
          });
          document.addEventListener('keydown', function (e) {
            if ((e.key === 'Escape' || e.key === 'Esc') && mask.classList.contains('open')) finish();
          });
        }
        mask.querySelector('.alert-icon').classList.toggle('error', !o.ok);
        mask.querySelector('.confirm-title').textContent = o.title;
        mask.querySelector('.confirm-msg').textContent = o.message;
        mask.querySelector('.alert-ok').textContent = o.confirmText;
        mask._resolve = resolve;
        App.openModal('alertMask');
      });
    },

    /* 窄屏上下堆叠的工作台（技能/角色/AI 配置）：点击左栏条目或新建后，若编辑区还在屏幕下方就滚到它 */
    revealStacked(el) {
      if (!el) return;
      const r = el.getBoundingClientRect();
      if (r.top > window.innerHeight * 0.45) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    },
  };
  window.App = App;
  document.addEventListener('click', function (e) {
    const mask = e.target.closest('.modal-mask');
    if (!mask || e.target !== mask) return;
    // 显式声明 data-static 的弹窗只能由关闭/取消按钮退出（如随记的阅读与编辑弹窗）。
    if (mask.hasAttribute('data-static')) return;
    // 含表单的弹窗：点击遮罩不关闭——避免误触空白处丢失已填内容（只能由取消/保存按钮关闭）；
    // 纯展示类弹窗（无表单，如总览单日详情、庆祝弹窗）保持遮罩点击即关闭。
    if (mask.querySelector('.modal form, .modal textarea, .modal input, .modal select')) return;
    App.closeModal(mask.id);
  });

  /* ---------- 弹窗内多行文本框：高度随内容自动增长，到达上限后在框内滚动 ---------- */
  (function autoGrowTextareas() {
    const baseCache = new WeakMap();

    /* 基线高度 = 按 rows 撑起的初始高度；量不到（隐藏或尚未布局）时按行高估算 */
    function baseline(el) {
      let base = baseCache.get(el);
      if (base != null) return base;
      base = el.offsetHeight;
      if (!base) {
        const cs = getComputedStyle(el);
        const lh = parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) || 13) * 1.2;
        const pad = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
        const rows = parseInt(el.getAttribute('rows') || '2', 10) || 2;
        base = Math.round(lh * rows + pad);
      }
      baseCache.set(el, base);
      return base;
    }

    /* 增高上限取 CSS 的 max-height（base.css：min(300px, 42vh)；个别字段可用更具体的规则收窄） */
    function limitOf(el) {
      const maxH = parseFloat(getComputedStyle(el).maxHeight);
      return maxH > 0 ? maxH : Math.round(window.innerHeight * 0.5);
    }

    function fit(el) {
      if (!el || el.tagName !== 'TEXTAREA' || typeof el.closest !== 'function') return;
      if (!el.closest('.modal-mask')) return;          // 只作用于弹窗内的填写框
      const min = baseline(el);
      const max = Math.max(min, limitOf(el));
      el.style.height = 'auto';                        // 先归零再量，删字后也能缩回
      const target = Math.min(Math.max(el.scrollHeight, min), max);
      el.style.height = target + 'px';
    }

    function fitAll(root) {
      if (!root) return;
      if (root.tagName === 'TEXTAREA') { fit(root); return; }
      if (typeof root.querySelectorAll !== 'function') return;
      root.querySelectorAll('textarea').forEach(fit);
    }

    /* 输入时即时跟随；中文输入法组字过程中不抖，组字结束后补一次 */
    document.addEventListener('input', function (e) {
      if (!e.target || e.target.tagName !== 'TEXTAREA' || e.isComposing) return;
      fit(e.target);
    });
    document.addEventListener('compositionend', function (e) {
      if (e.target && e.target.tagName === 'TEXTAREA') fit(e.target);
    });

    /* 弹窗打开、弹窗内动态插入条目（如总览单日详情）时补一次测量 */
    function sync(root) {
      if (root) fitAll(root);
    }

    new MutationObserver(function (list) {
      list.forEach(function (mu) {
        if (mu.type === 'attributes') {
          const m = mu.target;
          if (m.classList && m.classList.contains('modal-mask') && m.classList.contains('open')) sync(m);
          return;
        }
        mu.addedNodes.forEach(function (n) {
          if (n.nodeType !== 1) return;
          if (n.tagName === 'TEXTAREA' || (n.querySelector && n.querySelector('textarea'))) sync(n);
        });
      });
    }).observe(document.body, { attributes: true, attributeFilter: ['class'], childList: true, subtree: true });

    window.addEventListener('resize', function () { sync(document); });
    window.addEventListener('load', function () { sync(document); });
    sync(document);   // 首屏已有内容（如详情弹窗预填）先量一次
  })();

  /* ---------- 底部导航：记录/运动/我的/设置 Tab 打开对应底部抽屉 ---------- */
  (function bottomTabs() {
    const sheets = document.querySelectorAll('.modal-mask[id^="sheet"]');
    if (!sheets.length) return;
    document.addEventListener('click', function (e) {
      const open = e.target.closest('[data-open-modal]');
      if (open) { App.openModal(open.dataset.openModal); return; }
      const close = e.target.closest('.modal-mask[id^="sheet"] [data-close]');
      if (close) App.closeModal(close.dataset.close);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' && e.key !== 'Esc') return;
      sheets.forEach(function (m) { if (m.classList.contains('open')) App.closeModal(m.id); });
    });
  })();

  /* ---------- 手机端子页面返回：底栏直达页面是根页面不注入；其余页面左上角返回，优先浏览器上一页，直接打开回父页面 ---------- */
  (function mobileBackNavigation() {
    if (document.body.classList.contains('records-focus')) return;
    const path = location.pathname;
    const params = new URLSearchParams(location.search);
    const isProfileHome = path === '/profile' && params.get('home') === '1';
    if (isProfileHome) return;
    const rootPaths = ['/body', '/diet', '/overview', '/notes', '/agent'];
    if (rootPaths.indexOf(path) !== -1) return;
    const rules = {
      '/training': '/overview', '/swim': '/overview', '/dance': '/overview',
      '/state-record': '/overview', '/cycle': '/body', '/body/analysis': '/body',
      '/diet/report': '/diet',
      '/training-library': '/profile?home=1', '/reports': '/profile?home=1',
      '/profile': '/profile?home=1', '/profile/health-profile': '/body',
      '/agent/skills': '/agent', '/agent/personas': '/agent',
      '/system/users-management': '/profile?home=1', '/system/scheduler': '/profile?home=1',
      '/system/personas': '/profile?home=1', '/system/skills': '/profile?home=1',
      '/system/ai': '/profile?home=1', '/system/knowledge': '/profile?home=1',
      '/system/training-library': '/profile?home=1',
      '/system/dictionaries': '/profile?home=1',
    };
    let fallback = rules[path];
    if (path.indexOf('/system/users-management/') === 0) fallback = '/system/users-management';
    if (!fallback && path.indexOf('/system/') === 0) fallback = '/profile?home=1';
    if (!fallback) return;
    const head = document.querySelector('.content > .page-head') || document.querySelector('.content .page-head');
    if (!head || head.querySelector('.archive-back, [data-mobile-back]')) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'mobile-back';
    button.dataset.mobileBack = '1';
    button.setAttribute('aria-label', '返回上一页');
    button.innerHTML = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M12.5 4.5 7 10l5.5 5.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg><span>返回</span>';
    button.addEventListener('click', function () {
      let sameOrigin = false;
      try { sameOrigin = !!document.referrer && new URL(document.referrer).origin === location.origin; } catch (e) { /* 直接打开 */ }
      if (sameOrigin && history.length > 1) history.back();
      else location.href = fallback;
    });
    head.insertBefore(button, head.firstChild);
  })();

  /* ---------- 移动端软键盘视口同步（2026-12-18；V2.59 补焦点输入框主动避让） ---------- */
  (function viewportSync() {
    const vv = window.visualViewport;
    const root = document.documentElement;
    let raf = 0;
    let revealTimer = 0;
    let keyboardOpen = false;
    let fullLayoutHeight = Math.max(window.innerHeight, vv ? vv.height : 0);

    function isTyping(el) {
      if (!el || !el.tagName) return false;
      if (el.isContentEditable || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT') return true;
      if (el.tagName !== 'INPUT') return false;
      return !/^(button|submit|reset|checkbox|radio|file|range|color)$/i.test(el.type || 'text');
    }

    function scrollableParent(el) {
      const modal = el.closest('.modal-mask.open .modal');
      if (modal && modal.scrollHeight > modal.clientHeight) return modal;
      let node = el.parentElement;
      while (node && node !== document.body && node !== document.documentElement) {
        const style = getComputedStyle(node);
        if (/auto|scroll/.test(style.overflowY) && node.scrollHeight > node.clientHeight + 2) return node;
        node = node.parentElement;
      }
      return document.scrollingElement;
    }

    function revealFocused() {
      revealTimer = 0;
      const el = document.activeElement;
      if (!isTyping(el) || !el.isConnected) return;
      const height = vv ? vv.height : window.innerHeight;
      const offsetTop = vv ? (vv.offsetTop || 0) : 0;
      const rect = el.getBoundingClientRect();
      const margin = 18;
      if (rect.top >= offsetTop + margin && rect.bottom <= offsetTop + height - margin) return;
      const targetTop = offsetTop + Math.max(64, height * 0.38);
      const delta = rect.top - targetTop;
      const scroller = scrollableParent(el);
      if (scroller === document.scrollingElement) window.scrollBy(0, delta);
      else if (scroller) scroller.scrollTop += delta;
    }

    function scheduleReveal(delay) {
      clearTimeout(revealTimer);
      revealTimer = setTimeout(revealFocused, delay == null ? 80 : delay);
    }

    function apply() {
      raf = 0;
      if (!vv) return;
      if (!keyboardOpen) fullLayoutHeight = Math.max(fullLayoutHeight, window.innerHeight, vv.height);
      const h = Math.max(1, Math.round(vv.height));
      const top = Math.max(0, Math.round(vv.offsetTop || 0));
      const narrowed = vv.scale > 1.01 ? 0 : Math.max(0, Math.round(fullLayoutHeight - h));
      keyboardOpen = narrowed > 120;
      root.style.setProperty('--app-vvh', h + 'px');
      root.style.setProperty('--app-vvtop', top + 'px');
      root.classList.toggle('kb-open', keyboardOpen);
      if (isTyping(document.activeElement)) scheduleReveal(70);
    }
    function schedule() { if (!raf) raf = requestAnimationFrame(apply); }

    document.addEventListener('focusin', function (e) {
      if (!isTyping(e.target)) return;
      fullLayoutHeight = Math.max(fullLayoutHeight, window.innerHeight, vv ? vv.height : 0);
      scheduleReveal(0);
      scheduleReveal(180);
      setTimeout(function () { if (isTyping(e.target)) scheduleReveal(0); }, 380);
    });
    document.addEventListener('focusout', function () {
      setTimeout(function () { if (!isTyping(document.activeElement)) keyboardOpen = false; }, 80);
    });
    if (vv) {
      vv.addEventListener('resize', schedule);
      vv.addEventListener('scroll', schedule);
    }
    window.addEventListener('orientationchange', function () {
      fullLayoutHeight = window.innerHeight;
      schedule();
      scheduleReveal(250);
    });
    apply();
  })();
})();
