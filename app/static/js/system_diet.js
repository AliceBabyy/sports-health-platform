/* 官方食物库（/system/diet）：管理员桌面端表格与手机端列表共用一份逻辑。 */
(function () {
  'use strict';

  var API = '/api/system/diet/foods';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };
  var root = $('sdApp');
  if (!root) return;
  var isMobile = root.getAttribute('data-view') === 'mobile';

  var PAGE_SIZE = 20;
  var SOURCE_LABELS = {
    official: '管理员新建',
    cn_food_composition_v6: '中国食物成分表',
    cn_food_composition_cdc: '疾控营养平台',
    jp_mext_2020: '日本成分表',
    usda_fdc: 'USDA',
    hk_cfs: '香港食安'
  };

  var state = {
    page: 1,
    q: '',
    cat1: '',
    cat2: '',
    total: 0,
    pages: 0,
    officialTotal: 0,
    sourceCounts: {},
    items: [],
    taxonomy: [],
    loadSeq: 0,
    editingId: null,
    submitting: false,
    searchTimer: null,
    ai: { open: false, loading: false, seq: 0, result: null }
  };

  function fmtNum(v) {
    if (v == null || v === '') return '—';
    var n = Number(v);
    if (!isFinite(n)) return '—';
    return String(Math.round(n * 10) / 10);
  }

  function dec1(v) {
    return Math.round(Number(v) * 10) / 10;
  }

  function taxonomyMap() {
    var map = {};
    state.taxonomy.forEach(function (node) {
      var code = node.code || node.name;
      map[code] = node.children || [];
    });
    return map;
  }

  function nodeLabel(node) {
    if (typeof node === 'string') return node;
    return node.label || node.name || node.code || '';
  }
  function nodeCode(node) {
    if (typeof node === 'string') return node;
    return node.code || node.name || '';
  }

  function fillFilterCategories() {
    var c1 = $('sdCat1');
    var c2 = $('sdCat2');
    if (!c1 || !c2) return;
    var map = taxonomyMap();
    var current1 = state.cat1;
    var html1 = '<option value="">全部大类</option>';
    state.taxonomy.forEach(function (node) {
      html1 += '<option value="' + esc(nodeCode(node)) + '">' + esc(nodeLabel(node)) + '</option>';
    });
    c1.innerHTML = html1;
    c1.value = map[current1] ? current1 : '';
    state.cat1 = c1.value;
    var children = map[state.cat1] || [];
    var options = ['<option value="">全部小类</option>'];
    children.forEach(function (child) {
      options.push('<option value="' + esc(nodeCode(child)) + '">' + esc(nodeLabel(child)) + '</option>');
    });
    c2.innerHTML = options.join('');
    var childCodes = children.map(function (child) { return nodeCode(child); });
    if (state.cat1 && childCodes.indexOf(state.cat2) >= 0) {
      c2.value = state.cat2;
    } else {
      c2.value = '';
      state.cat2 = '';
    }
  }

  function fillFormCategories(presetL1, presetL2) {
    var c1 = $('sdFormCat1');
    var c2 = $('sdFormCat2');
    if (!c1 || !c2) return;
    var map = taxonomyMap();
    var html1 = '';
    state.taxonomy.forEach(function (node) {
      html1 += '<option value="' + esc(nodeCode(node)) + '">' + esc(nodeLabel(node)) + '</option>';
    });
    c1.innerHTML = html1;
    var firstCode = state.taxonomy[0] ? nodeCode(state.taxonomy[0]) : '';
    var l1 = map[presetL1] ? presetL1 : firstCode;
    c1.value = l1;
    fillFormSubCategories(presetL2);
    function fillFormSubCategories(l2Preset) {
      var children = map[c1.value] || [];
      var options = children.map(function (child) {
        return '<option value="' + esc(nodeCode(child)) + '">' + esc(nodeLabel(child)) + '</option>';
      });
      c2.innerHTML = options.join('');
      var childCodes = children.map(function (child) { return nodeCode(child); });
      if (l2Preset && childCodes.indexOf(l2Preset) >= 0) c2.value = l2Preset;
    }
    c1.onchange = function () { fillFormSubCategories(''); };
  }

  function render() {
    var body = $('sdBody');
    var empty = $('sdEmpty');
    var pager = $('sdPager');
    var counts = $('sdCounts');
    if (counts) {
      var text = '官方食物共 ' + state.officialTotal + ' 条';
      if (state.q || state.cat1 || state.cat2) text += ' · 当前筛选 ' + state.total + ' 条';
      counts.textContent = text;
    }
    if (!body) return;
    var rowsHtml = '';
    state.items.forEach(function (food) {
      var sourceLabel = SOURCE_LABELS[food.source] || food.source || '未知';
      var sourceTag = '<span class="sd-tag' + (food.source === 'official' ? ' sd-tag-official' : '') + '">' + esc(sourceLabel) + '</span>';
      var catText = (food.category_l1 || '未分类') + (food.category_l2 ? ' · ' + food.category_l2 : '');
      var aliasHtml = food.english_name ? '<div class="sd-alias">' + esc(food.english_name) + '</div>' : '';
      if (isMobile) {
        rowsHtml += '<div class="sd-item">' +
          '<div class="sd-item-top">' +
            '<div><div class="sd-name">' + esc(food.name) + '</div>' +
            (food.english_name ? '<div class="sd-alias">' + esc(food.english_name) + '</div>' : '') +
            '<div class="sd-cell-id">#' + food.id + '</div></div>' +
            sourceTag +
          '</div>' +
          '<div class="sd-item-meta">分类：<b>' + esc(catText) + '</b></div>' +
          '<div class="sd-item-meta">热量 <b>' + fmtNum(food.energy_kcal) + '</b> kcal · 蛋白 <b>' + fmtNum(food.protein_g) + '</b> g · 脂肪 <b>' + fmtNum(food.fat_g) + '</b> g · 碳水 <b>' + fmtNum(food.carb_g) + '</b> g</div>' +
          '<div class="sd-actions">' +
            '<button type="button" class="sd-link" data-act="edit" data-id="' + food.id + '">编辑</button>' +
            '<button type="button" class="sd-link sd-link-danger" data-act="del" data-id="' + food.id + '">删除</button>' +
          '</div>' +
        '</div>';
      } else {
        rowsHtml += '<tr>' +
          '<td><div class="sd-name">' + esc(food.name) + '</div>' + aliasHtml + '<div class="sd-cell-id">#' + food.id + '</div></td>' +
          '<td><div class="sd-cat">' + esc(food.category_l1 || '未分类') + '<small>' + esc(food.category_l2 || '—') + '</small></div></td>' +
          '<td class="sd-num">' + fmtNum(food.energy_kcal) + ' <small>kcal</small></td>' +
          '<td class="sd-num">' + fmtNum(food.protein_g) + ' / ' + fmtNum(food.fat_g) + ' / ' + fmtNum(food.carb_g) + ' <small>g</small></td>' +
          '<td>' + sourceTag + '</td>' +
          '<td><div class="sd-actions">' +
            '<button type="button" class="sd-link" data-act="edit" data-id="' + food.id + '">编辑</button>' +
            '<button type="button" class="sd-link sd-link-danger" data-act="del" data-id="' + food.id + '">删除</button>' +
          '</div></td>' +
        '</tr>';
      }
    });
    body.innerHTML = rowsHtml;
    if (empty) {
      var filtered = state.q || state.cat1 || state.cat2;
      empty.hidden = state.items.length > 0;
      if (!state.items.length) {
        empty.textContent = filtered ? '没有找到匹配的官方食物' : '还没有官方食物，点击右上角新增';
      }
    }
    if (pager) {
      pager.hidden = state.pages <= 1;
      var info = $('sdPagerInfo');
      if (info) info.textContent = '第 ' + state.page + ' / ' + state.pages + ' 页 · 共 ' + state.total + ' 条';
      var prev = $('sdPrev');
      var next = $('sdNext');
      if (prev) prev.disabled = state.page <= 1;
      if (next) next.disabled = state.page >= state.pages;
    }
  }

  async function load() {
    var seq = ++state.loadSeq;
    var params = new URLSearchParams();
    if (state.q) params.set('q', state.q);
    if (state.cat1) params.set('category_l1', state.cat1);
    if (state.cat2) params.set('category_l2', state.cat2);
    params.set('page', String(state.page));
    params.set('page_size', String(PAGE_SIZE));
    try {
      var data = await App.api(API + '?' + params.toString());
      if (seq !== state.loadSeq) return;
      state.taxonomy = data.taxonomy || [];
      state.items = data.list || [];
      state.total = data.total || 0;
      state.pages = data.pages || 0;
      state.officialTotal = data.official_total || 0;
      state.sourceCounts = data.source_counts || {};
      fillFilterCategories();
      render();
    } catch (err) {
      if (seq !== state.loadSeq) return;
      if ($('sdEmpty')) {
        $('sdEmpty').hidden = false;
        $('sdEmpty').textContent = err.message || '加载失败，请稍后重试';
      }
      App.toast(err.message || '加载失败', true);
    }
  }

  // ---------- AI 估算 ----------
  function fitAiInput() {
    var input = $('sdAiInput');
    if (!input) return;
    input.style.height = 'auto';
    var maxH = parseFloat(window.getComputedStyle(input).maxHeight);
    var target = input.scrollHeight;
    if (maxH > 0) target = Math.min(target, maxH);
    input.style.height = Math.max(target, 0) + 'px';
  }

  function setAiOpen(open) {
    state.ai.open = !!open;
    var toggle = $('sdAiToggle');
    var panel = $('sdAiPanel');
    if (toggle) toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (panel) panel.hidden = !open;
    if (open && $('sdAiInput')) $('sdAiInput').focus();
  }

  function clearAi() {
    state.ai.seq += 1;
    state.ai.loading = false;
    state.ai.result = null;
    var box = $('sdAiResult');
    if (box) { box.hidden = true; box.innerHTML = ''; }
    var ask = $('sdAiAsk');
    if (ask) { ask.disabled = false; ask.textContent = '询问'; }
    var input = $('sdAiInput');
    if (input) { input.value = ''; input.style.height = ''; }
    setAiOpen(false);
  }

  function aiPreviewHtml(food) {
    var macro = [
      ['热量', fmtNum(food.energy_kcal), 'kcal'],
      ['蛋白质', fmtNum(food.protein_g), 'g'],
      ['脂肪', fmtNum(food.fat_g), 'g'],
      ['碳水', fmtNum(food.carb_g), 'g']
    ];
    var extra = '';
    if (food.fiber_g != null) extra += '<span>膳食纤维 ' + fmtNum(food.fiber_g) + ' g</span>';
    if (food.sodium_mg != null) extra += '<span>钠 ' + fmtNum(food.sodium_mg) + ' mg</span>';
    if (food.alias) extra += '<span>别名：' + esc(food.alias) + '</span>';
    if (food.serving_name && food.serving_grams != null) {
      extra += '<span>常用份量：' + esc(food.serving_name) + ' · ' + fmtNum(food.serving_grams) + ' g</span>';
    }
    var cells = macro.map(function (it) {
      return '<div><span>' + it[0] + '</span><strong>' + esc(it[1]) + '</strong><em>' + it[2] + '</em></div>';
    }).join('');
    return '<div class="sd-ai-preview">' +
      '<div class="sd-ai-preview-head"><strong>' + esc(food.name) + '</strong><span>AI 估算 · 每 100g</span></div>' +
      '<div class="sd-ai-grid">' + cells + '</div>' +
      (extra ? '<div class="sd-ai-extra">' + extra + '</div>' : '') +
      '<div class="sd-ai-preview-actions">' +
        '<button type="button" class="btn btn-sm" data-ai-action="cancel">取消</button>' +
        '<button type="button" class="btn btn-sm btn-primary" data-ai-action="accept">填入数据</button>' +
      '</div></div>';
  }

  async function askAi() {
    if (state.ai.loading) return;
    var input = $('sdAiInput');
    var question = String(input.value || '').trim();
    if (!question) {
      App.toast('请先输入食物名称或描述', true);
      input.focus();
      return;
    }
    var seq = ++state.ai.seq;
    state.ai.loading = true;
    state.ai.result = null;
    var askBtn = $('sdAiAsk');
    var box = $('sdAiResult');
    askBtn.disabled = true;
    askBtn.textContent = '询问中…';
    box.hidden = false;
    box.innerHTML = '<div class="sd-ai-loading">AI 正在估算…</div>';
    try {
      var data = await App.api(API + '/ai', { method: 'POST', body: { question: question } });
      if (seq !== state.ai.seq) return;
      state.ai.loading = false;
      state.ai.result = data;
      box.hidden = false;
      box.innerHTML = aiPreviewHtml(data);
    } catch (err) {
      if (seq !== state.ai.seq) return;
      state.ai.loading = false;
      state.ai.result = null;
      box.hidden = false;
      box.innerHTML = '<div class="sd-ai-error">' + esc(err.message || 'AI 估算失败，请稍后再试') + '</div>';
      App.toast(err.message || 'AI 估算失败，请稍后再试', true);
    } finally {
      if (seq === state.ai.seq) {
        askBtn.disabled = false;
        askBtn.textContent = '询问';
      }
    }
  }

  function applyAiToForm() {
    var food = state.ai.result;
    if (!food) return;
    var form = $('sdForm');
    var el = form.elements;
    el.name.value = food.name || '';
    el.alias.value = food.alias || '';
    el.energy_kcal.value = food.energy_kcal == null ? '' : fmtNum(food.energy_kcal);
    el.protein_g.value = food.protein_g == null ? '0' : fmtNum(food.protein_g);
    el.fat_g.value = food.fat_g == null ? '0' : fmtNum(food.fat_g);
    el.carb_g.value = food.carb_g == null ? '0' : fmtNum(food.carb_g);
    el.fiber_g.value = food.fiber_g == null ? '' : fmtNum(food.fiber_g);
    el.sodium_mg.value = food.sodium_mg == null ? '' : fmtNum(food.sodium_mg);
    el.serving_name.value = food.serving_name || '';
    el.serving_grams.value = food.serving_grams == null ? '' : fmtNum(food.serving_grams);
    clearAi();
    App.toast('已填入表单，确认分类后点保存');
  }

  // ---------- 表单 ----------
  function resetForm() {
    var form = $('sdForm');
    form.reset();
    form.elements.protein_g.value = '0';
    form.elements.fat_g.value = '0';
    form.elements.carb_g.value = '0';
    clearAi();
    fillFormCategories('', '');
  }

  function openForm(detail) {
    state.editingId = detail ? detail.id : null;
    resetForm();
    $('sdFormTitle').textContent = detail ? '编辑官方食物' : '新增官方食物';
    if (detail) {
      var el = $('sdForm').elements;
      el.name.value = detail.name || '';
      el.alias.value = detail.alias || '';
      el.energy_kcal.value = detail.energy_kcal == null ? '' : fmtNum(detail.energy_kcal);
      el.protein_g.value = detail.protein_g == null ? '0' : fmtNum(detail.protein_g);
      el.fat_g.value = detail.fat_g == null ? '0' : fmtNum(detail.fat_g);
      el.carb_g.value = detail.carb_g == null ? '0' : fmtNum(detail.carb_g);
      el.fiber_g.value = detail.fiber_g == null ? '' : fmtNum(detail.fiber_g);
      el.sodium_mg.value = detail.sodium_mg == null ? '' : fmtNum(detail.sodium_mg);
      var portion = (detail.portions || [])[0];
      if (portion && portion.unit_name !== '100 克') {
        el.serving_name.value = portion.unit_name || '';
        el.serving_grams.value = portion.grams == null ? '' : fmtNum(portion.grams);
      }
      fillFormCategories(detail.category_l1_code || detail.category_l1 || '', detail.category_l2_code || detail.category_l2 || '');
    }
    App.openModal('sdFormModal');
  }

  function readNumber(form, key, label, required) {
    var raw = String(form.elements[key].value == null ? '' : form.elements[key].value).trim();
    if (!raw) {
      if (required) throw new Error('请填写' + label);
      return null;
    }
    var n = Number(raw);
    if (!isFinite(n) || n < 0) throw new Error(label + '需为不小于 0 的数字');
    return dec1(n);
  }

  function collectPayload() {
    var form = $('sdForm');
    var name = String(form.elements.name.value || '').trim();
    if (!name) throw new Error('请填写食物名称');
    var cat1 = String(form.elements.category_l1.value || '').trim();
    var cat2 = String(form.elements.category_l2.value || '').trim();
    if (!cat1 || !cat2) throw new Error('请选择食物分类');
    var energy = readNumber(form, 'energy_kcal', '热量', true);
    if (energy == null) throw new Error('请填写热量');
    if (energy > 1000) throw new Error('热量需在 0~1000 kcal 之间');
    var protein = readNumber(form, 'protein_g', '蛋白质', false);
    var fat = readNumber(form, 'fat_g', '脂肪', false);
    var carb = readNumber(form, 'carb_g', '碳水', false);
    if (protein != null && protein > 100) throw new Error('蛋白质需在 0~100 g 之间');
    if (fat != null && fat > 100) throw new Error('脂肪需在 0~100 g 之间');
    if (carb != null && carb > 100) throw new Error('碳水需在 0~100 g 之间');
    var fiber = readNumber(form, 'fiber_g', '膳食纤维', false);
    var sodium = readNumber(form, 'sodium_mg', '钠', false);
    if (fiber != null && fiber > 100) throw new Error('膳食纤维需在 0~100 g 之间');
    var servingName = String(form.elements.serving_name.value || '').trim();
    var servingGrams = readNumber(form, 'serving_grams', '常用份量克数', false);
    if (!!servingName !== (servingGrams != null)) throw new Error('常用份量名称与克数需同时填写');
    if (servingGrams != null && servingGrams <= 0) throw new Error('常用份量克数需大于 0');
    if (servingGrams != null && servingGrams > 5000) throw new Error('常用份量克数不能超过 5000 g');
    return {
      name: name,
      alias: String(form.elements.alias.value || '').trim(),
      category_l1: cat1,
      category_l2: cat2,
      energy_kcal: energy,
      protein_g: protein == null ? 0 : protein,
      fat_g: fat == null ? 0 : fat,
      carb_g: carb == null ? 0 : carb,
      fiber_g: fiber,
      sodium_mg: sodium,
      serving_name: servingName,
      serving_grams: servingGrams
    };
  }

  async function submitForm(e) {
    e.preventDefault();
    if (state.submitting) return;
    var payload;
    try {
      payload = collectPayload();
    } catch (err) {
      App.toast(err.message, true);
      return;
    }
    var btn = $('sdFormSubmit');
    var oldText = btn.textContent;
    state.submitting = true;
    btn.disabled = true;
    btn.textContent = '保存中…';
    try {
      if (state.editingId) {
        await App.api(API + '/' + state.editingId, { method: 'PUT', body: payload });
        App.toast('已保存官方食物《' + payload.name + '》');
      } else {
        await App.api(API, { method: 'POST', body: payload });
        App.toast('已新增官方食物《' + payload.name + '》');
        state.page = 1;
      }
      App.closeModal('sdFormModal');
      await load();
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      state.submitting = false;
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  async function openEdit(id) {
    try {
      var detail = await App.api(API + '/' + id);
      openForm(detail);
    } catch (err) {
      App.toast(err.message || '加载食物详情失败', true);
    }
  }

  async function deleteItem(id) {
    var item = state.items.filter(function (it) { return it.id === id; })[0];
    if (!item) return;
    var ok = await App.confirmDialog({
      title: '删除官方食物',
      message: '确定删除官方食物《' + item.name + '》吗？所有用户将不再看到该食物，相关收藏会一并清理，历史饮食记录保留名称与营养快照。删除后不可恢复。',
      confirmText: '删除',
      danger: true
    });
    if (!ok) return;
    try {
      await App.api(API + '/' + id, { method: 'DELETE' });
      App.toast('已删除官方食物《' + item.name + '》');
      if (state.items.length === 1 && state.page > 1) state.page -= 1;
      await load();
    } catch (err) {
      App.toast(err.message || '删除失败', true);
    }
  }

  // ---------- 事件 ----------
  function bindEvents() {
    $('sdAddBtn').addEventListener('click', function () { openForm(null); });
    $('sdSearch').addEventListener('input', function (e) {
      var value = String(e.target.value || '').trim();
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(function () {
        state.q = value;
        state.page = 1;
        load();
      }, 250);
    });
    $('sdCat1').addEventListener('change', function (e) {
      state.cat1 = String(e.target.value || '');
      state.cat2 = '';
      state.page = 1;
      fillFilterCategories();
      load();
    });
    $('sdCat2').addEventListener('change', function (e) {
      state.cat2 = String(e.target.value || '');
      state.page = 1;
      load();
    });
    $('sdReset').addEventListener('click', function () {
      state.q = '';
      state.cat1 = '';
      state.cat2 = '';
      state.page = 1;
      $('sdSearch').value = '';
      fillFilterCategories();
      load();
    });
    $('sdPrev').addEventListener('click', function () {
      if (state.page <= 1) return;
      state.page -= 1;
      load();
    });
    $('sdNext').addEventListener('click', function () {
      if (state.page >= state.pages) return;
      state.page += 1;
      load();
    });
    $('sdBody').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-act]');
      if (!btn) return;
      var id = Number(btn.getAttribute('data-id'));
      if (!id) return;
      if (btn.getAttribute('data-act') === 'edit') openEdit(id);
      else if (btn.getAttribute('data-act') === 'del') deleteItem(id);
    });

    $('sdFormClose').addEventListener('click', function () { App.closeModal('sdFormModal'); });
    $('sdFormCancel').addEventListener('click', function () { App.closeModal('sdFormModal'); });
    $('sdForm').addEventListener('submit', submitForm);
    $('sdAiToggle').addEventListener('click', function () { setAiOpen(!state.ai.open); });
    $('sdAiAsk').addEventListener('click', askAi);
    $('sdAiInput').addEventListener('input', function (e) {
      if (!e.isComposing) fitAiInput();
    });
    $('sdAiInput').addEventListener('compositionend', fitAiInput);
    $('sdAiInput').addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) {
        e.preventDefault();
        askAi();
      }
    });
    $('sdAiResult').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-ai-action]');
      if (!btn) return;
      var action = btn.getAttribute('data-ai-action');
      if (action === 'accept') applyAiToForm();
      else if (action === 'cancel') {
        var box = $('sdAiResult');
        state.ai.result = null;
        if (box) { box.hidden = true; box.innerHTML = ''; }
      }
    });
  }

  bindEvents();
  load();
})();