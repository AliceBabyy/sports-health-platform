"""官方动作图片的公共媒体存储：校验重编码、落盘 WebP 主图与缩略图、删除。

公共动作图片是全局共享资源（不同于 `/file` 按上传者隔离的个人文件），放在
`media/exercises/` 下，由 `GET /media/exercises/<filename>` 公开只读提供；
数据库只存相对 key（`exercises/<32 位十六进制>.webp`），缩略图约定同目录
`<32 位十六进制>-thumb.webp`。以后切换对象存储只需替换本模块的读写实现。
"""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

from app.modules.file.service import normalize_image
from config import settings

_BASE_DIR = Path(__file__).resolve().parents[3]
_KEY_RE = re.compile(r"^exercises/[0-9a-f]{32}\.webp$")
_FILENAME_RE = re.compile(r"^[0-9a-f]{32}(?:-thumb)?\.webp$")
URL_PREFIX = "/media/"


def media_root() -> Path:
    """媒体根目录：相对路径以项目根为基准（容器内即 /app/media）。"""
    raw = Path(settings.media_dir)
    if not raw.is_absolute():
        raw = _BASE_DIR / raw
    return raw.resolve()


def validate_key(key: str) -> str:
    if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
        raise ValueError("非法的图片 key")
    return key


def is_valid_filename(filename: str) -> bool:
    return isinstance(filename, str) and bool(_FILENAME_RE.fullmatch(filename))


def thumb_key(key: str) -> str:
    validate_key(key)
    return key[: -len(".webp")] + "-thumb.webp"


def public_url(key: str) -> str:
    return URL_PREFIX + validate_key(key)


def thumb_url(key: str) -> str:
    return URL_PREFIX + thumb_key(key)


def images_payload(keys: list[str] | None) -> list[dict]:
    """数据库 key 数组 → 接口返回的图片列表：`[{key, url, thumb_url}]`。"""
    payload: list[dict] = []
    for key in keys or []:
        try:
            validate_key(key)
        except ValueError:
            continue
        payload.append({"key": key, "url": public_url(key), "thumb_url": thumb_url(key)})
    return payload


def _path(rel: str) -> Path:
    root = media_root()
    path = (root / rel).resolve()
    if root not in path.parents:
        raise ValueError("非法的媒体路径")
    return path


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def save_image(content: bytes) -> str:
    """校验并重编码上传图片，写入主图与缩略图，返回新生成的主图 key。"""
    normalized = normalize_image(content)
    key = f"exercises/{uuid.uuid4().hex}.webp"
    _write_atomic(_path(key), normalized.main)
    _write_atomic(_path(thumb_key(key)), normalized.thumb)
    return key


def delete_image(key: str) -> None:
    """删除主图与缩略图；非法 key 抛 ValueError，文件不存在静默跳过。"""
    main_path = _path(validate_key(key))
    for path in (main_path, _path(thumb_key(key))):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def file_path(filename: str) -> Path | None:
    """公开只读读取用：校验文件名并返回磁盘路径；不存在或非法返回 None。"""
    if not is_valid_filename(filename):
        return None
    path = _path(f"exercises/{filename}")
    return path if path.is_file() else None