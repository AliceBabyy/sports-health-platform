/* 健身动作库（桌面端表格 + 手机端卡片共用）：筛选、详情、新建、编辑、启停与删除。
   所有用户文本先经 App.escapeHtml 转义；接口错误由 App.api 统一抛出 error 文案。 */
(function () {
  'use strict';

  var root = document.getElementById('tlApp');
  if (!root) return;
  var isMobile = root.dataset.view === 'mobile';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };

  var state = {
    items: [],
    counts: { total: 0, enabled: 0, disabled: 0 },
    options: { body_parts: [], categories: [], movement_patterns: [] },
    filters: { q: '', body_part: '', category: '', enabled: '' },
    editingId: null,
    detailItem: null,
    optionsBuilt: false,
    loadSeq: 0,
    searchTimer: null
  };

  var FILTER_KEYS = ['q', 'body_part', 'category', 'enabled'];
  var FORM_TEXT_FIELDS = [
    'name', 'alias', 'category', 'body_part', 'movement_pattern',
    'target_muscles', 'equipment', 'steps', 'cues', 'common_mistakes',
    'alternatives', 'notes'
  ];

  function hasFilters() {
    return FILTER_KEYS.some(function (k) { return state.filters[k] !== ''; });
  }

  function buildFilterOptions() {
    var part = $('tlPart');
    var cat = $('tlCategory');
    if (!part || !cat) return;
    var partHtml = '<option value="">全部部位</option>';
    state.options.body_parts.forEach(function (v) {
      partHtml += '<option value="' + esc(v) + '">' + esc(v) + '</option>';
    });
    var catHtml = '<option value="">全部分类</option>';
    state.options.categories.forEach(function (v) {
      catHtml += '<option value="' + esc(v) + '">' + esc(v) + '</option>';
    });
    part.innerHTML = partHtml;
    cat.innerHTML = catHtml;
  }

  function buildFormOptions() {
    var cat = $('tlFormCategory');
    var part = $('tlFormPart');
    var pattern = $('tlFormPattern');
    if (!cat || !part || !pattern) return;
    cat.innerHTML = state.options.categories.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + '</option>';
    }).join('');
    part.innerHTML = '<option value="">请选择部位</option>' + state.options.body_parts.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + '</option>';
    }).join('');
    pattern.innerHTML = '<option value="">不指定</option>' + state.options.movement_patterns.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + '</option>';
    }).join('');
  }

  function syncFilterControls() {
    $('tlSearch').value = state.filters.q;
    $('tlPart').value = state.filters.body_part;
    $('tlCategory').value = state.filters.category;
    $('tlStatus').value = state.filters.enabled;
  }

  function renderCounts() {
    var c = state.counts || { total: 0, enabled: 0, disabled: 0 };
    var text = '共 ' + c.total + ' 个动作 · 启用 ' + c.enabled + ' · 停用 ' + c.disabled;
    if (hasFilters()) text += ' · 当前 ' + state.items.length + ' 个';
    $('tlCounts').textContent = text;
    var tip = $('tlFilterTip');
    if (tip) tip.textContent = hasFilters() ? '筛选后显示 ' + state.items.length + ' 个' : '';
  }

  function emptyText() {
    if (hasFilters()) return '没有符合筛选条件的动作，调整筛选或点「重置」再看。';
    return '动作库为空，点「新增动作」添加一条。';
  }

  function tagsHtml(item) {
    var html = '<span class="tl-tag tl-tag-part">' + esc(item.body_part) + '</span>';
    html += '<span class="tl-tag">' + esc(item.category) + '</span>';
    if (item.movement_pattern) html += '<span class="tl-tag tl-tag-plain">' + esc(item.movement_pattern) + '</span>';
    if (!item.enabled) html += '<span class="tl-tag tl-tag-off">已停用</span>';
    return html;
  }

  function switchHtml(item) {
    return '<label class="tl-switch" title="' + (item.enabled ? '点击停用' : '点击启用') + '">' +
      '<input type="checkbox" data-action="toggle" data-id="' + item.id + '"' +
      (item.enabled ? ' checked' : '') + ' aria-label="启用或停用 ' + esc(item.name) + '">' +
      '<span class="tl-switch-slider"></span></label>';
  }

  function renderDesktop() {
    var tbody = $('tlBody');
    if (!tbody) return;
    var wrap = tbody.closest('.table-wrap');
    var empty = $('tlEmpty');
    if (!state.items.length) {
      tbody.innerHTML = '';
      if (wrap) wrap.hidden = true;
      empty.hidden = false;
      empty.textContent = emptyText();
      return;
    }
    if (wrap) wrap.hidden = false;
    empty.hidden = true;
    tbody.innerHTML = state.items.map(function (item) {
      return '<tr class="' + (item.enabled ? '' : 'tl-row-off') + '">' +
        '<td><div class="tl-name">' + esc(item.name) + '</div>' +
          (item.alias ? '<div class="tl-alias">' + esc(item.alias) + '</div>' : '') + '</td>' +
        '<td><div class="tl-tags">' + tagsHtml(item) + '</div></td>' +
        '<td class="tl-cell-clip" title="' + esc(item.equipment) + '">' + esc(item.equipment || '—') + '</td>' +
        '<td class="tl-cell-clip" title="' + esc(item.target_muscles) + '">' + esc(item.target_muscles || '—') + '</td>' +
        '<td>' + switchHtml(item) + '</td>' +
        '<td><div class="tl-actions">' +
          '<button type="button" class="btn btn-sm" data-action="detail" data-id="' + item.id + '">详情</button>' +
          '<button type="button" class="btn btn-sm" data-action="edit" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm btn-danger" data-action="delete" data-id="' + item.id + '">删除</button>' +
        '</div></td></tr>';
    }).join('');
  }

  function renderMobile() {
    var list = $('tlList');
    var empty = $('tlEmpty');
    if (!list || !empty) return;
    if (!state.items.length) {
      list.innerHTML = '';
      list.hidden = true;
      empty.hidden = false;
      empty.textContent = emptyText();
      return;
    }
    list.hidden = false;
    empty.hidden = true;
    list.innerHTML = state.items.map(function (item) {
      var meta = '';
      if (item.target_muscles) meta += '<div class="tl-item-line"><span>目标</span><p>' + esc(item.target_muscles) + '</p></div>';
      if (item.equipment) meta += '<div class="tl-item-line"><span>器械</span><p>' + esc(item.equipment) + '</p></div>';
      return '<article class="tl-item' + (item.enabled ? '' : ' tl-item-off') + '">' +
        '<div class="tl-item-head">' +
          '<div class="tl-item-title"><b>' + esc(item.name) + '</b>' +
            (item.alias ? '<span>' + esc(item.alias) + '</span>' : '') + '</div>' +
          switchHtml(item) +
        '</div>' +
        '<div class="tl-tags">' + tagsHtml(item) + '</div>' +
        (meta ? '<div class="tl-item-meta">' + meta + '</div>' : '') +
        '<div class="tl-item-actions">' +
          '<button type="button" class="btn btn-sm" data-action="detail" data-id="' + item.id + '">详情</button>' +
          '<button type="button" class="btn btn-sm" data-action="edit" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm btn-danger" data-action="delete" data-id="' + item.id + '">删除</button>' +
        '</div>' +
      '</article>';
    }).join('');
  }

  function render() {
    renderCounts();
    if (isMobile) renderMobile();
    else renderDesktop();
  }

  function applyData(data) {
    state.items = Array.isArray(data.list) ? data.list : [];
    state.counts = data.counts || { total: state.items.length, enabled: 0, disabled: 0 };
    state.options = data.options || state.options;
    if (!state.optionsBuilt) {
      buildFilterOptions();
      state.optionsBuilt = true;
    }
  }

  async function load() {
    var seq = ++state.loadSeq;
    var params = new URLSearchParams();
    params.set('page_size', '200');
    if (state.filters.q) params.set('q', state.filters.q);
    if (state.filters.body_part) params.set('body_part', state.filters.body_part);
    if (state.filters.category) params.set('category', state.filters.category);
    if (state.filters.enabled !== '') params.set('enabled', state.filters.enabled);
    try {
      var data = await App.api('/api/training-library?' + params.toString());
      if (seq !== state.loadSeq) return;
      applyData(data);
      render();
    } catch (err) {
      if (seq !== state.loadSeq) return;
      $('tlCounts').textContent = '加载失败';
      var empty = $('tlEmpty');
      if (empty) {
        empty.hidden = false;
        empty.textContent = err.message || '动作库加载失败，请稍后重试。';
      }
      if (!isMobile) {
        var tbody = $('tlBody');
        var wrap = tbody && tbody.closest('.table-wrap');
        if (tbody) tbody.innerHTML = '';
        if (wrap) wrap.hidden = true;
      } else {
        var list = $('tlList');
        if (list) { list.innerHTML = ''; list.hidden = true; }
      }
      App.toast(err.message || '动作库加载失败', true);
    }
  }

  function findItem(id) {
    for (var i = 0; i < state.items.length; i++) {
      if (state.items[i].id === id) return state.items[i];
    }
    return null;
  }

  function detailSection(title, text) {
    if (!text || !String(text).trim()) return '';
    return '<section class="tl-detail-sec"><h3>' + esc(title) + '</h3><p>' + esc(String(text).trim()) + '</p></section>';
  }

  function openDetail(item) {
    state.detailItem = item;
    $('tlDetailTitle').textContent = item.name;
    var sub = '';
    if (item.alias) sub += '<span class="tl-detail-alias">' + esc(item.alias) + '</span>';
    sub += '<div class="tl-tags">' + tagsHtml(item) + '<span class="tl-tag ' + (item.enabled ? 'tl-tag-on' : 'tl-tag-plain') + '">' + (item.enabled ? '已启用' : '已停用') + '</span></div>';
    $('tlDetailSub').innerHTML = sub;

    var html = '<div class="tl-detail-grid">' +
      '<div><span>目标肌群</span><p>' + esc(item.target_muscles || '—') + '</p></div>' +
      '<div><span>所需器械</span><p>' + esc(item.equipment || '—') + '</p></div>' +
      '</div>';
    html += detailSection('动作步骤', item.steps);
    html += detailSection('关键要点', item.cues);
    html += detailSection('常见错误', item.common_mistakes);
    html += detailSection('替代方案', item.alternatives);
    html += detailSection('备注 / 适用场景', item.notes);
    if (html.indexOf('tl-detail-sec') === -1 && !item.target_muscles && !item.equipment) {
      html += '<div class="tl-detail-empty">暂无动作说明，可点「编辑」补充。</div>';
    }
    $('tlDetailBody').innerHTML = html;
    App.openModal('tlDetailModal');
  }

  function openForm(item) {
    state.editingId = item ? item.id : null;
    $('tlFormTitle').textContent = item ? '编辑动作' : '新增动作';
    buildFormOptions();
    var form = $('tlForm');
    form.reset();
    if (item) {
      FORM_TEXT_FIELDS.forEach(function (key) {
        var field = form.elements.namedItem(key);
        if (field) field.value = item[key] || '';
      });
      form.elements.namedItem('enabled').checked = !!item.enabled;
    } else {
      form.elements.namedItem('category').value = state.options.categories[0] || '力量';
      form.elements.namedItem('body_part').value = '';
      form.elements.namedItem('movement_pattern').value = '';
      form.elements.namedItem('enabled').checked = true;
    }
    App.openModal('tlFormModal');
    if (!isMobile) {
      var nameInput = form.elements.namedItem('name');
      if (nameInput) setTimeout(function () { nameInput.focus(); }, 60);
    }
  }

  function readFormPayload() {
    var form = $('tlForm');
    var payload = {};
    FORM_TEXT_FIELDS.forEach(function (key) {
      var field = form.elements.namedItem(key);
      payload[key] = field ? String(field.value || '').trim() : '';
    });
    payload.enabled = !!form.elements.namedItem('enabled').checked;
    return payload;
  }

  async function submitForm(ev) {
    ev.preventDefault();
    var form = $('tlForm');
    if (!form.reportValidity()) return;
    var payload = readFormPayload();
    if (!payload.name) { App.toast('请填写动作名称', true); return; }
    if (!payload.body_part) { App.toast('请选择主要部位', true); return; }
    var btn = $('tlFormSubmit');
    var oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = '保存中…';
    try {
      if (state.editingId == null) {
        await App.api('/api/training-library', { method: 'POST', body: payload });
        App.toast('已新增动作《' + payload.name + '》');
      } else {
        await App.api('/api/training-library/' + state.editingId, { method: 'PUT', body: payload });
        App.toast('已保存动作《' + payload.name + '》');
      }
      App.closeModal('tlFormModal');
      state.editingId = null;
      await load();
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  async function toggleItem(id, checked, inputEl) {
    var item = findItem(id);
    if (!item) return;
    inputEl.disabled = true;
    try {
      await App.api('/api/training-library/' + id, { method: 'PUT', body: { enabled: checked } });
      App.toast((checked ? '已启用《' : '已停用《') + item.name + '》');
      await load();
    } catch (err) {
      inputEl.checked = !checked;
      inputEl.disabled = false;
      App.toast(err.message || '操作失败', true);
    }
  }

  async function deleteItem(item) {
    var ok = await App.confirmDialog({
      title: '删除动作',
      message: '确定删除《' + item.name + '》吗？删除后不可恢复。',
      confirmText: '删除',
      danger: true
    });
    if (!ok) return;
    try {
      await App.api('/api/training-library/' + item.id, { method: 'DELETE' });
      App.toast('已删除动作《' + item.name + '》');
      if (state.detailItem && state.detailItem.id === item.id) App.closeModal('tlDetailModal');
      await load();
    } catch (err) {
      App.toast(err.message || '删除失败', true);
    }
  }

  function bindEvents() {
    $('tlAddBtn').addEventListener('click', function () { openForm(null); });
    $('tlSearch').addEventListener('input', function (e) {
      var value = String(e.target.value || '').trim();
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(function () {
        state.filters.q = value;
        load();
      }, 260);
    });
    ['tlPart', 'tlCategory', 'tlStatus'].forEach(function (id) {
      $(id).addEventListener('change', function () {
        state.filters.body_part = $('tlPart').value;
        state.filters.category = $('tlCategory').value;
        state.filters.enabled = $('tlStatus').value;
        load();
      });
    });
    $('tlReset').addEventListener('click', function () {
      state.filters = { q: '', body_part: '', category: '', enabled: '' };
      clearTimeout(state.searchTimer);
      syncFilterControls();
      load();
    });

    root.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-action]');
      if (!btn || btn.tagName === 'INPUT') return;
      var action = btn.dataset.action;
      if (action === 'toggle') return;
      var item = findItem(Number(btn.dataset.id));
      if (!item) return;
      if (action === 'detail') openDetail(item);
      else if (action === 'edit') openForm(item);
      else if (action === 'delete') deleteItem(item);
    });
    root.addEventListener('change', function (e) {
      var input = e.target.closest('input[data-action="toggle"]');
      if (!input) return;
      toggleItem(Number(input.dataset.id), input.checked, input);
    });

    $('tlDetailClose').addEventListener('click', function () { App.closeModal('tlDetailModal'); });
    $('tlDetailClose2').addEventListener('click', function () { App.closeModal('tlDetailModal'); });
    $('tlDetailEdit').addEventListener('click', function () {
      var item = state.detailItem;
      if (!item) return;
      App.closeModal('tlDetailModal');
      openForm(item);
    });

    $('tlFormClose').addEventListener('click', function () { App.closeModal('tlFormModal'); });
    $('tlFormCancel').addEventListener('click', function () { App.closeModal('tlFormModal'); });
    $('tlForm').addEventListener('submit', submitForm);
  }

  bindEvents();
  load();
})();