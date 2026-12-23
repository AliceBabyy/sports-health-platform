"""统一文件模块的存储抽象：LocalStorage 负责 key 校验、目录解析与原子写入。

业务代码只通过 StorageBackend 的 save / read / delete / exists 访问文件字节；
以后迁移到对象存储时，新增同接口实现并切换 get_storage 即可，key 与数据库不变。
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Protocol

from config import settings

# key 由服务端生成：YYYY/MM/<32 位十六进制>.webp 或 YYYY/MM/<32 位十六进制>-thumb.webp
_KEY_RE = re.compile(r"^\d{4}/\d{2}/[0-9a-f]{32}(?:-thumb)?\.webp$")

_BASE_DIR = Path(__file__).resolve().parents[3]


def resolve_root(root: str | Path | None = None) -> Path:
    """解析存储根目录：相对路径以项目根为基准（容器内即 /app/uploads）。"""
    raw = Path(root if root is not None else settings.upload_dir)
    if not raw.is_absolute():
        raw = _BASE_DIR / raw
    return raw.resolve()


def validate_key(key: str) -> str:
    """key 必须严格匹配服务端生成的格式，拒绝 ..、绝对路径与任何多余字符。"""
    if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
        raise ValueError("非法的文件 key")
    return key


class StorageBackend(Protocol):
    """存储实现接口：本地磁盘与未来的对象存储都实现这组方法。"""

    def save(self, key: str, data: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def exists(self, key: str) -> bool: ...


class LocalStorage:
    """本地磁盘存储：文件落在 root 下，key 经白名单校验后解析，杜绝路径穿越。"""

    def __init__(self, root: str | Path | None = None):
        self.root = resolve_root(root)

    def _path(self, key: str) -> Path:
        validate_key(key)
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("非法的文件路径")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)  # 原子替换，避免留下半截文件

    def read(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    def exists(self, key: str) -> bool:
        try:
            return self._path(key).is_file()
        except ValueError:
            return False


def get_storage() -> StorageBackend:
    """当前启用的存储实现（本地磁盘，根目录取 settings.upload_dir）。"""
    return LocalStorage(settings.upload_dir)