"""系统用户管理 service：用户列表/筛选/统计、新建、编辑、启停、重置密码与彻底删除账号数据。"""
from math import ceil
import logging

from sqlalchemy import func, inspect, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import ADMIN_ROLE, ROLES, USER_ROLE
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.modules.agent.models import (
    AgentChatDefault,
    AgentConversation,
    AgentPersona,
    AgentPersonaVersion,
    AgentSkill,
    AgentSkillRun,
    AgentSkillVersion,
)
from app.modules.auth.models import User
from app.modules.body.models import (
    BodyBasicGoalRecord,
    BodyBasicRecord,
    BodyDimensionsGoalRecord,
    BodyDimensionsRecord,
)
from app.modules.cycle.models import PeriodLog, PeriodRecord, PeriodSetting
from app.modules.daily_advice.models import DailyAdvice
from app.modules.dance.models import DanceNote, DanceRecord
from app.modules.notes.models import Note, NoteChunk, NoteRevision
from app.modules.profile.models import HealthProfile
from app.modules.report.models import Report
from app.modules.state_record.models import (
    AppetiteRecord,
    InflammationRecord,
    MoodRecord,
    MyalgiaRecord,
    RecoveryRecord,
)
from app.modules.swim.models import SwimNote, SwimRecord
from app.modules.system.ai_config.models import AiProvider
from app.modules.training.models import TrainingNote, TrainingRecord, TrainingRecordItem

STATUSES = ("启用", "停用")
GENDERS = ("男", "女")


def _to_dict(row: User, current_user_id: int | None = None) -> dict:
    return {
        "id": row.id,
        "username": row.username,
        "display_name": row.display_name,
        "gender": row.gender,
        "age": row.age,
        "role": row.role,
        "status": row.status,
        "is_self": current_user_id is not None and row.id == current_user_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _count(query) -> int:
    return int(query.count() or 0)


def list_users(
    db: Session,
    keyword: str = "",
    role: str = "",
    status: str = "",
    page: int = 1,
    page_size: int = 20,
    current_user_id: int | None = None,
) -> dict:
    q = db.query(User)
    kw = (keyword or "").strip()
    if kw:
        q = q.filter(or_(
            User.username.contains(kw, autoescape=True),
            User.display_name.contains(kw, autoescape=True),
        ))
    role = (role or "").strip()
    if role:
        if role not in ROLES:
            raise AppError(400, "角色筛选无效")
        q = q.filter(User.role == role)
    status = (status or "").strip()
    if status:
        if status not in STATUSES:
            raise AppError(400, "状态筛选无效")
        q = q.filter(User.status == status)

    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    total = q.count()
    rows = (
        q.order_by(User.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    summary = {
        "total": _count(db.query(User)),
        "active": _count(db.query(User).filter(User.status == "启用")),
        "disabled": _count(db.query(User).filter(User.status == "停用")),
        "admins": _count(db.query(User).filter(User.role == ADMIN_ROLE)),
        "normal": _count(db.query(User).filter(User.role == USER_ROLE)),
    }
    return {
        "list": [_to_dict(row, current_user_id) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": ceil(total / page_size) if total else 0,
        "summary": summary,
    }


def _get_user(db: Session, user_id: int) -> User:
    row = db.get(User, user_id)
    if row is None:
        raise AppError(404, "用户不存在")
    return row


def _clean_username(value: str) -> str:
    username = (value or "").strip()
    if len(username) < 3 or len(username) > 32:
        raise AppError(400, "用户名长度需为 3~32 个字符")
    if any(ch.isspace() for ch in username):
        raise AppError(400, "用户名不能包含空白字符")
    return username


def _clean_password(value: str) -> str:
    password = value or ""
    if len(password) < 6:
        raise AppError(400, "密码长度至少 6 位")
    if len(password) > 64 or len(password.encode("utf-8")) > 72:
        raise AppError(400, "密码长度不能超过 64 个字符")
    return password


def _clean_display_name(value: str) -> str:
    name = (value or "").strip()
    if not name:
        raise AppError(400, "请填写昵称")
    if len(name) > 32:
        raise AppError(400, "昵称不能超过 32 个字符")
    return name


def _clean_gender(value: str | None) -> str | None:
    if value is None:
        return None
    gender = str(value).strip()
    if not gender:
        return None
    if gender not in GENDERS:
        raise AppError(400, "性别只能为「男」或「女」")
    return gender


def _clean_age(value) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise AppError(400, "年龄需为 1~120 的整数")
    try:
        age = int(value)
    except (TypeError, ValueError):
        raise AppError(400, "年龄需为 1~120 的整数") from None
    if isinstance(value, float) and not value.is_integer():
        raise AppError(400, "年龄需为 1~120 的整数")
    if not 1 <= age <= 120:
        raise AppError(400, "年龄需为 1~120 的整数")
    return age


def _clean_role(value: str) -> str:
    role = (value or "").strip() or USER_ROLE
    if role not in ROLES:
        raise AppError(400, "角色只能为「管理员」或「普通用户」")
    return role


def _clean_status(value: str) -> str:
    status = (value or "").strip() or "启用"
    if status not in STATUSES:
        raise AppError(400, "状态只能为「启用」或「停用」")
    return status


def _other_active_admin_count(db: Session, exclude_user_id: int) -> int:
    return int(db.query(User).filter(
        User.id != exclude_user_id,
        User.role == ADMIN_ROLE,
        User.status == "启用",
    ).count() or 0)


def create_user(db: Session, data: dict) -> dict:
    username = _clean_username(data.get("username", ""))
    password = _clean_password(data.get("password", ""))
    display_name = _clean_display_name(data.get("display_name", ""))
    gender = _clean_gender(data.get("gender"))
    age = _clean_age(data.get("age"))
    role = _clean_role(data.get("role", USER_ROLE))
    status = _clean_status(data.get("status", "启用"))

    if db.query(User.id).filter(User.username == username).first():
        raise AppError(400, "用户名已存在")

    row = User(
        username=username,
        password_hash=hash_password(password),
        display_name=display_name,
        gender=gender,
        age=age,
        role=role,
        status=status,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(400, "用户名已存在") from None
    db.refresh(row)
    return _to_dict(row)


def update_user(db: Session, actor: User, user_id: int, data: dict) -> dict:
    row = _get_user(db, user_id)
    display_name = _clean_display_name(data.get("display_name", ""))
    gender = _clean_gender(data.get("gender"))
    age = _clean_age(data.get("age"))
    role = _clean_role(data.get("role", row.role))
    status = _clean_status(data.get("status", row.status))

    if row.id == actor.id:
        if role != ADMIN_ROLE:
            raise AppError(400, "不能修改当前登录管理员自己的角色")
        if status != "启用":
            raise AppError(400, "不能停用当前登录的管理员账号")

    was_active_admin = row.role == ADMIN_ROLE and row.status == "启用"
    becomes_inactive = role != ADMIN_ROLE or status != "启用"
    if was_active_admin and becomes_inactive and _other_active_admin_count(db, row.id) == 0:
        raise AppError(400, "至少保留一个启用的管理员账号")

    row.display_name = display_name
    row.gender = gender
    row.age = age
    row.role = role
    row.status = status
    db.commit()
    db.refresh(row)
    return _to_dict(row, actor.id)


def set_status(db: Session, actor: User, user_id: int, status: str) -> dict:
    row = _get_user(db, user_id)
    new_status = _clean_status(status)
    if row.id == actor.id and new_status != "启用":
        raise AppError(400, "不能停用当前登录的管理员账号")
    if row.role == ADMIN_ROLE and row.status == "启用" and new_status != "启用":
        if _other_active_admin_count(db, row.id) == 0:
            raise AppError(400, "至少保留一个启用的管理员账号")
    row.status = new_status
    db.commit()
    db.refresh(row)
    return _to_dict(row, actor.id)


def reset_password(db: Session, user_id: int, password: str) -> dict:
    row = _get_user(db, user_id)
    clean = _clean_password(password)
    row.password_hash = hash_password(clean)
    db.commit()
    return {"ok": True, "user_id": row.id}


def _delete_checkpointer_threads(db: Session, thread_ids: list[str]) -> None:
    """删除用户会话在 LangGraph checkpointer 中的消息行（框架表存在时）。"""
    if not thread_ids:
        return
    from config import settings

    schema = getattr(settings, "agent_checkpointer_schema", None)
    bind = db.get_bind()
    insp = inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"
    effective_schema = None if is_sqlite else (schema or None)
    for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
        if not insp.has_table(table, schema=effective_schema):
            continue
        qualified = (
            f'"{effective_schema}"."{table}"' if effective_schema else f'"{table}"'
        )
        try:
            with db.begin_nested():
                for tid in thread_ids:
                    db.execute(
                        text(f"DELETE FROM {qualified} WHERE thread_id = :tid"),
                        {"tid": str(tid)},
                    )
        except Exception:
            # checkpointer 清理失败不回滚账号删除，孤儿线程不可再被访问
            logging.getLogger(__name__).exception("清理 LangGraph checkpointer 线程失败")


def _purge_user_data(db: Session, user_id: int) -> None:
    """清理用户全部业务数据（覆盖模型注册表内所有 user_id 归属表）。"""
    # 会话：先取线程 ID，再删除会话行
    thread_ids = [
        str(row[0])
        for row in db.query(AgentConversation.thread_id)
        .filter(AgentConversation.user_id == user_id)
        .all()
    ]
    db.query(AgentConversation).filter(
        AgentConversation.user_id == user_id
    ).delete(synchronize_session=False)
    _delete_checkpointer_threads(db, thread_ids)

    # 管理员维护人引用置空
    db.query(AgentChatDefault).filter(AgentChatDefault.updated_by == user_id).update(
        {AgentChatDefault.updated_by: None}, synchronize_session=False
    )
    db.query(AiProvider).filter(AiProvider.updated_by == user_id).update(
        {AiProvider.updated_by: None}, synchronize_session=False
    )

    # 用户私有技能及运行审计、私有角色及版本
    db.query(AgentSkillRun).filter(AgentSkillRun.user_id == user_id).delete(synchronize_session=False)
    skill_ids = [
        row[0] for row in db.query(AgentSkill.id).filter(AgentSkill.owner_user_id == user_id).all()
    ]
    if skill_ids:
        db.query(AgentSkillRun).filter(AgentSkillRun.skill_id.in_(skill_ids)).delete(synchronize_session=False)
        db.query(AgentSkillVersion).filter(AgentSkillVersion.skill_id.in_(skill_ids)).delete(synchronize_session=False)
        db.query(AgentSkill).filter(AgentSkill.id.in_(skill_ids)).delete(synchronize_session=False)
    persona_ids = [
        row[0] for row in db.query(AgentPersona.id).filter(AgentPersona.owner_user_id == user_id).all()
    ]
    if persona_ids:
        db.query(AgentPersonaVersion).filter(AgentPersonaVersion.persona_id.in_(persona_ids)).delete(synchronize_session=False)
        db.query(AgentPersona).filter(AgentPersona.id.in_(persona_ids)).delete(synchronize_session=False)

    # 随记（先删快照/分块，再删主表）
    db.query(NoteRevision).filter(NoteRevision.user_id == user_id).delete(synchronize_session=False)
    db.query(NoteChunk).filter(NoteChunk.user_id == user_id).delete(synchronize_session=False)
    db.query(Note).filter(Note.user_id == user_id).delete(synchronize_session=False)

    # 报告、每日建议、健康档案、状态记录
    for model in (
        Report, DailyAdvice, HealthProfile,
        AppetiteRecord, InflammationRecord, MoodRecord, MyalgiaRecord, RecoveryRecord,
    ):
        db.query(model).filter(model.user_id == user_id).delete(synchronize_session=False)

    # 运动记录与计划：先删子表，再删主表（逻辑外键）
    for parent, children in (
        (TrainingRecord, ((TrainingRecordItem, "training_id"), (TrainingNote, "training_id"))),
        (SwimRecord, ((SwimNote, "swim_id"),)),
        (DanceRecord, ((DanceNote, "dance_id"),)),
    ):
        ids = db.query(parent.id).filter(parent.user_id == user_id)
        for child, key in children:
            db.query(child).filter(getattr(child, key).in_(ids)).delete(synchronize_session=False)
        db.query(parent).filter(parent.user_id == user_id).delete(synchronize_session=False)

    # 身材数据、生理周期
    for model in (
        BodyBasicRecord, BodyBasicGoalRecord, BodyDimensionsRecord, BodyDimensionsGoalRecord,
        PeriodSetting, PeriodRecord, PeriodLog,
    ):
        db.query(model).filter(model.user_id == user_id).delete(synchronize_session=False)


def delete_user(db: Session, actor: User, user_id: int) -> dict:
    row = _get_user(db, user_id)
    if row.id == actor.id:
        raise AppError(400, "不能删除当前登录账号")
    if row.role == ADMIN_ROLE and row.status == "启用" and _other_active_admin_count(db, row.id) == 0:
        raise AppError(400, "至少保留一个启用的管理员账号")
    deleted_id = row.id
    try:
        _purge_user_data(db, deleted_id)
        db.delete(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "deleted_user_id": deleted_id}