/* 系统设置 · 用户管理：列表、筛选、新建/编辑、启停、重置密码、删除 */
(function () {
  const API = '/api/system/users-management';
  const pageEl = document.querySelector('.um-page');
  if (!pageEl) return;
  const CURRENT_ID = Number(pageEl.dataset.currentUserId || 0);

  const els = {
    tbody: document.getElementById('umTbody'),
    total: document.getElementById('umTotal'),
    active: document.getElementById('umActive'),
    disabled: document.getElementById('umDisabled'),
    admins: document.getElementById('umAdmins'),
    filters: document.getElementById('umFilters'),
    keyword: document.getElementById('umKeyword'),
    role: document.getElementById('umRole'),
    status: document.getElementById('umStatus'),
    reset: document.getElementById('umReset'),
    pageInfo: document.getElementById('umPageInfo'),
    prev: document.getElementById('umPrev'),
    next: document.getElementById('umNext'),
    userModal: document.getElementById('umUserModal'),
    userTitle: document.getElementById('umUserTitle'),
    userSub: document.getElementById('umUserSub'),
    userForm: document.getElementById('umUserForm'),
    fUsername: document.getElementById('umFUsername'),
    passwordField: document.getElementById('umPasswordField'),
    fPassword: document.getElementById('umFPassword'),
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

  const state = {
    page: 1,
    pages: 0,
    keyword: '',
    role: '',
    status: '',
    rows: [],
    editing: null,
    pwdTarget: null,
  };

  const esc = App.escapeHtml.bind(App);

  function fmtDate(iso) {
    if (!iso) return '—';
    return String(iso).replace('T', ' ').slice(0, 16);
  }

  function baseInfo(row) {
    const parts = [];
    if (row.gender) parts.push(row.gender);
    if (row.age != null) parts.push(row.age + '岁');
    return parts.length ? parts.join(' · ') : '—';
  }

  function rowHtml(row) {
    const roleCls = row.role === '管理员' ? 'um-badge-admin' : 'um-badge-normal';
    const statusCls = row.status === '启用' ? 'um-badge-on' : 'um-badge-off';
    const selfTag = row.is_self ? '<span class="um-self-tag">当前账号</span>' : '';
    const toggleLabel = row.status === '启用' ? '停用' : '启用';
    const toggleBtn = row.is_self
      ? ''
      : '<button class="btn btn-sm" type="button" data-action="toggle" data-id="' + row.id + '">' + toggleLabel + '</button>';
    const deleteBtn = row.is_self
      ? ''
      : '<button class="btn btn-sm btn-danger-text" type="button" data-action="delete" data-id="' + row.id + '">删除</button>';
    return '<tr>' +
      '<td class="um-cell-user" data-label="用户"><div class="um-user-cell">' +
        '<span class="um-user-name">' + esc(row.display_name) + selfTag + '</span>' +
        '<span class="um-user-id">@' + esc(row.username) + ' · ID ' + row.id + '</span>' +
      '</div></td>' +
      '<td data-label="性别 / 年龄">' + esc(baseInfo(row)) + '</td>' +
      '<td data-label="角色"><span class="um-badge ' + roleCls + '">' + esc(row.role) + '</span></td>' +
      '<td data-label="状态"><span class="um-badge ' + statusCls + '">' + esc(row.status) + '</span></td>' +
      '<td data-label="注册时间"><span class="um-date">' + esc(fmtDate(row.created_at)) + '</span></td>' +
      '<td class="um-cell-actions"><div class="um-actions">' +
        '<button class="btn btn-sm" type="button" data-action="detail" data-id="' + row.id + '">详情</button>' +
        '<button class="btn btn-sm" type="button" data-action="edit" data-id="' + row.id + '">编辑</button>' +
        '<button class="btn btn-sm" type="button" data-action="password" data-id="' + row.id + '">重置密码</button>' +
        toggleBtn + deleteBtn +
      '</div></td>' +
    '</tr>';
  }

  function render() {
    if (!state.rows.length) {
      els.tbody.innerHTML = '<tr><td colspan="6" class="um-empty">没有符合条件的用户</td></tr>';
    } else {
      els.tbody.innerHTML = state.rows.map(rowHtml).join('');
    }
    els.pageInfo.textContent = state.pages
      ? '第 ' + state.page + ' / ' + state.pages + ' 页'
      : '';
    els.prev.disabled = state.page <= 1;
    els.next.disabled = !state.pages || state.page >= state.pages;
  }

  async function load(page) {
    if (page != null) state.page = page;
    state.keyword = els.keyword.value.trim();
    state.role = els.role.value;
    state.status = els.status.value;
    const params = new URLSearchParams({
      keyword: state.keyword,
      role: state.role,
      status: state.status,
      page: String(state.page || 1),
      page_size: '20',
    });
    try {
      const data = await App.api(API + '?' + params.toString());
      state.rows = data.list || [];
      state.page = data.page || 1;
      state.pages = data.pages || 0;
      const s = data.summary || {};
      els.total.textContent = s.total != null ? s.total : '—';
      els.active.textContent = s.active != null ? s.active : '—';
      els.disabled.textContent = s.disabled != null ? s.disabled : '—';
      els.admins.textContent = s.admins != null ? s.admins : '—';
      render();
    } catch (err) {
      App.toast(err.message, true);
      els.tbody.innerHTML = '<tr><td colspan="6" class="um-empty">加载失败，请稍后重试</td></tr>';
    }
  }

  function findRow(id) {
    return state.rows.find(function (r) { return r.id === id; }) || null;
  }

  function openUserModal(row) {
    state.editing = row || null;
    const isEdit = !!row;
    els.userTitle.textContent = isEdit ? '编辑用户' : '新建用户';
    els.userSub.textContent = isEdit ? '修改资料、角色与状态；用户名创建后不可修改。' : '创建一个新的用户账号并设置初始密码。';
    els.fUsername.value = isEdit ? row.username : '';
    els.fUsername.disabled = isEdit;
    els.passwordField.hidden = isEdit;
    els.fPassword.value = '';
    els.fDisplayName.value = isEdit ? (row.display_name || '') : '';
    els.fGender.value = isEdit ? (row.gender || '') : '';
    els.fAge.value = isEdit && row.age != null ? String(row.age) : '';
    els.fRole.value = isEdit ? row.role : '普通用户';
    els.fStatus.value = isEdit ? row.status : '启用';
    const isSelf = isEdit && row.id === CURRENT_ID;
    els.fRole.disabled = isSelf;
    els.fStatus.disabled = isSelf;
    els.selfNote.hidden = !isSelf;
    els.userSubmit.disabled = false;
    App.openModal('umUserModal');
    setTimeout(function () {
      (isEdit ? els.fDisplayName : els.fUsername).focus();
    }, 30);
  }

  async function submitUser(e) {
    e.preventDefault();
    const editing = state.editing;
    const isEdit = !!editing;
    const ageRaw = els.fAge.value.trim();
    const payload = {
      display_name: els.fDisplayName.value.trim(),
      gender: els.fGender.value || null,
      age: ageRaw === '' ? null : Number(ageRaw),
      role: els.fRole.value,
      status: els.fStatus.value,
    };
    if (!isEdit) {
      payload.username = els.fUsername.value.trim();
      payload.password = els.fPassword.value;
      if (!payload.display_name) { App.toast('请填写昵称', true); return; }
      if (!payload.username) { App.toast('请填写用户名', true); return; }
      if (!payload.password || payload.password.length < 6) { App.toast('密码至少 6 位', true); return; }
    } else if (!payload.display_name) {
      App.toast('请填写昵称', true);
      return;
    }
    if (ageRaw !== '' && (!Number.isInteger(payload.age) || payload.age < 1 || payload.age > 120)) {
      App.toast('年龄需为 1~120 的整数', true);
      return;
    }
    els.userSubmit.disabled = true;
    try {
      if (isEdit) {
        await App.api(API + '/users/' + editing.id, { method: 'PUT', body: payload });
        App.toast('已保存');
      } else {
        await App.api(API + '/users', { method: 'POST', body: payload });
        App.toast('已创建用户');
      }
      App.closeModal('umUserModal');
      await load(isEdit ? state.page : 1);
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      els.userSubmit.disabled = false;
    }
  }

  function openPwdModal(row) {
    state.pwdTarget = row;
    els.pwdTarget.textContent = row.display_name + ' (@' + row.username + ')';
    els.pwdNew.value = '';
    els.pwdConfirm.value = '';
    els.pwdSubmit.disabled = false;
    App.openModal('umPwdModal');
    setTimeout(function () { els.pwdNew.focus(); }, 30);
  }

  async function submitPwd(e) {
    e.preventDefault();
    const row = state.pwdTarget;
    if (!row) return;
    const pwd = els.pwdNew.value;
    if (!pwd || pwd.length < 6) { App.toast('新密码至少 6 位', true); return; }
    if (pwd !== els.pwdConfirm.value) { App.toast('两次输入的密码不一致', true); return; }
    els.pwdSubmit.disabled = true;
    try {
      await App.api(API + '/users/' + row.id + '/reset-password', { method: 'POST', body: { password: pwd } });
      App.closeModal('umPwdModal');
      App.toast('已重置 ' + row.display_name + ' 的密码');
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      els.pwdSubmit.disabled = false;
    }
  }

  async function toggleStatus(row) {
    const next = row.status === '启用' ? '停用' : '启用';
    if (next === '停用') {
      const ok = await App.confirmDialog({
        title: '停用账号',
        message: '停用后「' + row.display_name + '」将无法登录，已有数据保留。',
        confirmText: '停用',
      });
      if (!ok) return;
    }
    try {
      await App.api(API + '/users/' + row.id + '/status', { method: 'POST', body: { status: next } });
      App.toast(next === '启用' ? '已启用该账号' : '已停用该账号');
      await load(state.page);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function removeUser(row) {
    const ok = await App.confirmDialog({
      title: '删除账号',
      message: '将永久删除「' + row.display_name + ' (@' + row.username + ')」及其全部健康与运动数据、AI 会话和随记，不可恢复。',
      confirmText: '确认删除',
    });
    if (!ok) return;
    try {
      await App.api(API + '/users/' + row.id, { method: 'DELETE' });
      App.toast('已删除账号');
      const targetPage = state.rows.length === 1 && state.page > 1 ? state.page - 1 : state.page;
      await load(targetPage);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  els.tbody.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const row = findRow(Number(btn.dataset.id));
    if (!row) return;
    const action = btn.dataset.action;
    if (action === 'detail') location.href = '/system/users-management/' + row.id;
    else if (action === 'edit') openUserModal(row);
    else if (action === 'password') openPwdModal(row);
    else if (action === 'toggle') toggleStatus(row);
    else if (action === 'delete') removeUser(row);
  });

  document.getElementById('umBtnNew').addEventListener('click', function () { openUserModal(null); });
  els.filters.addEventListener('submit', function (e) { e.preventDefault(); load(1); });
  els.role.addEventListener('change', function () { load(1); });
  els.status.addEventListener('change', function () { load(1); });
  els.reset.addEventListener('click', function () {
    els.keyword.value = '';
    els.role.value = '';
    els.status.value = '';
    load(1);
  });
  els.prev.addEventListener('click', function () { if (state.page > 1) load(state.page - 1); });
  els.next.addEventListener('click', function () { if (state.page < state.pages) load(state.page + 1); });
  els.userForm.addEventListener('submit', submitUser);
  els.pwdForm.addEventListener('submit', submitPwd);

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

  load(1);
})();