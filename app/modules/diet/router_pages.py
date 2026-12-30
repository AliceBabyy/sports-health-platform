"""饮食管理页面路由：GET /diet、GET /diet/report。"""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.constants import today_local
from app.core.deps import get_current_user
from app.core.templating import WEEKDAY_CN, render_page
from app.modules.auth.models import User
from app.modules.diet_report import service as diet_report_service
from database import get_db

router = APIRouter()


def _diet_report_entry(db: Session, user: User) -> dict:
    """饮食页底部「昨日饮食报告」入口数据；异常时降级为未生成态，不阻塞饮食页。"""
    try:
        return diet_report_service.entry(db, user)
    except Exception:  # pragma: no cover - 表未迁移等异常降级
        from app.modules.diet_report.service import yesterday_of

        day = yesterday_of()
        return {
            "date": day.isoformat(),
            "status": "none",
            "unread": False,
            "summary": None,
            "intake_kcal": None,
            "has_record": False,
            "generated_at": None,
            "subtitle": "昨天没有饮食记录",
        }


@router.get("/diet")
def diet_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return render_page(
        request,
        "diet/index.html",
        {"active": "diet", "diet_report_entry": _diet_report_entry(db, user)},
    )


@router.get("/diet/report")
def diet_report_page(
    request: Request,
    report_date: date | None = Query(None, alias="date"),
    user: User = Depends(get_current_user),
):
    yesterday = today_local() - timedelta(days=1)
    day = report_date or yesterday
    if day > yesterday:
        day = yesterday
    return render_page(
        request,
        "diet/report.html",
        {
            "active": "diet",
            "page_title": "昨日饮食报告",
            "report_date": day.isoformat(),
            "report_weekday": WEEKDAY_CN[day.weekday()],
            "yesterday_iso": yesterday.isoformat(),
        },
    )