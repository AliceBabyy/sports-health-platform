"""昨日饮食报告 API（挂在 /api/diet 下）：读取、手动重新生成、标记已查看。"""
from datetime import date

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.diet_report import service
from app.modules.diet_report.schemas import DietReportRegenerateIn, DietReportViewedIn
from database import get_db

router = APIRouter(prefix="/api/diet", tags=["diet_report"])


@router.get("/report")
def read_diet_report(
    report_date: date | None = Query(None, alias="date"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """读取某天的昨日饮食报告（缺省昨天）；只返回当前用户自己的行，无行 status=none。"""
    return service.read(db, user, report_date)


@router.post("/report/regenerate")
def regenerate_diet_report(
    payload: DietReportRegenerateIn = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """重新生成某天的饮食报告；仅允许昨天及更早、当天有记录；生成中 409，60 秒内复用。"""
    day = payload.date or service.yesterday_of()
    return service.generate(db, user, day, force=True)


@router.post("/report/viewed")
def mark_diet_report_viewed(
    payload: DietReportViewedIn = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """标记某天的报告已查看（幂等），清除饮食页入口未读标识。"""
    day = payload.date or service.yesterday_of()
    return service.mark_viewed(db, user, day)