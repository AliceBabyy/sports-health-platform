"""系统用户管理页面路由：GET /system/users-management（管理员门禁由 AdminGateMiddleware 统一拦截）。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.templating import render_page
from app.modules.auth.models import User
from database import get_db

router = APIRouter()


@router.get("/users-management")
def users_management_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return render_page(
        request,
        "system/users_management.html",
        {"active": "users_management", "page_title": "用户管理", "current_user_id": user.id},
    )