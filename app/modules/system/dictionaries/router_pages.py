"""业务字典管理页路由：相对前缀 /dictionaries，由 system 模块聚合为 GET /system/dictionaries。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.templating import render_page
from app.modules.auth.models import User
from database import get_db

from . import service

router = APIRouter(prefix="/dictionaries")


@router.get("")
def dictionaries_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return render_page(
        request,
        "system/dictionaries.html",
        {
            "active": "system_dictionaries",
            "init": {"types": service.list_types(db)},
        },
    )