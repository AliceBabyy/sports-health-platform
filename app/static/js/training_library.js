/* 健身动作库（桌面端表格 + 手机端卡片共用）：
   三类视图（全部动作 / 收藏动作 / 我的自定义动作）、筛选、详情（含动作图片）、
   新建/编辑/删除自定义动作、官方动作收藏与启停。
   所有用户文本先经 App.escapeHtml 转义；接口错误由 App.api 统一抛出 error 文案。 */
(function () {
  'use strict';

  var root = document.getElementById('tlApp');
  if (!root) return;
  var isMobile = root.dataset.view === 'mobile';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };

  var state = {
    scope: 'all',
    items: [],
    counts: { all: 0, favorites: 0, mine: 0, enabled: 0, disabled: 0 },
    options: { body_parts: [], categories: [], movement_patterns: [], popularity_options: [], equipment_types: [] },
    filters: { q: '', body_part: '', category: '', popularity: '', equipment: [], enabled: '' },
    editingId: null,
    detailItem: null,
    optionsBuilt: false,
    loadSeq: 0,
    searchTimer: null,
    page: 1,
    pageSize: isMobile ? 50 : 100,
    total: 0,
    pages: 0,
    loading: false
  };

  var FILTER_KEYS = ['q', 'body_part', 'category', 'popularity', 'equipment', 'enabled'];
  var FORM_TEXT_FIELDS = [
    'name', 'alias', 'category', 'body_part', 'movement_pattern',
    'target_muscles', 'equipment', 'steps', 'cues', 'common_mistakes',
    'alternatives', 'notes'
  ];

  function hasFilters() {
    return FILTER_KEYS.some(function (k) {
      var value = state.filters[k];
      if (Array.isArray(value)) return value.length > 0;
      return value !== '';
    });
  }

  function optionPairs(kind, legacyKey) {
    var opts = state.options[kind];
    if (opts && opts.length) return opts;
    return (state.options[legacyKey] || []).map(function (v) { return { value: v, label: v }; });
  }

  function optionsHtml(list) {
    return list.map(function (o) {
      return '<option value="' + esc(o.value) + '">' + esc(o.label) + '</option>';
    }).join('');
  }

  function buildFilterOptions() {
    var part = $('tlPart');
    var cat = $('tlCategory');
    var pop = $('tlPopularity');
    if (!part || !cat) return;
    var partHtml = '<option value="">全部部位</option>' + optionsHtml(optionPairs('body_parts_options', 'body_parts'));
    part.innerHTML = partHtml;
    var catHtml = '<option value="">全部分类</option>' + optionsHtml(optionPairs('categories_options', 'categories'));
    cat.innerHTML = catHtml;
    if (pop) {
      pop.innerHTML = '<option value="">全部主流程度</option>' + optionsHtml(optionPairs('popularity_options', 'popularity'));
    }
    var menu = $('tlEquipmentMenu');
    if (menu) {
      menu.innerHTML = '<div class="tl-multi-grid">' + (state.options.equipment_types || []).map(function (v) {
        return '<label class="tl-multi-opt"><input type="checkbox" value="' + esc(v) + '">' +
          '<span>' + esc(v) + '</span></label>';
      }).join('') + '</div>' +
        '<div class="tl-multi-foot">' +
          '<button type="button" class="btn btn-sm" id="tlEquipmentClear">清空</button>' +
          '<button type="button" class="btn btn-sm btn-primary" id="tlEquipmentDone">完成</button>' +
        '</div>';
    }
    updateEquipmentLabel();
  }

  function selectedEquipments() {
    var menu = $('tlEquipmentMenu');
    if (!menu) return [];
    return Array.prototype.slice.call(menu.querySelectorAll('input[type="checkbox"]:checked')).map(function (input) {
      return input.value;
    });
  }

  function updateEquipmentLabel() {
    var btn = $('tlEquipmentBtn');
    if (!btn) return;
    var values = state.filters.equipment || [];
    var text = '全部器械';
    if (values.length === 1) text = values[0];
    else if (values.length > 1) text = values[0] + ' 等 ' + values.length + ' 项';
    btn.textContent = text;
    btn.title = values.length ? values.join('、') : '全部器械';
  }

  function setEquipmentMenuOpen(open) {
    var wrap = $('tlEquipment');
    var btn = $('tlEquipmentBtn');
    var menu = $('tlEquipmentMenu');
    if (!wrap || !btn || !menu) return;
    wrap.classList.toggle('open', !!open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    menu.hidden = !open;
  }

  function buildFormOptions() {
    var cat = $('tlFormCategory');
    var part = $('tlFormPart');
    var pattern = $('tlFormPattern');
    if (!cat || !part || !pattern) return;
    cat.innerHTML = optionsHtml(optionPairs('categories_options', 'categories'));
    part.innerHTML = '<option value="">请选择部位</option>' + optionsHtml(optionPairs('body_parts_options', 'body_parts'));
    pattern.innerHTML = '<option value="">不指定</option>' + optionsHtml(optionPairs('movement_patterns_options', 'movement_patterns'));
  }

  function syncFilterControls() {
    $('tlSearch').value = state.filters.q;
    $('tlPart').value = state.filters.body_part;
    $('tlCategory').value = state.filters.category;
    if ($('tlPopularity')) $('tlPopularity').value = state.filters.popularity;
    var menu = $('tlEquipmentMenu');
    if (menu) {
      Array.prototype.slice.call(menu.querySelectorAll('input[type="checkbox"]')).forEach(function (input) {
        input.checked = (state.filters.equipment || []).indexOf(input.value) !== -1;
      });
    }
    updateEquipmentLabel();
    $('tlStatus').value = state.filters.enabled;
  }

  function syncTabs() {
    var tabs = $('tlTabs');
    if (tabs) {
      Array.prototype.slice.call(tabs.querySelectorAll('.tl-tab')).forEach(function (btn) {
        var active = btn.dataset.scope === state.scope;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-selected', active ? 'true' : 'false');
      });
    }
    var c = state.counts || {};
    if ($('tlCountAll')) $('tlCountAll').textContent = String(c.all || 0);
    if ($('tlCountFav')) $('tlCountFav').textContent = String(c.favorites || 0);
    if ($('tlCountMine')) $('tlCountMine').textContent = String(c.mine || 0);
    var mineOnly = document.querySelectorAll('[data-mine-only]');
    Array.prototype.slice.call(mineOnly).forEach(function (el) {
      el.hidden = state.scope !== 'mine';
    });
  }

  function renderCounts() {
    var c = state.counts || { all: 0, favorites: 0, mine: 0, enabled: 0, disabled: 0 };
    var text = '共 ' + c.all + ' 个动作 · 启用 ' + c.enabled + ' · 停用 ' + c.disabled + ' · 收藏 ' + c.favorites + ' · 自定义 ' + c.mine;
    if (hasFilters()) text += ' · 筛选结果 ' + state.total + ' 个';
    if (state.total > state.items.length) text += ' · 已加载 ' + state.items.length;
    $('tlCounts').textContent = text;
    var tip = $('tlFilterTip');
    if (tip) tip.textContent = hasFilters() ? '筛选出 ' + state.total + ' 个 · 已加载 ' + state.items.length : '';
    syncTabs();
  }

  function renderPager() {
    var pager = $('tlPager');
    var info = $('tlPagerInfo');
    var btn = $('tlLoadMore');
    if (!pager || !info || !btn) return;
    var remain = Math.max(0, state.total - state.items.length);
    if (!remain) {
      pager.hidden = true;
      return;
    }
    pager.hidden = false;
    info.textContent = '已显示 ' + state.items.length + ' / ' + state.total + ' 个动作';
    btn.disabled = !!state.loading;
    btn.textContent = state.loading ? '加载中…' : '加载更多（剩余 ' + remain + '）';
  }

  function emptyText() {
    if (hasFilters()) return '没有符合筛选条件的动作，调整筛选或点「重置」再看。';
    if (state.scope === 'favorites') return '还没有收藏动作，点动作旁边的 ☆ 即可收藏。';
    if (state.scope === 'mine') return '还没有自定义动作，点「新增动作」添加一条。';
    return '动作库为空，点「新增动作」添加一条。';
  }

  function starsOnly(item) {
    var code = item.popularity_code || '';
    if (code === '3_star') return '★★★';
    if (code === '2_star') return '★★';
    if (code === '1_star') return '★';
    var match = String(item.popularity || '').match(/★+/);
    return match ? match[0] : '';
  }

  function tagsHtml(item) {
    var html = '<span class="tl-tag tl-tag-part">' + esc(item.body_part) + '</span>';
    html += '<span class="tl-tag">' + esc(item.category) + '</span>';
    if (item.movement_pattern) html += '<span class="tl-tag tl-tag-plain">' + esc(item.movement_pattern) + '</span>';
    html += item.is_official
      ? '<span class="tl-tag tl-tag-official">官方</span>'
      : '<span class="tl-tag tl-tag-mine">自定义</span>';
    if (!item.enabled) html += '<span class="tl-tag tl-tag-off">已停用</span>';
    return html;
  }

  function switchHtml(item) {
    return '<label class="tl-switch" title="' + (item.enabled ? '点击停用' : '点击启用') + '">' +
      '<input type="checkbox" data-action="toggle" data-id="' + item.id + '"' +
      (item.enabled ? ' checked' : '') + ' aria-label="启用或停用 ' + esc(item.name) + '">' +
      '<span class="tl-switch-slider"></span></label>';
  }

  function favBtnHtml(item) {
    var on = !!item.favorited;
    return '<button type="button" class="tl-fav-btn' + (on ? ' is-on' : '') +
      '" data-action="favorite" data-id="' + item.id + '" aria-pressed="' + (on ? 'true' : 'false') +
      '" title="' + (on ? '取消收藏' : '收藏') + '" aria-label="' + (on ? '取消收藏 ' : '收藏 ') + esc(item.name) + '">' +
      (on ? '★' : '☆') + '</button>';
  }

  function thumbHtml(item, cls) {
    var images = item.images || [];
    if (!images.length) return '';
    return '<img class="' + cls + '" src="' + esc(images[0].thumb_url) + '" alt="" loading="lazy">';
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
      var actions = '<button type="button" class="btn btn-sm" data-action="detail" data-id="' + item.id + '">详情</button>';
      if (item.editable) {
        actions += '<button type="button" class="btn btn-sm" data-action="edit" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm btn-danger" data-action="delete" data-id="' + item.id + '">删除</button>';
      }
      return '<tr class="' + (item.enabled ? '' : 'tl-row-off ') + (item.favorited ? 'tl-row-fav' : '') + '">' +
        '<td><div class="tl-name-cell">' + thumbHtml(item, 'tl-thumb') +
          '<div class="tl-name-wrap"><div class="tl-name">' + esc(item.name) + '</div>' +
          (item.alias ? '<div class="tl-alias">' + esc(item.alias) + '</div>' : '') + '</div></div></td>' +
        '<td class="tl-pop-cell"><span class="tl-stars"' +
          (item.popularity ? ' title="' + esc(item.popularity) + '"' : '') + '>' +
          esc(starsOnly(item) || '—') + '</span></td>' +
        '<td><div class="tl-tags">' + tagsHtml(item) + '</div></td>' +
        '<td class="tl-cell-clip" title="' + esc(item.equipment) + '">' + esc(item.equipment || '—') + '</td>' +
        '<td class="tl-cell-clip" title="' + esc(item.target_muscles) + '">' + esc(item.target_muscles || '—') + '</td>' +
        '<td>' + switchHtml(item) + '</td>' +
        '<td>' + favBtnHtml(item) + '</td>' +
        '<td><div class="tl-actions">' + actions + '</div></td></tr>';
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
      var actions = '<button type="button" class="btn btn-sm" data-action="detail" data-id="' + item.id + '">详情</button>';
      if (item.editable) {
        actions += '<button type="button" class="btn btn-sm" data-action="edit" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm btn-danger" data-action="delete" data-id="' + item.id + '">删除</button>';
      }
      return '<article class="tl-item' + (item.enabled ? '' : ' tl-item-off') + (item.favorited ? ' tl-item-fav' : '') + '">' +
        '<div class="tl-item-head">' +
          '<div class="tl-item-main">' + thumbHtml(item, 'tl-thumb tl-thumb-mobile') +
            '<div class="tl-item-title"><b>' + esc(item.name) + '</b>' +
              (item.alias ? '<span>' + esc(item.alias) + '</span>' : '') + '</div>' +
          '</div>' +
          '<div class="tl-item-tools">' + favBtnHtml(item) + switchHtml(item) + '</div>' +
        '</div>' +
        '<div class="tl-tags">' + (item.popularity ? '<span class="tl-tag tl-tag-star">' + esc(starsOnly(item)) + '</span>' : '') +
        tagsHtml(item) + '</div>' +
        (meta ? '<div class="tl-item-meta">' + meta + '</div>' : '') +
        '<div class="tl-item-actions">' + actions + '</div>' +
      '</article>';
    }).join('');
  }

  function render() {
    renderCounts();
    if (isMobile) renderMobile();
    else renderDesktop();
    renderPager();
  }

  function applyData(data, append) {
    var list = Array.isArray(data.list) ? data.list : [];
    state.items = append ? state.items.concat(list) : list;
    state.total = Number(data.total) || 0;
    state.page = Number(data.page) || 1;
    state.pages = Number(data.pages) || 0;
    state.counts = data.counts || state.counts;
    state.options = data.options || state.options;
    if (!state.optionsBuilt) {
      buildFilterOptions();
      state.optionsBuilt = true;
    }
  }

  function buildParams(page) {
    var params = new URLSearchParams();
    params.set('scope', state.scope || 'all');
    params.set('page', String(page));
    params.set('page_size', String(state.pageSize));
    if (state.filters.q) params.set('q', state.filters.q);
    if (state.filters.body_part) params.set('body_part', state.filters.body_part);
    if (state.filters.category) params.set('category', state.filters.category);
    if (state.filters.popularity) params.set('popularity', state.filters.popularity);
    (state.filters.equipment || []).forEach(function (v) { params.append('equipment', v); });
    if (state.filters.enabled !== '') params.set('enabled', state.filters.enabled);
    return params;
  }

  async function load(append) {
    if (append && state.loading) return;
    var seq = ++state.loadSeq;
    state.loading = true;
    var nextPage = append ? state.page + 1 : 1;
    try {
      var data = await App.api('/api/training-library?' + buildParams(nextPage).toString());
      if (seq !== state.loadSeq) return;
      applyData(data, !!append);
      render();
    } catch (err) {
      if (seq !== state.loadSeq) return;
      if (append) {
        App.toast(err.message || '加载更多失败', true);
        return;
      }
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
    } finally {
      if (seq === state.loadSeq) {
        state.loading = false;
        renderPager();
      }
    }
  }

  async function refreshLoaded() {
    var seq = ++state.loadSeq;
    var targetPage = Math.max(1, state.page || 1);
    state.loading = true;
    var items = [];
    var last = null;
    try {
      for (var p = 1; p <= targetPage; p++) {
        var data = await App.api('/api/training-library?' + buildParams(p).toString());
        if (seq !== state.loadSeq) return;
        last = data;
        items = items.concat(Array.isArray(data.list) ? data.list : []);
        if (p >= (Number(data.pages) || 0)) break;
      }
      if (seq !== state.loadSeq || !last) return;
      state.items = items;
      state.total = Number(last.total) || 0;
      state.pages = Number(last.pages) || 0;
      state.page = Math.min(targetPage, state.pages || 1);
      state.counts = last.counts || state.counts;
      state.options = last.options || state.options;
      render();
    } catch (err) {
      if (seq === state.loadSeq) App.toast(err.message || '刷新失败', true);
    } finally {
      if (seq === state.loadSeq) {
        state.loading = false;
        renderPager();
      }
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

  function galleryHtml(item) {
    var images = item.images || [];
    if (!images.length) return '';
    return '<div class="tl-gallery" aria-label="动作图片">' + images.map(function (img) {
      return '<a class="tl-gallery-item" href="' + esc(img.url) + '" target="_blank" rel="noopener" title="查看大图">' +
        '<img src="' + esc(img.thumb_url) + '" alt="' + esc(item.name) + ' 动作图片" loading="lazy"></a>';
    }).join('') + '</div>';
  }

  function syncDetailActions(item) {
    var editBtn = $('tlDetailEdit');
    if (editBtn) editBtn.hidden = !item.editable;
    var favBtn = $('tlDetailFav');
    if (favBtn) {
      favBtn.textContent = item.favorited ? '取消收藏' : '收藏';
      favBtn.classList.toggle('is-on', !!item.favorited);
    }
    var toggleBtn = $('tlDetailToggle');
    if (toggleBtn) toggleBtn.textContent = item.enabled ? '停用' : '启用';
  }

  function openDetail(item) {
    state.detailItem = item;
    $('tlDetailTitle').textContent = item.name;
    var sub = '';
    if (item.alias) sub += '<span class="tl-detail-alias">' + esc(item.alias) + '</span>';
    sub += '<div class="tl-tags">' + tagsHtml(item) +
      '<span class="tl-tag ' + (item.enabled ? 'tl-tag-on' : 'tl-tag-plain') + '">' + (item.enabled ? '已启用' : '已停用') + '</span>' +
      (item.favorited ? '<span class="tl-tag tl-tag-fav">已收藏</span>' : '') + '</div>';
    $('tlDetailSub').innerHTML = sub;

    var html = galleryHtml(item);
    html += '<div class="tl-detail-grid">' +
      (item.popularity ? '<div><span>常用程度</span><p>' + esc(item.popularity) + '</p></div>' : '') +
      '<div><span>目标肌群</span><p>' + esc(item.target_muscles || '—') + '</p></div>' +
      '<div><span>所需器械</span><p>' + esc(item.equipment || '—') + '</p></div>' +
      '</div>';
    html += detailSection('动作步骤', item.steps);
    html += detailSection('关键要点', item.cues);
    html += detailSection('常见错误', item.common_mistakes);
    html += detailSection('替代方案', item.alternatives);
    html += detailSection('备注 / 适用场景', item.notes);
    if (item.is_official) {
      html += '<div class="tl-detail-note">官方动作由管理员维护内容与图片，你可以启用/停用或收藏它。</div>';
    }
    $('tlDetailBody').innerHTML = html;
    syncDetailActions(item);
    App.openModal('tlDetailModal');
  }

  function openForm(item) {
    if (item && !item.editable) return;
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
      form.elements.namedItem('category').value = item.category_code || item.category || '';
      form.elements.namedItem('body_part').value = item.body_part_code || item.body_part || '';
      form.elements.namedItem('movement_pattern').value = item.movement_pattern_code || item.movement_pattern || '';
      form.elements.namedItem('enabled').checked = !!item.enabled;
    } else {
      var firstCat = optionPairs('categories_options', 'categories')[0];
      form.elements.namedItem('category').value = firstCat ? firstCat.value : '力量';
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
      await refreshLoaded();
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  function replaceItem(updated) {
    for (var i = 0; i < state.items.length; i++) {
      if (state.items[i].id === updated.id) { state.items[i] = updated; break; }
    }
  }

  async function setFlag(item, key, value, fromDetail) {
    try {
      var updated = await App.api('/api/training-library/' + item.id, { method: 'PUT', body: (function () { var b = {}; b[key] = value; return b; })() });
      replaceItem(updated);
      if (fromDetail && state.detailItem && state.detailItem.id === updated.id) {
        state.detailItem = updated;
        openDetail(updated);
      }
      if (key === 'enabled') App.toast((value ? '已启用《' : '已停用《') + updated.name + '》');
      else App.toast((value ? '已收藏《' : '已取消收藏《') + updated.name + '》');
      await refreshLoaded();
    } catch (err) {
      App.toast(err.message || '操作失败', true);
      if (fromDetail && state.detailItem && state.detailItem.id === item.id) {
        openDetail(state.detailItem);
      } else {
        await refreshLoaded();
      }
    }
  }

  async function toggleItem(id, checked, inputEl) {
    var item = findItem(id);
    if (!item) return;
    if (inputEl) inputEl.disabled = true;
    await setFlag(item, 'enabled', checked, false);
    if (inputEl) { inputEl.disabled = false; inputEl.checked = !!checked; }
  }

  async function deleteItem(item) {
    if (!item.editable) return;
    var ok = await App.confirmDialog({
      title: '删除动作',
      message: '确定删除自定义动作《' + item.name + '》吗？删除后不可恢复。',
      confirmText: '删除',
      danger: true
    });
    if (!ok) return;
    try {
      await App.api('/api/training-library/' + item.id, { method: 'DELETE' });
      App.toast('已删除动作《' + item.name + '》');
      if (state.detailItem && state.detailItem.id === item.id) App.closeModal('tlDetailModal');
      await refreshLoaded();
    } catch (err) {
      App.toast(err.message || '删除失败', true);
    }
  }

  function bindEvents() {
    $('tlAddBtn').addEventListener('click', function () { openForm(null); });
    var tabs = $('tlTabs');
    if (tabs) {
      tabs.addEventListener('click', function (e) {
        var btn = e.target.closest('.tl-tab');
        if (!btn || btn.dataset.scope === state.scope) return;
        state.scope = btn.dataset.scope || 'all';
        syncTabs();
        load(false);
      });
    }
    $('tlSearch').addEventListener('input', function (e) {
      var value = String(e.target.value || '').trim();
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(function () {
        state.filters.q = value;
        load();
      }, 260);
    });
    ['tlPart', 'tlCategory', 'tlPopularity', 'tlStatus'].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('change', function () {
        state.filters.body_part = $('tlPart').value;
        state.filters.category = $('tlCategory').value;
        if ($('tlPopularity')) state.filters.popularity = $('tlPopularity').value;
        state.filters.enabled = $('tlStatus').value;
        load();
      });
    });
    var equipmentBtn = $('tlEquipmentBtn');
    var equipmentMenu = $('tlEquipmentMenu');
    if (equipmentBtn && equipmentMenu) {
      equipmentBtn.addEventListener('click', function () {
        setEquipmentMenuOpen(equipmentMenu.hidden);
      });
      equipmentMenu.addEventListener('change', function (e) {
        if (!e.target.matches('input[type="checkbox"]')) return;
        state.filters.equipment = selectedEquipments();
        updateEquipmentLabel();
        load();
      });
      equipmentMenu.addEventListener('click', function (e) {
        if (e.target.closest('#tlEquipmentClear')) {
          Array.prototype.slice.call(equipmentMenu.querySelectorAll('input[type="checkbox"]')).forEach(function (input) {
            input.checked = false;
          });
          state.filters.equipment = [];
          updateEquipmentLabel();
          load();
        } else if (e.target.closest('#tlEquipmentDone')) {
          setEquipmentMenuOpen(false);
        }
      });
      document.addEventListener('click', function (e) {
        if (!e.target.closest('#tlEquipment')) setEquipmentMenuOpen(false);
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !equipmentMenu.hidden) {
          setEquipmentMenuOpen(false);
          equipmentBtn.focus();
        }
      });
    }
    $('tlReset').addEventListener('click', function () {
      state.filters = { q: '', body_part: '', category: '', popularity: '', equipment: [], enabled: '' };
      clearTimeout(state.searchTimer);
      setEquipmentMenuOpen(false);
      syncFilterControls();
      load(false);
    });
    var loadMoreBtn = $('tlLoadMore');
    if (loadMoreBtn) loadMoreBtn.addEventListener('click', function () { load(true); });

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
      else if (action === 'favorite') setFlag(item, 'favorited', !item.favorited, false);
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
      if (!item || !item.editable) return;
      App.closeModal('tlDetailModal');
      openForm(item);
    });
    $('tlDetailFav').addEventListener('click', function () {
      var item = state.detailItem;
      if (!item) return;
      setFlag(item, 'favorited', !item.favorited, true);
    });
    $('tlDetailToggle').addEventListener('click', function () {
      var item = state.detailItem;
      if (!item) return;
      setFlag(item, 'enabled', !item.enabled, true);
    });

    $('tlFormClose').addEventListener('click', function () { App.closeModal('tlFormModal'); });
    $('tlFormCancel').addEventListener('click', function () { App.closeModal('tlFormModal'); });
    $('tlForm').addEventListener('submit', submitForm);
  }

  bindEvents();
  load(false);
})();