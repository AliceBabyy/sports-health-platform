/* 手机端记录主页：月历与本月概览；点击日期进入原状态记录表单。 */
(function () {
  const App = window.App;
  let calendar = window.INIT_RECORD_CAL;
  const today = window.RECORD_TODAY;
  const labels = window.RECORD_TYPE_LABELS || {};
  const grid = document.getElementById('recordCalGrid');

  function esc(value) { return App.escapeHtml(value == null ? '' : value); }
  function monthText() { return calendar.year + ' 年 ' + calendar.month + ' 月'; }
  function shiftMonth(offset) {
    const date = new Date(calendar.year, calendar.month - 1 + offset, 1);
    return date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0');
  }
  function renderSummary() {
    const summary = calendar.summary || { type_counts: {} };
    document.getElementById('recordOverviewMonth').textContent = monthText();
    document.getElementById('recordDayCount').textContent = summary.record_days || 0;
    document.getElementById('recordItemCount').textContent = summary.record_count || 0;
    document.getElementById('recordPeriodCount').textContent = summary.period_days || 0;
    document.getElementById('recordTypeSummary').innerHTML = Object.keys(labels).map(function (key) {
      return '<span>' + esc(labels[key]) + ' <b class="num">' + ((summary.type_counts || {})[key] || 0) + '</b></span>';
    }).join('');
  }
  function render() {
    renderSummary();
    const first = new Date(calendar.year, calendar.month - 1, 1);
    const offset = (first.getDay() + 6) % 7;
    let html = '';
    for (let i = 0; i < offset; i += 1) html += '<span class="cal-day cal-empty" aria-hidden="true"></span>';
    (calendar.days || []).forEach(function (day) {
      const number = Number(day.date.slice(-2));
      const period = day.phase_key === 'menstrual';
      html += '<button type="button" class="cal-day' + (day.date === today ? ' today-cell' : '') +
        '" data-record-date="' + day.date + '" aria-label="' + day.date + '">' +
        '<span class="cd-num num">' + number + '</span>' +
        (day.phase_label ? '<span class="cd-phase">' + esc(day.phase_label) + '</span>' : '') +
        '<span class="record-day-dots">' +
        (day.has_record ? '<i class="state-dot"></i>' : '') +
        (period ? '<i class="period-dot"></i>' : '') +
        '</span></button>';
    });
    grid.innerHTML = html;
  }
  function load(month) {
    App.api('/api/state-record/calendar?month=' + month).then(function (data) {
      calendar = data;
      render();
    }).catch(function (error) { App.toast(error.message, true); });
  }
  document.getElementById('recordPrevMonth').addEventListener('click', function () { load(shiftMonth(-1)); });
  document.getElementById('recordNextMonth').addEventListener('click', function () { load(shiftMonth(1)); });
  document.getElementById('recordCurrentMonth').addEventListener('click', function () { load(today.slice(0, 7)); });
  grid.addEventListener('click', function (event) {
    const button = event.target.closest('[data-record-date]');
    if (button) location.href = '/state-record?panel=daily&date=' + button.dataset.recordDate;
  });
  render();
})();
