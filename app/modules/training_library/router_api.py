"""健身动作库 API 路由（/api/training-library）：列表、详情、新建、编辑、启停/收藏、删除。

用户侧口径：
- 可见范围 = 官方动作 + 自己的自定义动作；
- 官方动作只读，`PUT` 只接受 `enabled` / `favorited` 两个个人状态字段；
- 自定义动作可编辑、可删除；
- 列表 `scope` 支持 all（全部动作）/ favorites（收藏动作）/ mine（我的自定义动作）。
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.training_library import service
from app.modules.training_library.schemas import TrainingLibraryCreate, TrainingLibraryUpdate
from database import get_db

router = APIRouter(prefix="/api/training-library", tags=["training_library"])


@router.get("")
def list_training_library(
    scope: str = Query("all", max_length=16),
    q: str = Query("", max_length=80),
    body_part: str = Query("", max_length=16),
    category: str = Query("", max_length=16),
    movement_pattern: str = Query("", max_length=16),
    popularity: str = Query("", max_length=64),
    equipment: list[str] | None = Query(None),
    enabled: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(service.DEFAULT_PAGE_SIZE, ge=1, le=service.MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """当前用户可见动作列表：支持视图（all/favorites/mine）、关键词、部位、分类、动作模式、器械与启停筛选。"""
    return service.list_items(
        db,
        user.id,
        scope=scope,
        q=q,
        body_part=body_part,
        category=category,
        movement_pattern=movement_pattern,
        popularity=popularity,
        equipment=equipment,
        enabled=enabled,
        page=page,
        page_size=page_size,
    )


@router.post("", status_code=201)
def create_training_library(
    payload: TrainingLibraryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """新建「我的自定义动作」；默认启用，同一用户自定义动作内名称唯一且不能与官方动作重名。"""
    return service.create_item(db, user.id, payload, source="user")


@router.get("/{item_id}")
def get_training_library(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.get_item(db, user.id, item_id)


@router.put("/{item_id}")
def update_training_library(
    item_id: int,
    payload: TrainingLibraryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """局部更新：自定义动作可改内容与个人状态；官方动作仅可传 `enabled` / `favorited`。"""
    return service.update_item(db, user.id, item_id, payload)


@router.delete("/{item_id}")
def delete_training_library(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除自定义动作；官方动作返回 403。"""
    return service.delete_item(db, user.id, item_id)