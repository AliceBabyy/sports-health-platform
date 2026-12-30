/* 官方动作库（/system/training-library，管理员）：官方动作增删改查与多图维护。
   桌面端表格与手机端表格共用一份逻辑；用户文本统一经 App.escapeHtml 转义。 */
(function () {
  'use strict';

  var root = document.getElementById('stlApp');
  if (!root) return;
  var isMobile = root.dataset.view === 'mobile';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };
  var MAX_IMAGES = 6;
  var API = '/api/system/training-library';
  var FORM_FIELDS = [
    'name', 'alias', 'category', 'popularity', 'body_part', 'movement_pattern',
    'target_muscles', 'equipment', 'steps', 'cues', 'common_mistakes',
    'alternatives', 'notes'
  ];

  var state = {
    items: [],
    counts: { total: 0, with_images: 0 },
    options: { body_parts: [], categories: [], movement_patterns: [], popularity: [], equipment_types: [] },
    filters: { q: '', body_part: '', category: '', popularity: '' },
    page: 1,
    pageSize: isMobile ? 30 : 50,
    total: 0,
    pages: 0,
    loading: false,
    loadSeq: 0,
    searchTimer: null,
    optionsBuilt: false,
    editingId: null,
    formImages: [],
    detailItem: null,
    uploading: false
  };

  function hasFilters() {
    return !!(state.filters.q || state.filters.body_part || state.filters.category || state.filters.popularity);
  }

  function starsOnly(item) {
    var code = item.popularity_code || '';
    if (code === '3_star') return '★★★';
    if (code === '2_star') return '★★';
    if (code === '1_star') return '★';
    var match = String(item.popularity || '').match(/★+/);
    return match ? match[0] : '';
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

  function buildOptions() {
    var part = $('stlPart');
    var cat = $('stlCategory');
    var filterPop = $('stlPopularity');
    if (part) {
      part.innerHTML = '<option value="">全部部位</option>' + optionsHtml(optionPairs('body_parts_options', 'body_parts'));
    }
    if (cat) {
      cat.innerHTML = '<option value="">全部分类</option>' + optionsHtml(optionPairs('categories_options', 'categories'));
    }
    if (filterPop) {
      filterPop.innerHTML = '<option value="">全部主流程度</option>' + optionsHtml(optionPairs('popularity_options', 'popularity'));
    }
    var fcat = $('stlFormCategory');
    var fpop = $('stlFormPopularity');
    var fpart = $('stlFormPart');
    var fpattern = $('stlFormPattern');
    if (fcat) fcat.innerHTML = optionsHtml(optionPairs('categories_options', 'categories'));
    if (fpop) fpop.innerHTML = optionsHtml(optionPairs('popularity_options', 'popularity'));
    if (fpart) fpart.innerHTML = '<option value="">请选择部位</option>' + optionsHtml(optionPairs('body_parts_options', 'body_parts'));
    if (fpattern) fpattern.innerHTML = '<option value="">不指定</option>' + optionsHtml(optionPairs('movement_patterns_options', 'movement_patterns'));
    state.optionsBuilt = true;
  }

  function buildParams(page) {
    var params = new URLSearchParams();
    params.set('page', String(page));
    params.set('page_size', String(state.pageSize));
    if (state.filters.q) params.set('q', state.filters.q);
    if (state.filters.body_part) params.set('body_part', state.filters.body_part);
    if (state.filters.category) params.set('category', state.filters.category);
    if (state.filters.popularity) params.set('popularity', state.filters.popularity);
    return params;
  }

  function tagsHtml(item) {
    var html = '<span class="stl-tag stl-tag-part">' + esc(item.body_part) + '</span>';
    html += '<span class="stl-tag">' + esc(item.category) + '</span>';
    if (item.movement_pattern) html += '<span class="stl-tag stl-tag-plain">' + esc(item.movement_pattern) + '</span>';
    if ((item.images || []).length) html += '<span class="stl-tag stl-tag-img">' + item.images.length + ' 图</span>';
    return html;
  }

  function renderCounts() {
    var c = state.counts || { total: 0, with_images: 0 };
    var text = '官方动作 ' + c.total + ' 个 · 已配图 ' + c.with_images + ' 个';
    if (hasFilters()) text += ' · 筛选结果 ' + state.total + ' 个';
    if (state.total > state.items.length) text += ' · 已加载 ' + state.items.length;
    $('stlCounts').textContent = text;
  }

  function renderPager() {
    var pager = $('stlPager');
    var info = $('stlPagerInfo');
    var btn = $('stlLoadMore');
    if (!pager || !info || !btn) return;
    var remain = Math.max(0, state.total - state.items.length);
    if (!remain) { pager.hidden = true; return; }
    pager.hidden = false;
    info.textContent = '已显示 ' + state.items.length + ' / ' + state.total + ' 个动作';
    btn.disabled = !!state.loading;
    btn.textContent = state.loading ? '加载中…' : '加载更多（剩余 ' + remain + '）';
  }

  function render() {
    renderCounts();
    var tbody = $('stlBody');
    var wrap = tbody && tbody.closest('.table-wrap');
    var empty = $('stlEmpty');
    if (!tbody) return;
    if (!state.items.length) {
      tbody.innerHTML = '';
      if (wrap) wrap.hidden = true;
      empty.hidden = false;
      empty.textContent = hasFilters() ? '没有符合筛选条件的官方动作。' : '暂无官方动作，点「新增」或运行种子脚本补齐。';
      renderPager();
      return;
    }
    if (wrap) wrap.hidden = false;
    empty.hidden = true;
    tbody.innerHTML = state.items.map(function (item) {
      var images = item.images || [];
      var thumb = images.length
        ? '<img class="stl-thumb" src="' + esc(images[0].thumb_url) + '" alt="" loading="lazy">'
        : '<span class="stl-thumb stl-thumb-empty">无图</span>';
      return '<tr>' +
        '<td>' + thumb + '</td>' +
        '<td><div class="stl-name">' + esc(item.name) + '</div>' +
          (item.alias ? '<div class="stl-alias">' + esc(item.alias) + '</div>' : '') +
          '<div class="stl-cell-id">#' + item.id + '</div></td>' +
        '<td class="stl-pop-cell"><span class="stl-stars"' +
          (item.popularity ? ' title="' + esc(item.popularity) + '"' : '') + '>' +
          esc(starsOnly(item) || '—') + '</span></td>' +
        '<td><div class="stl-tags">' + tagsHtml(item) + '</div></td>' +
        '<td class="stl-col-extra stl-cell-clip" title="' + esc(item.equipment) + '">' + esc(item.equipment || '—') + '</td>' +
        '<td class="stl-col-extra stl-cell-clip" title="' + esc(item.target_muscles) + '">' + esc(item.target_muscles || '—') + '</td>' +
        '<td><div class="stl-actions">' +
          '<button type="button" class="btn btn-sm" data-action="detail" data-id="' + item.id + '">详情</button>' +
          '<button type="button" class="btn btn-sm" data-action="edit" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm btn-danger" data-action="delete" data-id="' + item.id + '">删除</button>' +
        '</div></td></tr>';
    }).join('');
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
    if (!state.optionsBuilt) buildOptions();
  }

  async function load(append) {
    if (append && state.loading) return;
    var seq = ++state.loadSeq;
    state.loading = true;
    var nextPage = append ? state.page + 1 : 1;
    try {
      var data = await App.api(API + '?' + buildParams(nextPage).toString());
      if (seq !== state.loadSeq) return;
      applyData(data, !!append);
      render();
    } catch (err) {
      if (seq !== state.loadSeq) return;
      if (append) { App.toast(err.message || '加载更多失败', true); return; }
      $('stlCounts').textContent = '加载失败';
      var tbody = $('stlBody');
      var wrap = tbody && tbody.closest('.table-wrap');
      if (tbody) tbody.innerHTML = '';
      if (wrap) wrap.hidden = true;
      var empty = $('stlEmpty');
      if (empty) { empty.hidden = false; empty.textContent = err.message || '官方动作库加载失败'; }
      App.toast(err.message || '官方动作库加载失败', true);
    } finally {
      if (seq === state.loadSeq) { state.loading = false; renderPager(); }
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
        var data = await App.api(API + '?' + buildParams(p).toString());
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
      if (seq === state.loadSeq) { state.loading = false; renderPager(); }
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
    return '<section class="stl-detail-sec"><h3>' + esc(title) + '</h3><p>' + esc(String(text).trim()) + '</p></section>';
  }

  function galleryHtml(item) {
    var images = item.images || [];
    if (!images.length) return '<div class="stl-detail-note">该动作暂未配图。</div>';
    return '<div class="stl-gallery">' + images.map(function (img) {
      return '<a class="stl-gallery-item" href="' + esc(img.url) + '" target="_blank" rel="noopener" title="查看大图">' +
        '<img src="' + esc(img.thumb_url) + '" alt="' + esc(item.name) + ' 动作图片" loading="lazy"></a>';
    }).join('') + '</div>';
  }

  function openDetail(item) {
    state.detailItem = item;
    $('stlDetailTitle').textContent = item.name;
    $('stlDetailSub').innerHTML =
      (item.alias ? '<span class="stl-detail-alias">' + esc(item.alias) + '</span>' : '') +
      '<div class="stl-tags">' + tagsHtml(item) + '</div>';
    var html = galleryHtml(item);
    html += '<div class="stl-detail-grid">' +
      '<div><span>常用程度</span><p>' + esc(item.popularity || '—') + '</p></div>' +
      '<div><span>目标肌群</span><p>' + esc(item.target_muscles || '—') + '</p></div>' +
      '<div><span>所需器械</span><p>' + esc(item.equipment || '—') + '</p></div>' +
      '</div>';
    html += detailSection('动作步骤', item.steps);
    html += detailSection('关键要点', item.cues);
    html += detailSection('常见错误', item.common_mistakes);
    html += detailSection('替代方案', item.alternatives);
    html += detailSection('备注 / 适用场景', item.notes);
    $('stlDetailBody').innerHTML = html;
    App.openModal('stlDetailModal');
  }

  function renderFormImages() {
    var wrap = $('stlFormImages');
    var tip = $('stlUploadTip');
    if (!wrap) return;
    if (!state.formImages.length) {
      wrap.innerHTML = '<div class="stl-images-empty">暂无图片，点右侧「上传图片」添加（JPG / PNG / WebP，单张 ≤5MB）。</div>';
    } else {
      wrap.innerHTML = state.formImages.map(function (img, index) {
        return '<div class="stl-image-item' + (index === 0 ? ' is-cover' : '') + '">' +
          '<img src="' + esc(img.thumb_url) + '" alt="动作图片 ' + (index + 1) + '" loading="lazy">' +
          (index === 0 ? '<span class="stl-cover-badge">封面</span>' : '') +
          '<div class="stl-image-ops">' +
            (index > 0 ? '<button type="button" class="btn btn-sm" data-img-action="cover" data-index="' + index + '" title="设为封面">封面</button>' : '') +
            '<button type="button" class="btn btn-sm btn-danger" data-img-action="remove" data-index="' + index + '">移除</button>' +
          '</div></div>';
      }).join('');
    }
    if (tip) {
      tip.textContent = state.uploading ? '图片上传处理中…' : '已选 ' + state.formImages.length + ' / ' + MAX_IMAGES + ' 张，保存动作后生效。';
    }
    var label = $('stlUploadLabel');
    if (label) label.textContent = state.uploading ? '上传中…' : '＋ 上传图片';
  }

  function openForm(item) {
    state.editingId = item ? item.id : null;
    $('stlFormTitle').textContent = item ? '编辑官方动作' : '新增官方动作';
    buildOptions();
    var form = $('stlForm');
    form.reset();
    if (item) {
      FORM_FIELDS.forEach(function (key) {
        var field = form.elements.namedItem(key);
        if (field) field.value = item[key] || '';
      });
      form.elements.namedItem('category').value = item.category_code || item.category || '';
      form.elements.namedItem('popularity').value = item.popularity_code || item.popularity || '';
      form.elements.namedItem('body_part').value = item.body_part_code || item.body_part || '';
      form.elements.namedItem('movement_pattern').value = item.movement_pattern_code || item.movement_pattern || '';
      state.formImages = (item.images || []).map(function (img) { return { key: img.key, url: img.url, thumb_url: img.thumb_url }; });
    } else {
      var firstCat = optionPairs('categories_options', 'categories')[0];
      form.elements.namedItem('category').value = firstCat ? firstCat.value : '力量';
      var popPairs = optionPairs('popularity_options', 'popularity');
      var defaultPop = popPairs.filter(function (o) { return o.value === '2_star'; })[0] || popPairs[0];
      form.elements.namedItem('popularity').value = defaultPop ? defaultPop.value : '';
      form.elements.namedItem('body_part').value = '';
      form.elements.namedItem('movement_pattern').value = '';
      state.formImages = [];
    }
    renderFormImages();
    App.openModal('stlFormModal');
    if (!isMobile) {
      var nameInput = form.elements.namedItem('name');
      if (nameInput) setTimeout(function () { nameInput.focus(); }, 60);
    }
  }

  async function handleFiles(files) {
    var list = Array.prototype.slice.call(files || []);
    if (!list.length || state.uploading) return;
    if (state.formImages.length + list.length > MAX_IMAGES) {
      App.toast('每个动作最多 ' + MAX_IMAGES + ' 张图片', true);
      return;
    }
    state.uploading = true;
    renderFormImages();
    try {
      for (var i = 0; i < list.length; i++) {
        var fd = new FormData();
        fd.append('file', list[i]);
        var data = await App.postMultipart(API + '/images', fd);
        if (data && data.key) {
          state.formImages.push({ key: data.key, url: data.url, thumb_url: data.thumb_url });
          renderFormImages();
        }
      }
    } catch (err) {
      App.toast(err.message || '图片上传失败', true);
    } finally {
      state.uploading = false;
      renderFormImages();
    }
  }

  function readFormPayload() {
    var form = $('stlForm');
    var payload = {};
    FORM_FIELDS.forEach(function (key) {
      var field = form.elements.namedItem(key);
      payload[key] = field ? String(field.value || '').trim() : '';
    });
    payload.images = state.formImages.map(function (img) { return img.key; });
    return payload;
  }

  async function submitForm(ev) {
    ev.preventDefault();
    var form = $('stlForm');
    if (!form.reportValidity()) return;
    if (state.uploading) { App.toast('图片还在上传，请稍候'); return; }
    var payload = readFormPayload();
    if (!payload.name) { App.toast('请填写动作名称', true); return; }
    if (!payload.body_part) { App.toast('请选择主要部位', true); return; }
    if (!payload.popularity) { App.toast('请选择常用程度', true); return; }
    var btn = $('stlFormSubmit');
    var oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = '保存中…';
    try {
      if (state.editingId == null) {
        await App.api(API, { method: 'POST', body: payload });
        App.toast('已新增官方动作《' + payload.name + '》');
      } else {
        await App.api(API + '/' + state.editingId, { method: 'PUT', body: payload });
        App.toast('已保存官方动作《' + payload.name + '》');
      }
      App.closeModal('stlFormModal');
      state.editingId = null;
      await refreshLoaded();
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  async function deleteItem(item) {
    var ok = await App.confirmDialog({
      title: '删除官方动作',
      message: '确定删除官方动作《' + item.name + '》吗？所有用户将不再看到该动作，其图片文件也会一并清理，删除后不可恢复。',
      confirmText: '删除',
      danger: true
    });
    if (!ok) return;
    try {
      await App.api(API + '/' + item.id, { method: 'DELETE' });
      App.toast('已删除官方动作《' + item.name + '》');
      if (state.detailItem && state.detailItem.id === item.id) App.closeModal('stlDetailModal');
      await refreshLoaded();
    } catch (err) {
      App.toast(err.message || '删除失败', true);
    }
  }

  function bindEvents() {
    $('stlAddBtn').addEventListener('click', function () { openForm(null); });
    $('stlSearch').addEventListener('input', function (e) {
      var value = String(e.target.value || '').trim();
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(function () {
        state.filters.q = value;
        load(false);
      }, 260);
    });
    ['stlPart', 'stlCategory', 'stlPopularity'].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('change', function () {
        state.filters.body_part = $('stlPart').value;
        state.filters.category = $('stlCategory').value;
        state.filters.popularity = $('stlPopularity').value;
        load(false);
      });
    });
    $('stlReset').addEventListener('click', function () {
      state.filters = { q: '', body_part: '', category: '', popularity: '' };
      clearTimeout(state.searchTimer);
      $('stlSearch').value = '';
      $('stlPart').value = '';
      $('stlCategory').value = '';
      $('stlPopularity').value = '';
      load(false);
    });
    var more = $('stlLoadMore');
    if (more) more.addEventListener('click', function () { load(true); });

    root.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-action]');
      if (!btn) return;
      var item = findItem(Number(btn.dataset.id));
      if (!item) return;
      if (btn.dataset.action === 'detail') openDetail(item);
      else if (btn.dataset.action === 'edit') openForm(item);
      else if (btn.dataset.action === 'delete') deleteItem(item);
    });

    $('stlDetailClose').addEventListener('click', function () { App.closeModal('stlDetailModal'); });
    $('stlDetailClose2').addEventListener('click', function () { App.closeModal('stlDetailModal'); });
    $('stlDetailEdit').addEventListener('click', function () {
      var item = state.detailItem;
      if (!item) return;
      App.closeModal('stlDetailModal');
      openForm(item);
    });

    $('stlFormClose').addEventListener('click', function () { App.closeModal('stlFormModal'); });
    $('stlFormCancel').addEventListener('click', function () { App.closeModal('stlFormModal'); });
    $('stlForm').addEventListener('submit', submitForm);

    var imageInput = $('stlImageInput');
    if (imageInput) {
      imageInput.addEventListener('change', function () {
        var files = imageInput.files;
        handleFiles(files).then(function () { imageInput.value = ''; });
      });
    }
    var imagesWrap = $('stlFormImages');
    if (imagesWrap) {
      imagesWrap.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-img-action]');
        if (!btn) return;
        var index = Number(btn.dataset.index);
        if (btn.dataset.imgAction === 'remove') {
          state.formImages.splice(index, 1);
        } else if (btn.dataset.imgAction === 'cover' && index > 0) {
          var picked = state.formImages.splice(index, 1)[0];
          state.formImages.unshift(picked);
        }
        renderFormImages();
      });
    }
  }

  bindEvents();
  load(false);
})();