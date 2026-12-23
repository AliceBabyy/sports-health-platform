"""统一文件模块（/file）单测：图片校验/转码/去 EXIF/缩略图、归属隔离、删除、路径穿越与接口鉴权。"""
import io
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.modules.file import service
from app.modules.file.models import FileRecord
from app.modules.file.storage import LocalStorage
from database import get_db
from main import app


def _png_bytes(size=(64, 48), mode="RGB", color=(120, 180, 220)):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format="PNG")
    return buf.getvalue()


def _jpeg_with_exif(secret="Alice"):
    img = Image.new("RGB", (64, 48), (200, 100, 80))
    exif = Image.Exif()
    exif[0x013B] = secret  # Artist 标签
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


# ---------- 服务层 ----------

def test_create_file_reencodes_and_creates_thumb(db, tmp_path):
    storage = LocalStorage(tmp_path)
    out = service.create_file(db, 1, "body_photo", _png_bytes((2000, 1000)), storage=storage)

    assert out["url"] == f"/file/{out['id']}"
    assert out["thumb_url"] == f"/file/{out['id']}/thumb"
    assert (out["width"], out["height"]) == (1600, 800)  # 最长边压到 1600
    assert out["size_bytes"] > 0 and out["purpose"] == "body_photo"

    row = db.get(FileRecord, out["id"])
    assert row is not None and row.user_id == 1 and row.mime == "image/webp"
    assert storage.exists(row.storage_key) and storage.exists(row.thumb_key)
    assert "/" in row.storage_key and row.storage_key.endswith(".webp")
    assert row.thumb_key.endswith("-thumb.webp")

    data, mime = service.read_file(db, 1, out["id"], storage=storage)
    assert mime == "image/webp"
    main_img = Image.open(io.BytesIO(data))
    assert main_img.format == "WEBP" and main_img.size == (1600, 800)

    thumb, _ = service.read_file(db, 1, out["id"], thumb=True, storage=storage)
    thumb_img = Image.open(io.BytesIO(thumb))
    assert thumb_img.format == "WEBP" and max(thumb_img.size) <= service.THUMB_MAX_SIDE
    assert len(thumb) < len(data)


def test_create_file_strips_exif():
    src = _jpeg_with_exif("Alice")
    assert b"Alice" in src
    normalized = service.normalize_image(src)
    assert b"Alice" not in normalized.main
    out = Image.open(io.BytesIO(normalized.main))
    assert out.format == "WEBP"
    assert len(out.getexif()) == 0


def test_png_alpha_is_preserved():
    normalized = service.normalize_image(_png_bytes((40, 40), mode="RGBA", color=(0, 0, 0, 0)))
    out = Image.open(io.BytesIO(normalized.main))
    assert out.mode == "RGBA" and out.getpixel((0, 0))[3] == 0


def test_rejects_fake_image_and_unknown_format():
    with pytest.raises(AppError) as exc:
        service.normalize_image(b"not an image at all")
    assert exc.value.status == 400

    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (1, 2, 3)).save(buf, format="GIF")
    with pytest.raises(AppError) as exc:
        service.normalize_image(buf.getvalue())
    assert exc.value.status == 400 and "JPG" in exc.value.message


def test_create_file_validates_purpose_and_size(db, tmp_path, monkeypatch):
    storage = LocalStorage(tmp_path)
    with pytest.raises(AppError) as exc:
        service.create_file(db, 1, "not-a-purpose", _png_bytes(), storage=storage)
    assert exc.value.status == 400

    from config import settings

    monkeypatch.setattr(settings, "file_upload_max_bytes", 64)
    with pytest.raises(AppError) as exc:
        service.create_file(db, 1, "other", _png_bytes(), storage=storage)
    assert exc.value.status == 400
    assert db.execute(select(FileRecord)).first() is None


def test_owner_isolation_and_delete(db, tmp_path):
    storage = LocalStorage(tmp_path)
    out = service.create_file(db, 1, "avatar", _png_bytes(), storage=storage)
    row = db.get(FileRecord, out["id"])

    for fn in (lambda: service.read_file(db, 2, out["id"], storage=storage),
               lambda: service.read_file(db, 2, out["id"], thumb=True, storage=storage),
               lambda: service.delete_file(db, 2, out["id"], storage=storage)):
        with pytest.raises(AppError) as exc:
            fn()
        assert exc.value.status == 404
    assert db.get(FileRecord, out["id"]) is not None  # 他人删除不生效

    assert service.delete_file(db, 1, out["id"], storage=storage) == {"ok": True, "deleted_id": out["id"]}
    assert db.get(FileRecord, out["id"]) is None
    assert not storage.exists(row.storage_key) and not storage.exists(row.thumb_key)
    with pytest.raises(AppError) as exc:
        service.read_file(db, 1, out["id"], storage=storage)
    assert exc.value.status == 404


def test_storage_rejects_path_traversal(tmp_path):
    storage = LocalStorage(tmp_path)
    for key in ("../evil.webp", "2026/12/../../evil.webp", "/etc/passwd", "2026/12/abc.webp", ""):
        with pytest.raises(ValueError):
            storage.save(key, b"x")
        assert storage.exists(key) is False
    assert not (tmp_path.parent / "evil.webp").exists()

    with pytest.raises(FileNotFoundError):
        storage.read("2026/12/" + "a" * 32 + ".webp")


def test_failed_storage_write_leaves_no_row(db, tmp_path):
    class BrokenStorage(LocalStorage):
        def save(self, key, data):
            raise OSError("disk full")

    with pytest.raises(OSError):
        service.create_file(db, 1, "other", _png_bytes(), storage=BrokenStorage(tmp_path))
    assert db.execute(select(FileRecord)).first() is None


# ---------- 接口层（/file） ----------

def test_file_routes_require_login_and_isolate(db, tmp_path, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            # 未登录：401 JSON（不是 303 跳转）
            resp = client.post("/file/upload", files={"file": ("a.png", _png_bytes(), "image/png")}, data={"purpose": "other"})
            assert resp.status_code == 401 and resp.json()["code"] == "UNAUTHORIZED"

            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
            resp = client.post("/file/upload", files={"file": ("fake.jpg", b"abc", "image/jpeg")}, data={"purpose": "other"})
            assert resp.status_code == 400 and resp.json()["code"] == "BAD_REQUEST"

            resp = client.post("/file/upload", files={"file": ("a.png", _png_bytes((100, 80)), "image/png")}, data={"purpose": "avatar"})
            assert resp.status_code == 200
            meta = resp.json()
            assert meta["url"] == f"/file/{meta['id']}" and meta["width"] == 100 and meta["height"] == 80

            got = client.get(meta["url"])
            assert got.status_code == 200 and got.headers["content-type"] == "image/webp"
            assert Image.open(io.BytesIO(got.content)).size == (100, 80)
            thumb = client.get(meta["thumb_url"])
            assert thumb.status_code == 200 and max(Image.open(io.BytesIO(thumb.content)).size) <= 480

            # 他人无法读取/删除
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=2)
            assert client.get(meta["url"]).status_code == 404
            assert client.delete(meta["url"]).status_code == 404

            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
            assert client.delete(meta["url"]).json() == {"ok": True, "deleted_id": meta["id"]}
            assert client.get(meta["url"]).status_code == 404
    finally:
        app.dependency_overrides.clear()