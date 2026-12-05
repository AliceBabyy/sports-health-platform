"""舞蹈页面路由：GET /dance（日/周视图 + 前后翻页，?date= 指定锚点日；默认今天）。

2026-11 改版：支持从总览页按 ?date= 跳转；当日视图展示计划与记录两态。
2026-12-05：新增 ?granularity=day|week，周视图按 ISO 周展示七日计划/记录。
"""
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.constants import today_local
from app.core.deps import get_current_user
from app.core.sport_week import normalize_granularity, page_period
from app.core.templating import WEEKDAY_CN, render_page
from app.modules.auth.models import User
from app.modules.dance import service
from database import get_db

router = APIRouter()


@router.get("/dance")
def dance_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    day: date | None = Query(None, alias="date"),  # 前端链接统一 ?date=（2026-11-03 修：参数名与链接不一致致翻页失效）
    granularity: str = Query("day"),
):
    selected = day or today_local()
    granularity = normalize_granularity(granularity)
    period = page_period(selected, granularity)
    return render_page(
        request,
        "dance/index.html",
        {
            "active": "dance",
            "stats": service.stats(db, user.id),
            "selected_date": selected.isoformat(),
            "selected_date_str": selected.strftime("%m月%d日"),
            "selected_weekday": WEEKDAY_CN[selected.weekday()],
            "is_today": selected == today_local(),
            **period,
        },
    )
