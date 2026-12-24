/* 饮食记录页（桌面 + 手机共用）：当日汇总、餐次明细、食物搜索（名称/拼音/首字母/别名）、
   常用份量 + 克数录入、自定义食物、记录编辑删除、每日目标（自动推荐 / 手动）。
   所有用户文本先经 App.escapeHtml 转义；接口错误由 App.api 统一抛出 error 文案。 */
(function () {
  'use strict';

  var root = document.getElementById('dietApp');
  if (!root) return;
  var isMobile = root.dataset.view === 'mobile';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return App.escapeHtml(s == null ? '' : String(s)); };

  var MEALS = [
    { type: 'breakfast', label: '早餐' },
    { type: 'lunch', label: '午餐' },
    { type: 'dinner', label: '晚餐' },
    { type: 'snack', label: '加餐' }
  ];

  var state = {
    date: todayStr(),
    daily: null,
    goal: null,
    addMeal: 'breakfast',
    step: 'search',
    searchQ: '',
    browseScope: 'all',
    browseCategory: '',
    browseSubCategory: '',
    categories: [],
    customCount: 0,
    results: [],
    searchTimer: null,
    loadSeq: 0,
    selectedFood: null,
    portions: [],
    selectedPortionKey: '',
    unitName: '',
    unitCount: null,
    editingRecord: null,
    editingCustom: null,
    customReturn: 'search',
    goalPreviewTimer: null
  };

  // ---------- 日期与格式化 ----------
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function todayStr() {
    var d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function parseIso(iso) {
    var parts = iso.split('-');
    return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  }
  function shiftDate(iso, days) {
    var d = parseIso(iso);
    d.setDate(d.getDate() + days);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function weekdayLabel(d) {
    return ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()];
  }
  function dateLabel(iso) {
    var d = parseIso(iso);
    var base = d.getFullYear() + '年' + (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + weekdayLabel(d);
    var today = todayStr();
    if (iso === today) return '今天 · ' + base;
    if (iso === shiftDate(today, -1)) return '昨天 · ' + base;
    if (iso === shiftDate(today, 1)) return '明天 · ' + base;
    return base;
  }
  function defaultMealByHour() {
    var h = new Date().getHours();
    if (h < 10) return 'breakfast';
    if (h < 15) return 'lunch';
    if (h < 21) return 'dinner';
    return 'snack';
  }
  function mealLabel(type) {
    for (var i = 0; i < MEALS.length; i++) if (MEALS[i].type === type) return MEALS[i].label;
    return type;
  }
  function fmt1(v) {
    var n = Number(v || 0);
    return (Math.round(n * 10) / 10).toFixed(1);
  }
  function fmtInt(v) {
    return String(Math.round(Number(v || 0)));
  }
  function fmtTrim(v) {
    var n = Number(v || 0);
    return String(Math.round(n * 100) / 100);
  }
  function numOrNull(value) {
    if (value === '' || value == null) return null;
    var n = Number(value);
    return isFinite(n) ? n : null;
  }

  // ---------- 当日汇总 ----------
  async function loadDaily(silent) {
    var seq = ++state.loadSeq;
    try {
      var data = await App.api('/api/diet/daily?date=' + encodeURIComponent(state.date));
      if (seq !== state.loadSeq) return;
      state.daily = data;
      state.goal = data.goal;
      renderDaily();
    } catch (err) {
      if (!silent) App.toast(err.message || '加载失败', true);
    }
  }

  function renderDaily() {
    var data = state.daily;
    if (!data) return;
    $('dietDateLabel').textContent = dateLabel(state.date);
    var intake = data.intake || {};
    var goal = data.goal || {};
    var effective = goal.effective;
    $('dietIntakeKcal').textContent = fmtInt(intake.energy_kcal);
    $('dietTargetKcal').textContent = effective ? '/ ' + fmtInt(effective.target_kcal) + ' kcal' : '/ — kcal';

    var remainEl = $('dietRemainKcal');
    if (effective) {
      var diff = Number(effective.target_kcal) - Number(intake.energy_kcal || 0);
      remainEl.textContent = diff >= 0 ? ('还可摄入 ' + fmtInt(diff) + ' kcal') : ('已超出 ' + fmtInt(-diff) + ' kcal');
      remainEl.classList.toggle('is-over', diff < 0);
    } else {
      remainEl.textContent = goal.mode === 'auto' ? '未设置目标' : '';
      remainEl.classList.remove('is-over');
    }

    var macros = [
      { key: 'protein_g', label: '蛋白质', cls: 'protein' },
      { key: 'fat_g', label: '脂肪', cls: 'fat' },
      { key: 'carb_g', label: '碳水', cls: 'carb' }
    ];
    var macroHtml = '';
    macros.forEach(function (m) {
      var value = Number(intake[m.key] || 0);
      var target = effective ? Number(effective[m.key] || 0) : null;
      var pct = target && target > 0 ? Math.min(100, Math.round(value / target * 100)) : 0;
      var over = target !== null && value > target;
      macroHtml += '<div class="diet-macro diet-macro-' + m.cls + '">' +
        '<div class="diet-macro-top"><span class="diet-macro-label">' + m.label + '</span>' +
        '<span class="diet-macro-value">' + fmt1(value) + (target !== null ? ' / ' + fmt1(target) + ' g' : ' g') + '</span></div>' +
        '<div class="diet-bar"><i style="width:' + pct + '%"></i></div>' +
        '</div>';
    });
    $('dietMacros').innerHTML = macroHtml;

    var hint = $('dietGoalHint');
    if (goal.mode === 'auto' && goal.auto_reason) {
      hint.hidden = false;
      hint.textContent = goal.auto_reason;
    } else {
      hint.hidden = true;
      hint.textContent = '';
    }

    renderMeals(data.meals || []);
  }

  function renderMeals(meals) {
    var html = '';
    meals.forEach(function (meal) {
      var items = meal.items || [];
      html += '<section class="card diet-meal" data-meal="' + esc(meal.meal_type) + '">';
      html += '<div class="diet-meal-head"><div class="diet-meal-title">' + esc(meal.meal_label) +
        '<span class="diet-meal-kcal">' + fmtInt(meal.energy_kcal) + ' kcal</span></div>' +
        '<button type="button" class="btn btn-sm diet-meal-add" data-meal-add="' + esc(meal.meal_type) + '">＋ 添加</button></div>';
      if (!items.length) {
        html += '<div class="diet-meal-empty">还没有记录</div>';
      } else {
        items.forEach(function (item) {
          var unitText = '';
          if (item.unit_name) {
            unitText = item.unit_name;
            if (item.unit_count && Number(item.unit_count) !== 1) unitText += ' × ' + fmtTrim(item.unit_count);
          }
          var subParts = [];
          if (unitText) subParts.push(unitText);
          subParts.push(fmtTrim(item.amount_g) + ' g');
          if (item.note) subParts.push(item.note);
          html += '<div class="diet-item" data-id="' + item.id + '">' +
            '<div class="diet-item-main"><div class="diet-item-name">' + esc(item.food_name) + '</div>' +
            '<div class="diet-item-sub">' + esc(subParts.join(' · ')) + '</div></div>' +
            '<div class="diet-item-kcal">' + fmt1(item.energy_kcal) + ' kcal</div>' +
            '<div class="diet-item-actions">' +
            '<button type="button" class="diet-link" data-rec-edit="' + item.id + '">编辑</button>' +
            '<button type="button" class="diet-link diet-link-danger" data-rec-del="' + item.id + '">删除</button>' +
            '</div></div>';
        });
      }
      html += '</section>';
    });
    $('dietMeals').innerHTML = html;
  }

  function findRecord(id) {
    if (!state.daily) return null;
    var meals = state.daily.meals || [];
    for (var i = 0; i < meals.length; i++) {
      var items = meals[i].items || [];
      for (var j = 0; j < items.length; j++) {
        if (String(items[j].id) === String(id)) return items[j];
      }
    }
    return null;
  }

  async function deleteRecord(id) {
    var rec = findRecord(id);
    if (!rec) return;
    var ok = await App.confirmDialog({
      title: '删除饮食记录',
      message: '确定删除「' + rec.food_name + ' · ' + fmtTrim(rec.amount_g) + ' g」这条记录吗？',
      confirmText: '删除',
      danger: true
    });
    if (!ok) return;
    try {
      await App.api('/api/diet/records/' + id, { method: 'DELETE' });
      App.toast('已删除「' + rec.food_name + '」');
      await loadDaily();
    } catch (err) {
      App.toast(err.message || '删除失败', true);
    }
  }

  // ---------- 添加 / 编辑弹窗 ----------
  function setStep(step) {
    state.step = step;
    $('dietAddStepSearch').hidden = step !== 'search';
    $('dietAddStepPortion').hidden = step !== 'portion';
    $('dietAddStepCustom').hidden = step !== 'custom';
    var title = '记录饮食';
    if (state.editingRecord) title = '编辑记录';
    else if (step === 'custom') title = state.editingCustom ? '编辑自定义食物' : '自定义食物';
    else if (step === 'portion') title = '选择份量';
    $('dietAddTitle').textContent = title;
  }

  function renderMealChips() {
    var html = '';
    MEALS.forEach(function (m) {
      html += '<button type="button" class="diet-chip' + (state.addMeal === m.type ? ' is-active' : '') +
        '" data-meal="' + m.type + '">' + m.label + '</button>';
    });
    $('dietMealChips').innerHTML = html;
  }

  function openAdd(meal) {
    state.editingRecord = null;
    state.selectedFood = null;
    state.portions = [];
    state.selectedPortionKey = '';
    state.unitName = '';
    state.unitCount = null;
    state.searchQ = '';
    state.browseScope = 'all';
    state.browseCategory = '';
    state.browseSubCategory = '';
    state.results = [];
    state.customReturn = 'search';
    state.addMeal = meal || defaultMealByHour();
    $('dietSearchInput').value = '';
    renderMealChips();
    setStep('search');
    App.openModal('dietAddModal');
    renderCategoryChips();
    browseFoods();
    setTimeout(function () { if (!isMobile) $('dietSearchInput').focus(); }, 60);
  }

  async function openEdit(recordId) {
    var rec = findRecord(recordId);
    if (!rec) return;
    state.editingRecord = rec;
    state.addMeal = rec.meal_type;
    state.unitName = rec.unit_name || '';
    state.unitCount = rec.unit_count || null;
    state.selectedPortionKey = '';
    state.customReturn = 'portion';
    App.openModal('dietAddModal');
    if (rec.food_id) {
      try {
        var food = await App.api('/api/diet/foods/' + rec.food_id);
        applyFoodToPortion(food, rec.amount_g, rec.unit_name, rec.unit_count);
      } catch (err) {
        // 食物已不可见时用记录快照反推每 100g 数据，仍允许改克数与备注
        applyFoodToPortion(snapshotFoodFromRecord(rec), rec.amount_g, rec.unit_name, rec.unit_count);
      }
    } else {
      applyFoodToPortion(snapshotFoodFromRecord(rec), rec.amount_g, rec.unit_name, rec.unit_count);
    }
    $('dietNoteInput').value = rec.note || '';
    renderEditMealRow();
    setStep('portion');
  }

  function snapshotFoodFromRecord(rec) {
    var grams = Number(rec.amount_g) || 100;
    var ratio = 100 / grams;
    return {
      id: null,
      name: rec.food_name,
      editable: false,
      portions: [],
      energy_kcal: Number(rec.energy_kcal || 0) * ratio,
      protein_g: Number(rec.protein_g || 0) * ratio,
      fat_g: Number(rec.fat_g || 0) * ratio,
      carb_g: Number(rec.carb_g || 0) * ratio,
      gi: null
    };
  }

  function renderEditMealRow() {
    var row = $('dietEditMealRow');
    if (!row) return;
    if (!state.editingRecord) { row.hidden = true; return; }
    row.hidden = false;
    $('dietEditMealSelect').value = state.editingRecord.meal_type;
  }

  function applyFoodToPortion(food, presetGrams, presetUnit, presetCount) {
    state.selectedFood = food;
    var portions = (food.portions || []).slice();
    if (!portions.some(function (p) { return p.unit_name === '100 克'; })) {
      portions = [{ id: null, unit_name: '100 克', grams: 100 }].concat(portions);
    }
    state.portions = portions;
    $('dietPortionTitle').textContent = food.name;
    var subParts = ['每 100g', fmtInt(food.energy_kcal) + ' kcal'];
    if (food.protein_g != null) subParts.push('蛋白 ' + fmt1(food.protein_g) + 'g');
    if (food.fat_g != null) subParts.push('脂肪 ' + fmt1(food.fat_g) + 'g');
    if (food.carb_g != null) subParts.push('碳水 ' + fmt1(food.carb_g) + 'g');
    if (food.gi != null) subParts.push('GI ' + fmtTrim(food.gi));
    $('dietPortionPer100').textContent = subParts.join(' · ');
    $('dietEditCustomBtn').hidden = !food.editable;

    var matchedPortion = null;
    if (presetGrams != null && presetUnit) {
      for (var i = 0; i < portions.length; i++) {
        if (portions[i].unit_name === presetUnit && Number(portions[i].grams) === Number(presetGrams)) {
          matchedPortion = portions[i];
          state.selectedPortionKey = String(i);
          break;
        }
      }
    }
    if (presetGrams == null) {
      // 新记录：默认选第一个常用份量
      state.selectedPortionKey = '0';
      var first = portions[0];
      $('dietGramInput').value = first ? fmtTrim(first.grams) : '100';
      state.unitName = first ? first.unit_name : '';
      state.unitCount = first ? 1 : null;
    } else {
      if (!matchedPortion) {
        state.selectedPortionKey = '';
        state.unitName = presetUnit || '';
        state.unitCount = presetCount || null;
      }
      $('dietGramInput').value = fmtTrim(presetGrams);
    }
    renderPortionChips();
    updatePortionPreview();
  }

  function renderPortionChips() {
    var html = '';
    state.portions.forEach(function (p, idx) {
      var active = state.selectedPortionKey === String(idx);
      html += '<button type="button" class="diet-chip diet-portion-chip' + (active ? ' is-active' : '') +
        '" data-portion="' + idx + '">' + esc(p.unit_name) + '<span>' + fmtTrim(p.grams) + 'g</span></button>';
    });
    $('dietPortionChips').innerHTML = html;
  }

  function updatePortionPreview() {
    var food = state.selectedFood;
    var el = $('dietPortionPreview');
    if (!food) { el.innerHTML = ''; return; }
    var grams = Number($('dietGramInput').value);
    if (!isFinite(grams) || grams <= 0) {
      el.innerHTML = '<span class="diet-preview-empty">输入克数查看换算结果</span>';
      return;
    }
    var ratio = grams / 100;
    el.innerHTML =
      '<div class="diet-preview-kcal"><strong>' + fmtInt(Number(food.energy_kcal || 0) * ratio) + '</strong><span> kcal</span></div>' +
      '<div class="diet-preview-macros">蛋白质 ' + fmt1(Number(food.protein_g || 0) * ratio) + ' g · 脂肪 ' +
      fmt1(Number(food.fat_g || 0) * ratio) + ' g · 碳水 ' + fmt1(Number(food.carb_g || 0) * ratio) + ' g</div>';
  }

  function selectPortion(idx) {
    var p = state.portions[idx];
    if (!p) return;
    state.selectedPortionKey = String(idx);
    state.unitName = p.unit_name;
    state.unitCount = 1;
    $('dietGramInput').value = fmtTrim(p.grams);
    renderPortionChips();
    updatePortionPreview();
  }

  function onGramInput() {
    state.selectedPortionKey = '';
    state.unitName = '';
    state.unitCount = null;
    renderPortionChips();
    updatePortionPreview();
  }

  async function saveRecord() {
    var grams = Number($('dietGramInput').value);
    if (!isFinite(grams) || grams < 0.1 || grams > 5000) {
      App.toast('请填写 0.1~5000 克之间的食用量', true);
      return;
    }
    var note = String($('dietNoteInput').value || '').trim();
    var mealType = state.addMeal;
    if (state.editingRecord && $('dietEditMealSelect')) mealType = $('dietEditMealSelect').value;
    var btn = $('dietSaveRecordBtn');
    btn.disabled = true;
    try {
      if (state.editingRecord) {
        await App.api('/api/diet/records/' + state.editingRecord.id, {
          method: 'PUT',
          body: {
            meal_type: mealType,
            amount_g: grams,
            unit_name: state.unitName || '',
            unit_count: state.unitCount,
            note: note
          }
        });
        App.toast('已更新记录');
      } else {
        if (!state.selectedFood || !state.selectedFood.id) {
          App.toast('请先选择食物', true);
          btn.disabled = false;
          return;
        }
        await App.api('/api/diet/records', {
          method: 'POST',
          body: {
            record_date: state.date,
            meal_type: mealType,
            food_id: state.selectedFood.id,
            amount_g: grams,
            unit_name: state.unitName || '',
            unit_count: state.unitCount,
            note: note
          }
        });
        App.toast('已记录「' + state.selectedFood.name + '」');
      }
      App.closeModal('dietAddModal');
      await loadDaily();
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
    }
  }

  // ---------- 搜索与浏览 ----------
  function renderCategoryChips() {
    var html = '<button type="button" class="diet-chip' + (state.browseScope === 'all' && !state.browseCategory ? ' is-active' : '') +
      '" data-scope="all">全部</button>';
    html += '<button type="button" class="diet-chip diet-chip-custom' + (state.browseScope === 'custom' ? ' is-active' : '') +
      '" data-scope="custom">我的自定义' + (state.customCount ? ' ' + state.customCount : '') + '</button>';
    var activeCategory = null;
    state.categories.forEach(function (c) {
      var active = state.browseScope === 'all' && state.browseCategory === c.name;
      if (active) activeCategory = c;
      html += '<button type="button" class="diet-chip' + (active ? ' is-active' : '') +
        '" data-cat="' + esc(c.name) + '">' + esc(c.name) +
        (c.count ? '<span>' + c.count + '</span>' : '') + '</button>';
    });
    $('dietCategoryChips').innerHTML = html;

    var subEl = $('dietSubCategoryChips');
    if (subEl) {
      var children = (activeCategory && activeCategory.children) ? activeCategory.children : [];
      if (state.browseScope === 'all' && children.length) {
        var subHtml = '<button type="button" class="diet-chip' + (!state.browseSubCategory ? ' is-active' : '') +
          '" data-sub="">全部小类</button>';
        children.forEach(function (child) {
          var subActive = state.browseSubCategory === child.name;
          subHtml += '<button type="button" class="diet-chip' + (subActive ? ' is-active' : '') +
            '" data-sub="' + esc(child.name) + '">' + esc(child.name) +
            (child.count ? '<span>' + child.count + '</span>' : '') + '</button>';
        });
        subEl.innerHTML = subHtml;
        subEl.hidden = false;
      } else {
        subEl.innerHTML = '';
        subEl.hidden = true;
      }
    }
  }

  function resultRow(food, matchedBy) {
    var subParts = [];
    if (food.category_l1) subParts.push(food.category_l1 + (food.category_l2 ? ' · ' + food.category_l2 : ''));
    if (food.is_custom) subParts.push('自定义');
    if (matchedBy) subParts.push('命中' + matchedBy);
    var kcal = food.energy_kcal == null ? '—' : fmtInt(food.energy_kcal);
    return '<div class="diet-result" data-pick="' + food.id + '">' +
      '<div class="diet-result-main"><div class="diet-result-name">' + esc(food.name) + '</div>' +
      '<div class="diet-result-sub">' + esc(subParts.join(' · ') || '—') + '</div></div>' +
      '<div class="diet-result-kcal">' + kcal + '<span> kcal/100g</span></div>' +
      '<button type="button" class="diet-result-add" data-pick="' + food.id + '" aria-label="选择 ' + esc(food.name) + '">＋</button></div>';
  }

  function renderResults(list, emptyHtml) {
    if (!list || !list.length) {
      $('dietSearchResults').innerHTML = '<div class="diet-results-empty">' + emptyHtml + '</div>';
      return;
    }
    $('dietSearchResults').innerHTML = list.map(function (f) { return resultRow(f, f.matched_by || ''); }).join('');
  }

  async function doSearch() {
    var q = String($('dietSearchInput').value || '').trim();
    state.searchQ = q;
    if (!q) { await browseFoods(); return; }
    var seq = ++state.loadSeq;
    try {
      var data = await App.api('/api/diet/foods/search?q=' + encodeURIComponent(q) + '&limit=30');
      if (seq !== state.loadSeq) return;
      state.results = data.list || [];
      if (!state.results.length) {
        renderResults([], '没找到「' + esc(q) + '」<br><button type="button" class="btn btn-sm btn-primary diet-empty-create" data-create-from-q="1">创建自定义食物「' + esc(q) + '」</button>');
      } else {
        renderResults(state.results, '');
      }
    } catch (err) {
      App.toast(err.message || '搜索失败', true);
    }
  }

  async function browseFoods() {
    var seq = ++state.loadSeq;
    var scope = state.browseScope;
    var cat = state.browseCategory;
    var subCat = state.browseSubCategory;
    var url = '/api/diet/foods?scope=' + encodeURIComponent(scope) +
      '&category_l1=' + encodeURIComponent(cat) +
      '&category_l2=' + encodeURIComponent(subCat) +
      '&page_size=40';
    try {
      var data = await App.api(url);
      if (seq !== state.loadSeq) return;
      state.results = data.list || [];
      state.categories = data.categories || [];
      state.customCount = data.custom_count || 0;
      renderCategoryChips();
      if (!state.results.length) {
        if (scope === 'custom') {
          renderResults([], '还没有自定义食物<br><button type="button" class="btn btn-sm btn-primary diet-empty-create" data-create-from-q="1">＋ 新建自定义食物</button>');
        } else {
          renderResults([], '该分类下暂无食物');
        }
      } else {
        renderResults(state.results, '');
      }
    } catch (err) {
      App.toast(err.message || '加载食物库失败', true);
    }
  }

  async function pickFood(foodId) {
    try {
      var food = await App.api('/api/diet/foods/' + foodId);
      state.editingRecord = state.editingRecord || null;
      applyFoodToPortion(food, null, '', null);
      $('dietNoteInput').value = '';
      renderEditMealRow();
      setStep('portion');
    } catch (err) {
      App.toast(err.message || '加载食物失败', true);
    }
  }

  // ---------- 自定义食物 ----------
  function resetCustomForm(name) {
    var form = $('dietCustomForm');
    form.reset();
    if (name) form.elements.name.value = name;
    form.elements.protein_g.value = '0';
    form.elements.fat_g.value = '0';
    form.elements.carb_g.value = '0';
  }

  function openCustom(prefillName, editFood) {
    state.editingCustom = editFood || null;
    state.customReturn = editFood ? 'portion' : 'search';
    $('dietCustomTitle').textContent = editFood ? '编辑自定义食物' : '自定义食物';
    $('dietCustomSubmit').textContent = editFood ? '保存修改' : '保存并选择';
    resetCustomForm(prefillName || '');
    if (editFood) {
      var form = $('dietCustomForm');
      form.elements.name.value = editFood.name || '';
      form.elements.alias.value = editFood.alias || '';
      form.elements.energy_kcal.value = editFood.energy_kcal == null ? '' : editFood.energy_kcal;
      form.elements.protein_g.value = editFood.protein_g == null ? 0 : editFood.protein_g;
      form.elements.fat_g.value = editFood.fat_g == null ? 0 : editFood.fat_g;
      form.elements.carb_g.value = editFood.carb_g == null ? 0 : editFood.carb_g;
      form.elements.fiber_g.value = editFood.fiber_g == null ? '' : editFood.fiber_g;
      form.elements.sodium_mg.value = editFood.sodium_mg == null ? '' : editFood.sodium_mg;
      var p = (editFood.portions || [])[0];
      form.elements.serving_name.value = p ? p.unit_name : '';
      form.elements.serving_grams.value = p ? p.grams : '';
    }
    setStep('custom');
  }

  async function submitCustomForm(e) {
    e.preventDefault();
    var form = $('dietCustomForm');
    var el = form.elements;
    var servingName = String(el.serving_name.value || '').trim();
    var servingGrams = numOrNull(el.serving_grams.value);
    if ((servingName && servingGrams == null) || (!servingName && servingGrams != null)) {
      App.toast('常用份量名称与克数需同时填写', true);
      return;
    }
    var payload = {
      name: String(el.name.value || '').trim(),
      alias: String(el.alias.value || '').trim(),
      energy_kcal: numOrNull(el.energy_kcal.value),
      protein_g: numOrNull(el.protein_g.value) == null ? 0 : numOrNull(el.protein_g.value),
      fat_g: numOrNull(el.fat_g.value) == null ? 0 : numOrNull(el.fat_g.value),
      carb_g: numOrNull(el.carb_g.value) == null ? 0 : numOrNull(el.carb_g.value),
      fiber_g: numOrNull(el.fiber_g.value),
      sodium_mg: numOrNull(el.sodium_mg.value),
      serving_name: servingName,
      serving_grams: servingGrams
    };
    if (!payload.name) { App.toast('请填写食物名称', true); return; }
    if (payload.energy_kcal == null) { App.toast('请填写每 100g 热量', true); return; }
    var btn = $('dietCustomSubmit');
    btn.disabled = true;
    try {
      if (state.editingCustom) {
        var updated = await App.api('/api/diet/foods/' + state.editingCustom.id, { method: 'PUT', body: payload });
        App.toast('已保存自定义食物');
        var keepGrams = numOrNull($('dietGramInput').value);
        var keepUnit = state.unitName;
        var keepCount = state.unitCount;
        state.editingCustom = null;
        applyFoodToPortion(updated, keepGrams || null, keepUnit, keepCount);
        $('dietNoteInput').value = state.editingRecord ? ($('dietNoteInput').value || '') : '';
        renderEditMealRow();
        setStep('portion');
      } else {
        var created = await App.api('/api/diet/foods', { method: 'POST', body: payload });
        App.toast('已创建自定义食物');
        applyFoodToPortion(created, null, '', null);
        $('dietNoteInput').value = state.editingRecord ? ($('dietNoteInput').value || '') : '';
        setStep('portion');
      }
      $('dietEditCustomBtn').hidden = false;
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
    }
  }

  // ---------- 每日目标 ----------
  function goalMode() {
    var checked = document.querySelector('input[name="mode"]:checked');
    return checked ? checked.value : 'auto';
  }

  function renderGoalForm(goal) {
    state.goal = goal;
    var form = $('dietGoalForm');
    var mode = goal.mode || 'auto';
    var radios = form.querySelectorAll('input[name="mode"]');
    radios.forEach(function (r) { r.checked = (r.value === mode); });
    $('dietGoalActivity').value = goal.activity_level || 'light';
    $('dietGoalType').value = goal.goal_type || 'maintain';
    var manualDefaults = goal.saved || goal.effective || goal.auto || {};
    form.elements.target_kcal.value = manualDefaults.target_kcal != null ? fmtTrim(manualDefaults.target_kcal) : '';
    form.elements.protein_g.value = manualDefaults.protein_g != null ? fmtTrim(manualDefaults.protein_g) : '';
    form.elements.fat_g.value = manualDefaults.fat_g != null ? fmtTrim(manualDefaults.fat_g) : '';
    form.elements.carb_g.value = manualDefaults.carb_g != null ? fmtTrim(manualDefaults.carb_g) : '';
    syncGoalModeUI();
    renderGoalAutoPreview(goal);
  }

  function renderGoalAutoPreview(goal) {
    var el = $('dietGoalAutoPreview');
    if (!goal) { el.innerHTML = ''; return; }
    var auto = goal.auto;
    if (!auto) {
      el.innerHTML = '<div class="diet-auto-empty">' + esc(goal.auto_reason || '暂无法生成推荐目标') + '</div>';
      return;
    }
    el.innerHTML =
      '<div class="diet-auto-grid">' +
      '<div><span>每日热量</span><strong>' + fmtInt(auto.target_kcal) + '</strong><em>kcal</em></div>' +
      '<div><span>蛋白质</span><strong>' + fmtTrim(auto.protein_g) + '</strong><em>g</em></div>' +
      '<div><span>脂肪</span><strong>' + fmtTrim(auto.fat_g) + '</strong><em>g</em></div>' +
      '<div><span>碳水</span><strong>' + fmtTrim(auto.carb_g) + '</strong><em>g</em></div>' +
      '</div>' +
      '<div class="diet-auto-meta">基础代谢 ' + fmtInt(auto.bmr_kcal) + ' kcal · 每日消耗 ' + fmtInt(auto.tdee_kcal) +
      ' kcal · 活动系数 ' + auto.activity_factor + '</div>';
  }

  function syncGoalModeUI() {
    var manual = goalMode() === 'manual';
    $('dietGoalAutoFields').hidden = manual;
    $('dietGoalManualFields').hidden = !manual;
  }

  async function openGoal() {
    try {
      var goal = await App.api('/api/diet/goal');
      renderGoalForm(goal);
      App.openModal('dietGoalModal');
    } catch (err) {
      App.toast(err.message || '加载目标失败', true);
    }
  }

  async function previewGoalAuto() {
    var activity = $('dietGoalActivity').value;
    var goalType = $('dietGoalType').value;
    try {
      var goal = await App.api('/api/diet/goal?activity_level=' + encodeURIComponent(activity) + '&goal_type=' + encodeURIComponent(goalType));
      renderGoalAutoPreview(goal);
    } catch (err) {
      // 预览失败保持原样
    }
  }

  async function saveGoal(e) {
    e.preventDefault();
    var form = $('dietGoalForm');
    var mode = goalMode();
    var payload = {
      mode: mode,
      activity_level: $('dietGoalActivity').value,
      goal_type: $('dietGoalType').value
    };
    if (mode === 'manual') {
      payload.target_kcal = numOrNull(form.elements.target_kcal.value);
      payload.protein_g = numOrNull(form.elements.protein_g.value);
      payload.fat_g = numOrNull(form.elements.fat_g.value);
      payload.carb_g = numOrNull(form.elements.carb_g.value);
      if (payload.target_kcal == null || payload.protein_g == null || payload.fat_g == null || payload.carb_g == null) {
        App.toast('手动模式请填写完整的热量、蛋白质、脂肪与碳水目标', true);
        return;
      }
    }
    var btn = $('dietSaveGoal');
    btn.disabled = true;
    try {
      var saved = await App.api('/api/diet/goal', { method: 'PUT', body: payload });
      state.goal = saved;
      App.closeModal('dietGoalModal');
      App.toast('每日目标已保存');
      await loadDaily();
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
    }
  }

  // ---------- 事件绑定 ----------
  function bindRootEvents() {
    root.addEventListener('click', function (e) {
      var addBtn = e.target.closest('[data-meal-add]');
      if (addBtn) { openAdd(addBtn.dataset.mealAdd); return; }
      var editBtn = e.target.closest('[data-rec-edit]');
      if (editBtn) { openEdit(editBtn.dataset.recEdit); return; }
      var delBtn = e.target.closest('[data-rec-del]');
      if (delBtn) { deleteRecord(delBtn.dataset.recDel); return; }
    });
  }

  function bindHeaderEvents() {
    $('dietPrevDay').addEventListener('click', function () { state.date = shiftDate(state.date, -1); loadDaily(true); });
    $('dietNextDay').addEventListener('click', function () { state.date = shiftDate(state.date, 1); loadDaily(true); });
    $('dietTodayBtn').addEventListener('click', function () { state.date = todayStr(); loadDaily(true); });
    $('dietGoalBtn').addEventListener('click', openGoal);
    $('dietAddBtn').addEventListener('click', function () { openAdd(null); });
  }

  function bindAddModalEvents() {
    $('dietAddClose').addEventListener('click', function () { App.closeModal('dietAddModal'); });
    $('dietAddCancel2').addEventListener('click', function () { App.closeModal('dietAddModal'); });

    $('dietMealChips').addEventListener('click', function (e) {
      var chip = e.target.closest('[data-meal]');
      if (!chip) return;
      state.addMeal = chip.dataset.meal;
      renderMealChips();
    });

    $('dietSearchInput').addEventListener('input', function () {
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(doSearch, 280);
    });
    $('dietSearchInput').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        clearTimeout(state.searchTimer);
        doSearch();
      }
    });

    $('dietCategoryChips').addEventListener('click', function (e) {
      var btn = e.target.closest('button');
      if (!btn) return;
      $('dietSearchInput').value = '';
      state.searchQ = '';
      if (btn.dataset.scope) {
        state.browseScope = btn.dataset.scope;
        state.browseCategory = '';
        state.browseSubCategory = '';
      } else if (btn.dataset.cat) {
        state.browseScope = 'all';
        state.browseCategory = btn.dataset.cat;
        state.browseSubCategory = '';
      }
      renderCategoryChips();
      browseFoods();
    });

    var subChipsEl = $('dietSubCategoryChips');
    if (subChipsEl) {
      subChipsEl.addEventListener('click', function (e) {
        var btn = e.target.closest('button');
        if (!btn) return;
        $('dietSearchInput').value = '';
        state.searchQ = '';
        state.browseScope = 'all';
        state.browseSubCategory = btn.dataset.sub || '';
        renderCategoryChips();
        browseFoods();
      });
    }

    $('dietSearchResults').addEventListener('click', function (e) {
      var createBtn = e.target.closest('[data-create-from-q]');
      if (createBtn) {
        openCustom(state.searchQ || '', null);
        return;
      }
      var pick = e.target.closest('[data-pick]');
      if (pick) pickFood(pick.dataset.pick);
    });

    $('dietNewCustomBtn').addEventListener('click', function () { openCustom('', null); });
    $('dietPortionBack').addEventListener('click', function () {
      if (state.editingRecord) { App.closeModal('dietAddModal'); return; }
      setStep('search');
      browseFoods();
    });
    $('dietPortionChips').addEventListener('click', function (e) {
      var chip = e.target.closest('[data-portion]');
      if (!chip) return;
      selectPortion(Number(chip.dataset.portion));
    });
    $('dietGramInput').addEventListener('input', onGramInput);
    $('dietSaveRecordBtn').addEventListener('click', saveRecord);
    $('dietEditCustomBtn').addEventListener('click', function () {
      if (state.selectedFood && state.selectedFood.editable) openCustom('', state.selectedFood);
    });

    $('dietCustomBack').addEventListener('click', function () {
      if (state.editingCustom && state.selectedFood) {
        state.editingCustom = null;
        setStep('portion');
      } else {
        setStep('search');
      }
    });
    $('dietCustomCancel').addEventListener('click', function () {
      state.editingCustom = null;
      if (state.selectedFood) setStep('portion'); else setStep('search');
    });
    $('dietCustomForm').addEventListener('submit', submitCustomForm);
  }

  function bindGoalEvents() {
    $('dietGoalClose').addEventListener('click', function () { App.closeModal('dietGoalModal'); });
    $('dietGoalCancel').addEventListener('click', function () { App.closeModal('dietGoalModal'); });
    $('dietGoalForm').addEventListener('submit', saveGoal);
    $('dietGoalForm').querySelectorAll('input[name="mode"]').forEach(function (radio) {
      radio.addEventListener('change', syncGoalModeUI);
    });
    ['dietGoalActivity', 'dietGoalType'].forEach(function (id) {
      $(id).addEventListener('change', function () {
        if (goalMode() !== 'auto') return;
        clearTimeout(state.goalPreviewTimer);
        state.goalPreviewTimer = setTimeout(previewGoalAuto, 120);
      });
    });
  }

  /* 供手机端状态快捷记录（食欲）读取当前饮食页选中日期 */
  window.getDietSelectedDate = function () { return state.date; };

  bindHeaderEvents();
  bindRootEvents();
  bindAddModalEvents();
  bindGoalEvents();
  renderMealChips();
  $('dietDateLabel').textContent = dateLabel(state.date);
  loadDaily();
})();