"""系统用户管理 API（相对前缀 /users-management，由 system 模块挂载为 /api/system/users-management）。"""
from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.system.users import service
from app.modules.system.users.schemas import (
    ResetPasswordIn,
    UserCreateIn,
    UserStatusIn,
    UserUpdateIn,
)
from database import get_db

router = APIRouter(prefix="/users-management", tags=["system-users"])


@router.get("")
def list_users(
    keyword: str = Query(""),
    role: str = Query(""),
    status: str = Query(""),
    page: int = Query(1),
    page_size: int = Query(20),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.list_users(
        db, keyword=keyword, role=role, status=status,
        page=page, page_size=page_size, current_user_id=user.id,
    )


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreateIn = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.create_user(db, payload.model_dump())


@router.get("/users/{user_id}")
def get_user_detail(
    user_id: int,
    log_page: int = Query(1),
    log_page_size: int = Query(50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.get_user_detail(
        db, user_id, current_user_id=user.id,
        log_page=log_page, log_page_size=log_page_size,
    )


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateIn = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.update_user(db, user, user_id, payload.model_dump())


@router.post("/users/{user_id}/status")
def set_user_status(
    user_id: int,
    payload: UserStatusIn = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.set_status(db, user, user_id, payload.status)


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    payload: ResetPasswordIn = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.reset_password(db, user_id, payload.password)


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.delete_user(db, user, user_id)