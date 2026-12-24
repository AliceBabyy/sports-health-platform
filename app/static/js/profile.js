/* 个人信息页：头像上传/移除、资料保存 / 密码修改，成功后同步顶栏与「我的」页展示 */
(function () {
  const formProfile = document.getElementById('formProfile');
  const formPassword = document.getElementById('formPassword');
  const deleteModal = document.getElementById('modalAccountDelete');
  const deletePassword = document.getElementById('accountDeletePassword');
  const profileAvatar = document.getElementById('profileAvatar');
  const avatarInput = document.getElementById('avatarInput');
  const avatarUploadBtn = document.getElementById('avatarUploadBtn');
  const avatarRemoveBtn = document.getElementById('avatarRemoveBtn');
  let avatarUrl = profileAvatar?.dataset.avatarUrl || '';

  deleteModal?.querySelector('[data-close]')?.addEventListener('click', function () {
    App.closeModal('modalAccountDelete');
    deletePassword.value = '';
  });
  document.getElementById('openAccountDelete')?.addEventListener('click', function () {
    deletePassword.value = '';
    App.openModal('modalAccountDelete');
    deletePassword.focus();
  });
  deleteModal?.querySelectorAll('[data-delete-mode]').forEach(function (button) {
    button.addEventListener('click', async function () {
      if (!deletePassword.value) { App.toast('请输入当前密码', true); deletePassword.focus(); return; }
      const buttons = deleteModal.querySelectorAll('button');
      buttons.forEach(function (item) { item.disabled = true; });
      try {
        await App.api('/api/profile/account', { method: 'DELETE', body: {
          mode: button.dataset.deleteMode, current_password: deletePassword.value,
        } });
        location.href = '/login';
      } catch (err) {
        App.toast(err.message, true);
        buttons.forEach(function (item) { item.disabled = false; });
      }
    });
  });

  function currentInitial() {
    const name = (formProfile?.display_name?.value || document.getElementById('profileName')?.textContent || '').trim();
    return name ? Array.from(name)[0] : '';
  }

  function paintAvatar(el, url, fallback) {
    if (!el) return;
    if (url) {
      el.innerHTML = '';
      const img = document.createElement('img');
      img.src = url;
      img.alt = '头像';
      el.appendChild(img);
    } else {
      el.textContent = fallback || '';
    }
  }

  function paintAvatars(fallback) {
    const initial = fallback || currentInitial();
    document.querySelectorAll('.user-chip .user-avatar, #profileAvatar, .me-avatar').forEach(function (el) {
      paintAvatar(el, avatarUrl, initial);
    });
    if (profileAvatar) profileAvatar.dataset.avatarUrl = avatarUrl;
    if (avatarRemoveBtn) avatarRemoveBtn.hidden = !avatarUrl;
  }

  function syncIdentity(displayName) {
    if (!displayName) return;
    const nameEl = document.querySelector('.user-chip .user-chip-name');
    if (nameEl) nameEl.textContent = displayName;
    // 左侧账号概览同步昵称；有头像时保留头像，无头像时刷新昵称首字
    const sideName = document.getElementById('profileName');
    if (sideName) sideName.textContent = displayName;
    paintAvatars(Array.from(displayName)[0]);
  }

  if (avatarUploadBtn && avatarInput) {
    const maxMb = Number(avatarInput.dataset.maxMb || 5);
    avatarUploadBtn.addEventListener('click', function () { avatarInput.click(); });
    avatarInput.addEventListener('change', async function () {
      const file = avatarInput.files && avatarInput.files[0];
      if (!file) return;
      if (!/^image\/(jpeg|png|webp)$/i.test(file.type)) {
        App.toast('仅支持 JPG / PNG / WebP 图片', true);
        avatarInput.value = '';
        return;
      }
      if (file.size > maxMb * 1024 * 1024) {
        App.toast('图片不能超过 ' + maxMb + 'MB', true);
        avatarInput.value = '';
        return;
      }
      const oldText = avatarUploadBtn.textContent;
      avatarUploadBtn.disabled = true;
      avatarUploadBtn.textContent = '上传中…';
      try {
        const fd = new FormData();
        fd.append('file', file);
        const data = await App.postMultipart('/api/profile/avatar', fd);
        avatarUrl = data.avatar_url || '';
        paintAvatars();
        App.toast('头像已更新');
      } catch (err) {
        App.toast(err.message || '头像上传失败', true);
      } finally {
        avatarUploadBtn.disabled = false;
        avatarUploadBtn.textContent = oldText;
        avatarInput.value = '';
      }
    });
  }

  if (avatarRemoveBtn) {
    avatarRemoveBtn.addEventListener('click', async function () {
      const ok = App.confirmDialog
        ? await App.confirmDialog({ title: '移除头像', message: '移除后将恢复显示昵称首字，确定移除吗？' })
        : window.confirm('移除后将恢复显示昵称首字，确定移除吗？');
      if (!ok) return;
      const oldText = avatarRemoveBtn.textContent;
      avatarRemoveBtn.disabled = true;
      avatarRemoveBtn.textContent = '移除中…';
      try {
        await App.api('/api/profile/avatar', { method: 'DELETE' });
        avatarUrl = '';
        paintAvatars();
        App.toast('头像已移除');
      } catch (err) {
        App.toast(err.message, true);
      } finally {
        avatarRemoveBtn.disabled = false;
        avatarRemoveBtn.textContent = oldText;
      }
    });
  }

  if (formProfile) {
    formProfile.addEventListener('submit', async function (e) {
      e.preventDefault();
      const body = {
        display_name: formProfile.display_name.value.trim(),
        gender: formProfile.gender.value,
        age: formProfile.age.value,
      };
      try {
        const data = await App.api('/api/profile', { method: 'POST', body });
        syncIdentity(data.display_name);
        App.toast('资料已保存');
      } catch (err) {
        App.toast(err.message, true);
      }
    });
  }

  if (formPassword) {
    formPassword.addEventListener('submit', async function (e) {
      e.preventDefault();
      if (formPassword.new_password.value !== formPassword.confirm_password.value) {
        App.toast('两次输入的新密码不一致', true);
        return;
      }
      const body = {
        current_password: formPassword.current_password.value,
        new_password: formPassword.new_password.value,
        confirm_password: formPassword.confirm_password.value,
      };
      try {
        await App.api('/api/profile/password', { method: 'POST', body });
        App.toast('密码已更新');
        formPassword.reset();
      } catch (err) {
        App.toast(err.message, true);
      }
    });
  }
})();