/* 系统设置 · 用户详情：全量档案、各模块数据痕迹、访问记录与活动时间线 */
(function () {
  const API = '/api/system/users-management/users/';
  const pageEl = document.querySelector('.ud-page');
  if (!pageEl) return;
  const USER_ID = Number(pageEl.dataset.userId || 0);
  const CURRENT_ID = Number(pageEl.dataset.currentUserId || 0);
  const headEl = document.getElementById('udHead');
  const bodyEl = document.getElementById('udBody');

  const esc = App.escapeHtml.bind(App);
  const state = { data: null, logPage: 1, pwdTarget: null, editing: null };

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
        '<a class="btn btn-sm ud-back" href="/system/users-management">← 返回用户管理</a>' +
        '<div class="ud-identity"><div class="ud-title-row">' +
          '<h1 class="ud-title">' + esc(u.display_name) + '</h1>' +
          (u.is_self ? '<span class="ud-self-tag">当前账号</span>' : '') +
          badge(u.role, roleCls) + badge(u.status, statusCls) +
        '</div><div class="ud-sub">@' + esc(u.username) + ' · 用户 ID ' + u.id + '</div></div>' +
      '</div>' +
      '<div class="ud-head-actions">' + actions.join('') + '</div>';
  }

  function renderBody() {
    const d = state.data;
    const u = d.user;
    const s = d.summary;
    const parts = [];

    // 概览统计
    parts.push('<div class="ud-stats">' +
      '<div class="ud-stat"><span class="ud-stat-label">访问记录</span><span class="ud-stat-value num">' + esc(d.access.total) + '</span><span class="ud-stat-sub">页面与登录痕迹</span></div>' +
      '<div class="ud-stat"><span class="ud-stat-label">登录次数</span><span class="ud-stat-value num">' + esc(d.access.login_count) + '</span><span class="ud-stat-sub">失败 ' + esc(d.access.login_failed_count) + ' 次</span></div>' +
      '<div class="ud-stat"><span class="ud-stat-label">最近登录</span><span class="ud-stat-value" style="font-size:13px">' + esc(fmt(s.last_login)) + '</span><span class="ud-stat-sub">最新登录时间</span></div>' +
      '<div class="ud-stat"><span class="ud-stat-label">运动记录</span><span class="ud-stat-value num">' + esc(s.sport_total) + '</span><span class="ud-stat-sub">健身 / 游泳 / 舞蹈</span></div>' +
      '<div class="ud-stat"><span class="ud-stat-label">随记 / AI 会话</span><span class="ud-stat-value num">' + esc(s.notes_total) + ' / ' + esc(s.conversation_total) + '</span><span class="ud-stat-sub">便签+笔记 / 对话</span></div>' +
    '</div>');

    // 账号信息
    parts.push(card('账号信息', '注册与基础资料', kv([
      ['用户 ID', esc(u.id)],
      ['用户名', esc(u.username)],
      ['昵称', esc(u.display_name)],
      ['性别', esc(u.gender || '未填写')],
      ['年龄', u.age != null ? esc(u.age) + ' 岁' : '未填写'],
      ['角色', badge(u.role, u.role === '管理员' ? 'ud-badge-admin' : 'ud-badge-normal')],
      ['状态', badge(u.status, u.status === '启用' ? 'ud-badge-on' : 'ud-badge-off')],
      ['注册时间', esc(fmt(u.created_at))],
      ['更新时间', esc(fmt(u.updated_at))],
    ]), true));

    // 活动时间线
    const tl = d.timeline || [];
    const tlHtml = tl.length ? '<div class="ud-timeline">' + tl.map(function (e) {
      const labelMap = { access: '访问', training: '健身', swim: '游泳', dance: '舞蹈', body: '身材', notes: '随记', state: '状态', report: '报告', advice: '建议', agent: 'AI' };
      return '<div class="ud-event"><span class="ud-event-time">' + esc(fmt(e.time)) + '</span>' +
        badge(labelMap[e.kind] || e.kind, 'ud-badge-info') +
        '<div><div class="ud-event-title">' + esc(e.title) + '</div>' +
        (e.detail ? '<div class="ud-event-detail">' + esc(e.detail) + '</div>' : '') + '</div></div>';
    }).join('') + '</div>' : empty('暂无活动痕迹');
    parts.push(card('活动时间线', '最近 30 条动态汇总', tlHtml, true));

    // 访问记录
    const logs = d.access.logs || [];
    const actionLabels = { login: '登录成功', login_failed: '登录失败', logout: '退出登录', page: '页面访问' };
    const actionCls = { login: 'ud-badge-on', login_failed: 'ud-badge-off', logout: 'ud-badge-normal', page: 'ud-badge-info' };
    const logRows = logs.map(function (l) {
      return '<tr>' +
        '<td class="ud-nowrap">' + esc(fmt(l.created_at)) + '</td>' +
        '<td>' + badge(actionLabels[l.action] || l.action, actionCls[l.action] || 'ud-badge-info') + '</td>' +
        '<td><span class="ud-path">' + esc(l.method + ' ' + (l.path || '') + (l.query ? '?' + l.query : '')) + '</span></td>' +
        '<td class="ud-nowrap">' + (l.status_code != null ? esc(l.status_code) : '—') + '</td>' +
        '<td class="ud-nowrap">' + esc(l.ip || '—') + '</td>' +
        '<td><span class="ud-ua" title="' + esc(l.user_agent || '') + '">' + esc(l.user_agent || '—') + '</span></td>' +
      '</tr>';
    });
    const logPager = '<div class="ud-log-pages"><span class="ud-log-info">共 ' + esc(d.access.total) + ' 条' +
      (d.access.pages ? '，第 ' + esc(d.access.page) + ' / ' + esc(d.access.pages) + ' 页' : '') + '</span>' +
      '<div class="ud-log-btns"><button class="btn btn-sm" type="button" data-log-page="prev"' + (d.access.page <= 1 ? ' disabled' : '') + '>上一页</button>' +
      '<button class="btn btn-sm" type="button" data-log-page="next"' + (!d.access.pages || d.access.page >= d.access.pages ? ' disabled' : '') + '>下一页</button></div></div>';
    parts.push(card('访问记录', '登录、登出与页面访问痕迹', table(['时间', '动作', '请求', '状态', 'IP', 'User-Agent'], logRows) + logPager, true));

    // 身材数据
    const body = d.body;
    const bodyLatest = body.latest || {};
    const basic = bodyLatest.basic;
    const dims = bodyLatest.dimensions;
    const dimLabels = {
      neck_cm: '颈围', shoulder_width_cm: '肩宽', arm_circ_cm: '臂围', chest_circ_cm: '胸围',
      waist_circ_cm: '腰围', hip_circ_cm: '臀围', thigh_circ_cm: '大腿围', calf_circ_cm: '小腿围',
    };
    const goal = bodyLatest.basic_goal;
    const goalDims = bodyLatest.dimensions_goal;
    let bodyHtml = '<div class="ud-mini-stats">' +
      mini('基础记录', body.counts.basic) + mini('基础目标', body.counts.basic_goal) +
      mini('围度记录', body.counts.dimensions) + mini('围度目标', body.counts.dimensions_goal) + '</div>';
    if (basic) {
      bodyHtml += '<div class="ud-card-sub" style="margin-bottom:6px">最新基础（' + esc(fmtDate(basic.record_date)) + '）</div>' +
        kv([
          ['身高', fmtNum(basic.height_cm) + ' cm'],
          ['体重', fmtNum(basic.weight_kg) + ' kg'],
          ['体脂率', fmtNum(basic.body_fat_pct) + ' %'],
          ['更新时间', esc(fmt(basic.updated_at))],
        ]);
    }
    if (goal) {
      bodyHtml += '<div class="ud-card-sub" style="margin:10px 0 6px">最新目标（' + esc(fmtDate(goal.record_date)) + '）</div>' +
        kv([['目标体重', fmtNum(goal.target_weight_kg) + ' kg'], ['目标体脂率', fmtNum(goal.target_body_fat_pct) + ' %']]);
    }
    if (dims) {
      const dp = [];
      Object.keys(dimLabels).forEach(function (k) {
        if (dims[k] != null) dp.push([dimLabels[k], fmtNum(dims[k]) + ' cm']);
      });
      if (dp.length) {
        bodyHtml += '<div class="ud-card-sub" style="margin:10px 0 6px">最新围度（' + esc(fmtDate(dims.record_date)) + '）</div>' + kv(dp);
      }
    }
    if (goalDims) {
      const targetLabels = {
        target_arm_circ_cm: '目标臂围', target_chest_circ_cm: '目标胸围', target_waist_circ_cm: '目标腰围',
        target_hip_circ_cm: '目标臀围', target_thigh_circ_cm: '目标大腿围', target_calf_circ_cm: '目标小腿围',
      };
      const gp = [];
      Object.keys(targetLabels).forEach(function (k) {
        if (goalDims[k] != null) gp.push([targetLabels[k], fmtNum(goalDims[k]) + ' cm']);
      });
      if (gp.length) bodyHtml += '<div class="ud-card-sub" style="margin:10px 0 6px">最新目标围度（' + esc(fmtDate(goalDims.record_date)) + '）</div>' + kv(gp);
    }
    if (!basic && !dims && !goal && !goalDims) bodyHtml += empty('暂无身材数据');
    parts.push(card('身材数据', '身高 / 体重 / 体脂 / 围度', bodyHtml));

    // 三项运动
    function sportHtml(kind, block) {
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
    parts.push(card('健身训练', '最近 8 条', sportHtml('training', d.sports.training)));
    parts.push(card('游泳', '最近 8 条', sportHtml('swim', d.sports.swim)));
    parts.push(card('舞蹈', '最近 8 条', sportHtml('dance', d.sports.dance)));

    // 生理周期
    const cy = d.cycle;
    let cyHtml = '<div class="ud-mini-stats">' +
      mini('月经记录', cy.record_count) + mini('周期日志', cy.log_count) + '</div>';
    cyHtml += kv([
      ['参考周期', cy.setting ? esc(cy.setting.cycle_length) + ' 天' : '未设置'],
      ['参考经期', cy.setting ? esc(cy.setting.period_length) + ' 天' : '未设置'],
      ['最近月经', cy.latest_record ? esc(cy.latest_record.start_date) + (cy.latest_record.end_date ? ' ~ ' + esc(cy.latest_record.end_date) : '（未填结束）') : '—'],
      ['最近日志', cy.latest_log ? esc(cy.latest_log.log_date) + (cy.latest_log.note ? ' · ' + esc(cy.latest_log.note) : '') : '—'],
    ]);
    parts.push(card('生理周期', '参考值与最近记录', cyHtml));

    // 状态记录
    const stateRows = (d.state_records || []).map(function (st) {
      const l = st.latest;
      let val = '—', remark = '—';
      if (l) {
        if (st.key === 'mood') val = (l.state_labels || []).join('、') || '未选择';
        else val = l.star != null ? l.star + ' 星' : '未评分';
        remark = l.remark || '—';
      }
      return '<tr><td>' + esc(st.label) + '</td><td class="ud-nowrap">' + esc(st.count) + '</td>' +
        '<td class="ud-nowrap">' + (l ? esc(l.date) : '—') + '</td><td>' + esc(val) + '</td><td>' + esc(remark) + '</td></tr>';
    });
    parts.push(card('状态记录', '五类状态按天记录', table(['类型', '记录数', '最近日期', '最近评分', '最近备注'], stateRows)));

    // 健康档案
    const hp = d.health_profile;
    let hpHtml = '<div class="ud-mini-stats">' +
      mini('专项', hp.skill_count) + mini('套数', hp.set_count) +
      mini('题目', hp.question_count) + mini('已答', hp.answered_count) + '</div>';
    if (hp.sets && hp.sets.length) {
      hpHtml += hp.sets.map(function (st, idx) {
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
      hpHtml += empty('暂无健康档案');
    }
    parts.push(card('健康档案', '按专项成套展示全部问题与回答', hpHtml, true));

    // 随记
    const nt = d.notes;
    let noteHtml = '<div class="ud-mini-stats">' +
      mini('便签', nt.sticky_count) + mini('笔记', nt.note_count) + mini('已删除', nt.deleted_count) +
      mini('总字数', nt.char_count) + mini('向量块', nt.chunk_count) + mini('修订快照', nt.revision_count) + '</div>';
    noteHtml += table(['类型', '标题', '字数', '置顶', '更新时间'], (nt.recent || []).map(function (n) {
      return '<tr><td>' + esc(n.note_type === 'sticky' ? '便签' : '笔记') + '</td><td>' + esc(n.title || '（无标题）') + '</td>' +
        '<td class="ud-nowrap">' + esc(n.char_count) + '</td><td>' + (n.pinned ? '是' : '否') + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(n.updated_at)) + '</td></tr>';
    }));
    parts.push(card('随记', '标签/笔记、字数与最近记录', noteHtml));

    // 报告
    const rp = d.reports;
    let rpHtml = '<div class="ud-mini-stats">' + mini('总计', rp.total) + mini('周报', rp.weekly) + mini('月报', rp.monthly) + '</div>';
    rpHtml += table(['类型', '周期', '状态', '主题', '生成时间'], (rp.recent || []).map(function (r) {
      return '<tr><td>' + esc(r.period_type === 'weekly' ? '周报' : '月报') + '</td>' +
        '<td class="ud-nowrap">' + esc(r.period_start) + (r.period_end && r.period_end !== r.period_start ? ' ~ ' + esc(r.period_end) : '') + '</td>' +
        '<td>' + esc(r.status) + '</td><td>' + esc(r.headline || '—') + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(r.generated_at || r.created_at)) + '</td></tr>';
    }));
    parts.push(card('AI 运动报告', '周报 / 月报', rpHtml));

    // 每日建议
    const adv = d.daily_advice;
    let advHtml = '<div class="ud-mini-stats">' + mini('总条数', adv.total) + '</div>';
    if (adv.latest) {
      const a = adv.latest;
      advHtml += kv([
        ['日期', esc(a.advice_date)],
        ['状态', esc(a.status)],
        ['结论', esc(a.verdict || '—')],
        ['建议强度', esc(a.intensity || '—')],
        ['训练安排', esc(a.focus || '—')],
        ['更新时间', esc(fmt(a.updated_at || a.generated_at))],
      ]);
      if (a.text) advHtml += '<div class="ud-hp-q" style="padding:8px 0 0"><div class="ud-hp-answer">' + esc(a.text) + '</div></div>';
    } else {
      advHtml += empty('暂无每日建议');
    }
    parts.push(card('每日训练建议', '最近一条', advHtml));

    // AI 助手
    const ag = d.agent;
    let agHtml = '<div class="ud-mini-stats">' +
      mini('会话', ag.conversation_count) + mini('私有角色', ag.persona_count) +
      mini('私有技能', ag.skill_count) + mini('技能运行', ag.skill_run_count) +
      mini('最近运行', ag.latest_skill_run_at ? fmt(ag.latest_skill_run_at) : '—') + '</div>';
    agHtml += '<div class="ud-card-sub" style="margin-bottom:6px">最近会话</div>';
    agHtml += table(['标题', '角色', '模型', '置顶', '最近消息', '创建时间'], (ag.conversations || []).map(function (c) {
      return '<tr><td>' + esc(c.title) + '</td><td>' + esc(c.persona_name || '通用') + '</td>' +
        '<td>' + esc(c.model_name || '默认') + '</td><td>' + (c.pinned ? '是' : '否') + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(c.last_message_at)) + '</td>' +
        '<td class="ud-nowrap">' + esc(fmt(c.created_at)) + '</td></tr>';
    }));
    if (ag.personas.length || ag.skills.length) {
      agHtml += '<div class="ud-card-sub" style="margin:12px 0 6px">私有角色 / 技能</div>' +
        table(['类型', '名称', '标识', '状态', '更新时间'], [].concat(
          ag.personas.map(function (p) { return '<tr><td>角色</td><td>' + esc(p.name) + '</td><td>' + esc(p.persona_key) + '</td><td>' + esc(p.status) + '</td><td class="ud-nowrap">' + esc(fmt(p.updated_at)) + '</td></tr>'; }),
          ag.skills.map(function (s) { return '<tr><td>技能</td><td>' + esc(s.name) + '</td><td>' + esc(s.skill_key) + '</td><td>' + esc(s.status) + '</td><td class="ud-nowrap">' + esc(fmt(s.updated_at)) + '</td></tr>'; })
        ));
    }
    parts.push(card('AI 助手', '会话、私有角色与技能', agHtml, true));

    bodyEl.innerHTML = '<div class="ud-grid">' + parts.join('') + '</div>';
  }

  async function load(logPage) {
    if (logPage != null) state.logPage = logPage;
    try {
      const data = await App.api(API + USER_ID + '?log_page=' + state.logPage + '&log_page_size=50');
      state.data = data;
      renderHead();
      renderBody();
    } catch (err) {
      headEl.innerHTML = '<a class="btn btn-sm" href="/system/users-management">← 返回用户管理</a>';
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
    const btn = e.target.closest('[data-log-page]');
    if (!btn || btn.disabled) return;
    const dir = btn.dataset.logPage;
    const acc = state.data && state.data.access;
    if (!acc) return;
    if (dir === 'prev' && acc.page > 1) load(acc.page - 1);
    if (dir === 'next' && acc.page < acc.pages) load(acc.page + 1);
  });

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

  load();
})();