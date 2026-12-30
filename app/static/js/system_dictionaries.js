/* 业务字典管理页（桌面 + 手机共用） */
(function () {
  'use strict';
  var root = document.getElementById('dictApp');
  if (!root) return;
  var isMobile = root.dataset.view === 'mobile';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };
  var API = '/api/system/dictionaries';
  var state = {
    types: [],
    currentType: '',
    items: [],
    editingId: null,
    loadSeq: 0
  };

  function currentSpec() {
    return state.types.find(function (t) { return t.type_key === state.currentType; }) || null;
  }

  function renderTypes() {
    var el = $('dictTypeList');
    if (!el) return;
    el.innerHTML = state.types.map(function (t) {
      var active = t.type_key === state.currentType;
      return '<button type="button" class="dict-type-btn' + (active ? ' is-active' : '') +
        '" data-type="' + esc(t.type_key) + '">' +
        '<span>' + esc(t.name) + '</span>' +
        '<small>' + esc(t.item_count) + '</small></button>';
    }).join('');
  }

  function renderItems() {
    var spec = currentSpec();
    $('dictPanelTitle').textContent = spec ? spec.name : '字典项';
    $('dictPanelDesc').textContent = spec ? spec.description : '';
    var body = $('dictBody');
    var empty = $('dictEmpty');
    if (!state.items.length) {
      if (isMobile) body.innerHTML = '';
      else body.innerHTML = '';
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    if (isMobile) {
      body.innerHTML = state.items.map(function (item) {
        var prefix = item.parent_code ? '<span class="dict-parent-tag">' + esc(item.parent_code) + ' ›</span>' : '';
        return '<div class="dict-row-card' + (item.enabled ? '' : ' is-disabled') + '">' +
          '<div class="dict-row-main"><div class="dict-row-name">' + prefix + esc(item.label) + '</div>' +
          '<div class="dict-row-code">' + esc(item.code) + ' · 排序 ' + item.sort_order + '</div></div>' +
          '<div class="dict-row-actions">' +
          (item.enabled ? '<span class="dict-status on">启用</span>' : '<span class="dict-status">停用</span>') +
          '<button type="button" class="btn btn-sm" data-edit="' + item.id + '">编辑</button>' +
          (item.locked ? '' : '<button type="button" class="btn btn-sm dict-danger" data-delete="' + item.id + '">删除</button>') +
          '</div></div>';
      }).join('');
    } else {
      body.innerHTML = state.items.map(function (item) {
        var prefix = item.parent_code ? '<span class="dict-parent-tag">' + esc(item.parent_code) + ' › </span>' : '';
        return '<tr' + (item.enabled ? '' : ' class="is-disabled"') + '>' +
          '<td>' + prefix + esc(item.label) + (item.locked ? ' <span class="dict-lock-tag">内置</span>' : '') + '</td>' +
          '<td><code>' + esc(item.code) + '</code></td>' +
          '<td>' + item.sort_order + '</td>' +
          '<td>' + (item.enabled ? '<span class="dict-status on">启用</span>' : '<span class="dict-status">停用</span>') + '</td>' +
          '<td><button type="button" class="btn btn-sm" data-edit="' + item.id + '">编辑</button>' +
          (item.locked ? '' : '<button type="button" class="btn btn-sm dict-danger" data-delete="' + item.id + '">删除</button>') +
          '</td></tr>';
      }).join('');
    }
  }

  async function loadType(typeKey) {
    state.currentType = typeKey;
    renderTypes();
    var seq = ++state.loadSeq;
    try {
      var data = await App.api(API + '/' + encodeURIComponent(typeKey) + '/items');
      if (seq !== state.loadSeq) return;
      state.items = data.list || [];
      renderItems();
      var spec = currentSpec();
      if (spec) {
        spec.item_count = state.items.length;
        renderTypes();
      }
    } catch (err) {
      App.toast(err.message || '加载失败', true);
    }
  }

  async function loadTypes() {
    var data = await App.api(API + '/types');
    state.types = data.list || [];
    if (!state.types.length) return;
    var keep = state.types.some(function (t) { return t.type_key === state.currentType; });
    await loadType(keep ? state.currentType : state.types[0].type_key);
  }

  function openForm(item) {
    var spec = currentSpec();
    state.editingId = item ? item.id : null;
    $('dictFormTitle').textContent = item ? '编辑字典项' : '新增字典项';
    var form = $('dictForm');
    form.reset();
    form.elements.label.value = item ? item.label : '';
    form.elements.code.value = item ? item.code : '';
    form.elements.code.disabled = !!item;
    $('dictCodeHint').textContent = item ? '编码不可修改' : '支持中文、字母、数字、_ . -';
    form.elements.sort_order.value = item ? item.sort_order : '0';
    form.elements.enabled.checked = item ? !!item.enabled : true;
    var parentField = $('dictParentField');
    var parentSelect = $('dictParentSelect');
    if (spec && spec.hierarchical) {
      var roots = state.items.filter(function (it) { return !it.parent_code; });
      if (item && !item.parent_code) {
        // 编辑大类时不展示「所属大类」
        parentField.hidden = true;
      } else {
        parentField.hidden = false;
        parentSelect.innerHTML = (item ? '' : '<option value="">无（新增大类）</option>') + roots.map(function (r) {
          return '<option value="' + esc(r.code) + '">' + esc(r.label) + '</option>';
        }).join('');
        parentSelect.value = item ? (item.parent_code || '') : '';
        parentSelect.disabled = !!item;
      }
    } else {
      parentField.hidden = true;
    }
    App.openModal('dictFormModal');
  }

  async function submitForm(e) {
    e.preventDefault();
    var form = $('dictForm');
    var label = String(form.elements.label.value || '').trim();
    var code = String(form.elements.code.value || '').trim();
    if (!label) { App.toast('请填写名称', true); form.elements.label.focus(); return; }
    if (!state.editingId && !code) { App.toast('请填写编码', true); form.elements.code.focus(); return; }
    var payload = {
      label: label,
      sort_order: Number(form.elements.sort_order.value || 0),
      enabled: !!form.elements.enabled.checked
    };
    if (!state.editingId) {
      payload.code = code;
      var spec = currentSpec();
      if (spec && spec.hierarchical) payload.parent_code = $('dictParentSelect').value || null;
    }
    try {
      if (state.editingId) {
        await App.api(API + '/' + encodeURIComponent(state.currentType) + '/items/' + state.editingId, {
          method: 'PUT', body: JSON.stringify(payload)
        });
      } else {
        await App.api(API + '/' + encodeURIComponent(state.currentType) + '/items', {
          method: 'POST', body: JSON.stringify(payload)
        });
      }
      App.closeModal('dictFormModal');
      await loadTypes();
      await App.alertDialog({ title: '保存成功', message: '字典项已更新并生效' });
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    }
  }

  async function removeItem(item) {
    if (!window.confirm('确定删除「' + item.label + '」吗？')) return;
    try {
      await App.api(API + '/' + encodeURIComponent(state.currentType) + '/items/' + item.id, { method: 'DELETE' });
      await loadTypes();
      await App.alertDialog({ title: '删除成功', message: '字典项已删除' });
    } catch (err) {
      App.toast(err.message || '删除失败', true);
    }
  }

  function bindEvents() {
    $('dictTypeList').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-type]');
      if (!btn) return;
      loadType(btn.dataset.type);
    });
    $('dictAddBtn').addEventListener('click', function () { openForm(null); });
    $('dictForm').addEventListener('submit', submitForm);
    $('dictFormClose').addEventListener('click', function () { App.closeModal('dictFormModal'); });
    $('dictFormCancel').addEventListener('click', function () { App.closeModal('dictFormModal'); });
    $('dictBody').addEventListener('click', function (e) {
      var editBtn = e.target.closest('[data-edit]');
      if (editBtn) {
        var item = state.items.find(function (it) { return String(it.id) === editBtn.dataset.edit; });
        if (item) openForm(item);
        return;
      }
      var delBtn = e.target.closest('[data-delete]');
      if (delBtn) {
        var target = state.items.find(function (it) { return String(it.id) === delBtn.dataset.delete; });
        if (target) removeItem(target);
      }
    });
  }

  function init() {
    bindEvents();
    loadTypes().catch(function (err) {
      App.toast(err.message || '字典加载失败', true);
    });
  }
  init();
})();