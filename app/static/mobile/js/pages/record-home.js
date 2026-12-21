/* 手机端记录主页：复用状态记录同款月历；点击日期进入状态记录表单，下方入口跳转状态记录 / 生理周期。 */
(function () {
  const App = window.App;
  const PHASE_SHORT = {
    menstrual: '经期', follicular: '卵泡期', follicular_pre: '排卵前期', ovulation_day: '排卵日',
    follicular_post: '排卵后期', luteal_early: '黄体期', luteal_mid: '黄体期', luteal_late: '黄体期',
  };
  let calendar = window.INIT_RECORD_CAL;
  const today = window.RECORD_TODAY;
  const grid = document.getElementById('calGrid');

  function esc(value) { return App.escapeHtml(value == null ? '' : value); }
  function dateOf(s) { const p = s.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function monthStr(year, month) { return year + '-' + String(month).padStart(2, '0'); }
  function addMonths(s, n) {
    const d = dateOf(s + '-01');
    d.setMonth(d.getMonth() + n);
    return monthStr(d.getFullYear(), d.getMonth() + 1);
  }
  function render() {
    const firstDay = dateOf(calendar.year + '-' + String(calendar.month).padStart(2, '0') + '-01');
    const offset = (firstDay.getDay() + 6) % 7; // 周一开头
    document.getElementById('calTitle').textContent = calendar.year + ' 年 ' + calendar.month + ' 月';

    let html = '';
    for (let i = 0; i < offset; i += 1) html += '<div class="cal-day cal-empty" aria-hidden="true"></div>';
    (calendar.days || []).forEach(function (d) {
      const dd = dateOf(d.date);
      const isToday = d.date === today;
      const phaseTxt = d.phase_key ? (PHASE_SHORT[d.phase_key] || d.phase_label || '') : '';
      html += '<button type="button" class="cal-day' + (d.phase_group ? ' ph-' + d.phase_group : '') +
        (isToday ? ' selected today-cell' : '') + '" data-date="' + d.date + '"' +
        ' aria-label="' + d.date + ' ' + esc(phaseTxt) + '" aria-pressed="' + isToday + '">' +
        '<div class="cd-num num">' + dd.getDate() + '</div>' +
        (phaseTxt ? '<div class="cd-phase">' + esc(phaseTxt) + '</div>' : '') +
        (d.has_record ? '<span class="cd-dot"></span>' : '') + '</button>';
    });
    grid.innerHTML = html;
  }
  function load(month) {
    App.api('/api/state-record/calendar?month=' + month).then(function (data) {
      calendar = data;
      render();
    }).catch(function (error) { App.toast(error.message, true); });
  }
  document.getElementById('btnPrevMonth').addEventListener('click', function () { load(addMonths(monthStr(calendar.year, calendar.month), -1)); });
  document.getElementById('btnNextMonth').addEventListener('click', function () { load(addMonths(monthStr(calendar.year, calendar.month), 1)); });
  document.getElementById('btnGoToday').addEventListener('click', function () { load(today.slice(0, 7)); });
  grid.addEventListener('click', function (event) {
    const cell = event.target.closest('.cal-day[data-date]');
    if (cell) location.href = '/state-record?panel=daily&date=' + cell.dataset.date;
  });
  render();
})();