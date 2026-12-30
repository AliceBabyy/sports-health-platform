"""官方健身动作库管理员 API（相对前缀 /training-library，由 system 模块挂载为 /api/system/training-library）。

全部接口落在 /api/system 下，自动受 AdminGateMiddleware 管理员门禁保护，并显式挂 get_admin_user 依赖。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import get_admin_user
from app.core.exceptions import AppError
from app.modules.training_library import service
from app.modules.training_library.schemas import AdminTrainingLibraryCreate, AdminTrainingLibraryUpdate
from config import settings
from database import get_db

router = APIRouter(
    prefix="/training-library",
    tags=["system_training_library"],
    dependencies=[Depends(get_admin_user)],
)


@router.get("")
def list_official_items(
    q: str = Query("", max_length=80),
    body_part: str = Query("", max_length=16),
    category: str = Query("", max_length=16),
    movement_pattern: str = Query("", max_length=16),
    popularity: str = Query("", max_length=64),
    equipment: list[str] | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(service.DEFAULT_PAGE_SIZE, ge=1, le=service.MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    """管理员列出官方动作：支持关键词、部位、分类、动作模式、器械类型多选。"""
    return service.admin_list_items(
        db,
        q=q,
        body_part=body_part,
        category=category,
        movement_pattern=movement_pattern,
        popularity=popularity,
        equipment=equipment,
        page=page,
        page_size=page_size,
    )


@router.post("", status_code=201)
def create_official_item(payload: AdminTrainingLibraryCreate, db: Session = Depends(get_db)):
    """新建官方动作（可同时带图片 key 列表）。"""
    return service.admin_create_item(db, payload)


@router.post("/images", status_code=201)
async def upload_official_image(file: UploadFile = File(...)):
    """上传官方动作配图：校验重编码为 WebP 与缩略图后写入公共媒体目录，返回 key 与访问 URL。"""
    content = await file.read(settings.file_upload_max_bytes + 1)
    if len(content) > settings.file_upload_max_bytes:
        limit_mb = settings.file_upload_max_bytes // (1024 * 1024)
        raise AppError(400, f"图片不能超过 {limit_mb}MB")
    return service.upload_official_image(content)


@router.get("/{item_id}")
def get_official_item(item_id: int, db: Session = Depends(get_db)):
    return service.admin_get_item(db, item_id)


@router.put("/{item_id}")
def update_official_item(item_id: int, payload: AdminTrainingLibraryUpdate, db: Session = Depends(get_db)):
    """局部更新官方动作内容与图片列表（传 `images` 时以新列表整体替换）。"""
    return service.admin_update_item(db, item_id, payload)


@router.delete("/{item_id}")
def delete_official_item(item_id: int, db: Session = Depends(get_db)):
    """删除官方动作，并清理不再被引用的图片文件与该动作的用户状态。"""
    return service.admin_delete_item(db, item_id)