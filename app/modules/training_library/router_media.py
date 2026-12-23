"""公共媒体只读路由：GET /media/exercises/<filename>（官方动作图片，公开可读、长缓存）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.modules.training_library import media

router = APIRouter(tags=["media"])


@router.get("/media/exercises/{filename}", include_in_schema=False)
def get_exercise_media(filename: str):
    path = media.file_path(filename)
    if path is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )