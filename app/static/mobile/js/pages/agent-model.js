/* 手机端 AI 模型选择：紧凑按钮 + 页内下拉列表，真实 select 仍供 agent.js 使用。 */
(function () {
  const select = document.getElementById('chatModel');
  if (!select) return;
  const picker = document.createElement('div');
  picker.className = 'model-picker';
  picker.innerHTML =
    '<button type="button" class="model-picker-trigger" aria-haspopup="listbox" aria-expanded="false">' +
    '<span class="model-picker-label">模型</span><i aria-hidden="true">⌄</i></button>' +
    '<div class="model-picker-menu" role="listbox" aria-label="选择模型" hidden></div>';
  select.classList.add('model-native-select');
  select.parentNode.insertBefore(picker, select);
  picker.appendChild(select);
  const trigger = picker.querySelector('.model-picker-trigger');
  const label = picker.querySelector('.model-picker-label');
  const menu = picker.querySelector('.model-picker-menu');

  function close() {
    menu.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
  }
  function sync() {
    const selected = select.options[select.selectedIndex];
    label.textContent = selected ? selected.textContent : '模型';
    trigger.title = selected ? selected.textContent : '选择模型';
    menu.innerHTML = Array.from(select.options).map(function (option) {
      const active = option.value === select.value;
      return '<button type="button" role="option" class="model-option' + (active ? ' active' : '') +
        '" aria-selected="' + active + '" data-model-value="' + App.escapeHtml(option.value) + '">' +
        '<span>' + App.escapeHtml(option.textContent) + '</span>' + (active ? '<i>✓</i>' : '') + '</button>';
    }).join('');
  }
  trigger.addEventListener('click', function () {
    if (menu.hidden) {
      sync();
      menu.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      const active = menu.querySelector('.active') || menu.querySelector('button');
      if (active) active.focus();
    } else close();
  });
  menu.addEventListener('click', function (event) {
    const option = event.target.closest('[data-model-value]');
    if (!option) return;
    select.value = option.dataset.modelValue;
    select.dispatchEvent(new Event('change', { bubbles: true }));
    sync();
    close();
    trigger.focus();
  });
  menu.addEventListener('keydown', function (event) {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End', 'Escape'].includes(event.key)) return;
    event.preventDefault();
    if (event.key === 'Escape') { close(); trigger.focus(); return; }
    const options = Array.from(menu.querySelectorAll('button'));
    let index = options.indexOf(document.activeElement);
    if (event.key === 'Home') index = 0;
    else if (event.key === 'End') index = options.length - 1;
    else index = Math.max(0, Math.min(options.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)));
    if (options[index]) options[index].focus();
  });
  select.addEventListener('change', sync);
  new MutationObserver(sync).observe(select, { childList: true });
  document.addEventListener('click', function (event) { if (!picker.contains(event.target)) close(); });
  sync();
})();
