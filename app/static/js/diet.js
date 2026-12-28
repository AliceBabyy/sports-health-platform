/* 饮食记录页（桌面 + 手机共用）：当日汇总、餐次明细、食物搜索（名称/拼音/首字母/别名）、
   常用份量 + 克数录入、自定义食物（含问问 AI）、记录编辑删除、每日目标（智能推荐 / 手动）。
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
    favoriteCount: 0,
    favBusy: {},
    results: [],
    searchTimer: null,
    loadSeq: 0,
    selectedFood: null,
    portions: [],
    selectedPortionKey: '',
    unitName: '',
    unitCount: null,
    unitMode: 'g',
    editingRecord: null,
    editingCustom: null,
    customReturn: 'search',
    goalAuto: null,
    goalStep: 'current',
    aiFood: { seq: 0, loading: false, result: null, open: false },
    supplementEditing: null,
    supplementPickerId: null,
    supplementPickerQuery: '',
    supplementPickerCategory: 'all',
    supplementCustom: false,
    supplementFavBusy: {}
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
  function dec1(value) {
    var n = numOrNull(value);
    return n == null ? null : Math.round(n * 10) / 10;
  }
  function setRingProgress(el, radius, ratio) {
    if (!el) return;
    var c = 2 * Math.PI * radius;
    el.style.strokeDasharray = c.toFixed(2);
    el.style.strokeDashoffset = (c * (1 - Math.max(0, Math.min(1, ratio)))).toFixed(2);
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

    var ringBox = $('dietKcalRing');
    var ringFill = $('dietRingFill');
    if (ringFill) {
      var kcalIn = Number(intake.energy_kcal || 0);
      var kcalTarget = effective ? Number(effective.target_kcal || 0) : 0;
      var kcalRatio = kcalTarget > 0 ? Math.max(0, kcalIn / kcalTarget) : 0;
      setRingProgress(ringFill, 54, kcalRatio);
      setRingProgress($('dietRingOver'), 63, kcalRatio - 1);
      setRingProgress($('dietRingDanger'), 70, kcalRatio - 2);
      if (ringBox) {
        ringBox.classList.toggle('is-over', kcalTarget > 0 && kcalIn > kcalTarget);
        ringBox.classList.toggle('has-over', kcalTarget > 0 && kcalIn > kcalTarget);
        ringBox.classList.toggle('has-danger', kcalTarget > 0 && kcalIn > kcalTarget * 2);
        ringBox.classList.toggle('is-empty', !(kcalTarget > 0));
      }
    }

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
      var overAmount = target !== null && target > 0 && value > target ? value - target : 0;
      macroHtml += '<div class="diet-macro diet-macro-' + m.cls + '">' +
        '<div class="diet-macro-top"><span class="diet-macro-label">' + m.label + '</span>' +
        '<span class="diet-macro-value">' + fmt1(value) + (target !== null ? ' / ' + fmt1(target) + ' g' : ' g') + '</span></div>' +
        '<div class="diet-bar"><i style="width:' + pct + '%"></i></div>' +
        (overAmount >= 0.05 ? '<div class="diet-macro-over">超出 ' + fmt1(overAmount) + ' g</div>' : '') +
        '</div>';
    });
    $('dietMacros').innerHTML = macroHtml;

    var hint = $('dietGoalHint');
    if (goal.mode === 'auto' && goal.daily_training && !goal.daily_training.weight_missing) {
      var dt = goal.daily_training;
      var comboText = dt.is_rest ? '休息日' : (dt.training_label + (dt.is_default ? '（常用默认）' : ''));
      var detail = dt.is_rest
        ? ('基础 ' + fmtInt(dt.rest_target_kcal) + ' kcal')
        : ('基础 ' + fmtInt(dt.rest_target_kcal) + ' + 运动加回 ' + fmtInt(dt.addback_kcal) + ' kcal');
      hint.hidden = false;
      hint.innerHTML = '<span class="diet-goal-hint-text">今日：' + esc(comboText) + ' · ' + detail + '</span>' +
        '<button type="button" class="diet-link" data-daily-edit="1">调整今日组合</button>';
    } else if (goal.mode === 'auto' && goal.auto_reason) {
      hint.hidden = false;
      hint.textContent = goal.auto_reason;
    } else {
      hint.hidden = true;
      hint.textContent = '';
    }

    renderMeals(data.meals || []);
    renderSupplements(data.supplements || []);
  }

  function renderMeals(meals) {
    var html = '';
    meals.forEach(function (meal) {
      var items = meal.items || [];
      html += '<section class="card diet-meal" data-meal="' + esc(meal.meal_type) + '">';
      html += '<div class="diet-meal-head"><div class="diet-meal-title">' + esc(meal.meal_label) +
        '<span class="diet-meal-kcal">' + fmtInt(meal.energy_kcal) + ' kcal</span></div>' +
        '<div class="diet-meal-head-actions">' +
        '<button type="button" class="btn btn-sm diet-meal-detail-btn" data-meal-detail="' + esc(meal.meal_type) + '">查看详情</button>' +
        '<button type="button" class="btn btn-sm diet-meal-add" data-meal-add="' + esc(meal.meal_type) + '">＋ 添加</button>' +
        '</div></div>';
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

  // ---------- 营养素 / 补剂 ----------
  function supplementCatalog() {
    return (state.daily && state.daily.supplement_catalog) || [];
  }

  function findSupplementCatalogItem(id) {
    var list = supplementCatalog();
    for (var i = 0; i < list.length; i++) {
      if (Number(list[i].id) === Number(id)) return list[i];
    }
    return null;
  }

  function findSupplementRecord(id) {
    var list = (state.daily && state.daily.supplements) || [];
    for (var i = 0; i < list.length; i++) {
      if (Number(list[i].id) === Number(id)) return list[i];
    }
    return null;
  }

  function renderSupplements(items) {
    var listEl = $('dietSupplementList');
    if (!listEl) return;
    var countEl = $('dietSupplementCount');
    if (countEl) countEl.textContent = items.length ? String(items.length) : '';
    if (!items.length) {
      listEl.innerHTML = '<div class="diet-meal-empty">还没有记录</div>';
      return;
    }
    var html = '';
    items.forEach(function (item) {
      html += '<div class="diet-item diet-supplement-item" data-supp-id="' + item.id + '">' +
        '<div class="diet-item-main"><div class="diet-item-name diet-supplement-name">' + esc(item.name) + '</div></div>' +
        '<div class="diet-item-kcal diet-supplement-dose"><strong>' + fmtTrim(item.amount) + '</strong><em>' + esc(item.unit) + '</em></div>' +
        '<div class="diet-item-actions">' +
        '<button type="button" class="diet-link" data-sup-edit="' + item.id + '">编辑</button>' +
        '<button type="button" class="diet-link diet-link-danger" data-sup-del="' + item.id + '">删除</button>' +
        '</div></div>';
    });
    listEl.innerHTML = html;
  }

  var SUPPLEMENT_CATEGORY_ORDER = ['维生素', '矿物质', '运动补剂', '其他'];

  function supplementCategories() {
    var seen = {};
    var list = [];
    supplementCatalog().forEach(function (item) {
      var category = item.category || '其他';
      if (!seen[category]) {
        seen[category] = true;
        list.push(category);
      }
    });
    list.sort(function (a, b) {
      var ia = SUPPLEMENT_CATEGORY_ORDER.indexOf(a);
      var ib = SUPPLEMENT_CATEGORY_ORDER.indexOf(b);
      if (ia < 0) ia = 99;
      if (ib < 0) ib = 99;
      return ia - ib || a.localeCompare(b);
    });
    return list;
  }

  function renderSupplementCategoryChips() {
    var el = $('dietSupplementCategoryChips');
    if (!el) return;
    var current = state.supplementPickerCategory || 'all';
    var html = '<button type="button" class="diet-chip' + (current === 'all' ? ' is-active' : '') +
      '" data-sup-category="all">全部</button>';
    supplementCategories().forEach(function (category) {
      html += '<button type="button" class="diet-chip' + (current === category ? ' is-active' : '') +
        '" data-sup-category="' + esc(category) + '">' + esc(category) + '</button>';
    });
    html += '<button type="button" class="diet-chip diet-chip-favorite' + (current === 'favorite' ? ' is-active' : '') +
      '" data-sup-category="favorite">★ 我的收藏</button>';
    el.innerHTML = html;
  }

  function renderSupplementPicker(keepScroll) {
    var el = $('dietSupplementPicker');
    if (!el) return;
    var keepTop = keepScroll ? el.scrollTop : 0;
    var all = supplementCatalog();
    var category = state.supplementPickerCategory || 'all';
    var q = String(state.supplementPickerQuery || '').trim().toLowerCase();
    var list = all.filter(function (item) {
      var itemCategory = item.category || '其他';
      if (category === 'favorite') {
        if (!item.is_favorited) return false;
      } else if (category !== 'all' && itemCategory !== category) {
        return false;
      }
      if (!q) return true;
      return String(item.name || '').toLowerCase().indexOf(q) >= 0 ||
        String(itemCategory).toLowerCase().indexOf(q) >= 0;
    });
    if (!list.length) {
      var emptyText;
      if (q) {
        emptyText = '没有匹配的常用补剂，可点击下方「＋ 自定义添加」。';
      } else if (category === 'favorite') {
        emptyText = '还没有收藏常用补剂，点击列表右侧星标即可收藏。';
      } else if (!all.length) {
        emptyText = '暂无预置补剂，可点击下方「＋ 自定义添加」。';
      } else {
        emptyText = '这个分类下暂无预置补剂，可点击下方「＋ 自定义添加」。';
      }
      el.innerHTML = '<div class="diet-results-empty">' + emptyText + '</div>';
      return;
    }
    var groups = [];
    var groupMap = {};
    list.forEach(function (item) {
      var groupName = item.category || '其他';
      if (!groupMap[groupName]) {
        groupMap[groupName] = { name: groupName, items: [] };
        groups.push(groupMap[groupName]);
      }
      groupMap[groupName].items.push(item);
    });
    var html = '';
    groups.forEach(function (group) {
      group.items.sort(function (a, b) {
        return Number(!!b.is_favorited) - Number(!!a.is_favorited);
      });
      html += '<div class="diet-supplement-group">' +
        '<div class="diet-supplement-group-title">' + esc(group.name) + '</div>';
      group.items.forEach(function (item) {
        var active = Number(state.supplementPickerId) === Number(item.id);
        var fav = !!item.is_favorited;
        html += '<div class="diet-result diet-supplement-option-row' + (active ? ' is-active' : '') +
          '" data-sup-option="' + item.id + '">' +
          '<div class="diet-result-main"><div class="diet-result-name">' + esc(item.name) + '</div>' +
          '<div class="diet-result-sub">' + esc(group.name) + '</div></div>' +
          '<div class="diet-result-kcal">' + fmtTrim(item.default_amount) + '<span> ' + esc(item.unit) + '</span></div>' +
          '<button type="button" class="diet-result-add" data-sup-option="' + item.id +
          '" aria-label="选择 ' + esc(item.name) + '">＋</button>' +
          '<button type="button" class="diet-result-fav' + (fav ? ' is-fav' : '') +
          '" data-sup-fav="' + item.id + '" aria-pressed="' + (fav ? 'true' : 'false') +
          '" aria-label="' + (fav ? '取消收藏 ' : '收藏 ') + esc(item.name) + '">' + (fav ? '★' : '☆') + '</button>' +
          '</div>';
      });
      html += '</div>';
    });
    el.innerHTML = html;
    el.scrollTop = keepTop;
  }

  async function toggleSupplementFavorite(id) {
    var item = findSupplementCatalogItem(id);
    if (!item || state.supplementFavBusy[item.id]) return;
    state.supplementFavBusy[item.id] = true;
    var willFavorite = !item.is_favorited;
    try {
      var res = await App.api('/api/diet/supplements/catalog/' + item.id + '/favorite', {
        method: willFavorite ? 'POST' : 'DELETE'
      });
      item.is_favorited = !!(res && res.favorited);
      renderSupplementPicker(true);
      App.toast(item.is_favorited ? '已收藏' : '已取消收藏');
    } catch (err) {
      App.toast(err.message || '收藏操作失败', true);
    } finally {
      delete state.supplementFavBusy[item.id];
    }
  }

  function showSupplementStep(step) {
    $('dietSupplementStepPick').hidden = step !== 'pick';
    $('dietSupplementStepForm').hidden = step !== 'form';
  }

  function updateSupplementFormHead() {
    var titleEl = $('dietSupplementFormTitle');
    var subEl = $('dietSupplementFormSub');
    var backBtn = $('dietSupplementBack');
    var modalTitle = $('dietSupplementModalTitle');
    var record = state.supplementEditing;
    if (record) {
      titleEl.textContent = record.name;
      subEl.textContent = '编辑记录 · ' + dateLabel(record.record_date);
      backBtn.hidden = true;
      modalTitle.textContent = '编辑营养素 / 补剂';
      return;
    }
    backBtn.hidden = false;
    modalTitle.textContent = '填写补剂信息';
    var item = state.supplementPickerId != null ? findSupplementCatalogItem(state.supplementPickerId) : null;
    if (item && !state.supplementCustom) {
      titleEl.textContent = item.name;
      subEl.textContent = '默认 ' + fmtTrim(item.default_amount) + ' ' + item.unit + ' · ' + (item.category || '其他');
      backBtn.textContent = '‹ 重新选择补剂';
    } else {
      titleEl.textContent = '自定义添加';
      subEl.textContent = '填写名称、剂量和单位';
      backBtn.textContent = '‹ 返回补剂选择';
    }
  }

  function setSupplementDateHint(record) {
    var hint = $('dietSupplementDateHint');
    if (hint) hint.textContent = record ? '日期：' + dateLabel(record.record_date) : '记录日期：' + dateLabel(state.date);
  }

  function openSupplementModal(record) {
    state.supplementEditing = record || null;
    state.supplementPickerId = record && record.supplement_id != null ? record.supplement_id : null;
    state.supplementCustom = false;
    state.supplementPickerQuery = '';
    state.supplementPickerCategory = 'all';
    var searchEl = $('dietSupplementSearch');
    if (searchEl) searchEl.value = '';
    $('dietSupplementName').value = record ? record.name : '';
    $('dietSupplementAmount').value = record ? fmtTrim(record.amount) : '';
    $('dietSupplementUnit').value = record ? record.unit : 'mg';
    setSupplementDateHint(record);
    if (record) {
      showSupplementStep('form');
      updateSupplementFormHead();
    } else {
      $('dietSupplementModalTitle').textContent = '添加营养素 / 补剂';
      renderSupplementCategoryChips();
      renderSupplementPicker(false);
      showSupplementStep('pick');
    }
    App.openModal('dietSupplementModal');
  }

  function backToSupplementPicker() {
    state.supplementEditing = null;
    state.supplementCustom = false;
    $('dietSupplementModalTitle').textContent = '添加营养素 / 补剂';
    renderSupplementCategoryChips();
    renderSupplementPicker(true);
    showSupplementStep('pick');
  }

  function openSupplementCustomForm() {
    state.supplementEditing = null;
    state.supplementPickerId = null;
    state.supplementCustom = true;
    $('dietSupplementName').value = '';
    $('dietSupplementAmount').value = '';
    $('dietSupplementUnit').value = 'mg';
    setSupplementDateHint(null);
    showSupplementStep('form');
    updateSupplementFormHead();
    $('dietSupplementName').focus();
  }

  function selectSupplementOption(id) {
    var item = findSupplementCatalogItem(id);
    if (!item) return;
    state.supplementEditing = null;
    state.supplementPickerId = item.id;
    state.supplementCustom = false;
    $('dietSupplementName').value = item.name;
    $('dietSupplementAmount').value = fmtTrim(item.default_amount);
    $('dietSupplementUnit').value = item.unit;
    setSupplementDateHint(null);
    showSupplementStep('form');
    updateSupplementFormHead();
  }

  function onSupplementNameInput() {
    if (state.supplementEditing) return;
    if (state.supplementPickerId == null) return;
    var item = findSupplementCatalogItem(state.supplementPickerId);
    if (!item || item.name !== ($('dietSupplementName').value || '').trim()) {
      state.supplementPickerId = null;
      state.supplementCustom = true;
      updateSupplementFormHead();
    }
  }

  async function saveSupplement(e) {
    if (e && e.preventDefault) e.preventDefault();
    var nameEl = $('dietSupplementName');
    var amountEl = $('dietSupplementAmount');
    var unitEl = $('dietSupplementUnit');
    var btn = $('dietSupplementSubmit');
    var name = (nameEl.value || '').trim();
    if (!name) { App.toast('请填写名称', true); nameEl.focus(); return; }
    var rawAmount = (amountEl.value || '').trim();
    var amount = Number(rawAmount);
    if (rawAmount === '' || !isFinite(amount) || amount <= 0 || amount > 100000) {
      App.toast('剂量需大于 0 且不超过 100000', true); amountEl.focus(); return;
    }
    if (Math.abs(amount * 100 - Math.round(amount * 100)) > 1e-6) {
      App.toast('剂量最多保留 2 位小数', true); amountEl.focus(); return;
    }
    amount = Math.round(amount * 100) / 100;
    var editing = state.supplementEditing;
    var payload = { name: name, amount: amount, unit: unitEl.value };
    if (!editing) {
      payload.record_date = state.date;
      if (state.supplementPickerId != null && !state.supplementCustom) {
        var item = findSupplementCatalogItem(state.supplementPickerId);
        if (item && item.name === name) payload.supplement_id = item.id;
      }
    }
    btn.disabled = true;
    try {
      if (editing) {
        await App.api('/api/diet/supplements/' + editing.id, { method: 'PUT', body: payload });
        App.toast('已保存');
      } else {
        await App.api('/api/diet/supplements', { method: 'POST', body: payload });
        App.toast('已添加');
      }
      App.closeModal('dietSupplementModal');
      await loadDaily(true);
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
    }
  }

  function deleteSupplement(id) {
    var record = findSupplementRecord(id);
    if (!record) return;
    App.confirmDialog({
      title: '删除营养素 / 补剂',
      message: '确定删除「' + record.name + '」这条记录吗？',
      confirmText: '删除'
    }).then(function (ok) {
      if (!ok) return;
      App.api('/api/diet/supplements/' + record.id, { method: 'DELETE' }).then(function () {
        App.toast('已删除');
        return loadDaily(true);
      }).catch(function (err) {
        App.toast(err.message || '删除失败', true);
      });
    });
  }

  function bindSupplementEvents() {
    $('dietSupplementAddBtn').addEventListener('click', function () { openSupplementModal(null); });
    $('dietSupplementClose').addEventListener('click', function () { App.closeModal('dietSupplementModal'); });
    $('dietSupplementCancel').addEventListener('click', function () { App.closeModal('dietSupplementModal'); });
    $('dietSupplementCustomBtn').addEventListener('click', openSupplementCustomForm);
    $('dietSupplementBack').addEventListener('click', backToSupplementPicker);
    $('dietSupplementCategoryChips').addEventListener('click', function (e) {
      var chip = e.target.closest('[data-sup-category]');
      if (!chip) return;
      state.supplementPickerCategory = chip.dataset.supCategory || 'all';
      renderSupplementCategoryChips();
      renderSupplementPicker(false);
    });
    $('dietSupplementPicker').addEventListener('click', function (e) {
      var favBtn = e.target.closest('[data-sup-fav]');
      if (favBtn) {
        e.stopPropagation();
        toggleSupplementFavorite(Number(favBtn.dataset.supFav));
        return;
      }
      var option = e.target.closest('[data-sup-option]');
      if (option) selectSupplementOption(Number(option.dataset.supOption));
    });
    $('dietSupplementSearch').addEventListener('input', function () {
      state.supplementPickerQuery = this.value || '';
      renderSupplementPicker(false);
    });
    $('dietSupplementName').addEventListener('input', onSupplementNameInput);
    $('dietSupplementForm').addEventListener('submit', saveSupplement);
  }

  function openSupplementDetail() {
    var items = (state.daily && state.daily.supplements) || [];
    $('dietMealDetailTitle').textContent = '营养素 / 补剂 · 详情';
    var html = '<div class="diet-meal-detail-sum diet-supplement-detail-sum">' +
      '<div><span>补剂 / 营养素</span><strong>' + items.length + '</strong><em>条记录</em></div>' +
      '</div>';
    if (!items.length) {
      html += '<div class="diet-meal-detail-empty">今天还没有记录补剂</div>';
    } else {
      html += '<div class="diet-meal-detail-list">';
      items.forEach(function (item) {
        html += '<div class="diet-meal-detail-item">' +
          '<div class="diet-meal-detail-item-head">' +
          '<div class="diet-meal-detail-item-name">' + esc(item.name) + '</div>' +
          '<div class="diet-meal-detail-item-kcal">' + fmtTrim(item.amount) + ' ' + esc(item.unit) + '</div>' +
          '</div>' +
          '</div>';
      });
      html += '</div>';
    }
    $('dietMealDetailBody').innerHTML = html;
    App.openModal('dietMealDetailModal');
  }

  function openMealDetail(mealType) {
    var meals = (state.daily && state.daily.meals) || [];
    var meal = null;
    for (var i = 0; i < meals.length; i++) {
      if (String(meals[i].meal_type) === String(mealType)) { meal = meals[i]; break; }
    }
    if (!meal) return;
    $('dietMealDetailTitle').textContent = (meal.meal_label || mealLabel(mealType)) + ' · 详情';
    var items = meal.items || [];
    var html = '<div class="diet-meal-detail-sum">' +
      '<div class="is-kcal"><span>总热量</span><strong>' + fmtInt(meal.energy_kcal) + '</strong><em>kcal</em></div>' +
      '<div><span>蛋白质</span><strong>' + fmt1(meal.protein_g) + '</strong><em>g</em></div>' +
      '<div><span>脂肪</span><strong>' + fmt1(meal.fat_g) + '</strong><em>g</em></div>' +
      '<div><span>碳水</span><strong>' + fmt1(meal.carb_g) + '</strong><em>g</em></div>' +
      '</div>';
    if (!items.length) {
      html += '<div class="diet-meal-detail-empty">这一餐还没有记录</div>';
    } else {
      html += '<div class="diet-meal-detail-list">';
      items.forEach(function (item) {
        var qtyParts = [];
        if (item.unit_name) {
          var unitText = item.unit_name;
          if (item.unit_count && Number(item.unit_count) !== 1) unitText += ' × ' + fmtTrim(item.unit_count);
          qtyParts.push(unitText);
        }
        qtyParts.push(fmtTrim(item.amount_g) + ' g');
        var facts = [
          ['蛋白质', item.protein_g, 'g'],
          ['脂肪', item.fat_g, 'g'],
          ['碳水', item.carb_g, 'g'],
          ['膳食纤维', item.fiber_g, 'g'],
          ['钠', item.sodium_mg, 'mg']
        ];
        var cells = '';
        facts.forEach(function (f) {
          if (f[1] == null) return;
          cells += '<div><span>' + f[0] + '</span><strong>' + fmt1(f[1]) + '</strong><em>' + f[2] + '</em></div>';
        });
        html += '<div class="diet-meal-detail-item">' +
          '<div class="diet-meal-detail-item-head">' +
          '<div class="diet-meal-detail-item-name">' + esc(item.food_name) + '</div>' +
          '<div class="diet-meal-detail-item-kcal">' + fmt1(item.energy_kcal) + ' kcal</div>' +
          '</div>' +
          '<div class="diet-meal-detail-item-sub">' + esc(qtyParts.join(' · ')) + '</div>' +
          (cells ? '<div class="diet-meal-detail-grid">' + cells + '</div>' : '') +
          (item.note ? '<div class="diet-meal-detail-note">备注：' + esc(item.note) + '</div>' : '') +
          '</div>';
      });
      html += '</div>';
    }
    $('dietMealDetailBody').innerHTML = html;
    App.openModal('dietMealDetailModal');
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
    if (step !== 'custom') clearAiFoodResult();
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
    state.unitMode = 'g';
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
    state.unitMode = 'g';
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

  function isGramPortionName(name) {
    return /^100\s*(克|g)$/i.test(String(name || '').trim());
  }

  function isGramPortion(p) {
    return !!p && (p.id == null || isGramPortionName(p.unit_name));
  }

  function getBasePortion() {
    if (state.selectedPortionKey === '') return null;
    var idx = Number(state.selectedPortionKey);
    if (!isFinite(idx) || idx < 0 || idx >= state.portions.length) return null;
    return state.portions[idx] || null;
  }

  function gramsFromInput() {
    var raw = Number($('dietGramInput').value);
    if (!isFinite(raw) || raw <= 0) return null;
    if (state.unitMode === 'portion') {
      var base = getBasePortion();
      if (!base) return null;
      return Math.round(raw * Number(base.grams || 100) * 10) / 10;
    }
    return raw;
  }

  function renderUnitModeUi() {
    var isPortion = state.unitMode === 'portion';
    if ($('dietQtyLabel')) $('dietQtyLabel').textContent = isPortion ? '份数' : '克数（可食部）';
    if ($('dietQtyUnit')) $('dietQtyUnit').textContent = isPortion ? '份' : 'g';
  }

  function applyFoodToPortion(food, presetGrams, presetUnit, presetCount) {
    state.selectedFood = food;
    state.unitMode = 'g';
    state.selectedPortionKey = '';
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

    if (presetGrams == null) {
      // 新记录：默认克数模式，默认选 100 克基准份量
      var defaultIdx = 0;
      for (var d = 0; d < portions.length; d++) {
        if (isGramPortion(portions[d])) { defaultIdx = d; break; }
      }
      state.selectedPortionKey = String(defaultIdx);
      var first = portions[defaultIdx];
      state.unitMode = isGramPortion(first) ? 'g' : 'portion';
      $('dietGramInput').value = first ? (state.unitMode === 'portion' ? '1' : fmtTrim(first.grams)) : '100';
      state.unitName = first ? first.unit_name : '';
      state.unitCount = first ? 1 : null;
    } else if (presetUnit && presetCount != null && Number(presetCount) > 0 &&
               (!isGramPortionName(presetUnit) || Number(presetCount) !== 1)) {
      // 编辑由「份」模式保存的记录：还原为份数
      var perCount = Number(presetGrams) / Number(presetCount);
      var matchedByCount = false;
      for (var i = 0; i < portions.length; i++) {
        if (portions[i].unit_name === presetUnit && Math.abs(Number(portions[i].grams) - perCount) < 0.06) {
          state.unitMode = 'portion';
          state.selectedPortionKey = String(i);
          state.unitName = portions[i].unit_name;
          state.unitCount = Number(presetCount);
          $('dietGramInput').value = fmtTrim(presetCount);
          matchedByCount = true;
          break;
        }
      }
      if (!matchedByCount) {
        state.unitName = presetUnit || '';
        state.unitCount = presetCount || null;
        $('dietGramInput').value = fmtTrim(presetGrams);
      }
    } else {
      var matchedPortion = null;
      if (presetUnit) {
        for (var j = 0; j < portions.length; j++) {
          if (portions[j].unit_name === presetUnit && Number(portions[j].grams) === Number(presetGrams)) {
            matchedPortion = portions[j];
            state.selectedPortionKey = String(j);
            break;
          }
        }
      }
      if (!matchedPortion) {
        state.selectedPortionKey = '';
        state.unitName = presetUnit || '';
        state.unitCount = presetCount || null;
      }
      $('dietGramInput').value = fmtTrim(presetGrams);
    }
    renderUnitModeUi();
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
    var isPortion = state.unitMode === 'portion';
    var raw = Number($('dietGramInput').value);
    var grams = gramsFromInput();
    var base = isPortion ? getBasePortion() : null;
    var baseHtml = '';
    if (isPortion && base) {
      baseHtml = '<div class="diet-preview-base">1 份 = ' + esc(base.unit_name) + '（' + fmtTrim(base.grams) + ' g）</div>';
    }
    if (!isFinite(raw) || raw <= 0 || grams == null || !isFinite(grams) || grams <= 0) {
      el.innerHTML = baseHtml + '<span class="diet-preview-empty">' +
        (isPortion ? (base ? '输入份数查看换算结果' : '请选择常用份量') : '输入克数查看换算结果') + '</span>';
      return;
    }
    var ratio = grams / 100;
    el.innerHTML = baseHtml +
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
    if (isGramPortion(p)) {
      // 选中 100 克基准份量：按克输入
      state.unitMode = 'g';
      $('dietGramInput').value = fmtTrim(p.grams);
    } else {
      // 选中其他常用份量（如「一勺」）：按份输入，n 份 = n × 该份量克数
      state.unitMode = 'portion';
      $('dietGramInput').value = '1';
    }
    renderUnitModeUi();
    renderPortionChips();
    updatePortionPreview();
  }

  function onGramInput() {
    if (state.unitMode === 'portion') {
      var base = getBasePortion();
      var count = Number($('dietGramInput').value);
      state.unitName = base ? base.unit_name : '';
      state.unitCount = base && isFinite(count) && count > 0 ? Math.round(count * 100) / 100 : null;
    } else {
      state.selectedPortionKey = '';
      state.unitName = '';
      state.unitCount = null;
    }
    renderPortionChips();
    updatePortionPreview();
  }

  async function saveRecord() {
    var raw = Number($('dietGramInput').value);
    var grams = gramsFromInput();
    if (state.unitMode === 'portion') {
      if (!isFinite(raw) || raw < 0.1 || raw > 999) {
        App.toast('请填写 0.1~999 份之间的份数', true);
        return;
      }
      var base = getBasePortion();
      if (!base) { App.toast('请先选择常用份量', true); return; }
      if (grams == null || !isFinite(grams) || grams < 0.1 || grams > 5000) {
        App.toast('换算后的食用量需在 0.1~5000 克之间', true);
        return;
      }
      grams = Math.round(grams * 10) / 10;
      state.unitName = base.unit_name;
      state.unitCount = Math.round(raw * 100) / 100;
    } else {
      if (!isFinite(grams) || grams < 0.1 || grams > 5000) {
        App.toast('请填写 0.1~5000 克之间的食用量', true);
        return;
      }
      grams = Math.round(grams * 10) / 10;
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
    html += '<button type="button" class="diet-chip diet-chip-favorite' + (state.browseScope === 'favorite' ? ' is-active' : '') +
      '" data-scope="favorite">我的收藏' + (state.favoriteCount ? ' ' + state.favoriteCount : '') + '</button>';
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
    var fav = !!food.is_favorited;
    return '<div class="diet-result" data-pick="' + food.id + '">' +
      '<div class="diet-result-main"><div class="diet-result-name">' + esc(food.name) + '</div>' +
      '<div class="diet-result-sub">' + esc(subParts.join(' · ') || '—') + '</div></div>' +
      '<div class="diet-result-kcal">' + kcal + '<span> kcal/100g</span></div>' +
      '<button type="button" class="diet-result-add" data-pick="' + food.id + '" aria-label="选择 ' + esc(food.name) + '">＋</button>' +
      '<button type="button" class="diet-result-fav' + (fav ? ' is-fav' : '') + '" data-fav="' + food.id + '" aria-pressed="' + (fav ? 'true' : 'false') + '" aria-label="' + (fav ? '取消收藏 ' : '收藏 ') + esc(food.name) + '">' + (fav ? '★' : '☆') + '</button></div>';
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
      state.favoriteCount = data.favorite_count || 0;
      renderCategoryChips();
      if (!state.results.length) {
        if (scope === 'custom') {
          renderResults([], '还没有自定义食物<br><button type="button" class="btn btn-sm btn-primary diet-empty-create" data-create-from-q="1">＋ 新建自定义食物</button>');
        } else if (scope === 'favorite') {
          renderResults([], '还没有收藏食物<br>点击食物右侧的 ☆ 即可收藏');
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

  async function toggleFavorite(foodId) {
    var id = Number(foodId);
    if (!id || state.favBusy[id]) return;
    var food = null;
    state.results.forEach(function (it) { if (it.id === id) food = it; });
    if (!food) return;
    var wasFav = !!food.is_favorited;
    state.favBusy[id] = true;
    var resultsEl = $('dietSearchResults');
    var btn = resultsEl ? resultsEl.querySelector('[data-fav="' + id + '"]') : null;
    if (btn) btn.disabled = true;
    try {
      var res = await App.api('/api/diet/foods/' + id + '/favorite', { method: wasFav ? 'DELETE' : 'POST' });
      var favorited = !!(res && res.favorited);
      food.is_favorited = favorited;
      var currentBtn = resultsEl ? resultsEl.querySelector('[data-fav="' + id + '"]') : null;
      if (currentBtn) {
        currentBtn.classList.toggle('is-fav', favorited);
        currentBtn.textContent = favorited ? '★' : '☆';
        currentBtn.setAttribute('aria-pressed', favorited ? 'true' : 'false');
        currentBtn.setAttribute('aria-label', (favorited ? '取消收藏 ' : '收藏 ') + (food.name || ''));
      }
      if (state.browseScope === 'favorite' && !state.searchQ && !favorited) {
        await browseFoods();
      } else {
        if (favorited !== wasFav) state.favoriteCount = Math.max(0, state.favoriteCount + (favorited ? 1 : -1));
        renderCategoryChips();
      }
      App.toast(favorited ? '已收藏' : '已取消收藏');
    } catch (err) {
      App.toast(err.message || '收藏操作失败', true);
    } finally {
      delete state.favBusy[id];
      var doneBtn = resultsEl ? resultsEl.querySelector('[data-fav="' + id + '"]') : null;
      if (doneBtn) doneBtn.disabled = false;
    }
  }

  // ---------- 自定义食物：问问 AI ----------
  function fitAiInput() {
    var input = $('dietAiInput');
    if (!input) return;
    input.style.height = 'auto';
    var maxH = parseFloat(window.getComputedStyle(input).maxHeight);
    var target = input.scrollHeight;
    if (maxH > 0) target = Math.min(target, maxH);
    input.style.height = Math.max(target, 0) + 'px';
  }

  function resetAiInputBox() {
    var input = $('dietAiInput');
    if (!input) return;
    input.value = '';
    input.style.height = '';
  }

  function resetAiFood() {
    state.aiFood.seq += 1;
    state.aiFood.loading = false;
    state.aiFood.result = null;
    state.aiFood.open = false;
    var panel = $('dietAiPanel');
    if (panel) panel.hidden = true;
    var toggle = $('dietAiToggle');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
    resetAiInputBox();
    var ask = $('dietAiAsk');
    if (ask) { ask.disabled = false; ask.textContent = '询问'; }
    var box = $('dietAiResult');
    if (box) { box.hidden = true; box.innerHTML = ''; }
  }

  function setAiFoodOpen(open) {
    state.aiFood.open = !!open;
    var panel = $('dietAiPanel');
    if (panel) panel.hidden = !open;
    var toggle = $('dietAiToggle');
    if (toggle) toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function aiFoodResultHtml(food) {
    var macro = [
      ['热量', fmtInt(food.energy_kcal), 'kcal'],
      ['蛋白质', fmtTrim(food.protein_g), 'g'],
      ['脂肪', fmtTrim(food.fat_g), 'g'],
      ['碳水', fmtTrim(food.carb_g), 'g']
    ];
    var extra = '';
    if (food.fiber_g != null) extra += '<span>膳食纤维 ' + fmtTrim(food.fiber_g) + ' g</span>';
    if (food.sodium_mg != null) extra += '<span>钠 ' + fmtTrim(food.sodium_mg) + ' mg</span>';
    if (food.alias) extra += '<span>别名：' + esc(food.alias) + '</span>';
    if (food.serving_name && food.serving_grams != null) {
      extra += '<span>常用份量：' + esc(food.serving_name) + ' · ' + fmtTrim(food.serving_grams) + ' g</span>';
    }
    var cells = macro.map(function (it) {
      return '<div><span>' + it[0] + '</span><strong>' + esc(it[1]) + '</strong><em>' + it[2] + '</em></div>';
    }).join('');
    return '<div class="diet-ai-preview">' +
      '<div class="diet-ai-preview-head"><strong>' + esc(food.name) + '</strong><span>AI 估算 · 每 100g</span></div>' +
      '<div class="diet-ai-grid">' + cells + '</div>' +
      (extra ? '<div class="diet-ai-extra">' + extra + '</div>' : '') +
      '<div class="diet-ai-preview-actions">' +
      '<button type="button" class="btn btn-sm" data-ai-action="cancel">取消</button>' +
      '<button type="button" class="btn btn-sm btn-primary" data-ai-action="accept">填入数据</button>' +
      '</div></div>';
  }

  async function askFoodAi() {
    var ai = state.aiFood;
    if (ai.loading) return;
    var input = $('dietAiInput');
    var question = String(input.value || '').trim();
    if (!question) { App.toast('请先输入食物名称或描述', true); input.focus(); return; }
    var seq = ++ai.seq;
    ai.loading = true;
    ai.result = null;
    var askBtn = $('dietAiAsk');
    var box = $('dietAiResult');
    askBtn.disabled = true;
    askBtn.textContent = '询问中…';
    box.hidden = false;
    box.innerHTML = '<div class="diet-ai-loading"><span class="diet-auto-dots" aria-hidden="true"><i></i><i></i><i></i></span>AI 正在估算…</div>';
    try {
      var data = await App.api('/api/diet/foods/ai', { method: 'POST', body: { question: question } });
      if (seq !== ai.seq) return;
      ai.loading = false;
      ai.result = data;
      box.hidden = false;
      box.innerHTML = aiFoodResultHtml(data);
    } catch (err) {
      if (seq !== ai.seq) return;
      ai.loading = false;
      ai.result = null;
      box.hidden = true;
      box.innerHTML = '';
      App.toast(err.message || 'AI 估算失败，请稍后再试', true);
    } finally {
      if (seq === ai.seq) {
        askBtn.disabled = false;
        askBtn.textContent = '询问';
      }
    }
  }

  function clearAiFoodResult() {
    state.aiFood.seq += 1;
    state.aiFood.loading = false;
    state.aiFood.result = null;
    var box = $('dietAiResult');
    if (box) { box.hidden = true; box.innerHTML = ''; }
    var ask = $('dietAiAsk');
    if (ask) { ask.disabled = false; ask.textContent = '询问'; }
  }

  function applyAiFoodToForm() {
    var food = state.aiFood.result;
    if (!food) return;
    var form = $('dietCustomForm');
    var el = form.elements;
    el.name.value = food.name || '';
    el.alias.value = food.alias || '';
    el.energy_kcal.value = food.energy_kcal == null ? '' : fmtTrim(food.energy_kcal);
    el.protein_g.value = food.protein_g == null ? '0' : fmtTrim(food.protein_g);
    el.fat_g.value = food.fat_g == null ? '0' : fmtTrim(food.fat_g);
    el.carb_g.value = food.carb_g == null ? '0' : fmtTrim(food.carb_g);
    el.fiber_g.value = food.fiber_g == null ? '' : fmtTrim(food.fiber_g);
    el.sodium_mg.value = food.sodium_mg == null ? '' : fmtTrim(food.sodium_mg);
    el.serving_name.value = food.serving_name || '';
    el.serving_grams.value = food.serving_grams == null ? '' : fmtTrim(food.serving_grams);
    clearAiFoodResult();
    setAiFoodOpen(false);
    App.toast('已填入表单，确认后点保存并选择');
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
    resetAiFood();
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
    var servingGrams = dec1(el.serving_grams.value);
    if (servingGrams != null && servingGrams <= 0) {
      App.toast('常用份量克数需大于 0', true);
      return;
    }
    if ((servingName && servingGrams == null) || (!servingName && servingGrams != null)) {
      App.toast('常用份量名称与克数需同时填写', true);
      return;
    }
    var energyKcal = dec1(el.energy_kcal.value);
    var proteinG = dec1(el.protein_g.value);
    var fatG = dec1(el.fat_g.value);
    var carbG = dec1(el.carb_g.value);
    var payload = {
      name: String(el.name.value || '').trim(),
      alias: String(el.alias.value || '').trim(),
      energy_kcal: energyKcal,
      protein_g: proteinG == null ? 0 : proteinG,
      fat_g: fatG == null ? 0 : fatG,
      carb_g: carbG == null ? 0 : carbG,
      fiber_g: dec1(el.fiber_g.value),
      sodium_mg: dec1(el.sodium_mg.value),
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
        var keepGrams = gramsFromInput();
        var keepUnit = state.unitName;
        var keepCount = state.unitCount;
        var keepMode = state.unitMode;
        state.editingCustom = null;
        applyFoodToPortion(updated, keepGrams || null, keepUnit, keepCount);
        if (keepMode === 'g' && state.unitMode !== 'g') {
          state.unitMode = 'g';
          state.selectedPortionKey = '';
          state.unitName = '';
          state.unitCount = null;
          if (keepGrams) $('dietGramInput').value = fmtTrim(Math.round(keepGrams * 10) / 10);
          renderUnitModeUi();
          renderPortionChips();
          updatePortionPreview();
        }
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
  var GOAL_CALC_PAUSE_MS = 800;
  var GOAL_TYPE_LABELS = { lose: '减脂', maintain: '保持', gain: '增重' };
  var GOAL_LEVEL_LABELS = { none: '无', light: '轻', medium: '中', high: '高' };
  var GOAL_LEVEL_KEYS = ['none', 'light', 'medium', 'high'];
  var GOAL_ADDBACK_DEFAULTS = { lose: '50', maintain: '100', gain: '100' };

  function clearGoalAutoTimer() {
    if (state.goalAuto && state.goalAuto.timer) {
      clearTimeout(state.goalAuto.timer);
      state.goalAuto.timer = null;
    }
  }

  function resetGoalAuto() {
    clearGoalAutoTimer();
    state.goalAuto = {
      data: null, phase: 'idle', loading: false, canSave: false, seq: 0, timer: null, popup: true
    };
  }

  function goalLoadingHtml(text) {
    return '<div class="diet-auto-loading"><span class="diet-auto-dots" aria-hidden="true"><i></i><i></i><i></i></span>' +
      esc(text || '正在计算推荐目标…') + '</div>';
  }

  function goalThinkHtml(text) {
    return '<div class="diet-think-line"><span class="diet-auto-dots" aria-hidden="true"><i></i><i></i><i></i></span>' +
      esc(text) + '</div>';
  }

  function goalMetricGridHtml(obj) {
    return '<div class="diet-auto-grid">' +
      '<div><span>每日热量</span><strong>' + fmtInt(obj.target_kcal) + '</strong><em>kcal</em></div>' +
      '<div><span>蛋白质</span><strong>' + fmtTrim(obj.protein_g) + '</strong><em>g</em></div>' +
      '<div><span>脂肪</span><strong>' + fmtTrim(obj.fat_g) + '</strong><em>g</em></div>' +
      '<div><span>碳水</span><strong>' + fmtTrim(obj.carb_g) + '</strong><em>g</em></div>' +
      '</div>';
  }

  function goalCurrentHtml(goal) {
    var eff = goal && goal.effective;
    if (!eff) {
      var reason = goal && goal.auto_reason ? goal.auto_reason : '';
      return '<div class="diet-goal-current-card is-empty">' +
        '<div class="diet-goal-current-empty-title">还没有设置每日目标</div>' +
        '<div class="diet-goal-current-empty-desc">' + esc(reason || '设定后，每天会自动统计已摄入与剩余额度') + '</div>' +
        '</div>';
    }
    var label = (goal && goal.goal_type_label) || GOAL_TYPE_LABELS[goal && goal.goal_type] || '保持';
    var modeText = goal.mode === 'manual' ? '手动设置' : '智能推荐';
    var extra = '';
    var meta = '';
    if (goal.mode === 'auto' && goal.daily_training) {
      var dt = goal.daily_training;
      if (dt.weight_missing) {
        extra = '<div class="diet-goal-breakdown"><div class="diet-goal-breakdown-row">· 当前体重缺失，今日暂按休息日基础目标计算</div></div>';
      } else if (dt.is_rest) {
        extra = '<div class="diet-goal-breakdown"><div class="diet-goal-breakdown-row">· 今日为休息日 · 基础目标 ' + fmtInt(dt.rest_target_kcal) + ' kcal</div></div>';
      } else {
        extra = '<div class="diet-goal-breakdown">' +
          '<div class="diet-goal-breakdown-row">· 今日组合：' + esc(dt.training_label) + (dt.is_default ? '（常用默认）' : '') + '</div>' +
          '<div class="diet-goal-breakdown-row">· 休息日基础 ' + fmtInt(dt.rest_target_kcal) + ' kcal + 运动加回 ' + fmtInt(dt.addback_kcal) + ' kcal（估算消耗 ' + fmtInt(dt.exercise_kcal) + ' kcal，' + dt.addback_pct + '%）</div>' +
          '</div>';
      }
    }
    if (goal.auto) {
      var stepsText = goal.auto.average_steps != null ? (goal.auto.average_steps + ' 步') : '步数未填，按默认 1.25';
      meta = '基础代谢 ' + fmtInt(goal.auto.bmr_kcal) + ' kcal · 活动系数 ' + goal.auto.step_activity_factor + '（' + stepsText + '）';
    } else if (goal.mode === 'auto' && goal.auto_reason) {
      meta = '沿用上次设置的目标 · ' + goal.auto_reason;
    }
    return '<div class="diet-goal-current-card">' +
      '<div class="diet-goal-current-head">' +
      '<span class="diet-goal-current-title">当前生效目标</span>' +
      '<span class="diet-goal-tag">' + esc(label) + ' · ' + esc(modeText) + '</span>' +
      '</div>' +
      goalMetricGridHtml(eff) +
      extra +
      (meta ? '<div class="diet-auto-meta">' + esc(meta) + '</div>' : '') +
      '</div>';
  }

  function setGoalStep(step) {
    state.goalStep = step;
    $('dietGoalStepCurrent').hidden = step !== 'current';
    $('dietGoalStepChoose').hidden = step !== 'choose';
    $('dietGoalManualForm').hidden = step !== 'manual';
    $('dietGoalAutoForm').hidden = step !== 'auto';
    var daily = $('dietGoalStepDaily');
    if (daily) daily.hidden = step !== 'daily';
    App.syncModalScroll();
  }

  function closeGoalAsk() {
    var mask = $('dietGoalAskMask');
    if (mask) mask.classList.remove('open');
    App.syncModalScroll();
  }

  function closeGoalModal() {
    clearGoalAutoTimer();
    closeGoalAsk();
    App.closeModal('dietGoalModal');
  }

  async function finishGoalSaved(saved) {
    state.goal = saved;
    clearGoalAutoTimer();
    closeGoalAsk();
    resetGoalAuto();
    App.closeModal('dietGoalModal');
    App.toast('每日目标已更新');
    await loadDaily();
  }

  function fmtMonthDay(iso) {
    if (!iso) return '';
    var parts = iso.split('-');
    return Number(parts[1]) + ' 月 ' + Number(parts[2]) + ' 日';
  }

  function goalBasicsFormHtml(data) {
    var rows = '';
    (data.missing || []).forEach(function (item) {
      var label = esc(item.label);
      if (item.kind === 'select') {
        var opts = (item.options || []).map(function (o) {
          return '<option value="' + esc(o) + '">' + esc(o) + '</option>';
        }).join('');
        rows += '<label class="diet-field"><span>' + label + ' *</span>' +
          '<select class="select" data-basic="' + esc(item.key) + '" data-required="1" data-label="' + label + '">' +
          '<option value="">请选择</option>' + opts + '</select></label>';
      } else {
        var unit = item.unit ? ' ' + esc(item.unit) : '';
        var val = item.value != null ? ' value="' + esc(item.value) + '"' : '';
        rows += '<label class="diet-field"><span>' + label + unit + ' *</span>' +
          '<input class="input" type="number" inputmode="decimal" min="' + item.min + '" max="' + item.max + '" step="0.1" data-basic="' +
          esc(item.key) + '" data-required="1" data-label="' + label + '"' + val + '></label>';
      }
    });
    (data.optional_missing || []).forEach(function (item) {
      var val = item.value != null ? ' value="' + esc(item.value) + '"' : '';
      rows += '<label class="diet-field"><span>' + esc(item.label) + ' ' + esc(item.unit || '') + '（选填）</span>' +
        '<input class="input" type="number" inputmode="decimal" min="' + item.min + '" max="' + item.max + '" step="0.1" data-basic="' +
        esc(item.key) + '" data-label="' + esc(item.label) + '"' + val + '></label>';
    });
    var valTip = '确认后性别/年龄写回账号资料，身高/体重/体脂写入今日身材数据；返回或取消则本次计算中断。';
    return '<div class="diet-auto-form">' +
      '<div class="diet-auto-form-title">还差几项基础信息</div>' +
      '<div class="diet-form-grid">' + rows + '</div>' +
      '<div class="diet-form-hint">' + valTip + '</div>' +
      '<div class="diet-auto-actions"><button type="button" class="btn btn-sm btn-primary" data-goal-action="save-basics">确认并计算</button></div>' +
      '</div>';
  }

  function goalOptionalFatHtml(data) {
    var item = (data.optional_missing || [])[0] || {};
    var val = item.value != null ? ' value="' + esc(item.value) + '"' : '';
    return '<div class="diet-auto-optional">' +
      '<div class="diet-auto-optional-text">补充体脂率可让基础代谢算得更准（选填，可跳过）</div>' +
      '<div class="diet-auto-optional-row">' +
      '<input class="input" type="number" inputmode="decimal" min="3" max="60" step="0.1" data-basic-optional="body_fat_pct" placeholder="体脂率"' + val + '>' +
      '<span class="diet-auto-optional-unit">%</span>' +
      '<button type="button" class="btn btn-sm" data-goal-action="save-body-fat">保存</button>' +
      '</div></div>';
  }

  function goalBreakdownHtml(data) {
    var res = data.result || {};
    var rest = data.rest || {};
    var rows = [];
    rows.push('休息日基础 <strong>' + fmtInt(rest.target_kcal) + ' kcal</strong>：基础代谢 ' + fmtInt(rest.bmr_kcal) + ' kcal × 活动系数 ' + rest.step_activity_factor + '（' + esc(rest.step_band_label || '') + '）' + (rest.goal_delta_kcal ? '，目标调整 ' + (rest.goal_delta_kcal > 0 ? '+' : '') + rest.goal_delta_kcal + ' kcal' : ''));
    if (res.is_rest) {
      rows.push('今日组合：<strong>休息日</strong>，不叠加运动消耗');
    } else {
      rows.push('今日组合：<strong>' + esc(res.training_label) + '</strong>，估算运动消耗 ' + fmtInt(res.exercise_kcal) + ' kcal，按 ' + res.addback_pct + '% 加回 <strong>' + fmtInt(res.addback_kcal) + ' kcal</strong>');
    }
    if (res.addback_kcal > 0) {
      rows.push('蛋白质、脂肪保持基础值不变；加回热量全部折算给碳水（+' + fmtTrim(res.extra_carb_g) + ' g）');
    } else {
      rows.push('蛋白质、脂肪与碳水均按休息日基础值');
    }
    return '<div class="diet-goal-breakdown">' + rows.map(function (row) {
      return '<div class="diet-goal-breakdown-row">· ' + row + '</div>';
    }).join('') + '</div>';
  }

  function goalResultHtml(data) {
    var res = data.result || {};
    var sources = (res.sources || []).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('');
    return '<div class="diet-auto-result">' +
      goalMetricGridHtml(res) +
      goalBreakdownHtml(data) +
      '<ul class="diet-auto-sources">' + sources + '</ul>' +
      '</div>';
  }

  function goalAskHtml(data) {
    var res = data.result;
    var goalType = data.goal_type || ($('dietGoalType') && $('dietGoalType').value) || 'maintain';
    var sources = (res.sources || []).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('');
    var diff = '';
    var eff = state.goal && state.goal.effective;
    var diffVal = eff && eff.target_kcal != null ? Math.round(res.target_kcal - Number(eff.target_kcal)) : null;
    if (diffVal != null) {
      diff = diffVal === 0
        ? '<div class="diet-goal-ask-diff is-same">与当前目标一致</div>'
        : '<div class="diet-goal-ask-diff">较当前目标 <strong>' + (diffVal > 0 ? '+' : '') + diffVal + ' kcal</strong></div>';
    }
    return '<div class="diet-goal-ask-sub"><span class="diet-goal-ask-tag">' + esc(GOAL_TYPE_LABELS[goalType] || '保持') +
      '</span>休息日基础 + 常用训练组合</div>' +
      goalMetricGridHtml(res) +
      goalBreakdownHtml(data) +
      diff +
      '<ul class="diet-auto-sources">' + sources + '</ul>' +
      '<div class="diet-goal-ask-question">要把常用目标设为这个吗？</div>';
  }

  function openGoalAsk() {
    var ga = state.goalAuto;
    if (!ga || !ga.data || !ga.data.result) return;
    $('dietGoalAskBody').innerHTML = goalAskHtml(ga.data);
    var useBtn = $('dietGoalAskUse');
    useBtn.disabled = false;
    useBtn.textContent = '用这个目标';
    $('dietGoalAskMask').classList.add('open');
    App.syncModalScroll();
  }

  function dismissGoalAsk() {
    var ga = state.goalAuto;
    closeGoalAsk();
    if (!ga || !ga.data || !ga.data.result) return;
    ga.phase = 'result';
    renderGoalAuto();
  }

  function scheduleGoalResult(delay, popup) {
    var ga = state.goalAuto;
    if (!ga) return;
    clearGoalAutoTimer();
    ga.timer = setTimeout(function () {
      if (state.goalAuto !== ga) return;
      ga.timer = null;
      if (!ga.data || !ga.data.result) return;
      ga.phase = 'result';
      renderGoalAuto();
      if (popup) openGoalAsk();
    }, delay);
  }

  function levelChipsHtml(kind, value) {
    return GOAL_LEVEL_KEYS.map(function (key) {
      return '<button type="button" class="diet-level-chip' + (key === value ? ' is-active' : '') +
        '" data-goal-level="' + kind + '" data-level="' + key + '">' + GOAL_LEVEL_LABELS[key] + '</button>';
    }).join('');
  }

  function getActiveLevel(kind) {
    var box = kind === 'daily-strength' ? $('dietGoalDailyStrengthChips') :
      (kind === 'daily-cardio' ? $('dietGoalDailyCardioChips') :
        (kind === 'strength' ? $('dietGoalStrengthChips') : $('dietGoalCardioChips')));
    if (!box) return 'none';
    var btn = box.querySelector('.diet-level-chip.is-active');
    return btn ? btn.dataset.level : 'none';
  }

  function renderGoalAutoConfigFromGoal(goal) {
    var s = (goal && goal.settings) || {};
    var goalType = s.goal_type || (goal && goal.goal_type) || 'maintain';
    $('dietGoalType').value = goalType;
    $('dietGoalStrengthChips').innerHTML = levelChipsHtml('strength', s.default_strength_level || 'none');
    $('dietGoalCardioChips').innerHTML = levelChipsHtml('cardio', s.default_cardio_level || 'none');
    $('dietGoalAddback').value = String(s.addback_pct != null ? s.addback_pct : (GOAL_ADDBACK_DEFAULTS[goalType] || '100'));
    $('dietGoalSteps').value = s.average_steps != null ? s.average_steps : '';
    updateGoalStepsHint();
  }

  function updateGoalStepsHint() {
    var el = $('dietGoalStepsHint');
    if (!el) return;
    var raw = ($('dietGoalSteps').value || '').trim();
    if (raw === '') {
      el.textContent = '不填平均步数时，日常活动系数按默认 1.25 计算。';
      return;
    }
    var n = Number(raw);
    if (!isFinite(n) || n < 0) { el.textContent = '平均步数需为 0~100000 的整数'; return; }
    var factor = n < 4000 ? '1.20' : (n < 7500 ? '1.25' : (n < 10000 ? '1.30' : '1.35'));
    el.textContent = '日均约 ' + Math.round(n) + ' 步，对应活动系数 ' + factor + '。';
  }

  function renderGoalAuto() {
    var el = $('dietGoalAutoPreview');
    var ga = state.goalAuto;
    if (!el) return;
    if (!ga || ga.loading || !ga.data) {
      el.innerHTML = goalLoadingHtml();
      return;
    }
    var data = ga.data;
    if (data.missing && data.missing.length) {
      ga.canSave = false;
      el.innerHTML = goalBasicsFormHtml(data);
      return;
    }
    var html = '';
    if (data.optional_missing && data.optional_missing.length) {
      html += goalOptionalFatHtml(data);
    }
    if (ga.phase === 'thinking') {
      html += '<div class="diet-activity-card diet-activity-think">' +
        goalThinkHtml('正在根据休息日基础与训练组合计算推荐目标…') + '</div>';
      ga.canSave = false;
    } else if (ga.phase === 'result' && data.result) {
      html += goalResultHtml(data);
      ga.canSave = true;
    } else {
      html += '<div class="diet-auto-empty">' + esc(data.auto_reason || '正在准备推荐…') + '</div>';
      ga.canSave = false;
    }
    el.innerHTML = html;
  }

  async function openGoal() {
    try {
      var goal = await App.api('/api/diet/goal');
      state.goal = goal;
      resetGoalAuto();
      closeGoalAsk();
      $('dietGoalCurrent').innerHTML = goalCurrentHtml(goal);
      $('dietGoalReset').textContent = goal.effective ? '重设目标' : '设置目标';
      var todayBtn = $('dietGoalTodayCombo');
      if (todayBtn) todayBtn.hidden = !(goal.mode === 'auto' && goal.daily_training);
      setGoalStep('current');
      App.openModal('dietGoalModal');
    } catch (err) {
      App.toast(err.message || '加载目标失败', true);
    }
  }

  function enterGoalAuto() {
    resetGoalAuto();
    closeGoalAsk();
    renderGoalAutoConfigFromGoal(state.goal);
    setGoalStep('auto');
    fetchGoalAuto({ popup: true });
  }

  function enterGoalManual() {
    clearGoalAutoTimer();
    closeGoalAsk();
    var form = $('dietGoalManualForm');
    var goal = state.goal || {};
    var prefill = goal.saved || goal.effective || goal.auto || {};
    form.elements.target_kcal.value = prefill.target_kcal != null ? fmtTrim(prefill.target_kcal) : '';
    form.elements.protein_g.value = prefill.protein_g != null ? fmtTrim(prefill.protein_g) : '';
    form.elements.fat_g.value = prefill.fat_g != null ? fmtTrim(prefill.fat_g) : '';
    form.elements.carb_g.value = prefill.carb_g != null ? fmtTrim(prefill.carb_g) : '';
    setGoalStep('manual');
  }

  async function fetchGoalAuto(opts) {
    opts = opts || {};
    if (!state.goalAuto) resetGoalAuto();
    var ga = state.goalAuto;
    clearGoalAutoTimer();
    closeGoalAsk();
    ga.seq += 1;
    var seq = ga.seq;
    ga.loading = true;
    ga.canSave = false;
    ga.data = null;
    ga.phase = 'idle';
    ga.popup = opts.popup !== false;
    renderGoalAuto();
    var goalType = $('dietGoalType').value;
    var url = '/api/diet/goal/auto?goal_type=' + encodeURIComponent(goalType) +
      '&default_strength_level=' + encodeURIComponent(getActiveLevel('strength')) +
      '&default_cardio_level=' + encodeURIComponent(getActiveLevel('cardio')) +
      '&addback_pct=' + encodeURIComponent($('dietGoalAddback').value);
    var stepsRaw = ($('dietGoalSteps').value || '').trim();
    if (stepsRaw === '') {
      url += '&clear_average_steps=1';
    } else {
      var stepsNum = Math.round(Number(stepsRaw));
      if (!isFinite(stepsNum) || stepsNum < 0 || stepsNum > 100000) {
        ga.loading = false;
        ga.phase = 'idle';
        $('dietGoalAutoPreview').innerHTML = '<div class="diet-auto-empty">平均步数需在 0~100000 之间</div>';
        return;
      }
      url += '&average_steps=' + encodeURIComponent(stepsNum);
    }
    try {
      var data = await App.api(url);
      if (seq !== state.goalAuto.seq) return;
      ga.loading = false;
      ga.data = data;
      if (data.result) {
        ga.phase = 'thinking';
        renderGoalAuto();
        scheduleGoalResult(ga.popup ? GOAL_CALC_PAUSE_MS : 380, ga.popup);
        return;
      }
      ga.phase = 'idle';
      renderGoalAuto();
    } catch (err) {
      if (seq !== state.goalAuto.seq) return;
      ga.loading = false;
      ga.data = null;
      ga.phase = 'idle';
      $('dietGoalAutoPreview').innerHTML = '<div class="diet-auto-empty">' + esc(err.message || '计算失败，请稍后重试') + '</div>' +
        '<div class="diet-auto-actions"><button type="button" class="btn btn-sm" data-goal-action="retry-auto">重新计算</button></div>';
    }
  }

  async function postGoalBasics(payload) {
    try {
      var res = await App.api('/api/diet/goal/auto/basics', { method: 'POST', body: payload });
      if (res && res.messages && res.messages.length) App.toast(res.messages.join('；'));
      var popup = !state.goalAuto || state.goalAuto.popup !== false;
      await fetchGoalAuto({ popup: popup });
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    }
  }

  async function submitGoalBasics() {
    var el = $('dietGoalAutoPreview');
    var inputs = el.querySelectorAll('[data-basic]');
    var payload = {};
    for (var i = 0; i < inputs.length; i++) {
      var input = inputs[i];
      var key = input.dataset.basic;
      var raw = (input.value || '').trim();
      var label = input.dataset.label || key;
      if (!raw) {
        if (input.dataset.required === '1') { App.toast('请填写' + label, true); input.focus(); return; }
        continue;
      }
      if (key === 'gender') { payload.gender = raw; continue; }
      var num = Number(raw);
      var min = input.min !== '' ? Number(input.min) : -Infinity;
      var max = input.max !== '' ? Number(input.max) : Infinity;
      if (!isFinite(num) || num < min || num > max) { App.toast(label + '填写有误', true); input.focus(); return; }
      payload[key] = num;
    }
    if (!Object.keys(payload).length) { App.toast('请填写基础信息', true); return; }
    await postGoalBasics(payload);
  }

  async function submitGoalBodyFat() {
    var input = $('dietGoalAutoPreview').querySelector('[data-basic-optional="body_fat_pct"]');
    if (!input) return;
    var raw = (input.value || '').trim();
    if (!raw) { App.toast('请填写体脂率', true); input.focus(); return; }
    var num = Number(raw);
    if (!isFinite(num) || num < 3 || num > 60) { App.toast('体脂率需在 3~60% 之间', true); input.focus(); return; }
    await postGoalBasics({ body_fat_pct: num });
  }

  function selectLevelChip(chip) {
    var box = chip.parentElement;
    if (!box) return;
    var chips = box.querySelectorAll('.diet-level-chip');
    for (var i = 0; i < chips.length; i++) chips[i].classList.remove('is-active');
    chip.classList.add('is-active');
  }

  function onGoalAutoClick(e) {
    var chip = e.target.closest('[data-goal-level]');
    if (chip) {
      selectLevelChip(chip);
      fetchGoalAuto({ popup: false });
      return;
    }
    var btn = e.target.closest('[data-goal-action]');
    if (!btn) return;
    var action = btn.dataset.goalAction;
    if (action === 'retry-auto') {
      fetchGoalAuto({ popup: true });
    } else if (action === 'save-basics') {
      submitGoalBasics();
    } else if (action === 'save-body-fat') {
      submitGoalBodyFat();
    }
  }

  function readGoalAutoConfig() {
    var stepsRaw = ($('dietGoalSteps').value || '').trim();
    var steps = null;
    if (stepsRaw !== '') {
      var num = Number(stepsRaw);
      if (!isFinite(num) || num < 0 || num > 100000) {
        App.toast('平均步数需在 0~100000 之间', true);
        return null;
      }
      steps = Math.round(num);
    }
    var addback = Number($('dietGoalAddback').value);
    if ([0, 50, 100].indexOf(addback) < 0) addback = 100;
    return {
      goal_type: $('dietGoalType').value,
      default_strength_level: getActiveLevel('strength'),
      default_cardio_level: getActiveLevel('cardio'),
      addback_pct: addback,
      average_steps: steps
    };
  }

  function buildAutoPayload() {
    var cfg = readGoalAutoConfig();
    if (!cfg) return null;
    return {
      mode: 'auto',
      activity_level: (state.goal && state.goal.activity_level) || 'light',
      goal_type: cfg.goal_type,
      default_strength_level: cfg.default_strength_level,
      default_cardio_level: cfg.default_cardio_level,
      addback_pct: cfg.addback_pct,
      average_steps: cfg.average_steps
    };
  }

  async function saveGoalAuto(e) {
    if (e && e.preventDefault) e.preventDefault();
    var ga = state.goalAuto;
    if (!ga || !ga.data || !ga.data.result || (ga.phase !== 'ask' && ga.phase !== 'result')) {
      App.toast('请先看完推荐目标再保存', true);
      return;
    }
    var payload = buildAutoPayload();
    if (!payload) return;
    var autoBtn = $('dietSaveGoal');
    var useBtn = $('dietGoalAskUse');
    if (autoBtn) autoBtn.disabled = true;
    if (useBtn) { useBtn.disabled = true; useBtn.textContent = '正在保存…'; }
    try {
      var saved = await App.api('/api/diet/goal', { method: 'PUT', body: payload });
      await finishGoalSaved(saved);
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      if (autoBtn) autoBtn.disabled = false;
      if (useBtn) { useBtn.disabled = false; useBtn.textContent = '用这个目标'; }
    }
  }

  async function saveGoalManual(e) {
    e.preventDefault();
    var form = $('dietGoalManualForm');
    var payload = {
      mode: 'manual',
      activity_level: (state.goal && state.goal.activity_level) || 'light',
      goal_type: (state.goal && state.goal.goal_type) || 'maintain',
      target_kcal: numOrNull(form.elements.target_kcal.value),
      protein_g: numOrNull(form.elements.protein_g.value),
      fat_g: numOrNull(form.elements.fat_g.value),
      carb_g: numOrNull(form.elements.carb_g.value)
    };
    if (payload.target_kcal == null || payload.protein_g == null || payload.fat_g == null || payload.carb_g == null) {
      App.toast('请填写完整的热量、蛋白质、脂肪与碳水目标', true);
      return;
    }
    var btn = $('dietSaveGoalManual');
    btn.disabled = true;
    try {
      var saved = await App.api('/api/diet/goal', { method: 'PUT', body: payload });
      await finishGoalSaved(saved);
    } catch (err) {
      App.toast(err.message || '保存失败', true);
    } finally {
      btn.disabled = false;
    }
  }

  // ---------- 按天调整训练组合 ----------
  function renderDailyCombo() {
    var c = state.dailyCombo || { date: state.date, strength: 'none', cardio: 'none' };
    var label = c.date === todayStr() ? '今日' : fmtMonthDay(c.date);
    var hint = $('dietGoalDailyHint');
    if (hint) hint.textContent = label + '的训练组合：力量训练与有氧训练都选“无”即休息日。';
    $('dietGoalDailyStrengthChips').innerHTML = levelChipsHtml('daily-strength', c.strength || 'none');
    $('dietGoalDailyCardioChips').innerHTML = levelChipsHtml('daily-cardio', c.cardio || 'none');
  }

  function enterDailyCombo(goal) {
    state.goal = goal;
    var dt = (goal && goal.daily_training) || {};
    state.dailyCombo = {
      date: state.date,
      strength: dt.strength_level || 'none',
      cardio: dt.cardio_level || 'none'
    };
    renderDailyCombo();
    setGoalStep('daily');
  }

  async function openDailyCombo() {
    try {
      var goal = await App.api('/api/diet/goal?date=' + encodeURIComponent(state.date));
      state.goal = goal;
      resetGoalAuto();
      closeGoalAsk();
      enterDailyCombo(goal);
      App.openModal('dietGoalModal');
    } catch (err) {
      App.toast(err.message || '加载每日组合失败', true);
    }
  }

  async function saveDailyCombo() {
    var c = state.dailyCombo;
    if (!c) return;
    var btn = $('dietGoalDailySave');
    btn.disabled = true;
    try {
      var res = await App.api('/api/diet/daily-training', {
        method: 'PUT',
        body: { record_date: c.date, strength_level: c.strength || 'none', cardio_level: c.cardio || 'none' }
      });
      state.goal = res.goal;
      App.closeModal('dietGoalModal');
      App.toast('当日训练组合已更新');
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
      var detailBtn = e.target.closest('[data-meal-detail]');
      if (detailBtn) { openMealDetail(detailBtn.dataset.mealDetail); return; }
      var addBtn = e.target.closest('[data-meal-add]');
      if (addBtn) { openAdd(addBtn.dataset.mealAdd); return; }
      var editBtn = e.target.closest('[data-rec-edit]');
      if (editBtn) { openEdit(editBtn.dataset.recEdit); return; }
      var delBtn = e.target.closest('[data-rec-del]');
      if (delBtn) { deleteRecord(delBtn.dataset.recDel); return; }
      var supEditBtn = e.target.closest('[data-sup-edit]');
      if (supEditBtn) { openSupplementModal(findSupplementRecord(supEditBtn.dataset.supEdit)); return; }
      var supDelBtn = e.target.closest('[data-sup-del]');
      if (supDelBtn) { deleteSupplement(supDelBtn.dataset.supDel); return; }
    });
    var detailClose = $('dietMealDetailClose');
    if (detailClose) detailClose.addEventListener('click', function () { App.closeModal('dietMealDetailModal'); });
    var supDetailBtn = $('dietSupplementDetailBtn');
    if (supDetailBtn) supDetailBtn.addEventListener('click', openSupplementDetail);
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
      var favBtn = e.target.closest('[data-fav]');
      if (favBtn) {
        toggleFavorite(favBtn.dataset.fav);
        return;
      }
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
    $('dietAiToggle').addEventListener('click', function () {
      var willOpen = !state.aiFood.open;
      setAiFoodOpen(willOpen);
      if (willOpen) $('dietAiInput').focus();
    });
    $('dietAiAsk').addEventListener('click', askFoodAi);
    $('dietAiInput').addEventListener('input', function (e) {
      if (!e.isComposing) fitAiInput();
    });
    $('dietAiInput').addEventListener('compositionend', fitAiInput);
    $('dietAiInput').addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) {
        e.preventDefault();
        askFoodAi();
      }
    });
    $('dietAiResult').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-ai-action]');
      if (!btn) return;
      if (btn.dataset.aiAction === 'accept') applyAiFoodToForm();
      else clearAiFoodResult();
    });
  }

  function bindGoalEvents() {
    $('dietGoalClose').addEventListener('click', closeGoalModal);
    $('dietGoalCancel').addEventListener('click', closeGoalModal);
    $('dietGoalReset').addEventListener('click', function () { setGoalStep('choose'); });
    $('dietGoalChooseBack').addEventListener('click', function () { setGoalStep('current'); });
    $('dietGoalStepChoose').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-goal-choice]');
      if (!btn) return;
      if (btn.dataset.goalChoice === 'auto') enterGoalAuto();
      else enterGoalManual();
    });
    var todayComboBtn = $('dietGoalTodayCombo');
    if (todayComboBtn) todayComboBtn.addEventListener('click', function () {
      enterDailyCombo(state.goal || {});
    });
    $('dietGoalManualBack').addEventListener('click', function () { setGoalStep('choose'); });
    $('dietGoalAutoBack').addEventListener('click', function () {
      clearGoalAutoTimer();
      closeGoalAsk();
      setGoalStep('choose');
    });
    $('dietGoalManualForm').addEventListener('submit', saveGoalManual);
    $('dietGoalAutoForm').addEventListener('submit', saveGoalAuto);
    $('dietGoalAutoForm').addEventListener('click', onGoalAutoClick);
    $('dietGoalType').addEventListener('change', function () {
      if (state.goalStep !== 'auto') return;
      var def = GOAL_ADDBACK_DEFAULTS[$('dietGoalType').value] || '100';
      $('dietGoalAddback').value = def;
      fetchGoalAuto({ popup: false });
    });
    var addbackEl = $('dietGoalAddback');
    if (addbackEl) addbackEl.addEventListener('change', function () {
      if (state.goalStep === 'auto') fetchGoalAuto({ popup: false });
    });
    var stepsEl = $('dietGoalSteps');
    if (stepsEl) {
      stepsEl.addEventListener('input', updateGoalStepsHint);
      stepsEl.addEventListener('change', function () {
        if (state.goalStep === 'auto') fetchGoalAuto({ popup: false });
      });
    }
    $('dietGoalStepDaily').addEventListener('click', function (e) {
      var chip = e.target.closest('[data-goal-level]');
      if (!chip) return;
      selectLevelChip(chip);
      var kind = chip.dataset.goalLevel;
      if (!state.dailyCombo) state.dailyCombo = { date: state.date, strength: 'none', cardio: 'none' };
      if (kind === 'daily-strength') state.dailyCombo.strength = chip.dataset.level;
      else if (kind === 'daily-cardio') state.dailyCombo.cardio = chip.dataset.level;
    });
    $('dietGoalDailyBack').addEventListener('click', function () {
      $('dietGoalCurrent').innerHTML = goalCurrentHtml(state.goal || {});
      var todayBtn = $('dietGoalTodayCombo');
      if (todayBtn) todayBtn.hidden = !(state.goal && state.goal.mode === 'auto' && state.goal.daily_training);
      setGoalStep('current');
    });
    $('dietGoalDailySave').addEventListener('click', saveDailyCombo);
    $('dietGoalAskClose').addEventListener('click', dismissGoalAsk);
    $('dietGoalAskEdit').addEventListener('click', dismissGoalAsk);
    $('dietGoalAskMask').addEventListener('click', function (e) {
      if (e.target === $('dietGoalAskMask')) dismissGoalAsk();
    });
    $('dietGoalAskUse').addEventListener('click', saveGoalAuto);
    $('dietGoalHint').addEventListener('click', function (e) {
      if (e.target.closest('[data-daily-edit]')) openDailyCombo();
    });
  }

  /* 供手机端状态快捷记录（食欲）读取当前饮食页选中日期 */
  window.getDietSelectedDate = function () { return state.date; };

  bindHeaderEvents();
  bindRootEvents();
  bindAddModalEvents();
  bindGoalEvents();
  bindSupplementEvents();
  renderMealChips();
  $('dietDateLabel').textContent = dateLabel(state.date);
  loadDaily();
})();