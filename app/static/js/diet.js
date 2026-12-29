/* 饮食记录页（桌面 + 手机共用）：当日汇总、餐次明细、食物搜索（名称/拼音/首字母/别名）、
   常用份量 + 克数录入、自定义食物（含问问 AI）、记录编辑删除、每日目标（手动）。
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
    goalStep: 'current',
    goalAi: null,
    goalAiSeq: 0,
    goalSwitchSeq: 0,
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
      remainEl.textContent = '';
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
    box.innerHTML = '<div class="diet-ai-loading"><span class="diet-ai-dots" aria-hidden="true"><i></i><i></i><i></i></span>AI 正在估算…</div>';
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

// ---------- 每日目标（手动设置 / AI 推荐 / 训练日·休息日切换） ----------
  var GOAL_AI_LABELS = {
    mild_lose: '温和减脂',
    standard_lose: '标准减脂',
    maintain: '维持',
    gain: '增重'
  };
  var GOAL_AI_DESCS = {
    mild_lose: '小幅热量缺口，更易坚持',
    standard_lose: '标准热量缺口，进度更快',
    maintain: '保持当前体重与状态',
    gain: '适量热量盈余，帮助增重'
  };
  var EXERCISE_MODE_LABELS = {
    A: '有氧',
    B: '无氧',
    C: '都有',
    D: '无'
  };
  var EXERCISE_MODE_DESCS = {
    A: '舞蹈 / 游泳',
    B: '力量 / 健身',
    C: '力量 + 有氧',
    D: '不运动'
  };

  function fmt2(v) {
    return (Math.round(Number(v || 0) * 100) / 100).toFixed(2);
  }

  function goalAiBasicView(ai) {
    var basic = Object.assign({}, (ai && ai.ctx && ai.ctx.basic) || {});
    var o = (ai && ai.overrides) || {};
    ['gender', 'age', 'height_cm', 'weight_kg', 'body_fat_pct'].forEach(function (k) {
      if (o[k] !== undefined && o[k] !== null && o[k] !== '') basic[k] = o[k];
    });
    return basic;
  }

  function goalAiMissing(ai) {
    var list = (ai && ai.ctx && ai.ctx.basic && ai.ctx.basic.missing) || [];
    var o = (ai && ai.overrides) || {};
    return list.filter(function (item) {
      return o[item.key] === undefined || o[item.key] === null || o[item.key] === '';
    });
  }

  function goalAiBmi(ai) {
    var b = goalAiBasicView(ai);
    var h = Number(b.height_cm);
    var w = Number(b.weight_kg);
    if (!isFinite(h) || !isFinite(w) || h <= 0 || w <= 0) return null;
    return Math.round(w / Math.pow(h / 100, 2) * 10) / 10;
  }

  function goalAiBmrInfo(ai, basicOverride) {
    var b = basicOverride ? Object.assign({}, goalAiBasicView(ai), basicOverride) : goalAiBasicView(ai);
    var o = (ai && ai.overrides) || {};
    var ctxBasic = (ai && ai.ctx && ai.ctx.basic) || {};
    var hasBfOverride = basicOverride && basicOverride.body_fat_pct !== undefined && basicOverride.body_fat_pct !== null
      || (o.body_fat_pct !== undefined && o.body_fat_pct !== null && o.body_fat_pct !== '');
    var bf = b.body_fat_pct;
    if (!hasBfOverride && ctxBasic.body_fat_ignored && ctxBasic.body_fat_raw != null) bf = ctxBasic.body_fat_raw;
    var bfNum = (bf === undefined || bf === null || bf === '') ? null : Number(bf);
    var validBf = bfNum !== null && isFinite(bfNum) && bfNum >= 3 && bfNum <= 60;
    var ignored = bfNum !== null && isFinite(bfNum) && !validBf;
    var gender = b.gender;
    var age = Number(b.age);
    var height = Number(b.height_cm);
    var weight = Number(b.weight_kg);
    if (!(gender === '男' || gender === '女') || !isFinite(age) || !isFinite(height) || !isFinite(weight)) return null;
    var kcal;
    var formula;
    if (validBf) {
      var lbm = weight * (1 - bfNum / 100);
      kcal = 370 + 21.6 * lbm;
      formula = 'katch_mcardle';
    } else {
      kcal = gender === '男'
        ? 10 * weight + 6.25 * height - 5 * age + 5
        : 10 * weight + 6.25 * height - 5 * age - 161;
      formula = 'mifflin';
    }
    return {
      kcal: Math.round(kcal * 10) / 10,
      formula: formula,
      ignored: ignored,
      bfProvided: bfNum !== null && isFinite(bfNum)
    };
  }

  function goalAiFormulaLabel(formula) {
    return formula === 'katch_mcardle' ? 'Katch-McArdle' : 'Mifflin-St Jeor';
  }

  function goalAiBmrNoteHtml(info) {
    if (!info) return '';
    if (info.ignored) return '体脂率异常已忽略，基础代谢改用 Mifflin-St Jeor 公式';
    if (!info.bfProvided) return '未提供体脂率，基础代谢按 Mifflin-St Jeor 公式计算';
    return '基础代谢按 Katch-McArdle 公式计算';
  }

  function goalAiLoadingHtml(title, desc) {
    return '<div class="diet-goal-ai-loading">' +
      '<span class="diet-goal-ai-spinner" aria-hidden="true"></span>' +
      '<div class="diet-goal-ai-loading-title">' + esc(title) + '</div>' +
      '<div class="diet-goal-ai-loading-desc">' + esc(desc) + '</div>' +
      '</div>';
  }

  function goalAiGoalTypeHtml(ai) {
    var bmi = goalAiBmi(ai);
    var loseDisabled = bmi !== null && bmi < 18.5;
    var missing = goalAiMissing(ai);
    var html = '<div class="diet-goal-ai-title">选择目标类型</div>';
    if (ai.notice) html += '<div class="diet-goal-ai-warn">' + esc(ai.notice) + '</div>';
    if (bmi !== null) {
      html += '<div class="diet-goal-ai-bmi' + (loseDisabled ? ' is-low' : '') + '">当前 BMI <strong>' + fmtTrim(bmi) + '</strong>' +
        (loseDisabled ? '，偏低，不建议减脂' : '') + '</div>';
    }
    html += '<div class="diet-goal-ai-options">';
    Object.keys(GOAL_AI_LABELS).forEach(function (key) {
      var disabled = (key === 'mild_lose' || key === 'standard_lose') && loseDisabled;
      html += '<button type="button" class="diet-goal-ai-option' + (ai.goal_type === key ? ' is-active' : '') + '"' +
        ' data-ga-action="pick-goal" data-value="' + key + '"' + (disabled ? ' disabled' : '') + '>' +
        '<span class="diet-goal-ai-option-name">' + GOAL_AI_LABELS[key] + '</span>' +
        '<span class="diet-goal-ai-option-desc">' + (disabled ? 'BMI 偏低，不建议减脂' : GOAL_AI_DESCS[key]) + '</span>' +
        '</button>';
    });
    html += '</div>';
    if (missing.length) {
      html += '<div class="diet-goal-ai-note">基础资料缺少：' + esc(missing.map(function (m) { return m.label; }).join('、')) + '，下一步补充</div>';
    }
    html += '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn btn-primary" data-ga-action="goal-next"' + (ai.goal_type ? '' : ' disabled') + '>下一步</button>' +
      '</div>';
    return html;
  }

  function goalAiBasicsHtml(ai) {
    var missing = (ai.ctx && ai.ctx.basic && ai.ctx.basic.missing) || [];
    var html = '<div class="diet-goal-ai-title">补充基础资料</div>' +
      '<div class="diet-goal-ai-desc">用于计算基础代谢，本次填写仅用于本次推荐。</div>' +
      '<form id="dietGoalAiBasicsForm" class="diet-goal-ai-form" autocomplete="off">' +
      '<div class="diet-goal-ai-grid2">';
    missing.forEach(function (item) {
      var value = (ai.overrides && ai.overrides[item.key] != null) ? ai.overrides[item.key] : '';
      html += '<label class="diet-goal-ai-field"><span>' + esc(item.label) + (item.unit ? '（' + esc(item.unit) + '）' : '') + ' *</span>';
      if (item.kind === 'select') {
        html += '<select class="select" name="' + esc(item.key) + '">' +
          '<option value="">请选择</option>' +
          (item.options || []).map(function (opt) {
            return '<option value="' + esc(opt) + '"' + (String(value) === String(opt) ? ' selected' : '') + '>' + esc(opt) + '</option>';
          }).join('') +
          '</select>';
      } else {
        html += '<input class="input" name="' + esc(item.key) + '" type="number" inputmode="decimal" min="' + esc(item.min) + '" max="' + esc(item.max) + '" step="1" value="' + esc(value) + '" required>';
      }
      html += '</label>';
    });
    html += '</div>' +
      '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn" data-ga-action="back" data-to="goal_type">上一步</button>' +
      '<button type="submit" class="btn btn-primary">确认</button>' +
      '</div></form>';
    return html;
  }

  function goalAiStepsHtml(ai) {
    var bmr = goalAiBmrInfo(ai);
    var html = '';
    if (bmr) {
      html += '<div class="diet-goal-ai-card">' +
        '<div class="diet-goal-ai-card-row"><span>基础代谢 BMR</span>' +
        '<strong>' + esc(fmtTrim(bmr.kcal)) + ' <em>kcal</em></strong></div>' +
        '<div class="diet-goal-ai-card-sub">公式：' + goalAiFormulaLabel(bmr.formula) + ' · ' + esc(goalAiBmrNoteHtml(bmr)) + '</div>' +
        '</div>';
    }
    html += '<div class="diet-goal-ai-title">你的日均步数是多少？</div>' +
      '<div class="diet-goal-ai-desc">选填；留空将按默认档 1.20 估算，并在结果中标注「步数按默认档估算」。</div>' +
      '<form id="dietGoalAiStepsForm" class="diet-goal-ai-form" autocomplete="off">' +
      '<label class="diet-goal-ai-field"><span>日均步数（步）</span>' +
      '<input class="input" name="steps" type="number" inputmode="numeric" min="0" max="100000" step="1" value="' + esc(ai.steps != null ? ai.steps : '') + '" placeholder="如 8000"></label>' +
      '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn" data-ga-action="back" data-to="goal_type">上一步</button>' +
      '<button type="button" class="btn" data-ga-action="steps-skip">跳过</button>' +
      '<button type="submit" class="btn btn-primary">下一步</button>' +
      '</div></form>';
    return html;
  }

  function goalAiExerciseHtml(ai) {
    var html = '<div class="diet-goal-ai-title">是否有运动习惯？</div>' +
      '<div class="diet-goal-ai-desc">选择后会自动读取近 30 天运动记录（仅用于计算活动系数）。</div>' +
      '<div class="diet-goal-ai-options is-two">';
    ['A', 'B', 'C', 'D'].forEach(function (mode) {
      html += '<button type="button" class="diet-goal-ai-option' + (ai.exercise_mode === mode ? ' is-active' : '') + '"' +
        ' data-ga-action="pick-exercise" data-value="' + mode + '">' +
        '<span class="diet-goal-ai-option-name">' + mode + ' · ' + EXERCISE_MODE_LABELS[mode] + '</span>' +
        '<span class="diet-goal-ai-option-desc">' + EXERCISE_MODE_DESCS[mode] + '</span>' +
        '</button>';
    });
    html += '</div>' +
      '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn" data-ga-action="back" data-to="steps">上一步</button>' +
      '<button type="button" class="btn btn-primary" data-ga-action="exercise-next"' + (ai.exercise_mode ? '' : ' disabled') + '>下一步</button>' +
      '</div>';
    return html;
  }

  function goalAiManualStatsHtml(ai) {
    var html = '<div class="diet-goal-ai-title">手动填写运动情况</div>' +
      '<div class="diet-goal-ai-desc">近 30 天没有查到对应运动记录，请填写每周次数与平均每次时长，按同一套规则计算活动系数。</div>' +
      '<form id="dietGoalAiManualForm" class="diet-goal-ai-form" autocomplete="off">';
    var labels = { strength: '力量训练（无氧）', aerobic: '有氧训练（舞蹈 / 游泳）' };
    (ai.manualTypes || []).forEach(function (type) {
      html += '<div class="diet-goal-ai-stat-box"><div class="diet-goal-ai-subtitle">' + labels[type] + '</div>' +
        '<div class="diet-goal-ai-grid2">' +
        '<label class="diet-goal-ai-field"><span>每周次数 *</span>' +
        '<input class="input" name="' + type + '_freq" type="number" inputmode="decimal" min="0" max="14" step="0.1" placeholder="如 3" required></label>' +
        '<label class="diet-goal-ai-field"><span>平均每次（分钟）*</span>' +
        '<input class="input" name="' + type + '_min" type="number" inputmode="numeric" min="0" max="600" step="1" placeholder="如 60" required></label>' +
        '</div></div>';
    });
    html += '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn" data-ga-action="back" data-to="exercise">上一步</button>' +
      '<button type="submit" class="btn btn-primary">确认</button>' +
      '</div></form>';
    return html;
  }

  function goalAiConfirmHtml(ai) {
    var b = goalAiBasicView(ai);
    var bmr = goalAiBmrInfo(ai);
    var mode = ai.exercise_mode;
    var useStrength = mode === 'B' || mode === 'C';
    var useAerobic = mode === 'A' || mode === 'C';
    var ctxBasic = (ai.ctx && ai.ctx.basic) || {};
    var bfPlaceholder = ctxBasic.body_fat_ignored && ctxBasic.body_fat_raw != null
      ? ('原记录 ' + fmtTrim(ctxBasic.body_fat_raw) + '% 异常，忽略')
      : '选填，如 22';
    var html = '<div class="diet-goal-ai-title">确认基础与运动数据</div>' +
      '<div class="diet-goal-ai-desc">' + esc(b.gender || '—') + ' · ' + esc(b.age || '—') + ' 岁 · 身高 ' + esc(fmtTrim(b.height_cm)) + ' cm，体重与体脂率可修改。</div>' +
      '<form id="dietGoalAiConfirmForm" class="diet-goal-ai-form" autocomplete="off">' +
      '<div class="diet-goal-ai-grid2">' +
      '<label class="diet-goal-ai-field"><span>体重（kg）*</span>' +
      '<input class="input" name="weight_kg" type="number" inputmode="decimal" min="20" max="300" step="0.1" value="' + esc(b.weight_kg != null ? b.weight_kg : '') + '" required></label>' +
      '<label class="diet-goal-ai-field"><span>体脂率（%）</span>' +
      '<input class="input" name="body_fat_pct" type="number" inputmode="decimal" min="0" max="100" step="0.1" value="' + esc(b.body_fat_pct != null ? b.body_fat_pct : '') + '" placeholder="' + esc(bfPlaceholder) + '"></label>' +
      '</div>';
    html += '<div class="diet-goal-ai-card"><div class="diet-goal-ai-card-row"><span>基础代谢 BMR</span>' +
      '<strong><span id="dietGoalAiConfirmBmrValue">' + (bmr ? esc(fmtTrim(bmr.kcal)) : '—') + '</span> <em>kcal</em></strong></div>' +
      '<div class="diet-goal-ai-card-sub" id="dietGoalAiConfirmBmrNote">' + esc(bmr ? ('公式：' + goalAiFormulaLabel(bmr.formula) + ' · ' + goalAiBmrNoteHtml(bmr)) : '') + '</div></div>';
    html += '<div class="diet-goal-ai-subtitle">近 30 天运动统计（可修改）</div>';
    if (useStrength) {
      var sf = ai.stats && ai.stats.strength ? ai.stats.strength.freq : 0;
      var sm = ai.stats && ai.stats.strength ? ai.stats.strength.min : 0;
      html += '<div class="diet-goal-ai-stat-box"><div class="diet-goal-ai-subtitle">力量训练（无氧）</div>' +
        '<div class="diet-goal-ai-grid2">' +
        '<label class="diet-goal-ai-field"><span>每周次数</span><input class="input" name="strength_freq" type="number" inputmode="decimal" min="0" max="14" step="0.1" value="' + esc(sf) + '"></label>' +
        '<label class="diet-goal-ai-field"><span>平均每次（分钟）</span><input class="input" name="strength_min" type="number" inputmode="numeric" min="0" max="600" step="1" value="' + esc(sm) + '"></label>' +
        '</div></div>';
    }
    if (useAerobic) {
      var af = ai.stats && ai.stats.aerobic ? ai.stats.aerobic.freq : 0;
      var am = ai.stats && ai.stats.aerobic ? ai.stats.aerobic.min : 0;
      html += '<div class="diet-goal-ai-stat-box"><div class="diet-goal-ai-subtitle">有氧训练（舞蹈 / 游泳）</div>' +
        '<div class="diet-goal-ai-grid2">' +
        '<label class="diet-goal-ai-field"><span>每周次数</span><input class="input" name="aerobic_freq" type="number" inputmode="decimal" min="0" max="14" step="0.1" value="' + esc(af) + '"></label>' +
        '<label class="diet-goal-ai-field"><span>平均每次（分钟）</span><input class="input" name="aerobic_min" type="number" inputmode="numeric" min="0" max="600" step="1" value="' + esc(am) + '"></label>' +
        '</div></div>';
    }
    html += '<label class="diet-goal-ai-field"><span>每周训练天数（1~7 天）*</span>' +
      '<input class="input" name="training_days" type="number" inputmode="numeric" min="1" max="7" step="1" value="' + esc(ai.training_days != null ? ai.training_days : 1) + '" required></label>' +
      '<div class="diet-goal-ai-note">训练天数用于估算每周平均摄入，默认按近 30 天去重日期自动统计，可手动调整。</div>' +
      '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn" data-ga-action="back" data-to="exercise">上一步</button>' +
      '<button type="submit" class="btn btn-primary">生成推荐</button>' +
      '</div></form>';
    return html;
  }

  function goalAiTargetHtml(title, sub, obj, highlight) {
    return '<div class="diet-goal-ai-target' + (highlight ? ' is-active' : '') + '">' +
      '<div class="diet-goal-ai-target-head"><strong>' + esc(title) + '</strong><span>' + esc(sub || '') + '</span></div>' +
      goalMetricGridHtml(obj) +
      '</div>';
  }

  function goalAiResultHtml(ai) {
    var r = ai.result || {};
    var meta = r.meta || {};
    var sourceLabel = r.pal_source === 'llm' ? 'AI 微调' : (r.pal_fallback ? '规则兜底' : '规则计算');
    if (r.pal_estimated) sourceLabel += ' · 步数估算';
    var html = '<div class="diet-goal-ai-title">' + esc(r.goal_type_label || GOAL_AI_LABELS[r.goal_type] || '') + '推荐结果</div>';
    if (r.pal_fallback) {
      html += '<div class="diet-goal-ai-warn diet-goal-ai-fallback">' +
        '<span>活动系数由规则估算（AI 估算异常已兜底）</span>' +
        '<button type="button" class="btn btn-sm diet-goal-ai-retry" data-ga-action="retry-ai"' + (ai.retrying ? ' disabled' : '') + '>' +
        (ai.retrying ? '重试中…' : '重试 AI 估算') + '</button>' +
        '</div>';
    }
    html += '<div class="diet-goal-ai-card">' +
      '<div class="diet-goal-ai-metrics">' +
      '<div><span>基础代谢 BMR</span><strong>' + esc(fmtTrim(r.bmr_kcal)) + '</strong><em>' + goalAiFormulaLabel(r.bmr_formula) + '</em></div>' +
      '<div><span>活动系数 PAL</span><strong>' + esc(fmt2(r.pal)) + '</strong><em>' + esc(sourceLabel) + '</em></div>' +
      '<div><span>每日消耗 TDEE</span><strong>' + esc(fmtTrim(r.tdee_kcal)) + '</strong><em>kcal</em></div>' +
      '<div><span>每周平均摄入</span><strong>' + esc(fmtTrim(r.weekly_avg_kcal)) + '</strong><em>kcal</em></div>' +
      '</div>';
    var pd = r.pal_detail || {};
    var palDetailText = 'PAL：步数基准 ' + fmt2(pd.steps_base) + ' + 力量加成 ' + fmt2(pd.strength_bonus) + ' + 有氧加成 ' + fmt2(pd.aerobic_bonus);
    if (meta.exercise_mode === 'D') palDetailText = 'PAL：步数基准 ' + fmt2(pd.steps_base) + '（无运动习惯，不加运动分）';
    html += '<div class="diet-goal-ai-card-sub">' + esc(palDetailText) + '</div>';
    if (r.pal_source === 'llm' && r.pal_reason) {
      html += '<div class="diet-goal-ai-card-sub">AI 微调理由：' + esc(r.pal_reason) + '</div>';
    }
    html += '</div>';

    if (r.is_split && r.rest) {
      html += '<div class="diet-goal-ai-targets">' +
        goalAiTargetHtml('训练日', '每周 ' + r.training_days + ' 天', r.training, false) +
        goalAiTargetHtml('休息日', '默认生效', r.rest, true) +
        '</div>' +
        '<div class="diet-goal-ai-note">训练日与休息日蛋白质、脂肪相同，仅热量与碳水不同；采纳后默认按休息日计算，可在目标卡随时切换。</div>';
    } else {
      html += goalAiTargetHtml('每日目标', '不区分训练日/休息日', r.training, true);
    }

    var adj = r.adjustments || [];
    if (adj.length) {
      html += '<div class="diet-goal-ai-adjust"><div class="diet-goal-ai-subtitle">推荐依据与调整说明</div><ul>' +
        adj.map(function (a) { return '<li>' + esc(a) + '</li>'; }).join('') +
        '</ul></div>';
    }
    html += '<div class="diet-goal-ai-actions">' +
      '<button type="button" class="btn btn-primary" data-ga-action="apply-goal"' + (ai.applying ? ' disabled' : '') + '>' +
      (ai.applying ? '保存中…' : '确认采纳') + '</button>' +
      '</div>';
    return html;
  }

  function goalAiStepHtml(ai) {
    if (!ai) return '';
    switch (ai.step) {
      case 'loading_context':
        return goalAiLoadingHtml('正在获取数据中…', '读取基础资料与身体数据');
      case 'loading_records':
        return goalAiLoadingHtml('正在获取运动记录…', '统计近 30 天力量与有氧运动');
      case 'loading_preview':
        return goalAiLoadingHtml('正在计算推荐目标…', '按公式计算 BMR、PAL、TDEE 与营养素');
      case 'goal_type': return goalAiGoalTypeHtml(ai);
      case 'basics': return goalAiBasicsHtml(ai);
      case 'steps': return goalAiStepsHtml(ai);
      case 'exercise': return goalAiExerciseHtml(ai);
      case 'manual_stats': return goalAiManualStatsHtml(ai);
      case 'confirm': return goalAiConfirmHtml(ai);
      case 'result': return goalAiResultHtml(ai);
      case 'error':
        return '<div class="diet-goal-ai-title">无法生成目标</div>' +
          '<div class="diet-goal-ai-warn">' + esc(ai.error || '计算失败，请稍后重试') + '</div>' +
          '<div class="diet-goal-ai-actions">' +
          '<button type="button" class="btn btn-primary" data-ga-action="ai-back">返回修改</button>' +
          '</div>';
      default:
        return '';
    }
  }

  function renderGoalAi() {
    var body = $('dietGoalAiBody');
    if (!body) return;
    if (!state.goalAi) { body.innerHTML = ''; return; }
    body.innerHTML = goalAiStepHtml(state.goalAi);
  }

  function goalAiRequestBody(ai) {
    var body = {
      goal_type: ai.goal_type,
      exercise_mode: ai.exercise_mode || 'D',
      steps: ai.steps == null ? null : ai.steps,
      llm_enhance: true
    };
    var o = ai.overrides || {};
    ['gender', 'age', 'height_cm', 'weight_kg', 'body_fat_pct'].forEach(function (k) {
      if (o[k] !== undefined && o[k] !== null && o[k] !== '') body[k] = o[k];
    });
    if (body.exercise_mode !== 'D') {
      body.strength_freq = ai.stats && ai.stats.strength ? Number(ai.stats.strength.freq || 0) : 0;
      body.strength_min = ai.stats && ai.stats.strength ? Number(ai.stats.strength.min || 0) : 0;
      body.aerobic_freq = ai.stats && ai.stats.aerobic ? Number(ai.stats.aerobic.freq || 0) : 0;
      body.aerobic_min = ai.stats && ai.stats.aerobic ? Number(ai.stats.aerobic.min || 0) : 0;
      body.training_days = ai.training_days || 1;
    }
    return body;
  }

  async function startGoalAi() {
    var seq = ++state.goalAiSeq;
    state.goalAi = {
      seq: seq,
      step: 'loading_context',
      ctx: null,
      overrides: {},
      goal_type: '',
      steps: null,
      exercise_mode: '',
      stats: { strength: { freq: 0, min: 0 }, aerobic: { freq: 0, min: 0 } },
      training_days: null,
      manualTypes: [],
      result: null,
      retrying: false,
      applying: false,
      notice: '',
      error: '',
      prevStep: 'goal_type'
    };
    setGoalStep('ai');
    renderGoalAi();
    try {
      var ctx = await App.api('/api/diet/goal/ai/context');
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.ctx = ctx;
      state.goalAi.step = 'goal_type';
      renderGoalAi();
    } catch (err) {
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.error = err.message || '获取数据失败';
      state.goalAi.prevStep = 'goal_type';
      state.goalAi.step = 'error';
      renderGoalAi();
    }
  }

  async function runGoalPreview() {
    if (!state.goalAi) return;
    var ai = state.goalAi;
    var seq = ai.seq;
    ai.error = '';
    ai.step = 'loading_preview';
    renderGoalAi();
    try {
      var res = await App.api('/api/diet/goal/ai/preview', { method: 'POST', body: goalAiRequestBody(ai) });
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.result = res;
      state.goalAi.step = 'result';
      renderGoalAi();
    } catch (err) {
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.error = err.message || '生成失败，请稍后重试';
      state.goalAi.prevStep = ai.exercise_mode === 'D' ? 'steps' : 'confirm';
      state.goalAi.step = 'error';
      renderGoalAi();
    }
  }

  async function retryGoalAiPal() {
    if (!state.goalAi || state.goalAi.retrying || !state.goalAi.result) return;
    var ai = state.goalAi;
    var seq = ai.seq;
    ai.retrying = true;
    var btn = document.querySelector('#dietGoalAiBody [data-ga-action="retry-ai"]');
    if (btn) { btn.disabled = true; btn.textContent = '重试中…'; }
    try {
      var res = await App.api('/api/diet/goal/ai/preview', { method: 'POST', body: goalAiRequestBody(ai) });
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.result = res;
    } catch (err) {
      if (state.goalAi && state.goalAi.seq === seq) App.toast(err.message || 'AI 重试失败，仍使用规则值', true);
    } finally {
      if (state.goalAi && state.goalAi.seq === seq) {
        state.goalAi.retrying = false;
        renderGoalAi();
      }
    }
  }

  async function applyGoalAi() {
    if (!state.goalAi || !state.goalAi.result || state.goalAi.applying) return;
    var ai = state.goalAi;
    var seq = ai.seq;
    ai.applying = true;
    renderGoalAi();
    try {
      var saved = await App.api('/api/diet/goal/ai/apply', { method: 'POST', body: goalAiRequestBody(ai) });
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi = null;
      state.goal = saved;
      App.closeModal('dietGoalModal');
      App.toast('每日目标已更新');
      await loadDaily();
    } catch (err) {
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.applying = false;
      renderGoalAi();
      App.toast(err.message || '保存失败', true);
    }
  }

  function openGoalAiStep(nextStep) {
    if (!state.goalAi) return;
    state.goalAi.step = nextStep;
    renderGoalAi();
  }

  function startExerciseFlow() {
    var ai = state.goalAi;
    if (!ai || !ai.exercise_mode) return;
    if (ai.exercise_mode === 'D') {
      ai.stats = { strength: { freq: 0, min: 0 }, aerobic: { freq: 0, min: 0 } };
      ai.training_days = 0;
      ai.manualTypes = [];
      runGoalPreview();
      return;
    }
    var act = (ai.ctx && ai.ctx.activity) || {};
    var s = act.strength || {};
    var a = act.aerobic || {};
    var useStrength = ai.exercise_mode === 'B' || ai.exercise_mode === 'C';
    var useAerobic = ai.exercise_mode === 'A' || ai.exercise_mode === 'C';
    ai.stats = {
      strength: { freq: useStrength ? Number(s.freq || 0) : 0, min: useStrength ? Number(s.minutes || 0) : 0 },
      aerobic: { freq: useAerobic ? Number(a.freq || 0) : 0, min: useAerobic ? Number(a.minutes || 0) : 0 }
    };
    var manual = [];
    if (useStrength && Number(s.record_count || 0) === 0) manual.push('strength');
    if (useAerobic && Number(a.record_count || 0) === 0) manual.push('aerobic');
    ai.manualTypes = manual;
    var td = Number(act.training_days || 0);
    ai.training_days = (td >= 1 && td <= 7) ? Math.round(td) : 1;
    var seq = ai.seq;
    ai.step = 'loading_records';
    renderGoalAi();
    setTimeout(function () {
      if (!state.goalAi || state.goalAi.seq !== seq) return;
      state.goalAi.step = manual.length ? 'manual_stats' : 'confirm';
      renderGoalAi();
    }, 0);
  }

  function submitBasicsForm(form) {
    var ai = state.goalAi;
    if (!ai) return;
    var missing = (ai.ctx && ai.ctx.basic && ai.ctx.basic.missing) || [];
    var next = Object.assign({}, ai.overrides || {});
    for (var i = 0; i < missing.length; i++) {
      var item = missing[i];
      var el = form.elements[item.key];
      if (!el) continue;
      var raw = String(el.value || '').trim();
      if (item.kind === 'select') {
        if (!raw) { App.toast('请选择' + item.label, true); return; }
        next[item.key] = raw;
      } else {
        if (!raw) { App.toast('请填写' + item.label, true); return; }
        var num = Number(raw);
        if (!isFinite(num) || num < item.min || num > item.max) {
          App.toast(item.label + '需在 ' + item.min + '~' + item.max + (item.unit || '') + ' 之间', true);
          return;
        }
        next[item.key] = item.key === 'age' ? Math.round(num) : num;
      }
    }
    ai.overrides = next;
    var bmi = goalAiBmi(ai);
    if (bmi !== null && bmi < 18.5 && (ai.goal_type === 'mild_lose' || ai.goal_type === 'standard_lose')) {
      ai.goal_type = '';
      ai.notice = 'BMI 偏低（' + fmtTrim(bmi) + '），不建议减脂，请选择维持或增重';
      ai.step = 'goal_type';
      renderGoalAi();
      return;
    }
    ai.notice = '';
    ai.step = 'steps';
    renderGoalAi();
  }

  function submitStepsForm(form, skip) {
    var ai = state.goalAi;
    if (!ai) return;
    if (skip) {
      ai.steps = null;
    } else {
      var raw = String(form.elements.steps.value || '').trim();
      if (raw === '') {
        ai.steps = null;
      } else {
        var n = Number(raw);
        if (!isFinite(n) || Math.floor(n) !== n || n < 0 || n > 100000) {
          App.toast('日均步数需在 0~100000 之间的整数', true);
          return;
        }
        ai.steps = n;
      }
    }
    ai.step = 'exercise';
    renderGoalAi();
  }

  function submitManualStatsForm(form) {
    var ai = state.goalAi;
    if (!ai) return;
    var labels = { strength: '力量训练', aerobic: '有氧训练' };
    var next = {
      strength: Object.assign({}, ai.stats && ai.stats.strength || { freq: 0, min: 0 }),
      aerobic: Object.assign({}, ai.stats && ai.stats.aerobic || { freq: 0, min: 0 })
    };
    for (var i = 0; i < (ai.manualTypes || []).length; i++) {
      var type = ai.manualTypes[i];
      var freq = numOrNull(form.elements[type + '_freq'].value);
      var min = numOrNull(form.elements[type + '_min'].value);
      if (freq == null || min == null) {
        App.toast('请填写完整的' + labels[type] + '每周次数与平均时长', true);
        return;
      }
      if (freq < 0 || freq > 14) { App.toast(labels[type] + '每周次数需在 0~14 之间', true); return; }
      if (min < 0 || min > 600) { App.toast(labels[type] + '平均每次时长需在 0~600 分钟之间', true); return; }
      if (freq > 0 && min <= 0) { App.toast('请填写' + labels[type] + '平均每次运动时长', true); return; }
      next[type] = { freq: freq, min: min };
    }
    ai.stats = next;
    ai.step = 'confirm';
    renderGoalAi();
  }

  function updateConfirmBmr() {
    var form = $('dietGoalAiConfirmForm');
    if (!form || !state.goalAi) return;
    var ai = state.goalAi;
    var w = numOrNull(form.elements.weight_kg.value);
    var bfRaw = String(form.elements.body_fat_pct.value || '').trim();
    var override = {};
    if (w != null && w >= 20 && w <= 300) override.weight_kg = w;
    if (bfRaw !== '') {
      var bf = numOrNull(bfRaw);
      if (bf != null) override.body_fat_pct = bf;
    }
    var info = goalAiBmrInfo(ai, override);
    var valEl = $('dietGoalAiConfirmBmrValue');
    var noteEl = $('dietGoalAiConfirmBmrNote');
    if (valEl) valEl.textContent = info ? fmtTrim(info.kcal) : '—';
    if (noteEl) noteEl.textContent = info ? ('公式：' + goalAiFormulaLabel(info.formula) + ' · ' + goalAiBmrNoteHtml(info)) : '';
  }

  function submitConfirmForm(form) {
    var ai = state.goalAi;
    if (!ai) return;
    var w = numOrNull(form.elements.weight_kg.value);
    if (w == null || w < 20 || w > 300) {
      App.toast('体重需在 20~300 kg 之间', true);
      return;
    }
    var bfRaw = String(form.elements.body_fat_pct.value || '').trim();
    var bf = null;
    if (bfRaw !== '') {
      bf = numOrNull(bfRaw);
      if (bf == null || bf < 0 || bf > 100) {
        App.toast('体脂率需在 0~100 之间', true);
        return;
      }
    }
    var mode = ai.exercise_mode;
    var nextStats = {
      strength: { freq: 0, min: 0 },
      aerobic: { freq: 0, min: 0 }
    };
    var labels = { strength: '力量训练', aerobic: '有氧训练' };
    var need = [];
    if (mode === 'B' || mode === 'C') need.push('strength');
    if (mode === 'A' || mode === 'C') need.push('aerobic');
    for (var i = 0; i < need.length; i++) {
      var type = need[i];
      var freq = numOrNull(form.elements[type + '_freq'] ? form.elements[type + '_freq'].value : '0');
      var min = numOrNull(form.elements[type + '_min'] ? form.elements[type + '_min'].value : '0');
      if (freq == null) freq = 0;
      if (min == null) min = 0;
      if (freq < 0 || freq > 14) { App.toast(labels[type] + '每周次数需在 0~14 之间', true); return; }
      if (min < 0 || min > 600) { App.toast(labels[type] + '平均每次时长需在 0~600 分钟之间', true); return; }
      if (freq > 0 && min <= 0) { App.toast('请填写' + labels[type] + '平均每次运动时长', true); return; }
      nextStats[type] = { freq: freq, min: min };
    }
    var td = numOrNull(form.elements.training_days.value);
    if (td == null || Math.floor(td) !== td || td < 1 || td > 7) {
      App.toast('每周训练天数需为 1~7 的整数', true);
      return;
    }
    ai.overrides = ai.overrides || {};
    ai.overrides.weight_kg = w;
    if (bfRaw !== '') ai.overrides.body_fat_pct = bf;
    else delete ai.overrides.body_fat_pct;
    ai.stats = nextStats;
    ai.training_days = td;
    runGoalPreview();
  }

  function onGoalAiClick(e) {
    var btn = e.target.closest('[data-ga-action]');
    if (!btn || btn.disabled || !state.goalAi) return;
    var action = btn.dataset.gaAction;
    var ai = state.goalAi;
    if (action === 'pick-goal') {
      ai.goal_type = btn.dataset.value;
      ai.notice = '';
      renderGoalAi();
    } else if (action === 'goal-next') {
      if (!ai.goal_type) return;
      ai.step = goalAiMissing(ai).length ? 'basics' : 'steps';
      renderGoalAi();
    } else if (action === 'back') {
      ai.step = btn.dataset.to || 'goal_type';
      ai.notice = '';
      renderGoalAi();
    } else if (action === 'ai-back') {
      ai.step = ai.prevStep || 'goal_type';
      ai.error = '';
      renderGoalAi();
    } else if (action === 'steps-skip') {
      ai.steps = null;
      ai.step = 'exercise';
      renderGoalAi();
    } else if (action === 'pick-exercise') {
      ai.exercise_mode = btn.dataset.value;
      renderGoalAi();
    } else if (action === 'exercise-next') {
      startExerciseFlow();
    } else if (action === 'apply-goal') {
      applyGoalAi();
    } else if (action === 'retry-ai') {
      retryGoalAiPal();
    }
  }

  function onGoalAiSubmit(e) {
    var form = e.target;
    if (!form || !form.id) return;
    if (form.id === 'dietGoalAiBasicsForm') {
      e.preventDefault();
      submitBasicsForm(form);
    } else if (form.id === 'dietGoalAiStepsForm') {
      e.preventDefault();
      submitStepsForm(form, false);
    } else if (form.id === 'dietGoalAiManualForm') {
      e.preventDefault();
      submitManualStatsForm(form);
    } else if (form.id === 'dietGoalAiConfirmForm') {
      e.preventDefault();
      submitConfirmForm(form);
    }
  }

  function goalMetricGridHtml(obj) {
    return '<div class="diet-goal-grid">' +
      '<div><span>每日热量</span><strong>' + fmtInt(obj.target_kcal) + '</strong><em>kcal</em></div>' +
      '<div><span>蛋白质</span><strong>' + fmtTrim(obj.protein_g) + '</strong><em>g</em></div>' +
      '<div><span>脂肪</span><strong>' + fmtTrim(obj.fat_g) + '</strong><em>g</em></div>' +
      '<div><span>碳水</span><strong>' + fmtTrim(obj.carb_g) + '</strong><em>g</em></div>' +
      '</div>';
  }

  function goalCurrentHtml(goal) {
    var eff = goal && goal.effective;
    var saved = goal && goal.saved;
    if (!eff) {
      return '<div class="diet-goal-current-card is-empty">' +
        '<div class="diet-goal-current-empty-title">还没有设置每日目标</div>' +
        '<div class="diet-goal-current-empty-desc">设定后，每天会自动统计已摄入与剩余额度</div>' +
        '</div>';
    }
    var split = !!(goal.is_split && saved && saved.training && saved.rest);
    var curDay = goal.day_type || 'rest';
    var tagText = '手动设置';
    if (saved && saved.mode === 'auto') {
      tagText = 'AI 推荐' + (saved.goal_type_label ? ' · ' + saved.goal_type_label : '');
    }
    var html = '<div class="diet-goal-current-card">' +
      '<div class="diet-goal-current-head">' +
      '<span class="diet-goal-current-title">当前生效目标</span>' +
      '<span class="diet-goal-tag">' + esc(tagText) + '</span>' +
      '</div>';
    if (split) {
      html += '<div class="diet-goal-day-switch" role="group" aria-label="切换训练日与休息日标准">' +
        '<button type="button" class="diet-goal-day-btn' + (curDay === 'training' ? ' is-active' : '') + '" data-goal-day="training" aria-pressed="' + (curDay === 'training') + '">训练日</button>' +
        '<button type="button" class="diet-goal-day-btn' + (curDay === 'rest' ? ' is-active' : '') + '" data-goal-day="rest" aria-pressed="' + (curDay === 'rest') + '">休息日</button>' +
        '</div>' +
        '<div class="diet-goal-day-hint">当前按' + (curDay === 'rest' ? '休息日' : '训练日') + '标准计算，可随时切换</div>';
    }
    html += goalMetricGridHtml(eff);
    if (split && saved) {
      var other = curDay === 'training' ? saved.rest : saved.training;
      var otherLabel = curDay === 'training' ? '休息日' : '训练日';
      if (other) html += '<div class="diet-goal-other">另一套（' + otherLabel + '）：' + fmtInt(other.target_kcal) + ' kcal</div>';
    }
    if (saved && saved.mode === 'auto' && saved.meta && saved.meta.bmr != null) {
      var m = saved.meta;
      html += '<div class="diet-goal-meta">BMR ' + fmtTrim(m.bmr) + ' kcal · PAL ' + fmt2(m.pal) + ' · TDEE ' + fmtTrim(m.tdee) + ' kcal' +
        (m.pal_estimated ? ' · 步数估算' : '') + '</div>';
    }
    html += '</div>';
    return html;
  }

  function setGoalStep(step) {
    state.goalStep = step;
    $('dietGoalStepCurrent').hidden = step !== 'current';
    $('dietGoalAiStep').hidden = step !== 'ai';
    $('dietGoalManualForm').hidden = step !== 'manual';
  }

  function closeGoalModal() {
    state.goalAiSeq++;
    state.goalAi = null;
    state.goalSwitchSeq++;
    App.closeModal('dietGoalModal');
  }

  async function openGoal() {
    try {
      var goal = await App.api('/api/diet/goal');
      state.goal = goal;
      $('dietGoalCurrent').innerHTML = goalCurrentHtml(goal);
      setGoalStep('current');
      App.openModal('dietGoalModal');
    } catch (err) {
      App.toast(err.message || '加载目标失败', true);
    }
  }

  async function switchGoalDay(dayType) {
    if (!state.goal || !state.goal.is_split || state.goal.day_type === dayType) return;
    var seq = ++state.goalSwitchSeq;
    var buttons = $('dietGoalCurrent').querySelectorAll('[data-goal-day]');
    for (var i = 0; i < buttons.length; i++) buttons[i].disabled = true;
    try {
      var updated = await App.api('/api/diet/goal/day-type', { method: 'PUT', body: { day_type: dayType } });
      if (seq !== state.goalSwitchSeq) return;
      state.goal = updated;
      $('dietGoalCurrent').innerHTML = goalCurrentHtml(updated);
      await loadDaily(true);
      if (seq !== state.goalSwitchSeq) return;
      App.toast(dayType === 'training' ? '已切换为训练日标准' : '已切换为休息日标准');
    } catch (err) {
      if (seq !== state.goalSwitchSeq) return;
      App.toast(err.message || '切换失败', true);
      $('dietGoalCurrent').innerHTML = goalCurrentHtml(state.goal);
    }
  }

  function enterGoalManual() {
    var form = $('dietGoalManualForm');
    var goal = state.goal || {};
    var prefill = goal.current_target || goal.effective || (goal.saved && goal.saved.training) || {};
    form.elements.target_kcal.value = prefill.target_kcal != null ? fmtTrim(prefill.target_kcal) : '';
    form.elements.protein_g.value = prefill.protein_g != null ? fmtTrim(prefill.protein_g) : '';
    form.elements.fat_g.value = prefill.fat_g != null ? fmtTrim(prefill.fat_g) : '';
    form.elements.carb_g.value = prefill.carb_g != null ? fmtTrim(prefill.carb_g) : '';
    setGoalStep('manual');
  }

  async function saveGoalManual(e) {
    e.preventDefault();
    var form = $('dietGoalManualForm');
    var payload = {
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
      state.goal = saved;
      state.goalAiSeq++;
      state.goalAi = null;
      App.closeModal('dietGoalModal');
      App.toast('每日目标已更新');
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
    $('dietGoalManualStart').addEventListener('click', enterGoalManual);
    $('dietGoalAiStart').addEventListener('click', startGoalAi);
    $('dietGoalManualBack').addEventListener('click', function () { setGoalStep('current'); });
    $('dietGoalManualForm').addEventListener('submit', saveGoalManual);
    $('dietGoalCurrent').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-goal-day]');
      if (!btn || btn.disabled) return;
      switchGoalDay(btn.dataset.goalDay);
    });
    var aiStep = $('dietGoalAiStep');
    aiStep.addEventListener('click', onGoalAiClick);
    aiStep.addEventListener('submit', onGoalAiSubmit);
    aiStep.addEventListener('input', function (e) {
      if (!state.goalAi || state.goalAi.step !== 'confirm') return;
      if (e.target && (e.target.name === 'weight_kg' || e.target.name === 'body_fat_pct')) updateConfirmBmr();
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