/* 手机端「每日建议」：侧栏卡已移出，仅保留运动总览页右上角小标 + 弹出卡（独立于桌面 sidebar_advice.js）。
   按 [data-advice-card] 初始化，保持与桌面端一致的刷新/展开逻辑。 */
(function () {
  const rootCards = document.querySelectorAll('[data-advice-card]');
  if (!rootCards.length) return;

  let loading = false;
  const cards = [];

  function clearAdviceUnread() {
    const badge = document.getElementById('adviceBadge');
    if (!badge) return;
    const dot = badge.querySelector('.advice-unread');
    if (!dot) return;
    dot.remove();
    badge.classList.remove('has-unread');
    badge.setAttribute('aria-label', '查看每日建议');
    App.api('/api/daily-advice/viewed', { method: 'POST', body: {} }).catch(function () {});
  }

  function syncButtons() {
    cards.forEach(function (c) {
      c.btn.disabled = loading || c.textEl.dataset.status === 'generating';
    });
  }

  rootCards.forEach(function (root) {
    const textEl = root.querySelector('.advice-lines');
    const btn = root.querySelector('.advice-refresh');
    const wrap = root.querySelector('.advice-wrap');
    const toggle = root.querySelector('.advice-toggle');
    if (!textEl || !btn || !wrap || !toggle) return;

    const card = { root, textEl, btn, wrap, toggle, expanded: false, measureTimer: 0 };

    function renderToggleState() {
      toggle.hidden = false;
      toggle.textContent = card.expanded ? '收起' : '展开';
      toggle.setAttribute('aria-expanded', card.expanded ? 'true' : 'false');
    }

    function applyExpandedHeight() {
      if (!card.expanded) {
        textEl.style.maxHeight = '';
        return;
      }
      const limit = Math.min(Math.round(window.innerHeight * 0.46), 420);
      textEl.style.maxHeight = Math.min(textEl.scrollHeight, limit) + 'px';
    }

    function measure() {
      card.measureTimer = 0;
      if (card.expanded) {
        applyExpandedHeight();
        renderToggleState();
        return;
      }
      textEl.classList.remove('is-expanded');
      textEl.style.maxHeight = '';
      wrap.classList.remove('is-clamped');
      const overflow = textEl.scrollHeight > textEl.clientHeight + 2;
      toggle.hidden = !overflow;
      wrap.classList.toggle('is-clamped', overflow);
      toggle.textContent = '展开';
      toggle.setAttribute('aria-expanded', 'false');
    }

    card.scheduleMeasure = function (delay) {
      if (card.measureTimer) clearTimeout(card.measureTimer);
      card.measureTimer = setTimeout(measure, delay || 40);
    };

    card.setText = function (text) {
      textEl.textContent = text || '';
      card.expanded = false;
      textEl.classList.remove('is-expanded');
      textEl.style.maxHeight = '';
      card.scheduleMeasure(260);
    };

    card.render = function (data) {
      textEl.dataset.status = data.status || 'none';
      if (data.status === 'ready' && data.text) card.setText(data.text);
      else if (data.status === 'generating') card.setText('今日建议生成中');
      else card.setText('今日建议未生成');
      syncButtons();
    };

    toggle.addEventListener('click', function () {
      card.expanded = !card.expanded;
      textEl.classList.toggle('is-expanded', card.expanded);
      wrap.classList.remove('is-clamped');
      applyExpandedHeight();
      renderToggleState();
      if (!card.expanded) card.scheduleMeasure(260);
    });

    btn.addEventListener('click', function () {
      if (loading) return;
      loading = true;
      cards.forEach(function (c) {
        c.textEl.dataset.status = 'generating';
        c.setText('今日建议生成中');
      });
      syncButtons();
      App.api('/api/daily-advice/regenerate', { method: 'POST', body: { force: true } })
        .then(function (data) {
          cards.forEach(function (c) { c.render(data); });
          if (data.status === 'ready' && data.text) clearAdviceUnread();
        })
        .catch(function (err) {
          App.toast(err.message || '重新生成失败', true);
          cards.forEach(function (c) {
            c.textEl.dataset.status = 'none';
            c.setText('今日建议未生成');
          });
        })
        .then(function () {
          loading = false;
          syncButtons();
        });
    });

    cards.push(card);
    card.scheduleMeasure(40);
  });

  if (!cards.length) return;

  window.addEventListener('resize', function () {
    cards.forEach(function (c) {
      if (c.expanded) applyExpandedHeightFor(c);
      else c.scheduleMeasure(180);
    });
  });

  function applyExpandedHeightFor(c) {
    const limit = Math.min(Math.round(window.innerHeight * 0.46), 420);
    c.textEl.style.maxHeight = Math.min(c.textEl.scrollHeight, limit) + 'px';
  }

  /* ---------- 运动总览页（手机端）：右上角「每日建议」小标 + 弹出卡 ---------- */
  (function advicePopover() {
    const badge = document.getElementById('adviceBadge');
    const mask = document.getElementById('advicePopMask');
    if (!badge || !mask) return;
    const closeBtn = mask.querySelector('[data-advice-close]');
    const mq = window.matchMedia('(max-width: 768px)');
    let hideTimer = 0;
    let touchStart = null;

    function isOpen() { return !mask.hidden; }

    function open() {
      if (!mq.matches) return;
      clearTimeout(hideTimer);
      mask.hidden = false;
      mask.classList.remove('open');
      document.documentElement.classList.add('modal-open');
      badge.setAttribute('aria-expanded', 'true');
      const lines = mask.querySelector('.advice-lines');
      if (lines && lines.dataset.status === 'ready') clearAdviceUnread();
      // 强制一帧布局后再加 open，保证从右上角滑入的过渡生效
      requestAnimationFrame(function () {
        requestAnimationFrame(function () { mask.classList.add('open'); });
      });
    }

    function close() {
      if (mask.hidden) return;
      mask.classList.remove('open');
      document.documentElement.classList.remove('modal-open');
      badge.setAttribute('aria-expanded', 'false');
      clearTimeout(hideTimer);
      hideTimer = setTimeout(function () {
        if (!mask.classList.contains('open')) mask.hidden = true;
      }, 200);
    }

    badge.addEventListener('click', function () { if (isOpen()) close(); else open(); });
    if (closeBtn) closeBtn.addEventListener('click', close);
    // 点击空白遮罩收起
    mask.addEventListener('click', function (e) { if (e.target === mask) close(); });
    document.addEventListener('keydown', function (e) {
      if ((e.key === 'Escape' || e.key === 'Esc') && isOpen()) close();
    });
    // 在空白遮罩上滑动（触摸）即收起
    mask.addEventListener('touchstart', function (e) {
      if (e.target !== mask || !e.touches.length) { touchStart = null; return; }
      touchStart = { x: e.touches[0].clientX, y: e.touches[0].clientY };
    }, { passive: true });
    mask.addEventListener('touchmove', function (e) {
      if (!touchStart || e.target !== mask || !e.touches.length) return;
      const dx = e.touches[0].clientX - touchStart.x;
      const dy = e.touches[0].clientY - touchStart.y;
      if (Math.sqrt(dx * dx + dy * dy) > 10) { touchStart = null; close(); }
    }, { passive: true });
    mask.addEventListener('touchend', function () { touchStart = null; }, { passive: true });
    mask.addEventListener('touchcancel', function () { touchStart = null; }, { passive: true });
    if (mq.addEventListener) {
      mq.addEventListener('change', function (e) { if (!e.matches) close(); });
    }
  })();
})();