/* 运动模块（健身/游泳/舞蹈）周视图公共渲染（2026-12-05）
   数据源：GET /api/training/week | /api/swim-records/week | /api/dance-records/week?date=
   统一口径：ISO 周（周一~周日），七日逐日展示该模块全部计划/记录；
   每条计划/记录一个可点击 chip（点开编辑弹窗），每天右上角「＋」新建该日计划。 */
(function () {
  const App = window.App;

  function mdShort(iso) {
    return Number(iso.slice(5, 7)) + '/' + iso.slice(8, 10);
  }

  /* data: {days:[{date, weekday, plans, records, minutes, kcal, list:[...]}], stats}
     opts: {today, item(row) -> {main, meta}} */
  function stripHtml(data, opts) {
    opts = opts || {};
    const today = opts.today || '';
    return (data.days || []).map(function (day) {
      const chips = (day.list || []).map(function (row) {
        const planned = row.status === 'planned';
        const info = (opts.item ? opts.item(row) : {}) || {};
        return '<button type="button" class="sw-chip ' + (planned ? 'is-plan' : 'is-rec') + '" data-wid="' + row.id + '">' +
          '<span class="sw-chip-line"><span class="sw-dot ' + (planned ? 'plan' : 'rec') + '"></span>' +
          '<span class="sw-tag">' + (planned ? '计' : '记') + '</span>' +
          '<span class="sw-main">' + App.escapeHtml(info.main || '') + '</span></span>' +
          (info.meta ? '<span class="sw-meta">' + App.escapeHtml(info.meta) + '</span>' : '') +
          '</button>';
      }).join('');
      const foot = ['计 ' + day.plans, '记 ' + day.records];
      if (day.minutes) foot.push(day.minutes + ' 分');
      if (day.kcal) foot.push(day.kcal + ' kcal');
      return '<div class="sw-day' + (day.date === today ? ' is-today' : '') + '">' +
        '<div class="sw-day-head"><span class="sw-wd">' + day.weekday +
        '<em class="sw-md num">' + mdShort(day.date) + '</em></span>' +
        '<button type="button" class="sw-add" data-add-day="' + day.date + '" title="为这一天新建计划">＋</button></div>' +
        '<div class="sw-day-body">' + (chips || '<span class="sw-empty">—</span>') + '</div>' +
        '<div class="sw-day-foot num">' + foot.join(' · ') + '</div></div>';
    }).join('');
  }

  function summaryHtml(stats) {
    const parts = ['记录 ' + stats.records, '计划 ' + stats.plans];
    if (stats.minutes) parts.push(stats.minutes + ' 分钟');
    if (stats.kcal) parts.push(stats.kcal + ' kcal');
    return '<span class="sw-sum-label">本周合计</span>' +
      '<span class="sw-sum-value num">' + parts.join(' · ') + '</span>';
  }

  /* 在周数据里按 id 找当前条目（三个模块共用一个入口，避免各自遍历） */
  function findItem(data, id) {
    const days = (data && data.days) || [];
    for (let i = 0; i < days.length; i++) {
      const list = days[i].list || [];
      for (let j = 0; j < list.length; j++) {
        if (String(list[j].id) === String(id)) return list[j];
      }
    }
    return null;
  }

  window.SportWeek = { stripHtml: stripHtml, summaryHtml: summaryHtml, findItem: findItem };
})();
