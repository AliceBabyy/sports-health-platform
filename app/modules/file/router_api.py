"""统一文件 API 路由（/file）：上传、读取原图/缩略图、删除，全部按上传者隔离。"""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.file import service
from app.modules.file.schemas import FileDeleteOut, FileOut
from config import settings
from database import get_db

router = APIRouter(prefix="/file", tags=["file"])

_CACHE_HEADERS = {"Cache-Control": "private, max-age=86400"}


@router.post("/upload", response_model=FileOut)
async def upload_file(
    file: UploadFile = File(...),
    purpose: str = Form("other"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """上传一张图片（JPG/PNG/WebP，≤上传上限）：统一转 WebP、去 EXIF、生成缩略图。"""
    # 多读 1 字节即可判断超限，避免把超大文件整个读进内存
    content = await file.read(settings.file_upload_max_bytes + 1)
    return service.create_file(db, user.id, purpose, content)


@router.get("/{file_id}/thumb", response_class=Response)
def get_file_thumb(
    file_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """读取本人文件的缩略图（最长边 ≤480 WebP）。"""
    data, mime = service.read_file(db, user.id, file_id, thumb=True)
    return Response(content=data, media_type=mime, headers=_CACHE_HEADERS)


@router.get("/{file_id}", response_class=Response)
def get_file(
    file_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """读取本人文件原图（最长边 ≤1600 WebP）。"""
    data, mime = service.read_file(db, user.id, file_id)
    return Response(content=data, media_type=mime, headers=_CACHE_HEADERS)


@router.delete("/{file_id}", response_model=FileDeleteOut)
def delete_file(
    file_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除本人文件（元数据 + 存储中的原图与缩略图）。"""
    return service.delete_file(db, user.id, file_id)