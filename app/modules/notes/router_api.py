"""随记 API 路由（/api/notes）：便签列表与排序、笔记分页搜索、详情、新建、编辑、软删除。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.notes import chunks as note_chunks
from app.modules.notes import service
from app.modules.notes.schemas import NoteIn, NoteSortIn
from database import get_db

router = APIRouter(prefix="/api/notes", tags=["notes"])


@router.get("/stickies")
def list_stickies(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """便签全量：按 sort / 更新时间排序，页面自行决定铺几条。"""
    return service.list_stickies(db, user.id)


@router.post("/reorder")
def reorder_stickies(
    payload: NoteSortIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """便签拖拽排序：按 ids 顺序写 1..N。"""
    return service.reorder_stickies(db, user.id, payload.ids)


@router.get("")
def list_notes(
    page: int = Query(1, ge=1),
    page_size: int = Query(5, ge=1, le=100),
    q: str = Query("", max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """笔记分页：只返回标题 / 摘要 / 更新时间，搜索按标题 > 摘要 > 正文优先级。"""
    return service.list_notes(db, user.id, page, page_size, q)


@router.post("")
def create_note(
    payload: NoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.create_note(db, user.id, payload)


@router.get("/{note_id}")
def get_note(
    note_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.get_note(db, user.id, note_id)


@router.get("/{note_id}/chunks")
def get_note_chunks(
    note_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """页面块视图：列出整篇切块与定位元信息，只读。"""
    return note_chunks.page_chunks(db, user.id, note_id)


@router.put("/{note_id}")
def update_note(
    note_id: int,
    payload: NoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.update_note(db, user.id, note_id, payload)


@router.delete("/{note_id}")
def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """软删除：只置 deleted_at，不物理删除。"""
    if not service.delete_note(db, user.id, note_id):
        raise AppError(404, "随记不存在或已删除")
    return {"ok": True}
