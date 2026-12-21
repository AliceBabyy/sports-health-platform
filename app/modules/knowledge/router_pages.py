"""内置知识库页面路由：相对前缀 /knowledge，由 system 模块聚合为 GET /system/knowledge。

页面挂在 /system 下，受 AdminGateMiddleware 管理员门禁保护；模板按设备自动切换桌面/手机端。
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.templating import render_page
from app.modules.auth.models import User
from app.modules.knowledge import service
from database import get_db

router = APIRouter(prefix="/knowledge")


@router.get("")
def knowledge_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return render_page(
        request,
        "system/knowledge.html",
        {
            "active": "system_knowledge",
            "init": service.page_context(db),
        },
    )