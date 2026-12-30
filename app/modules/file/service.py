"""统一文件服务：图片校验、重编码去 EXIF、缩略图、落盘与归属校验。

存储的永远是服务端生成的 WebP 字节（最长边 ≤1600）和一份缩略图（最长边 ≤480）；
原文件的后缀、MIME、EXIF 一概不信，只认 Pillow 实际解码结果。
"""
from __future__ import annotations

import hashlib
import io
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.file.models import FileRecord
from app.modules.file.storage import StorageBackend, get_storage
from config import settings

logger = logging.getLogger(__name__)

# 用途白名单：仅作分类展示，不改变权限边界（一律按上传者隔离）
PURPOSES: dict[str, str] = {
    "body_photo": "身材照片",
    "diet_photo": "饮食照片",
    "training_photo": "训练照片",
    "exercise_photo": "动作库图片",
    "avatar": "头像",
    "chat_image": "对话图片",
    "other": "其他",
}

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAIN_MAX_SIDE = 1600  # 原图最长边上限 px
THUMB_MAX_SIDE = 480  # 缩略图最长边上限 px
MAIN_QUALITY = 82
THUMB_QUALITY = 75
MAX_PIXELS = 25_000_000  # 解码前按宽高先拦掉超大图，防内存炸弹
MIME = "image/webp"


@dataclass(frozen=True)
class NormalizedImage:
    main: bytes
    thumb: bytes
    width: int
    height: int
    sha256: str


def _open_image(content: bytes) -> Image.Image:
    if not content:
        raise AppError(400, "上传的文件为空")
    limit = settings.file_upload_max_bytes
    if len(content) > limit:
        raise AppError(400, f"图片不能超过 {limit // (1024 * 1024)}MB")
    try:
        img = Image.open(io.BytesIO(content))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_FORMATS:
            raise AppError(400, "仅支持 JPG / PNG / WebP 图片")
        if img.width * img.height > MAX_PIXELS:
            raise AppError(400, "图片尺寸过大")
        img.load()
    except AppError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise AppError(400, "仅支持 JPG / PNG / WebP 图片")
    return img


def _flatten(img: Image.Image) -> Image.Image:
    """按 EXIF 方向旋正并重建像素画布：新图不带任何 EXIF / ICC 等元数据。"""
    transposed = ImageOps.exif_transpose(img) or img
    has_alpha = transposed.mode in ("RGBA", "LA") or (
        transposed.mode == "P" and "transparency" in transposed.info
    )
    target_mode = "RGBA" if has_alpha else "RGB"
    converted = transposed.convert(target_mode)
    clean = Image.new(target_mode, converted.size)
    clean.paste(converted)
    return clean


def _fit(img: Image.Image, max_side: int) -> Image.Image:
    w, h = img.size
    longest = max(w, h)
    if longest <= max_side:
        return img
    scale = max_side / longest
    return img.resize(
        (max(1, round(w * scale)), max(1, round(h * scale))),
        Image.Resampling.LANCZOS,
    )


def _encode_webp(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=quality, method=4)
    return buf.getvalue()


def normalize_image(content: bytes) -> NormalizedImage:
    """校验并重编码：返回原图（WebP）、缩略图（WebP）与尺寸、哈希。"""
    img = _open_image(content)
    try:
        clean = _flatten(img)
    finally:
        img.close()
    main_img = _fit(clean, MAIN_MAX_SIDE)
    thumb_img = _fit(clean, THUMB_MAX_SIDE)
    main = _encode_webp(main_img, MAIN_QUALITY)
    thumb = _encode_webp(thumb_img, THUMB_QUALITY)
    return NormalizedImage(
        main=main,
        thumb=thumb,
        width=main_img.width,
        height=main_img.height,
        sha256=hashlib.sha256(main).hexdigest(),
    )


def _new_keys(now: datetime | None = None) -> tuple[str, str]:
    """按年月分片、UUID 命名（写后不改，便于缓存与将来迁移）。"""
    now = now or datetime.now()
    base = f"{now:%Y/%m}/{uuid.uuid4().hex}"
    return f"{base}.webp", f"{base}-thumb.webp"


def to_dict(row: FileRecord) -> dict:
    return {
        "id": row.id,
        "purpose": row.purpose,
        "url": f"/file/{row.id}",
        "thumb_url": f"/file/{row.id}/thumb",
        "width": row.width,
        "height": row.height,
        "size_bytes": row.size_bytes,
        "created_at": row.created_at.isoformat() if row.created_at else "",
    }


def create_file(
    db: Session,
    user_id: int,
    purpose: str,
    content: bytes,
    storage: StorageBackend | None = None,
) -> dict:
    """上传一张图片：校验用途与图片 → 重编码 → 写原图与缩略图 → 插元数据。"""
    purpose = (purpose or "").strip()
    if purpose not in PURPOSES:
        raise AppError(400, "不支持的文件用途")
    normalized = normalize_image(content)
    storage = storage or get_storage()
    main_key, thumb_key = _new_keys()
    row = FileRecord(
        user_id=user_id,
        purpose=purpose,
        storage_key=main_key,
        thumb_key=thumb_key,
        mime=MIME,
        size_bytes=len(normalized.main),
        width=normalized.width,
        height=normalized.height,
        sha256=normalized.sha256,
    )
    try:
        storage.save(main_key, normalized.main)
        storage.save(thumb_key, normalized.thumb)
        db.add(row)
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        for key in (main_key, thumb_key):
            try:
                storage.delete(key)
            except Exception:  # noqa: BLE001 清理失败只记日志，原异常照抛
                logger.exception("清理文件失败 key=%s", key)
        raise
    return to_dict(row)


def get_owned(db: Session, user_id: int, file_id: int) -> FileRecord:
    """按上传者归属取记录；不存在或属于他人都按 404 处理，不暴露 id 是否存在。"""
    row = db.execute(
        select(FileRecord).where(FileRecord.id == file_id, FileRecord.user_id == user_id)
    ).scalar_one_or_none()
    if row is None:
        raise AppError(404, "文件不存在")
    return row


def read_file(
    db: Session,
    user_id: int,
    file_id: int,
    *,
    thumb: bool = False,
    storage: StorageBackend | None = None,
) -> tuple[bytes, str]:
    """读取原图或缩略图字节，返回 (bytes, mime)。"""
    row = get_owned(db, user_id, file_id)
    key = row.thumb_key if thumb else row.storage_key
    if not key:
        raise AppError(404, "文件不存在")
    storage = storage or get_storage()
    try:
        data = storage.read(key)
    except (FileNotFoundError, ValueError):
        logger.warning("文件记录存在但存储缺失 id=%s key=%s", file_id, key)
        raise AppError(404, "文件已丢失")
    return data, row.mime


def delete_file(
    db: Session,
    user_id: int,
    file_id: int,
    storage: StorageBackend | None = None,
) -> dict:
    """删除本人文件：先删元数据，再尽量删存储里的原图与缩略图。"""
    row = get_owned(db, user_id, file_id)
    keys = [k for k in (row.storage_key, row.thumb_key) if k]
    db.delete(row)
    db.commit()
    storage = storage or get_storage()
    for key in keys:
        try:
            storage.delete(key)
        except Exception:  # noqa: BLE001 文件已删或删不掉不影响记录删除结果
            logger.exception("删除文件失败 key=%s", key)
    return {"ok": True, "deleted_id": file_id}