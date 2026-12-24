"""身材数据页面路由：GET /body、GET /body/analysis（手机端数据分析子页）。"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.constants import (
    BODY_GROUPS,
    BODY_KEYS,
    BODY_LABELS,
    BODY_UNITS,
    CARD_KEYS,
    GROUP_LABELS,
    TREND_KEYS,
)
from app.core.deps import get_current_user
from app.core.templating import is_mobile_request, render_page
from app.modules.auth.models import User
from app.modules.body import service as body_service
from app.modules.body import trend_service
from database import get_db

router = APIRouter()


def _body_context(db: Session, user: User) -> dict:
    snap = body_service.latest_snapshot(db, user.id)
    initial_trend = trend_service.build_trend(db, user.id, "weight", "half_year")
    return {
        "active": "body",
        "snapshot": snap,
        "achievements": body_service.achievement_progress(db, user.id),
        "initial_trend": initial_trend,
        "body_keys": BODY_KEYS,
        "body_labels": BODY_LABELS,
        "body_units": BODY_UNITS,
        "body_groups": BODY_GROUPS,
        "group_labels": GROUP_LABELS,
        "card_keys": CARD_KEYS,
        "trend_keys": TREND_KEYS,
        "user_gender": user.gender,
    }


@router.get("/body")
def body_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return render_page(request, "body/index.html", _body_context(db, user))


@router.get("/body/analysis")
def body_analysis_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not is_mobile_request(request):
        return RedirectResponse("/body", status_code=303)
    return render_page(request, "body/analysis.html", _body_context(db, user))
