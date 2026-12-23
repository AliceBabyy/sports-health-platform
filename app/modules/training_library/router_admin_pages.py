"""健身动作库管理员页面路由：相对前缀 /training-library，由 system 模块聚合为 GET /system/training-library。

页面挂在 /system 下，受 AdminGateMiddleware 管理员门禁保护；模板按设备自动切换桌面/手机端。
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.templating import render_page
from app.modules.auth.models import User
from database import get_db

router = APIRouter(prefix="/training-library")


@router.get("")
def admin_training_library_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return render_page(
        request,
        "system/training_library.html",
        {"active": "system_training_library"},
    )