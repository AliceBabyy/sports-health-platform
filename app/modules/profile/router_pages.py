"""个人信息页面路由：GET /profile（账号资料）与 GET /profile/health-profile（健康档案）。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.access import is_female
from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.core.templating import is_mobile_request, render_page
from app.modules.auth.models import User
from app.modules.profile import service, test_sessions
from app.modules.profile.aspect_skills import ASPECT_SKILLS, PROFILE_SKILL_MAP, skill_name
from app.modules.profile.questionnaire import answered_count, question_count
from config import settings
from database import get_db

router = APIRouter()


@router.get("/profile")
def profile_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 手机端“我的”是独立聚合页；桌面端即使带 home 参数也保持原账号资料页。
    if request.query_params.get("home") == "1" and is_mobile_request(request):
        return render_page(
            request,
            "profile/home.html",
            {"active": "profile_home", "page_title": "我的"},
        )
    return render_page(
        request,
        "profile/index.html",
        {
            "active": "profile_basic",
            "created_at": user.created_at.strftime("%Y-%m-%d %H:%M") if user.created_at else "—",
            "updated_at": user.updated_at.strftime("%Y-%m-%d %H:%M") if user.updated_at else "—",
            "avatar_max_mb": max(1, settings.file_upload_max_bytes // (1024 * 1024)),
        },
    )


def _page_set(question_set: dict) -> dict:
    generated_at = question_set.get("generated_at")
    return {
        "set_id": question_set["set_id"],
        "skill_key": question_set["skill_key"],
        "name": skill_name(question_set["skill_key"]),
        "generated_at": generated_at.strftime("%Y-%m-%d %H:%M") if generated_at else "—",
        "items": question_set["questions"],
    }


@router.get("/profile/health-profile")
def health_profile_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """展示全部专项卡；已建立的展示最近一套，未建立的直接提供新增入口。"""
    row = service.get_health_profile(db, user.id)
    latest_by_skill = {
        item["skill_key"]: item for item in (row.sets if row else [])
    }
    cards = []
    visible_skills = [
        skill for skill in ASPECT_SKILLS
        if not skill["female_only"] or is_female(user.gender)
    ]
    for index, skill in enumerate(visible_skills, start=1):
        question_set = latest_by_skill.get(skill["key"])
        cards.append({
            "skill_key": skill["key"],
            "name": skill_name(skill["key"]),
            "description": skill["description"],
            "aspects": list(skill["aspects"]),
            "sort_order": skill["sort_order"],
            "index": index,
            "filled": question_set is not None,
            "set": _page_set(question_set) if question_set else None,
            "question_count": question_count(question_set) if question_set else 0,
            "answered_count": answered_count(question_set) if question_set else 0,
        })

    total_questions = sum(card["question_count"] for card in cards)
    total_answers = sum(card["answered_count"] for card in cards)
    filled_count = sum(1 for card in cards if card["filled"])
    latest_at = max(
        (card["set"]["generated_at"] for card in cards if card["set"]),
        default="—",
    )
    return render_page(
        request,
        "profile/health_profile.html",
        {
            "active": "health_profile",
            "filled": filled_count > 0,
            "cards": cards,
            "filled_count": filled_count,
            "total_questions": total_questions,
            "total_answers": total_answers,
            "latest_at": latest_at,
        },
    )


@router.get("/profile/health-profile/test/{conversation_id}")
def health_profile_test_page(
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """健康档案专项测试页：一次测试会话的答题视图（只在 ask_user 卡片中作答，无底部输入框）。"""
    row = test_sessions.get_test_conversation(db, user.id, conversation_id)
    skill_key = row.profile_skill_key
    skill = PROFILE_SKILL_MAP.get(skill_key)
    if skill is None:
        raise AppError(404, "档案专项不存在")
    if skill.get("female_only") and not is_female(user.gender):
        raise AppError(403, "生理期档案仅适用于女性用户")
    return render_page(
        request,
        "profile/health_test.html",
        {
            "active": "health_profile_test",
            "test_conversation_id": row.id,
            "test_skill_key": skill_key,
            "test_mode": row.profile_test_mode or "create",
            "test_title": test_sessions.test_page_title(skill_key),
            "test_slash_alias": skill["slash_alias"],
            "test_started": row.last_message_at is not None,
        },
    )
