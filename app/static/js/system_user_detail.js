/* 系统设置 · 用户详情：默认展示账号信息与身材数据，其余数据以按钮 + 弹窗查看 */
(function () {
  const API = '/api/system/users-management/users/';
  const pageEl = document.querySelector('.ud-page');
  if (!pageEl) return;
  const USER_ID = Number(pageEl.dataset.userId || 0);
  const CURRENT_ID = Number(pageEl.dataset.currentUserId || 0);
  const headEl = document.getElementById('udHead');
  const bodyEl = document.getElementById('udBody');
  const sectionTitleEl = document.getElementById('udSectionTitle');
  const sectionBodyEl = document.getElementById('udSectionBody');

  const esc = App.escapeHtml.bind(App);
  const APPETITE_CN = { none: '无食欲', low: '食欲冷淡', normal: '食欲正常', slightly_high: '食欲略高', high: '食欲亢奋' };
  const state = { data: null, logPage: 1, pwdTarget: null, editing: null, sectionKey: null };

  const U = {
    userModal: document.getElementById('umUserModal'),
    userForm: document.getElementById('umUserForm'),
    userTitle: document.getElementById('umUserTitle'),
    userSub: document.getElementById('umUserSub'),
    fUsername: document.getElementById('umFUsername'),
    fDisplayName: document.getElementById('umFDisplayName'),
    fGender: document.getElementById('umFGender'),
    fAge: document.getElementById('umFAge'),
    fRole: document.getElementById('umFRole'),
    fStatus: document.getElementById('umFStatus'),
    selfNote: document.getElementById('umSelfNote'),
    userSubmit: document.getElementById('umUserSubmit'),
    pwdModal: document.getElementById('umPwdModal'),
    pwdForm: document.getElementById('umPwdForm'),
    pwdTarget: document.getElementById('umPwdTarget'),
    pwdNew: document.getElementById('umPwdNew'),
    pwdConfirm: document.getElementById('umPwdConfirm'),
    pwdSubmit: document.getElementById('umPwdSubmit'),
  };

  function fmt(iso) {
    if (!iso) return '—';
    return String(iso).replace('T', ' ').slice(0, 19);
  }
  function fmtDate(iso) {
    if (!iso) return '—';
    return String(iso).slice(0, 10);
  }
  function fmtNum(v) {
    if (v == null || v === '') return '—';
    const n = Number(v);
    return Number.isFinite(n) ? String(Math.round(n * 100) / 100) : String(v);
  }
  function fmtDur(sec) {
    if (sec == null) return '—';
    const s = Math.max(0, Math.round(Number(sec) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h) return h + '时' + m + '分';
    if (m) return m + '分' + (r ? r + '秒' : '');
    return r + '秒';
  }
  function badge(text, cls) { return '<span class="ud-badge ' + (cls || 'ud-badge-info') + '">' + esc(text) + '</span>'; }
  function kv(pairs) {
    return '<div class="ud-kv">' + pairs.map(function (p) {
      return '<div class="ud-kv-item"><span class="ud-kv-label">' + p[0] + '</span><span class="ud-kv-value">' + p[1] + '</span></div>';
    }).join('') + '</div>';
  }
  function mini(label, value) {
    return '<span class="ud-mini">' + esc(label) + ' <b>' + esc(value) + '</b></span>';
  }
  function table(headers, rows) {
    if (!rows || !rows.length) return '<div class="ud-empty">暂无记录</div>';
    return '<div class="table-wrap"><table class="ud-table"><thead><tr>' +
      headers.map(function (h) { return '<th>' + h + '</th>'; }).join('') +
      '</tr></thead><tbody>' + rows.join('') + '</tbody></table></div>';
  }
  function card(title, sub, bodyHtml, wide) {
    return '<section class="ud-card' + (wide ? ' ud-wide' : '') + '">' +
      '<div class="ud-card-head"><span class="ud-card-title">' + esc(title) + '</span>' +
      (sub ? '<span class="ud-card-sub">' + esc(sub) + '</span>' : '') + '</div>' +
      '<div class="ud-card-body">' + bodyHtml + '</div></section>';
  }
  function empty(msg) { return '<div class="ud-empty">' + esc(msg || '暂无数据') + '</div>'; }
  function subTitle(text) { return '<div class="ud-card-sub ud-sec-sub">' + esc(text) + '</div>'; }

  /* ---------- 页头 ---------- */
  function renderHead() {
    const u = state.data.user;
    const roleCls = u.role === '管理员' ? 'ud-badge-admin' : 'ud-badge-normal';
    const statusCls = u.status === '启用' ? 'ud-badge-on' : 'ud-badge-off';
    const actions = [];
    actions.push('<button class="btn btn-sm" type="button" data-ud-action="edit">编辑资料</button>');
    actions.push('<button class="btn btn-sm" type="button" data-ud-action="password">重置密码</button>');
    if (!u.is_self) {
      actions.push('<button class="btn btn-sm" type="button" data-ud-action="toggle">' + (u.status === '启用' ? '停用账号' : '启用账号') + '</button>');
      actions.push('<button class="btn btn-sm btn-danger" type="button" data-ud-action="delete">删除账号</button>');
    }
    headEl.innerHTML =
      '<div class="ud-head-top">' +
        '<a class="btn btn-sm ud-back" href="/system/users-management" data-mobile-back="1">← 返回用户管理</a>' +
        '<div class="ud-identity"><div class="ud-title-row">' +
          '<h1 class="ud-title">' + esc(u.display_name) + '</h1>' +
          (u.is_self ? '<span class="ud-self-tag">当前账号</span>' : '') +
          badge(u.role, roleCls) + badge(u.status, statusCls) +
        '</div><div class="ud-sub">@' + esc(u.username) + ' · 用户 ID ' + u.id + '</div></div>' +
      '</div>' +
      '<div class="ud-head-actions">' + actions.join('') + '</div>';
  }

  /* ---------- 直接展示的两块：账号信息 + 身材数据 ---------- */
  function buildAccountCard() {
    const d = state.data;
    const u = d.user;
    const s = d.summary;
    const overview = '<div class="ud-mini-stats">' +
      mini('访问记录', d.access.total) + mini('登录', d.access.login_count) +
      mini('运动', s.sport_total) + mini('随记', s.notes_total) +
      mini('AI 会话', s.conversation_total) +
      mini('最近登录', s.last_login ? fmt(s.last_login) : '—') + '</div>';
    const info = kv([
      ['用户 ID', esc(u.id)],
      ['用户名', esc(u.username)],
      ['昵称', esc(u.display_name)],
      ['性别', esc(u.gender || '未填写')],
      ['年龄', u.age != null ? esc(u.age) + ' 岁' : '未填写'],
      ['角色', badge(u.role, u.role === '管理员' ? 'ud-badge-admin' : 'ud-badge-normal')],
      ['状态', badge(u.status, u.status === '启用' ? 'ud-badge-on' : 'ud-badge-off')],
      ['注册时间', esc(fmt(u.created_at))],
      ['更新时间', esc(fmt(u.updated_at))],
    ]);
    return card('账号信息', '注册与基础资料', overview + info, true);
  }

  function buildBodyHtml() {
    const body = state.data.body;
    const latest = body.latest || {};
    const basic = latest.basic;
    const dims = latest.dimensions;
    const goal = latest.basic_goal;
    const goalDims = latest.dimensions_goal;
    const dimLabels = {
      neck_cm: '颈围', shoulder_width_cm: '肩宽', arm_circ_cm: '臂围', chest_circ_cm: '胸围',
      waist_circ_cm: '腰围', hip_circ_cm: '臀围', thigh_circ_cm: '大腿围', calf_circ_cm: '小腿围',
    };
    const targetLabels = {
      target_arm_circ_cm: '目标臂围', target_chest_circ_cm: '目标胸围', target_waist_circ_cm: '目标腰围',
      target_hip_circ_cm: '目标臀围', target_thigh_circ_cm: '目标大腿围', target_calf_circ_cm: '目标小腿围',
    };
    let html = '<div class="ud-mini-stats">' +
      mini('基础记录', body.counts.basic) + mini('基础目标', body.counts.basic_goal) +
      mini('围度记录', body.counts.dimensions) + mini('围度目标', body.counts.dimensions_goal) + '</div>';
    if (basic) {
      html += subTitle('最新基础（' + fmtDate(basic.record_date) + '）') + kv([
        ['身高', fmtNum(basic.height_cm) + ' cm'],
        ['体重', fmtNum(basic.weight_kg) + ' kg'],
        ['体脂率', fmtNum(basic.body_fat_pct) + ' %'],
        ['更新时间', esc(fmt(basic.updated_at))],
      ]);
    }
    if (goal) {
      html += subTitle('最新目标（' + fmtDate(goal.record_date) + '）') +
        kv([['目标体重', fmtNum(goal.target_weight_kg) + ' kg'], ['目标体脂率', fmtNum(goal.target_body_fat_pct) + ' %']]);
    }
    if (dims) {
      const dp = [];
      Object.keys(dimLabels).forEach(function (k) {
        if (dims[k] != null) dp.push([dimLabels[k], fmtNum(dims[k]) + ' cm']);
      });
      if (dp.length) html += subTitle('最新围度（' + fmtDate(dims.record_date) + '）') + kv(dp);
    }
    if (goalDims) {
      const gp = [];
      Object.keys(targetLabels).forEach(function (k) {
        if (goalDims[k] != null) gp.push([targetLabels[k], fmtNum(goalDims[k]) + ' cm']);
      });
      if (gp.length) html += subTitle('最新目标围度（' + fmtDate(goalDims.record_date) + '）') + kv(gp);
    }
    if (!basic && !dims && !goal && !goalDims) html += empty('暂无身材数据');
    return html;
  }

  /* ---------- 弹窗内容构造器 ---------- */
  function buildTimelineHtml() {
    const tl = state.data.timeline || [];
    if (!tl.length) return empty('暂无活动痕迹');
    const labelMap = { access: '访问', training: '健身', swim: '游泳', dance: '舞蹈', body: '身材', notes: '随记', state: '状态', report: '报告', advice: '建议', agent: 'AI' };
    return '<div class="ud-timeline">' + tl.map(function (e) {
      return '<div class="ud-event"><span class="ud-event-time">' + esc(fmt(e.time)) + '</span>' +
        badge(labelMap[e.kind] || e.kind, 'ud-badge-info') +
        '<div><div class="ud-event-title">' + esc(e.title) + '</div>' +
        (e.detail ? '<div class="ud-event-detail">' + esc(e.detail) + '</div>' : '') + '</div></div>';
    }).join('') + '</div>';
  }

  function buildAccessHtml() {
    const acc = state.data.access;
    const logs = acc.logs || [];
    const actionLabels = { login: '登录成功', login_failed: '登录失败', logout: '退出登录', page: '页面访问' };
    const actionCls = { login: 'ud-badge-on', login_failed: 'ud-badge-off', logout: 'ud-badge-normal', page: 'ud-badge-info' };
    const rows = logs.map(function (l) {
      return '<tr>' +
        '<td class="ud-nowrap">' + esc(fmt(l.created_at)) + '</td>' +
        '<td>' + badge(actionLabels[l.action] || l.action, actionCls[l.action] || 'ud-badge-info') + '</td>' +
        '<td><span class="ud-path">' + esc(l.method + ' ' + (l.path || '') + (l.query ? '?' + l.query : '')) + '</span></td>' +
        '<td class="ud-nowrap">' + (l.status_code != null ? esc(l.status_code) : '—') + '</td>' +
        '<td class="ud-nowrap">' + esc(l.ip || '—') + '</td>' +
        '<td><span class="ud-ua" title="' + esc(l.user_agent || '') + '">' + esc(l.user_agent || '—') + '</span></td>' +
      '</tr>';
    });
    const pager = '<div class="ud-log-pages"><span class="ud-log-info">共 ' + esc(acc.total) + ' 条' +
      (acc.pages ? '，第 ' + esc(acc.page) + ' / ' + esc(acc.pages) + ' 页' : '') + '</span>' +
      '<div class="ud-log-btns"><button class="btn btn-sm" type="button" data-log-page="prev"' + (acc.page <= 1 ? ' disabled' : '') + '>上一页</button>' +
      '<button class="btn btn-sm" type="button" data-log-page="next"' + (!acc.pages || acc.page >= acc.pages ? ' disabled' : '') + '>下一页</button></div></div>';
    return table(['时间', '动作', '请求', '状态', 'IP', 'User-Agent'], rows) + pager;
  }

  function buildSportHtml(kind) {
    const block = state.data.sports[kind];
    const recent = block.recent || [];
    const stats = '<div class="ud-mini-stats">' +
      mini('总计', block.total) + mini('记录', block.recorded) + mini('计划', block.planned) +
      mini('累计时长', fmtDur(block.duration_s)) + mini('累计热量', fmtNum(block.calories) + ' kcal') +
      mini('最近日期', block.latest_date || '—') + '</div>';
    const rows = recent.map(function (r) {
      return '<tr><td class="ud-nowrap">' + esc(r.date) + '</td><td>' + esc(r.status === 'planned' ? '计划' : '记录') +
        '</td><td class="ud-nowrap">' + esc(fmtDur(r.duration_s)) + '</td><td class="ud-nowrap">' + fmtNum(r.calories) +
        '</td><td>' + esc(r.summary || '—') + (r.remark ? '<div class="ud-muted">' + esc(r.remark) + '</div>' : '') + '</td></tr>';
    });
    return stats + table(['日期', '状态', '时长', '热量', '内容 / 备注'], rows);
  }

  function buildCycleHtml() {
    const cy = state.data.cycle;
    let html = '<div class="ud-mini-stats">' +
      mini('月经记录', cy.record_count) + mini('周期日志', cy.log_count) + '</div>';
    html += kv([
      ['参考周期', cy.setting ? esc(cy.setting.cycle_length) + ' 天' : '未设置'],
      ['参考经期', cy.setting ? esc(cy.setting.period_length) + ' 天' : '未设置'],
      ['最近月经', cy.latest_record ? esc(cy.latest_record.start_date) + (cy.latest_record.end_date ? ' ~ ' + esc(cy.latest_record.end_date) : '（未填结束）') : '—'],
      ['最近日志', cy.latest_log ? esc(cy.latest_log.log_date) + (cy.latest_log.note ? ' · ' + esc(cy.latest_log.note) : '') : '—'],
    ]);
    return html;
  }

  function buildStateHtml() {
    const rows = (state.data.state_records || []).map(function (st) {
      const l = st.latest;
      let val = '—', remark = '—';
      if (l) {
        if (st.key === 'mood') val = (l.state_labels || []).join('、') || '未选择';
        else if (st.key === 'appetite') val = l.level_label || APPETITE_CN[l.level] || '—';
        else val = l.star != null ? l.star + ' 星' : '未评分';
        remark = l.remark || '—';
      }
      return '<tr><td>' + esc(st.label) + '</td><td class="ud-nowrap">' + esc(st.count) + '</td>' +
        '<td class="ud-nowrap">' + (l ? esc(l.date) : '—') + '</td><td>' + esc(val) + '</td><td>' + esc(remark) + '</td></tr>';
    });
    return table(['类型', '记录数', '最近日期', '最近评分', '最近备注'], rows);
  }

  function buildHealthProfileHtml() {
    const hp = state.data.health_profile;
    let html = '<div class="ud-mini-stats">' +
      mini('专项', hp.skill_count) + mini('套数', hp.set_count) +
      mini('题目', hp.question_count) + mini('已答', hp.answered_count) + '</div>';
    if (hp.sets && hp.sets.length) {
      html += hp.sets.map(function (st, idx) {
        const answered = st.questions.filter(function (q) { return q.answered; }).length;
        return '<details class="ud-hp-set"' + (idx < 2 ? ' open' : '') + '><summary>' +
          '<span>' + esc(st.skill_name) + '</span>' +
          '<span class="ud-hp-meta">' + esc(st.set_id) + ' · ' + st.questions.length + ' 题 / 已答 ' + answered + ' · ' + esc(fmt(st.generated_at)) + '</span>' +
          '</summary><div>' + st.questions.map(function (q) {
            return '<div class="ud-hp-q"><div class="ud-hp-label">' + esc(q.local_key) + ' · ' + esc(q.label) + '</div>' +
              '<div class="ud-hp-answer">' + (q.answered ? esc(q.answer) : '<span class="ud-muted">未回答</span>') + '</div></div>';
          }).join('') + '</div></details>';
      }).join('');
    } else {
      html += empty('暂无健康档案');
    }
    return html;
  }

  function buildNotesHtml() {
    const nt = state.data.notes;
    let html = '<div class="ud-mini-stats">' +
      mini('便签', nt.sticky_count) + mini('笔记', nt.note_count) + mini('已删除', nt.deleted_count) +
      mini('总字数', nt.char_count) + mini('向量块', nt.chunk_count) + mini('修订快照', nt.revision_count) + '</div>';
    html += table(['类型', '标题', '字数', '置顶', '更新时间'], (nt.recent || []).map(function (n) {
      return '<tr><td>' + esc(n.note_type === 'sticky' ? '便签' : '笔记') + '</td><td>' + esc(n.title || '（无标题）') + '</td>' +
        '<td class="ud-nowrap">' + esc(n.char_count) + '</td><td>' + (n.pinned ? '是' : '否') + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(n.updated_at)) + '</td></tr>';
    }));
    return html;
  }

  function buildReportsHtml() {
    const rp = state.data.reports;
    let html = '<div class="ud-mini-stats">' + mini('总计', rp.total) + mini('周报', rp.weekly) + mini('月报', rp.monthly) + '</div>';
    html += table(['类型', '周期', '状态', '主题', '生成时间'], (rp.recent || []).map(function (r) {
      return '<tr><td>' + esc(r.period_type === 'weekly' ? '周报' : '月报') + '</td>' +
        '<td class="ud-nowrap">' + esc(r.period_start) + (r.period_end && r.period_end !== r.period_start ? ' ~ ' + esc(r.period_end) : '') + '</td>' +
        '<td>' + esc(r.status) + '</td><td>' + esc(r.headline || '—') + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(r.generated_at || r.created_at)) + '</td></tr>';
    }));
    return html;
  }

  function buildAdviceHtml() {
    const adv = state.data.daily_advice;
    let html = '<div class="ud-mini-stats">' + mini('总条数', adv.total) + '</div>';
    if (adv.latest) {
      const a = adv.latest;
      html += kv([
        ['日期', esc(a.advice_date)],
        ['状态', esc(a.status)],
        ['结论', esc(a.verdict || '—')],
        ['建议强度', esc(a.intensity || '—')],
        ['训练安排', esc(a.focus || '—')],
        ['更新时间', esc(fmt(a.updated_at || a.generated_at))],
      ]);
      if (a.text) html += '<div class="ud-hp-q" style="padding:8px 0 0"><div class="ud-hp-answer">' + esc(a.text) + '</div></div>';
    } else {
      html += empty('暂无每日建议');
    }
    return html;
  }

  function buildAgentHtml() {
    const ag = state.data.agent;
    let html = '<div class="ud-mini-stats">' +
      mini('会话', ag.conversation_count) + mini('私有角色', ag.persona_count) +
      mini('私有技能', ag.skill_count) + mini('技能运行', ag.skill_run_count) +
      mini('最近运行', ag.latest_skill_run_at ? fmt(ag.latest_skill_run_at) : '—') + '</div>';
    html += subTitle('最近会话');
    html += table(['标题', '角色', '模型', '置顶', '最近消息', '创建时间'], (ag.conversations || []).map(function (c) {
      return '<tr><td>' + esc(c.title) + '</td><td>' + esc(c.persona_name || '通用') + '</td>' +
        '<td>' + esc(c.model_name || '默认') + '</td><td>' + (c.pinned ? '是' : '否') + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(c.last_message_at)) + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(c.created_at)) + '</td></tr>';
    }));
    if (ag.personas.length || ag.skills.length) {
      html += subTitle('私有角色 / 技能') +
        table(['类型', '名称', '标识', '状态', '更新时间'], [].concat(
          ag.personas.map(function (p) { return '<tr><td>角色</td><td>' + esc(p.name) + '</td><td>' + esc(p.persona_key) + '</td><td>' + esc(p.status) + '</td><td class="ud-nowrap">' + esc(fmt(p.updated_at)) + '</td></tr>'; }),
          ag.skills.map(function (s) { return '<tr><td>技能</td><td>' + esc(s.name) + '</td><td>' + esc(s.skill_key) + '</td><td>' + esc(s.status) + '</td><td class="ud-nowrap">' + esc(fmt(s.updated_at)) + '</td></tr>'; })
        ));
    }
    return html;
  }

  const SECTIONS = [
    { key: 'timeline', label: '活动时间线', hint: function (d) { return '最近 ' + (d.timeline || []).length + ' 条动态'; }, render: buildTimelineHtml },
    { key: 'access', label: '访问记录', hint: function (d) { return d.access.total + ' 条 · 登录 ' + d.access.login_count + ' 次'; }, render: buildAccessHtml },
    { key: 'training', label: '健身训练', hint: function (d) { return d.sports.training.total + ' 条记录'; }, render: function () { return buildSportHtml('training'); } },
    { key: 'swim', label: '游泳', hint: function (d) { return d.sports.swim.total + ' 条记录'; }, render: function () { return buildSportHtml('swim'); } },
    { key: 'dance', label: '舞蹈', hint: function (d) { return d.sports.dance.total + ' 条记录'; }, render: function () { return buildSportHtml('dance'); } },
    { key: 'cycle', label: '生理周期', hint: function (d) { return '月经 ' + d.cycle.record_count + ' 条 · 日志 ' + d.cycle.log_count + ' 条'; }, render: buildCycleHtml },
    { key: 'state_records', label: '状态记录', hint: function (d) { return (d.state_records || []).length + ' 类状态'; }, render: buildStateHtml },
    { key: 'health_profile', label: '健康档案', hint: function (d) { return d.health_profile.set_count + ' 套 · 已答 ' + d.health_profile.answered_count + '/' + d.health_profile.question_count; }, render: buildHealthProfileHtml },
    { key: 'notes', label: '随记', hint: function (d) { return '便签 ' + d.notes.sticky_count + ' · 笔记 ' + d.notes.note_count; }, render: buildNotesHtml },
    { key: 'reports', label: 'AI 运动报告', hint: function (d) { return d.reports.total + ' 份'; }, render: buildReportsHtml },
    { key: 'daily_advice', label: '每日训练建议', hint: function (d) { return d.daily_advice.total + ' 条'; }, render: buildAdviceHtml },
    { key: 'agent', label: 'AI 助手', hint: function (d) { return '会话 ' + d.agent.conversation_count + ' · 角色 ' + d.agent.persona_count + ' · 技能 ' + d.agent.skill_count; }, render: buildAgentHtml },
  ];

  function renderBody() {
    const d = state.data;
    const buttons = SECTIONS.map(function (sec) {
      return '<button class="ud-sec-btn" type="button" data-ud-section="' + sec.key + '">' +
        '<span class="ud-sec-name">' + esc(sec.label) + '</span>' +
        '<span class="ud-sec-hint">' + esc(sec.hint(d)) + '</span>' +
        '<span class="ud-sec-arrow">查看 →</span></button>';
    }).join('');
    bodyEl.innerHTML =
      '<div class="ud-primary-grid">' +
        buildAccountCard() +
        card('身材数据', '身高 / 体重 / 体脂 / 围度', buildBodyHtml(), true) +
      '</div>' +
      '<section class="ud-card ud-more-card">' +
        '<div class="ud-card-head"><span class="ud-card-title">更多数据</span><span class="ud-card-sub">点击按钮弹窗查看</span></div>' +
        '<div class="ud-card-body"><div class="ud-btn-grid">' + buttons + '</div></div>' +
      '</section>';
  }

  function openSection(key) {
    const def = SECTIONS.find(function (s) { return s.key === key; });
    if (!def || !state.data || !sectionBodyEl) return;
    state.sectionKey = key;
    sectionTitleEl.textContent = def.label;
    sectionBodyEl.innerHTML = def.render(state.data);
    sectionBodyEl.scrollTop = 0;
    App.openModal('udSectionModal');
  }

  /* ---------- 数据加载与操作 ---------- */
  async function load(logPage, keepSection) {
    if (logPage != null) state.logPage = logPage;
    try {
      const data = await App.api(API + USER_ID + '?log_page=' + state.logPage + '&log_page_size=50');
      state.data = data;
      renderHead();
      renderBody();
      if (keepSection) openSection(keepSection);
    } catch (err) {
      headEl.innerHTML = '<a class="btn btn-sm" href="/system/users-management" data-mobile-back="1">← 返回用户管理</a>';
      bodyEl.innerHTML = '<div class="ud-error">' + esc(err.message || '加载失败') + '</div>';
    }
  }

  function openEdit() {
    const u = state.data.user;
    state.editing = u;
    U.userTitle.textContent = '编辑用户';
    U.userSub.textContent = '修改资料、角色与状态；用户名创建后不可修改。';
    U.fUsername.value = u.username;
    U.fDisplayName.value = u.display_name || '';
    U.fGender.value = u.gender || '';
    U.fAge.value = u.age != null ? String(u.age) : '';
    U.fRole.value = u.role;
    U.fStatus.value = u.status;
    const isSelf = u.id === CURRENT_ID;
    U.fRole.disabled = isSelf;
    U.fStatus.disabled = isSelf;
    U.selfNote.hidden = !isSelf;
    U.userSubmit.disabled = false;
    App.openModal('umUserModal');
    setTimeout(function () { U.fDisplayName.focus(); }, 30);
  }

  async function submitEdit(e) {
    e.preventDefault();
    const u = state.editing;
    if (!u) return;
    const ageRaw = U.fAge.value.trim();
    const payload = {
      display_name: U.fDisplayName.value.trim(),
      gender: U.fGender.value || null,
      age: ageRaw === '' ? null : Number(ageRaw),
      role: U.fRole.value,
      status: U.fStatus.value,
    };
    if (!payload.display_name) { App.toast('请填写昵称', true); return; }
    if (ageRaw !== '' && (!Number.isInteger(payload.age) || payload.age < 1 || payload.age > 120)) {
      App.toast('年龄需为 1~120 的整数', true);
      return;
    }
    U.userSubmit.disabled = true;
    try {
      await App.api(API + u.id, { method: 'PUT', body: payload });
      App.closeModal('umUserModal');
      App.toast('已保存');
      await load();
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      U.userSubmit.disabled = false;
    }
  }

  function openPwd() {
    const u = state.data.user;
    state.pwdTarget = u;
    U.pwdTarget.textContent = u.display_name + ' (@' + u.username + ')';
    U.pwdNew.value = '';
    U.pwdConfirm.value = '';
    U.pwdSubmit.disabled = false;
    App.openModal('umPwdModal');
    setTimeout(function () { U.pwdNew.focus(); }, 30);
  }

  async function submitPwd(e) {
    e.preventDefault();
    const u = state.pwdTarget;
    if (!u) return;
    const pwd = U.pwdNew.value;
    if (!pwd || pwd.length < 6) { App.toast('新密码至少 6 位', true); return; }
    if (pwd !== U.pwdConfirm.value) { App.toast('两次输入的密码不一致', true); return; }
    U.pwdSubmit.disabled = true;
    try {
      await App.api(API + u.id + '/reset-password', { method: 'POST', body: { password: pwd } });
      App.closeModal('umPwdModal');
      App.toast('已重置密码');
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      U.pwdSubmit.disabled = false;
    }
  }

  async function toggleStatus() {
    const u = state.data.user;
    const next = u.status === '启用' ? '停用' : '启用';
    if (next === '停用') {
      const ok = await App.confirmDialog({
        title: '停用账号',
        message: '停用后「' + u.display_name + '」将无法登录，已有数据保留。',
        confirmText: '停用',
      });
      if (!ok) return;
    }
    try {
      await App.api(API + u.id + '/status', { method: 'POST', body: { status: next } });
      App.toast(next === '启用' ? '已启用该账号' : '已停用该账号');
      await load();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function removeUser() {
    const u = state.data.user;
    const ok = await App.confirmDialog({
      title: '删除账号',
      message: '将永久删除「' + u.display_name + ' (@' + u.username + ')」及其全部健康与运动数据、AI 会话和随记，不可恢复。',
      confirmText: '确认删除',
    });
    if (!ok) return;
    try {
      await App.api(API + u.id, { method: 'DELETE' });
      App.toast('已删除账号');
      setTimeout(function () { location.href = '/system/users-management'; }, 300);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  /* ---------- 事件绑定 ---------- */
  headEl.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-ud-action]');
    if (!btn) return;
    const action = btn.dataset.udAction;
    if (action === 'edit') openEdit();
    else if (action === 'password') openPwd();
    else if (action === 'toggle') toggleStatus();
    else if (action === 'delete') removeUser();
  });

  bodyEl.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-ud-section]');
    if (btn) openSection(btn.dataset.udSection);
  });

  if (sectionBodyEl) {
    sectionBodyEl.addEventListener('click', function (e) {
      const btn = e.target.closest('[data-log-page]');
      if (!btn || btn.disabled || !state.data) return;
      const dir = btn.dataset.logPage;
      const acc = state.data.access;
      if (dir === 'prev' && acc.page > 1) load(acc.page - 1, 'access');
      if (dir === 'next' && acc.page < acc.pages) load(acc.page + 1, 'access');
    });
  }

  U.userForm.addEventListener('submit', submitEdit);
  U.pwdForm.addEventListener('submit', submitPwd);
  function bindModalClose(modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.addEventListener('click', function (e) { if (e.target === modal) App.closeModal(modalId); });
    modal.querySelectorAll('[data-close="' + modalId + '"]').forEach(function (btn) {
      btn.addEventListener('click', function () { App.closeModal(modalId); });
    });
  }
  bindModalClose('umUserModal');
  bindModalClose('umPwdModal');
  bindModalClose('udSectionModal');

  load();
})();