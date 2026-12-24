"""用户头像单测：上传/替换/移除接口、旧头像清理、页面头像渲染。"""
import io

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.file import service as file_service
from app.modules.file.models import FileRecord
from app.modules.file.storage import LocalStorage
from database import get_db
from main import app


def _png_bytes(size=(120, 90), color=(120, 180, 220)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def avatar_env(db, tmp_path, monkeypatch):
    storage = LocalStorage(tmp_path)
    monkeypatch.setattr(file_service, "get_storage", lambda: storage)
    user = User(id=1, username="alice", password_hash="x", display_name="张三",
                role="普通用户", status="启用")
    db.add(user)
    db.commit()

    app.dependency_overrides[get_db] = lambda: db

    def _current_user(request: Request):
        # 页面模板从 request.state.user 取登录用户，接口与页面共用此覆盖
        row = db.get(User, 1)
        request.state.user = row
        return row

    app.dependency_overrides[get_current_user] = _current_user
    try:
        yield db, storage, TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_upload_avatar_sets_field_and_page_renders_image(avatar_env):
    db, storage, client = avatar_env
    res = client.post("/api/profile/avatar", files={"file": ("a.png", _png_bytes(), "image/png")})
    assert res.status_code == 200, res.text
    data = res.json()
    file_id = data["avatar_file_id"]
    assert file_id and data["avatar_url"] == f"/file/{file_id}/thumb"

    db.expire_all()
    user = db.get(User, 1)
    assert user.avatar_file_id == file_id
    row = db.get(FileRecord, file_id)
    assert row.user_id == 1 and row.purpose == "avatar"
    assert storage.exists(row.storage_key) and storage.exists(row.thumb_key)

    # 本人可读取缩略图，返回 WebP
    thumb = client.get(data["avatar_url"])
    assert thumb.status_code == 200
    assert Image.open(io.BytesIO(thumb.content)).format == "WEBP"

    # 桌面与手机资料页、顶栏、我的页都渲染头像图片
    page = client.get("/profile", headers={"User-Agent": "Mozilla/5.0 Windows"})
    assert page.status_code == 200
    assert f'<img src="/file/{file_id}/thumb"' in page.text
    assert 'id="avatarUploadBtn"' in page.text and 'id="avatarRemoveBtn"' in page.text

    mobile = client.get("/profile?home=1", headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile"})
    assert mobile.status_code == 200
    assert f'<img src="/file/{file_id}/thumb"' in mobile.text


def test_replace_avatar_removes_old_file(avatar_env):
    db, storage, client = avatar_env
    first = client.post("/api/profile/avatar", files={"file": ("a.png", _png_bytes(), "image/png")}).json()
    old_row = db.get(FileRecord, first["avatar_file_id"])
    old_keys = (old_row.storage_key, old_row.thumb_key)

    second = client.post("/api/profile/avatar", files={"file": ("b.png", _png_bytes((80, 80), (200, 80, 80)), "image/png")})
    assert second.status_code == 200
    new_id = second.json()["avatar_file_id"]
    assert new_id != first["avatar_file_id"]

    db.expire_all()
    assert db.get(User, 1).avatar_file_id == new_id
    assert db.get(FileRecord, first["avatar_file_id"]) is None
    assert not storage.exists(old_keys[0]) and not storage.exists(old_keys[1])
    assert db.get(FileRecord, new_id) is not None


def test_remove_avatar_clears_field_and_is_idempotent(avatar_env):
    db, storage, client = avatar_env
    uploaded = client.post("/api/profile/avatar", files={"file": ("a.png", _png_bytes(), "image/png")}).json()
    row = db.get(FileRecord, uploaded["avatar_file_id"])
    keys = (row.storage_key, row.thumb_key)

    res = client.delete("/api/profile/avatar")
    assert res.status_code == 200
    assert res.json() == {"ok": True, "avatar_file_id": None, "avatar_url": None}
    db.expire_all()
    assert db.get(User, 1).avatar_file_id is None
    assert db.get(FileRecord, uploaded["avatar_file_id"]) is None
    assert not storage.exists(keys[0]) and not storage.exists(keys[1])

    again = client.delete("/api/profile/avatar")
    assert again.status_code == 200 and again.json()["avatar_url"] is None


def test_upload_avatar_rejects_invalid_image(avatar_env):
    db, storage, client = avatar_env
    res = client.post("/api/profile/avatar", files={"file": ("a.txt", b"not an image", "text/plain")})
    assert res.status_code == 400
    db.expire_all()
    assert db.get(User, 1).avatar_file_id is None
    assert db.execute(select(FileRecord)).first() is None


def test_profile_update_returns_avatar_fields(avatar_env):
    db, storage, client = avatar_env
    uploaded = client.post("/api/profile/avatar", files={"file": ("a.png", _png_bytes(), "image/png")}).json()
    res = client.post("/api/profile", json={"display_name": "李四", "gender": "男", "age": "30"})
    assert res.status_code == 200
    data = res.json()
    assert data["avatar_file_id"] == uploaded["avatar_file_id"]
    assert data["avatar_url"] == uploaded["avatar_url"]