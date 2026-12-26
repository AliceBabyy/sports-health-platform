/* 健康档案：全部专项卡片；点「新增/编辑」进入弹窗，可改问题、改回答并追加新题 */
(function () {
  const modal = document.getElementById('hpModal');
  const body = document.getElementById('hpModalBody');
  const title = document.getElementById('hpModalTitle');
  const sub = document.getElementById('hpModalSub');
  const count = document.getElementById('hpModalCount');
  const saveBtn = document.getElementById('hpSave');
  const retestBtn = document.getElementById('hpRetest');
  const clearBtn = document.getElementById('hpClear');
  const cards = Array.isArray(window.INIT_HP_CARDS) ? window.INIT_HP_CARDS : [];
  const CARD_BY_KEY = new Map(cards.map(function (card) { return [card.skill_key, card]; }));
  const esc = (window.App && App.escapeHtml) ? App.escapeHtml.bind(App) : function (value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  };

  let state = null;

  function questionFromCard(card) {
    const questionSet = card && card.set;
    if (questionSet && Array.isArray(questionSet.items)) {
      return questionSet.items.map(function (item) {
        return {
          local_key: item.local_key,
          aspect: item.aspect,
          label: item.label || '',
          hint: item.hint || '',
          placeholder: item.placeholder || '',
          max_length: item.max_length || 200,
          answer: item.answer || '',
        };
      });
    }
    return [{
      local_key: 'q1',
      aspect: (card && card.aspects && card.aspects[0]) || 'exercise',
      label: '',
      hint: '',
      placeholder: '',
      max_length: 200,
      answer: '',
    }];
  }

  function updateCount() {
    if (!state) return;
    count.textContent = state.questions.length + ' 题';
  }

  function renderEditor() {
    if (!state) return;
    const rows = state.questions.length ? state.questions.map(function (q, index) {
      const value = esc(q.label);
      const answer = esc(q.answer);
      return '' +
        '<div class="hp-qedit" data-local-key="' + esc(q.local_key) + '">' +
          '<div class="hp-qedit-head">' +
            '<span class="hp-qno">' + String(index + 1).padStart(2, '0') + '</span>' +
            '<input class="input hp-q-label" type="text" maxlength="48" value="' + value + '" placeholder="写下问题">' +
            '<button class="hp-q-del" type="button" data-action="remove-question" data-index="' + index +
              '" aria-label="删除这道问题" title="删除这道问题">删除</button>' +
          '</div>' +
          (q.hint ? '<div class="hp-qhint">' + esc(q.hint) + '</div>' : '') +
          '<textarea class="input hp-q-answer" rows="2" maxlength="' + q.max_length + '" placeholder="' +
            esc(q.placeholder || '写下你的回答') + '">' + answer + '</textarea>' +
          '<div class="hp-qedit-foot"><span class="hp-char-count">0/' + q.max_length + '</span></div>' +
        '</div>';
    }).join('') : '<div class="hp-qedit-empty">已删除全部问题，保存后将移除这个专项档案。</div>';

    body.innerHTML = rows +
      '<button class="hp-add-question" type="button"><span aria-hidden="true">+</span> 添加一个问题</button>';

    body.querySelectorAll('.hp-q-answer').forEach(function (textarea) {
      const update = function () {
        const foot = textarea.closest('.hp-qedit')?.querySelector('.hp-char-count');
        if (foot) foot.textContent = textarea.value.length + '/' + textarea.maxLength;
      };
      textarea.addEventListener('input', update);
      update();
    });
    body.querySelector('.hp-add-question')?.addEventListener('click', addQuestion);
    updateCount();
  }

  function capture() {
    if (!state) return;
    const byKey = new Map(state.questions.map(function (q) { return [q.local_key, q]; }));
    body.querySelectorAll('.hp-qedit').forEach(function (row) {
      const q = byKey.get(row.dataset.localKey);
      if (!q) return;
      q.label = row.querySelector('.hp-q-label').value;
      q.answer = row.querySelector('.hp-q-answer').value;
    });
  }

  function removeQuestion(index) {
    if (!state) return;
    capture();
    state.questions.splice(index, 1);
    state.questions.forEach(function (q, i) { q.local_key = 'q' + (i + 1); });
    renderEditor();
  }

  function addQuestion() {
    if (!state) return;
    capture();
    const last = state.questions[state.questions.length - 1];
    const aspect = (last && last.aspect) || state.aspects[0] || 'exercise';
    state.questions.push({
      local_key: 'q' + (state.questions.length + 1),
      aspect: aspect,
      label: '',
      hint: '',
      placeholder: '',
      max_length: 200,
      answer: '',
    });
    renderEditor();
    const rows = body.querySelectorAll('.hp-qedit');
    const lastRow = rows[rows.length - 1];
    lastRow?.scrollIntoView({ block: 'nearest' });
    lastRow?.querySelector('.hp-q-label')?.focus();
  }

  function openCard(card) {
    const data = CARD_BY_KEY.get(card.dataset.skillKey);
    if (!data) return;
    state = {
      skillKey: data.skill_key,
      skillName: data.name,
      setId: data.set ? data.set.set_id : '',
      aspects: data.aspects || [],
      questions: questionFromCard(data),
    };
    if (retestBtn) retestBtn.hidden = !state.setId;
    title.textContent = (state.setId ? '编辑档案 · ' : '新增档案 · ') + state.skillName;
    sub.textContent = state.setId
      ? '已有 ' + state.questions.length + ' 题；可修改、删除问题与回答，也可以在末尾继续添加。'
      : '从空白问题开始；写下问题与回答，也可以继续添加更多问题。';
    renderEditor();
    App.openModal('hpModal');
  }

  async function save() {
    if (!state || !saveBtn) return;
    capture();
    if (!state.questions.length) {
      if (!state.setId) {
        App.toast('至少需要一个问题', true);
        return;
      }
      const ok = await App.confirmDialog({
        title: '删除专项档案',
        message: '「' + state.skillName + '」的全部问题与回答都会被删除，不可找回。',
        confirmText: '删除',
      });
      if (!ok) return;
    }
    const blank = state.questions.find(function (q) { return !q.label.trim(); });
    if (blank) {
      App.toast('请先填写问题', true);
      return;
    }
    const deletingSet = !state.questions.length && !!state.setId;
    const payload = {
      skill_key: state.skillKey,
      questions: state.questions.map(function (q) {
        return {
          local_key: q.local_key,
          aspect: q.aspect,
          label: q.label.trim(),
          hint: q.hint || '',
          placeholder: q.placeholder || '',
          max_length: q.max_length,
          answer: q.answer.trim(),
        };
      }),
    };
    saveBtn.disabled = true;
    saveBtn.textContent = '保存中…';
    try {
      const url = state.setId
        ? '/api/profile/health-profile/sets/' + encodeURIComponent(state.setId)
        : '/api/profile/health-profile/sets';
      await App.api(url, { method: state.setId ? 'PUT' : 'POST', body: payload });
      App.closeModal('hpModal');
      App.toast(deletingSet ? '已删除该专项档案' : '已保存');
      setTimeout(function () { location.reload(); }, 350);
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = '保存';
    }
  }

  /* 开启一次专项测试会话（create=空档案测试并填写，retest=清空整套重新测试），随后进入答题页 */
  async function startTest(skillKey, skillName, mode, triggerBtn) {
    if (triggerBtn) triggerBtn.disabled = true;
    try {
      const res = await App.api('/api/profile/health-profile/test-sessions', {
        method: 'POST',
        body: { skill_key: skillKey, mode: mode },
      });
      if (res && res.url) {
        location.href = res.url;
        return;
      }
      App.toast('未能开启测试', true);
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      if (triggerBtn) triggerBtn.disabled = false;
    }
  }

  async function retestCurrent() {
    if (!state) return;
    const ok = await App.confirmDialog({
      title: '重新测试 · ' + state.skillName,
      message: '会清空「' + state.skillName + '」现有的全部问题与回答，由 AI 重新逐题测试，保存后整体替换旧档案，不可找回。',
      confirmText: '重新测试',
    });
    if (!ok) return;
    App.closeModal('hpModal');
    await startTest(state.skillKey, state.skillName, 'retest', retestBtn);
  }

  document.getElementById('hpGrid')?.addEventListener('click', function (e) {
    const card = e.target.closest('.hp-card');
    if (!card) return;
    const testBtn = e.target.closest('[data-action="test"]');
    if (testBtn) {
      const data = CARD_BY_KEY.get(card.dataset.skillKey);
      if (data) startTest(data.skill_key, data.name, 'create', testBtn);
      return;
    }
    const btn = e.target.closest('[data-action="open"]');
    if (btn) openCard(card);
  });

  body?.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-action="remove-question"]');
    if (!btn) return;
    const index = parseInt(btn.dataset.index || '-1', 10);
    if (Number.isInteger(index) && index >= 0) removeQuestion(index);
  });

  modal?.querySelectorAll('[data-close="hpModal"]').forEach(function (btn) {
    btn.addEventListener('click', function () { App.closeModal('hpModal'); });
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modal?.classList.contains('open')) App.closeModal('hpModal');
  });
  saveBtn?.addEventListener('click', save);
  retestBtn?.addEventListener('click', retestCurrent);

  clearBtn?.addEventListener('click', async function () {
    const ok = await App.confirmDialog({
      title: '清空档案',
      message: '会删除全部已存储的专项问题与答案，清空后不可找回。',
      confirmText: '清空',
    });
    if (!ok) return;
    try {
      await App.api('/api/profile/health-profile', { method: 'DELETE' });
      App.toast('档案已清空');
      location.href = '/profile/health-profile';
    } catch (err) {
      App.toast(err.message, true);
    }
  });
})();
