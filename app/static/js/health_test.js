/* 健康档案专项测试 · 答题页脚本（桌面端与手机端共用）
 *
 * 每次测试 = 一次 source=profile_test 的会话：首次进入自动发 "/专项别名" 调起对应专项 skill，
 * 之后用户只回答 ask_user 卡片（页面底部没有聊天输入框），答完由 AI 调
 * save_health_profile_aspect 落库，页面切换到完成态。
 */
(function () {
  'use strict';

  const root = document.getElementById('quizApp');
  if (!root) return;

  const convId = Number(root.dataset.conversationId);
  const skillKey = root.dataset.skillKey || '';
  const mode = root.dataset.mode || 'create';
  const slashAlias = root.dataset.slashAlias || '';
  const pageTitle = root.dataset.title || '健康档案测试';
  const body = document.getElementById('quizBody');
  const answeredEl = document.getElementById('quizAnswered');
  const apiBase = '/api/agent/conversations/' + convId + '/messages';
  const SAVE_STATUSES = ['created', 'updated', 'replaced', 'already_exists'];
  const PROFILE_URL = '/profile/health-profile';

  let messagesData = { turns: [], generating: false };
  let busy = false;
  let errorText = '';
  let retryAction = null;
  let editingIndex = 0;
  let selectedOpts = [];
  let pendingSig = '';
  let pollTimer = 0;

  function esc(value) {
    return App.escapeHtml(String(value == null ? '' : value));
  }

  function newClientMsgId() {
    return 'quiz-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8);
  }

  function iconCheck() {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5 10 17.5 19 7.5"/></svg>';
  }

  function tipHtml() {
    return '<div class="quiz-tip">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3.5 13.9 9.1 19.5 11l-5.6 1.9L12 18.5l-1.9-5.6L4.5 11l5.6-1.9z"/><path d="M18.5 3.5v4M16.5 5.5h4"/></svg>' +
      '<span>AI 会根据你的回答继续出题，答完自动写入健康档案</span></div>';
  }

  function thinkingHtml() {
    return '<div class="quiz-thinking"><i></i><i></i><i></i> AI 正在准备下一题…</div>';
  }

  function errorHtml() {
    if (!errorText) return '';
    return '<div class="quiz-error"><span>' + esc(errorText) + '</span>' +
      (retryAction ? '<button class="btn" type="button" id="quizRetry">重试</button>' : '') +
      '</div>';
  }

  /* ---------- SSE 读取（与对话页同一协议） ---------- */
  function parseFrame(raw) {
    let event = 'message';
    const dataLines = [];
    raw.split('\n').forEach(function (line) {
      if (line.startsWith('event:')) event = line.slice(6).trim();
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
    });
    let data = {};
    if (dataLines.length) {
      try { data = JSON.parse(dataLines.join('')); } catch (e) { /* 忽略坏帧 */ }
    }
    return { event: event, data: data };
  }

  async function consumeSse(res, onFrame) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      const frames = buffer.split('\n\n');
      buffer = frames.pop();
      frames.forEach(function (frame) { onFrame(parseFrame(frame)); });
    }
  }

  async function postStream(payload) {
    const res = await fetch(apiBase, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.status === 401) { location.href = '/login'; throw new Error('未登录'); }
    if (!res.ok || !res.body) {
      let msg = '请求失败（' + res.status + '）';
      try { const j = await res.json(); if (j && j.error) msg = j.error; } catch (e) { /* 非 JSON */ }
      throw new Error(msg);
    }
    let failure = '';
    await consumeSse(res, function (evt) {
      if (evt.event === 'error') {
        failure = (evt.data && evt.data.message) || '生成失败';
      }
    });
    if (failure) throw new Error(failure);
  }

  /* ---------- 从消息历史提取要渲染的内容 ---------- */
  function latestTurn() {
    const turns = messagesData.turns || [];
    return turns.length ? turns[turns.length - 1] : null;
  }

  function asksOf(turn) {
    return ((turn && turn.blocks) || []).filter(function (b) { return b && b.type === 'ask'; });
  }

  function saveRun(turn) {
    const runs = (turn && turn.tool_runs) || [];
    return runs.find(function (run) {
      return run && run.tool === 'save_health_profile_aspect' &&
        run.data && run.data.ok === true &&
        SAVE_STATUSES.indexOf(run.data.status) >= 0;
    }) || null;
  }

  function lastText(turn) {
    const blocks = (turn && turn.blocks) || [];
    for (let i = blocks.length - 1; i >= 0; i -= 1) {
      const b = blocks[i];
      if (b && b.type === 'text' && String(b.content || '').trim()) return String(b.content).trim();
    }
    return '';
  }

  function pendingAskInfo(turn) {
    const asks = asksOf(turn);
    let index = 0;
    asks.forEach(function (ask, i) {
      if (!ask.answer && ask.pending) index = i + 1;
    });
    return { index: index, total: asks.length, asks: asks };
  }

  /* ---------- 渲染 ---------- */
  function doneRowHtml(ask, index, canEdit) {
    const skipped = !!(ask.skipped && !ask.answer);
    const editing = editingIndex === index;
    let html = '<div class="quiz-done" data-ask-index="' + index + '">' +
      '<div class="quiz-done-top">' +
        '<span class="quiz-check' + (skipped ? ' is-skipped' : '') + '">' + (skipped ? '–' : iconCheck()) + '</span>' +
        '<span class="quiz-done-q">' + esc(ask.question || '') + '</span>' +
        (canEdit && !editing ? '<button class="quiz-done-edit" type="button" data-edit="' + index + '">修改</button>' : '') +
      '</div>';
    if (editing) {
      html += '<div class="quiz-edit-box">' +
        '<textarea id="quizEditInput" rows="2">' + esc(ask.answer || '') + '</textarea>' +
        '<div class="quiz-edit-actions">' +
          '<button class="btn" type="button" id="quizEditCancel">取消</button>' +
          '<button class="btn btn-primary" type="button" id="quizEditSave" data-index="' + index + '">保存</button>' +
        '</div></div>';
    } else if (skipped) {
      html += '<div class="quiz-done-a is-skipped">已跳过这题</div>';
    } else {
      html += '<div class="quiz-done-a">' + esc(ask.answer || '') + '</div>';
    }
    html += '</div>';
    return html;
  }

  function pendingCardHtml(ask, askNo) {
    const options = ask.options || [];
    return '<section class="quiz-card" data-role="question">' +
      '<div class="quiz-card-top">' +
        '<span class="quiz-step">第 ' + askNo + ' 题</span>' +
        (ask.multiple ? '<span class="quiz-tag">可多选</span>' : '<span class="quiz-tag"></span>') +
      '</div>' +
      '<h2 class="quiz-question">' + esc(ask.question || '') + '</h2>' +
      '<p class="quiz-hint">' + (options.length ? '可以点选下面的选项，也可以直接写下自己的情况' : '写下你的情况即可，不确定可以跳过这题') + '</p>' +
      (options.length
        ? '<div class="quiz-options" role="group" aria-label="选项">' +
            options.map(function (opt, i) {
              const on = selectedOpts.indexOf(opt) >= 0;
              return '<button class="quiz-opt' + (on ? ' selected' : '') + '" type="button" data-opt-idx="' + i + '">' + esc(opt) + '</button>';
            }).join('') +
          '</div>'
        : '') +
      '<div class="quiz-reply">' +
        '<textarea class="input quiz-input" id="quizInput" rows="2" placeholder="' + (options.length ? '也可以直接输入回答…' : '输入你的回答…') + '"></textarea>' +
        '<div class="quiz-reply-row">' +
          '<button class="quiz-skip" type="button" id="quizSkip">跳过这题</button>' +
          '<button class="btn btn-primary quiz-send" type="button" id="quizSend"' + (ask.multiple ? ' disabled' : '') + '>发送</button>' +
        '</div>' +
      '</div>' +
    '</section>';
  }

  function resultHtml(run) {
    const data = run.data || {};
    const args = run.args || {};
    const questions = Array.isArray(args.questions) ? args.questions : [];
    const answers = args.answers || {};
    const items = questions.filter(function (q) { return q && answers[q.key]; }).map(function (q) {
      return '<div class="quiz-result-item"><div class="q">' + esc(q.label || '') + '</div>' +
        '<div class="a">' + esc(answers[q.key]) + '</div></div>';
    }).join('');
    const sub = mode === 'retest'
      ? '已清空旧档案并整体替换为本次结果，可随时编辑或再次测试'
      : '已写入健康档案，可随时编辑或重新测试';
    return '<div class="quiz-result">' +
      '<div class="quiz-result-icon">' + iconCheck() + '</div>' +
      '<h2>' + esc(data.skill_name || pageTitle) + '档案已保存</h2>' +
      '<p class="quiz-result-sub">本次共 ' + (data.question_count || 0) + ' 题 · 记录 ' + (data.answered_count || 0) + ' 题答案<br>' + sub + '</p>' +
      (items ? '<div class="quiz-result-card">' + items + '</div>' : '') +
      '<div class="quiz-result-actions">' +
        '<a class="btn btn-primary btn-block" href="' + PROFILE_URL + '">返回健康档案</a>' +
        '<button class="btn quiz-retest" type="button" id="quizRetest">重新测试</button>' +
      '</div>' +
    '</div>';
  }

  function endViewHtml(turn) {
    const text = lastText(turn);
    return '<div class="quiz-result">' +
      '<div class="quiz-result-icon is-muted">' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 7.5v5.5M12 16.5h.01"/><circle cx="12" cy="12" r="8.5"/></svg>' +
      '</div>' +
      '<h2>本次测试未写入档案</h2>' +
      '<p class="quiz-result-sub">' + esc(text || '已结束本次测试，档案保持原样。') + '</p>' +
      '<div class="quiz-result-actions">' +
        '<a class="btn btn-primary btn-block" href="' + PROFILE_URL + '">返回健康档案</a>' +
        '<button class="btn quiz-retest" type="button" id="quizRetest">重新测试</button>' +
      '</div>' +
    '</div>';
  }

  function syncAnsweredCount(turn) {
    const asks = asksOf(turn);
    const count = asks.filter(function (a) { return a.answer || a.skipped; }).length;
    if (answeredEl) answeredEl.textContent = String(count);
  }

  function render() {
    const turn = latestTurn();
    const asks = asksOf(turn);
    syncAnsweredCount(turn);

    const run = turn ? saveRun(turn) : null;
    if (run) {
      body.innerHTML = resultHtml(run);
      return;
    }

    const info = pendingAskInfo(turn);
    const loading = busy || messagesData.generating;
    const pendingAsk = info.index > 0 ? asks[info.index - 1] : null;
    const sig = pendingAsk ? String(pendingAsk.call_id || '') + '#' + info.index : '';
    if (sig !== pendingSig) {
      pendingSig = sig;
      selectedOpts = [];
    }

    let html = tipHtml();
    if (!turn && loading) {
      html += thinkingHtml();
      body.innerHTML = html + errorHtml();
      return;
    }

    if (asks.length) {
      asks.forEach(function (ask, i) {
        const no = i + 1;
        const isPending = no === info.index;
        if (isPending) return;
        if (ask.answer || ask.skipped) {
          html += doneRowHtml(ask, no, info.index > 0 && editingIndex !== no) +
            (editingIndex === no ? '' : '');
        }
      });
      if (pendingAsk) {
        html += pendingCardHtml(pendingAsk, info.index);
      } else if (!run && !loading) {
        // 本轮所有问题已答完、但没有保存记录（例如用户选择不保存或保存失败）
        html += endViewHtml(turn);
      }
    } else if (!loading) {
      // 没有问答卡片：展示助手最后一句话或空态
      const text = lastText(turn);
      if (text) html += '<div class="quiz-note">' + esc(text) + '</div>';
      if (turn) {
        html += '<div class="quiz-result-actions">' +
          '<a class="btn btn-primary btn-block" href="' + PROFILE_URL + '">返回健康档案</a>' +
          '<button class="btn quiz-retest" type="button" id="quizRetest">重新测试</button>' +
        '</div>';
      }
    }

    if (loading) html += thinkingHtml();
    html += errorHtml();
    body.innerHTML = html;

    if (editingIndex > 0) {
      const editInput = document.getElementById('quizEditInput');
      if (editInput) {
        editInput.focus();
        editInput.setSelectionRange(editInput.value.length, editInput.value.length);
      }
    }
  }

  /* ---------- 数据加载与轮询 ---------- */
  async function reload(keepError) {
    const data = await App.api(apiBase);
    messagesData = data || { turns: [], generating: false };
    if (!keepError) errorText = '';
  }

  function stopPolling() {
    if (pollTimer) {
      clearTimeout(pollTimer);
      pollTimer = 0;
    }
  }

  function schedulePoll() {
    stopPolling();
    pollTimer = setTimeout(async function () {
      pollTimer = 0;
      try {
        await reload(true);
      } catch (e) { /* 下次继续 */ }
      render();
      if (messagesData.generating) schedulePoll();
    }, 2500);
  }

  /* ---------- 交互动作 ---------- */
  async function startConversation() {
    if (busy) return;
    busy = true;
    errorText = '';
    retryAction = startConversation;
    messagesData = { turns: [], generating: true };
    render();
    try {
      await postStream({
        content: '/' + slashAlias,
        client_msg_id: newClientMsgId(),
        web_search: false,
      });
      busy = false;
      await reload();
      retryAction = null;
    } catch (err) {
      busy = false;
      try {
        await reload(true);
        if ((messagesData.turns || []).length) {
          messagesData.generating = false;
          errorText = '';
          App.toast(err.message, true);
        } else {
          messagesData.generating = false;
          errorText = err.message || '开启测试失败';
        }
      } catch (e2) {
        messagesData.generating = false;
        errorText = err.message || '开启测试失败';
      }
    }
    render();
  }

  async function submitAnswer(answer, skipped) {
    if (busy) return;
    const text = String(answer || '').trim();
    if (!skipped && !text) {
      App.toast('请先作答，或点「跳过这题」', true);
      return;
    }
    busy = true;
    editingIndex = 0;
    errorText = '';
    retryAction = null;
    render();
    try {
      const payload = {
        content: skipped ? '跳过' : text,
        client_msg_id: newClientMsgId(),
        web_search: false,
      };
      if (skipped) payload.skip_ask = true;
      await postStream(payload);
      busy = false;
      await reload();
    } catch (err) {
      busy = false;
      try { await reload(true); } catch (e2) { /* 保留原错误 */ }
      App.toast(err.message || '提交失败', true);
    }
    render();
    if (!busy && (messagesData.generating)) schedulePoll();
  }

  async function saveEdit(index) {
    const input = document.getElementById('quizEditInput');
    const answer = input ? input.value.trim() : '';
    if (!answer) {
      App.toast('回答不能为空', true);
      return;
    }
    if (busy) return;
    busy = true;
    errorText = '';
    render();
    try {
      await App.api(apiBase + '/ask-update', {
        method: 'POST',
        body: { ask_index: index, answer: answer },
      });
      busy = false;
      editingIndex = 0;
      await reload();
      App.toast('已更新回答');
    } catch (err) {
      busy = false;
      editingIndex = 0;
      try { await reload(true); } catch (e2) { /* 忽略 */ }
      App.toast(err.message || '修改失败', true);
    }
    render();
  }

  async function retest() {
    const ok = await App.confirmDialog({
      title: '重新测试',
      message: '会开启一轮新的「' + pageTitle + '」，已保存的旧答案不会带入，保存后将清空并整体替换该专项档案。',
      confirmText: '重新测试',
    });
    if (!ok) return;
    try {
      const res = await App.api('/api/profile/health-profile/test-sessions', {
        method: 'POST',
        body: { skill_key: skillKey, mode: 'retest' },
      });
      if (res && res.url) {
        location.href = res.url;
        return;
      }
      App.toast('未能开启测试', true);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  function currentPendingAsk() {
    const turn = latestTurn();
    const info = pendingAskInfo(turn);
    return info.index > 0 ? info.asks[info.index - 1] : null;
  }

  function submitPending() {
    const ask = currentPendingAsk();
    if (!ask || busy) return;
    const input = document.getElementById('quizInput');
    const typed = input ? input.value.trim() : '';
    let answer = typed;
    if (!answer && selectedOpts.length) answer = selectedOpts.join('、');
    submitAnswer(answer, false);
  }

  /* ---------- 事件委托 ---------- */
  body.addEventListener('click', function (e) {
    const optBtn = e.target.closest('[data-opt-idx]');
    if (optBtn) {
      const ask = currentPendingAsk();
      if (!ask || busy) return;
      const options = ask.options || [];
      const opt = options[Number(optBtn.dataset.optIdx)];
      if (opt == null) return;
      if (ask.multiple) {
        const at = selectedOpts.indexOf(opt);
        if (at >= 0) selectedOpts.splice(at, 1); else selectedOpts.push(opt);
      } else {
        selectedOpts = selectedOpts[0] === opt ? [] : [opt];
      }
      body.querySelectorAll('[data-opt-idx]').forEach(function (node) {
        node.classList.toggle('selected', selectedOpts.indexOf(options[Number(node.dataset.optIdx)]) >= 0);
      });
      const sendBtn = document.getElementById('quizSend');
      const input = document.getElementById('quizInput');
      if (sendBtn) {
        const hasText = !!(input && input.value.trim());
        sendBtn.disabled = ask.multiple ? !(selectedOpts.length || hasText) : false;
      }
      return;
    }
    if (e.target.closest('#quizSend')) { submitPending(); return; }
    if (e.target.closest('#quizSkip')) {
      if (busy) return;
      const ask = currentPendingAsk();
      if (ask) submitAnswer('跳过', true);
      return;
    }
    if (e.target.closest('#quizRetry')) {
      const action = retryAction;
      if (action) action();
      return;
    }
    if (e.target.closest('#quizRetest')) { retest(); return; }
    const editBtn = e.target.closest('[data-edit]');
    if (editBtn) {
      editingIndex = Number(editBtn.dataset.edit) || 0;
      render();
      return;
    }
    if (e.target.closest('#quizEditCancel')) {
      editingIndex = 0;
      render();
      return;
    }
    const saveBtn = e.target.closest('#quizEditSave');
    if (saveBtn) {
      saveEdit(Number(saveBtn.dataset.index) || 0);
    }
  });

  body.addEventListener('input', function (e) {
    const target = e.target;
    if (target && target.id === 'quizInput') {
      const ask = currentPendingAsk();
      const sendBtn = document.getElementById('quizSend');
      if (sendBtn && ask) {
        sendBtn.disabled = ask.multiple ? !(selectedOpts.length || target.value.trim()) : false;
      }
    }
  });

  body.addEventListener('keydown', function (e) {
    if (e.isComposing) return;
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      if (e.target && e.target.id === 'quizInput') {
        e.preventDefault();
        submitPending();
      }
    }
  });

  /* ---------- 启动 ---------- */
  async function init() {
    render();
    try {
      await reload();
    } catch (err) {
      messagesData = { turns: [], generating: false };
      errorText = err.message || '加载失败';
      retryAction = init;
      render();
      return;
    }
    if (messagesData.generating) {
      render();
      schedulePoll();
      return;
    }
    if (!(messagesData.turns || []).length) {
      startConversation();
      return;
    }
    render();
  }

  init();
})();