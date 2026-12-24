"""状态记录页面：手机端记录主页 / 当日填写，桌面端保持原单页。"""
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.access import is_female
from app.core.deps import get_current_user
from app.core.templating import is_mobile_request, render_page
from app.modules.auth.models import User
from app.modules.state_record import service
from app.modules.state_record.models import (
    APPETITE_LEVELS,
    MOOD_STATE_HINTS,
    MOOD_STATES,
    STATE_TYPES,
    STATE_TYPE_LABELS,
)
from database import get_db

router = APIRouter()


@router.get("/state-record")
def state_record_page(
    request: Request,
    selected_date: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    today = date.today()
    # 手机端食欲 / 心情 / 肌肉疼痛已迁到饮食、首页与健身训练页，状态记录页只展示炎症与恢复。
    mobile_state_types = [t for t in STATE_TYPES if t not in ("appetite", "mood", "myalgia")]
    mobile = is_mobile_request(request)
    selected = selected_date if mobile and selected_date else today
    calendar_data = service.calendar_with_records(db, user, selected.year, selected.month)
    daily = service.get_by_date(db, user.id, selected)
    show_home = (
        mobile
        and request.query_params.get("panel") != "daily"
        and request.query_params.get("records") != "1"
    )
    return render_page(
        request,
        "mobile/state_record/home.html" if show_home else "state_record/index.html",
        {
            "active": "state_record",
            "page_title": "记录" if show_home else "状态记录",
            "calendar": calendar_data,
            "daily": daily,
            "today_str": today.isoformat(),
            "selected_str": selected.isoformat(),
            "show_cycle": is_female(user.gender),
            "state_types": mobile_state_types if mobile else STATE_TYPES,
            "state_type_labels": STATE_TYPE_LABELS,
            "mood_states": [
                {"key": key, "label": label, "hint": MOOD_STATE_HINTS[key]}
                for key, label in MOOD_STATES.items()
            ],
            "appetite_levels": [
                {"key": key, "label": label} for key, label in APPETITE_LEVELS.items()
            ],
        },
    )
