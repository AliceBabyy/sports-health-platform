"""个人信息 API 路由（/api/profile）：基本资料更新 / 密码修改 / 健康档案。"""
from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.core.access import is_female
from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.profile import service, test_sessions
from config import settings
from app.modules.profile.aspect_skills import PROFILE_SKILL_MAP, skill_name
from app.modules.profile.schemas import (
    AccountDeleteIn,
    HealthProfileIn,
    HealthProfileSetIn,
    HealthProfileTestIn,
    PasswordChangeIn,
    ProfileUpdateIn,
)
from database import get_db

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _set_payload(question_set: dict) -> dict:
    generated_at = question_set.get("generated_at")
    return {
        "set_id": question_set["set_id"],
        "skill_key": question_set["skill_key"],
        "name": skill_name(question_set["skill_key"]),
        "generated_at": generated_at.isoformat() if generated_at else None,
        "items": [
            {
                "local_key": item["local_key"],
                "aspect": item["aspect"],
                "label": item["label"],
                "hint": item["hint"],
                "placeholder": item["placeholder"],
                "max_length": item["max_length"],
                "answer": item["answer"],
            }
            for item in question_set["questions"]
        ],
    }


def _health_profile_payload(db: Session, user: User) -> dict:
    row = service.get_health_profile(db, user.id)
    sets = row.sets if row else []
    if not is_female(user.gender):
        sets = [item for item in sets if item["skill_key"] != "profile_cycle"]
    return {
        "ok": True,
        "filled": bool(sets),
        "sets": [_set_payload(item) for item in sets],
    }


@router.post("")
def update_profile(
    payload: ProfileUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新基本资料（昵称/性别/年龄）；返回最新值供前端同步顶栏。"""
    service.update_profile(db, user, payload.display_name, payload.gender, payload.age)
    return {
        "ok": True,
        "display_name": user.display_name,
        "gender": user.gender,
        "age": user.age,
        **service.avatar_payload(user),
    }


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """上传并设置头像（JPG/PNG/WebP，≤上传上限）：自动转 WebP、去 EXIF、生成缩略图，替换后清理旧头像。"""
    content = await file.read(settings.file_upload_max_bytes + 1)
    service.set_avatar(db, user, content)
    return {"ok": True, **service.avatar_payload(user)}


@router.delete("/avatar")
def delete_avatar(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """移除头像并清理头像文件，界面回退为昵称首字。"""
    service.remove_avatar(db, user)
    return {"ok": True, **service.avatar_payload(user)}


@router.post("/password")
def change_password(
    payload: PasswordChangeIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """修改密码：当前密码校验 + 新密码两次一致，成功后保持登录态。"""
    if payload.new_password != payload.confirm_password:
        raise AppError(400, "两次输入的新密码不一致")
    service.change_password(db, user, payload.current_password, payload.new_password)
    return {"ok": True}


@router.delete("/account")
def delete_account(
    payload: AccountDeleteIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service.delete_account(db, user, payload.mode, payload.current_password)
    request.session.clear()
    return {"ok": True}


@router.get("/health-profile")
def read_health_profile(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """读取已存储的专项档案；未填写时 `filled=false`、`sets=[]`。"""
    return _health_profile_payload(db, user)


@router.put("/health-profile")
def save_health_profile(
    payload: HealthProfileIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """逐题保存已存储档案：空串清空该题，但保留该套与题目结构。"""
    service.save_health_profile_items(db, user, payload.items)
    return _health_profile_payload(db, user)


@router.post("/health-profile/sets")
def create_health_profile_set(
    payload: HealthProfileSetIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """页面新增专项档案：至少 1 题、不设上限；已有该专项时直接编辑最近一套。"""
    service.save_health_profile_page_set(db, user, payload.skill_key, payload.questions)
    return _health_profile_payload(db, user)


@router.put("/health-profile/sets/{set_id}")
def update_health_profile_set(
    set_id: str,
    payload: HealthProfileSetIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """页面编辑专项档案：可修改问题与答案，并在末尾追加新题。"""
    service.update_health_profile_page_set(db, user, set_id, payload.questions, payload.skill_key)
    return _health_profile_payload(db, user)


@router.post("/health-profile/test-sessions")
def create_health_profile_test_session(
    payload: HealthProfileTestIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """开启一次健康档案专项测试会话：返回会话 id 与测试页地址，页面随后跳转答题页。"""
    row = test_sessions.create_test_conversation(db, user, payload.skill_key, payload.mode)
    skill = PROFILE_SKILL_MAP[row.profile_skill_key]
    return {
        "ok": True,
        "conversation_id": row.id,
        "skill_key": row.profile_skill_key,
        "mode": row.profile_test_mode,
        "title": test_sessions.test_page_title(row.profile_skill_key),
        "slash_alias": skill["slash_alias"],
        "url": f"/profile/health-profile/test/{row.id}",
    }


@router.delete("/health-profile")
def clear_health_profile(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """清空档案：删除全部套装行。"""
    service.clear_health_profile(db, user)
    return {"ok": True}
