"""系统用户管理 service：用户列表/筛选/统计、新建、编辑、启停、重置密码与彻底删除账号数据。"""
from datetime import date, datetime
from decimal import Decimal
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
from app.modules.profile.aspect_skills import skill_name
from app.modules.profile.models import HealthProfile
from app.modules.report.models import Report
from app.modules.state_record.models import (
    APPETITE_LEVELS,
    MOOD_STATES,
    STATE_MODELS,
    STATE_TYPE_LABELS,
    AppetiteRecord,
    InflammationRecord,
    MoodRecord,
    MyalgiaRecord,
    RecoveryRecord,
    StateQuickView,
)
from app.modules.swim.models import SwimNote, SwimRecord
from app.modules.system.ai_config.models import AiProvider
from app.modules.system.users.models import UserAccessLog
from app.modules.training.models import TrainingNote, TrainingRecord, TrainingRecordItem, TrainingRecordItemGroup
from app.modules.training_library.models import TrainingLibraryItem, TrainingLibraryUserState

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

    # 报告、每日建议、健康档案、状态记录、健身动作库
    for model in (
        Report, DailyAdvice, HealthProfile,
        AppetiteRecord, InflammationRecord, MoodRecord, MyalgiaRecord, RecoveryRecord,
        StateQuickView,
    ):
        db.query(model).filter(model.user_id == user_id).delete(synchronize_session=False)
    db.query(TrainingLibraryItem).filter(TrainingLibraryItem.owner_user_id == user_id).delete(synchronize_session=False)
    db.query(TrainingLibraryUserState).filter(TrainingLibraryUserState.user_id == user_id).delete(synchronize_session=False)

    # 运动记录与计划：先删孙表/子表，再删主表（逻辑外键）
    _training_ids = db.query(TrainingRecord.id).filter(TrainingRecord.user_id == user_id)
    _item_ids = db.query(TrainingRecordItem.id).filter(TrainingRecordItem.training_id.in_(_training_ids))
    db.query(TrainingRecordItemGroup).filter(TrainingRecordItemGroup.item_id.in_(_item_ids)).delete(synchronize_session=False)
    for parent, children in (
        (TrainingRecord, ((TrainingRecordItem, "training_id"), (TrainingNote, "training_id"))),
        (SwimRecord, ((SwimNote, "swim_id"),)),
        (DanceRecord, ((DanceNote, "dance_id"),)),
    ):
        ids = db.query(parent.id).filter(parent.user_id == user_id)
        for child, key in children:
            db.query(child).filter(getattr(child, key).in_(ids)).delete(synchronize_session=False)
        db.query(parent).filter(parent.user_id == user_id).delete(synchronize_session=False)

    # 访问痕迹、身材数据、生理周期
    db.query(User).filter(User.id == user_id).update({User.avatar_file_id: None}, synchronize_session=False)
    db.query(UserAccessLog).filter(UserAccessLog.user_id == user_id).delete(synchronize_session=False)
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


# ---------- 用户详情：信息汇总、数据痕迹与访问记录 ----------

def _ser(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _row_dict(row, exclude: tuple[str, ...] = ("user_id",)) -> dict | None:
    if row is None:
        return None
    return {
        col.key: _ser(getattr(row, col.key))
        for col in inspect(row).mapper.column_attrs
        if col.key not in exclude
    }


def _safe_count(db: Session, model, user_id: int, *filters) -> int:
    q = db.query(model).filter(model.user_id == user_id)
    if filters:
        q = q.filter(*filters)
    return int(q.count() or 0)


def _sport_block(db: Session, model, user_id: int) -> tuple[dict, list]:
    q = db.query(model).filter(model.user_id == user_id)
    total = q.count()
    recorded = q.filter(model.status == "recorded").count()
    planned = q.filter(model.status == "planned").count()
    duration_s = db.query(func.coalesce(func.sum(model.duration_s), 0)).filter(
        model.user_id == user_id, model.status == "recorded",
    ).scalar() or 0
    calories = db.query(func.coalesce(func.sum(model.calories), 0)).filter(
        model.user_id == user_id, model.status == "recorded",
    ).scalar() or 0
    latest_date = db.query(func.max(model.date)).filter(model.user_id == user_id).scalar()
    recent = q.order_by(model.date.desc(), model.id.desc()).limit(8).all()
    return {
        "total": total,
        "planned": planned,
        "recorded": recorded,
        "duration_s": int(duration_s or 0),
        "calories": float(calories or 0),
        "latest_date": _ser(latest_date),
    }, recent


def _event(events: list, time_value, kind: str, title: str, detail: str = "") -> None:
    ts = _ser(time_value)
    if not ts:
        return
    if len(ts) == 10:
        ts = ts + "T00:00:00"
    events.append({"time": ts, "kind": kind, "title": title, "detail": detail})


def get_user_detail(
    db: Session,
    user_id: int,
    current_user_id: int | None = None,
    log_page: int = 1,
    log_page_size: int = 50,
) -> dict:
    """管理员查看单个用户的全量档案：基础信息 + 各模块数据统计/最近记录 + 访问痕迹 + 活动时间线。"""
    user = _get_user(db, user_id)
    uid = user.id

    # ---- 访问/登录痕迹 ----
    log_page = max(1, int(log_page or 1))
    log_page_size = max(1, min(100, int(log_page_size or 50)))
    logs_q = db.query(UserAccessLog).filter(UserAccessLog.user_id == uid)
    logs_total = logs_q.count()
    logs = (
        logs_q.order_by(UserAccessLog.created_at.desc(), UserAccessLog.id.desc())
        .offset((log_page - 1) * log_page_size)
        .limit(log_page_size)
        .all()
    )
    login_count = _safe_count(db, UserAccessLog, uid, UserAccessLog.action == "login")
    login_failed_count = _safe_count(db, UserAccessLog, uid, UserAccessLog.action == "login_failed")
    last_login = db.query(func.max(UserAccessLog.created_at)).filter(
        UserAccessLog.user_id == uid, UserAccessLog.action == "login",
    ).scalar()
    access_logs = [
        {
            "id": row.id,
            "action": row.action,
            "method": row.method,
            "path": row.path,
            "query": row.query,
            "status_code": row.status_code,
            "ip": row.ip,
            "user_agent": row.user_agent,
            "created_at": _ser(row.created_at),
        }
        for row in logs
    ]

    # ---- 身材 ----
    body_models = {
        "basic": BodyBasicRecord,
        "basic_goal": BodyBasicGoalRecord,
        "dimensions": BodyDimensionsRecord,
        "dimensions_goal": BodyDimensionsGoalRecord,
    }
    body_counts = {key: _safe_count(db, model, uid) for key, model in body_models.items()}
    body_latest = {}
    for key, model in body_models.items():
        row = (
            db.query(model).filter(model.user_id == uid)
            .order_by(model.record_date.desc(), model.id.desc()).first()
        )
        body_latest[key] = _row_dict(row, exclude=("user_id",))

    # ---- 三项运动 ----
    training_stats, training_rows = _sport_block(db, TrainingRecord, uid)
    swim_stats, swim_rows = _sport_block(db, SwimRecord, uid)
    dance_stats, dance_rows = _sport_block(db, DanceRecord, uid)

    training_ids = [r.id for r in training_rows]
    items_map: dict[int, list] = {}
    if training_ids:
        for item in (
            db.query(TrainingRecordItem)
            .filter(TrainingRecordItem.training_id.in_(training_ids))
            .order_by(TrainingRecordItem.sort.asc(), TrainingRecordItem.id.asc())
            .all()
        ):
            items_map.setdefault(item.training_id, []).append(item.exercise_name)
    training_recent = []
    for r in training_rows:
        names = items_map.get(r.id, [])
        summary = "、".join(names[:3]) + (" 等" if len(names) > 3 else "") if names else "—"
        training_recent.append({
            "id": r.id, "date": _ser(r.date), "status": str(r.status),
            "duration_s": r.duration_s, "calories": _ser(r.calories),
            "summary": summary, "remark": r.remark,
            "updated_at": _ser(r.updated_at), "created_at": _ser(r.created_at),
        })
    training_stats["recent"] = training_recent

    swim_recent = []
    for r in swim_rows:
        parts = []
        if r.distance_m is not None:
            parts.append(f"{r.distance_m} m")
        if r.main_stroke:
            parts.append(str(r.main_stroke))
        if r.laps is not None:
            parts.append(f"{r.laps} 趟")
        swim_recent.append({
            "id": r.id, "date": _ser(r.date), "status": str(r.status),
            "duration_s": r.duration_s, "calories": _ser(r.calories),
            "distance_m": r.distance_m, "main_stroke": r.main_stroke,
            "laps": r.laps, "total_strokes": r.total_strokes,
            "summary": " · ".join(parts) if parts else "—",
            "remark": r.remark,
            "updated_at": _ser(r.updated_at), "created_at": _ser(r.created_at),
        })
    swim_stats["recent"] = swim_recent

    dance_recent = []
    for r in dance_rows:
        parts = [p for p in (r.dance_type, r.style, r.teacher) if p]
        dance_recent.append({
            "id": r.id, "date": _ser(r.date), "status": str(r.status),
            "duration_s": r.duration_s, "calories": _ser(r.calories),
            "dance_type": r.dance_type, "style": r.style, "teacher": r.teacher,
            "stars": r.stars,
            "summary": " · ".join(parts) if parts else "—",
            "remark": r.remark,
            "updated_at": _ser(r.updated_at), "created_at": _ser(r.created_at),
        })
    dance_stats["recent"] = dance_recent

    # ---- 生理周期 ----
    setting = db.get(PeriodSetting, uid)
    cycle_record = (
        db.query(PeriodRecord).filter(PeriodRecord.user_id == uid)
        .order_by(PeriodRecord.start_date.desc(), PeriodRecord.id.desc()).first()
    )
    cycle_log = (
        db.query(PeriodLog).filter(PeriodLog.user_id == uid)
        .order_by(PeriodLog.log_date.desc(), PeriodLog.id.desc()).first()
    )
    cycle = {
        "setting": _row_dict(setting, exclude=("user_id",)) if setting else None,
        "record_count": _safe_count(db, PeriodRecord, uid),
        "log_count": _safe_count(db, PeriodLog, uid),
        "latest_record": _row_dict(cycle_record, exclude=("user_id",)),
        "latest_log": _row_dict(cycle_log, exclude=("user_id",)),
    }

    # ---- 状态记录五类 ----
    state_records = []
    for key, model in STATE_MODELS.items():
        q = db.query(model).filter(model.user_id == uid)
        latest = q.order_by(model.date.desc(), model.id.desc()).first()
        latest_dict = _row_dict(latest, exclude=("user_id",)) if latest else None
        if latest_dict and key == "mood":
            states = latest_dict.get("state") or []
            latest_dict["state_labels"] = [MOOD_STATES.get(s, s) for s in states]
        if latest_dict and key == "appetite":
            latest_dict["level_label"] = APPETITE_LEVELS.get(latest_dict.get("level"), None)
        state_records.append({
            "key": key,
            "label": STATE_TYPE_LABELS.get(key, key),
            "count": q.count(),
            "latest": latest_dict,
        })

    # ---- 健康档案 ----
    entries = (
        db.query(HealthProfile).filter(HealthProfile.user_id == uid)
        .order_by(
            HealthProfile.set_generated_at.desc(),
            HealthProfile.set_id.asc(),
            HealthProfile.sort_order.asc(),
            HealthProfile.id.asc(),
        ).all()
    )
    sets_map: dict[tuple, dict] = {}
    for entry in entries:
        map_key = (entry.skill_key, entry.set_id)
        item = sets_map.get(map_key)
        if item is None:
            item = {
                "set_id": entry.set_id,
                "skill_key": entry.skill_key,
                "skill_name": skill_name(entry.skill_key),
                "generated_at": _ser(entry.set_generated_at),
                "updated_at": _ser(getattr(entry, "updated_at", None)),
                "questions": [],
            }
            sets_map[map_key] = item
        answer = (entry.answer or "").strip()
        item["questions"].append({
            "local_key": entry.local_key,
            "aspect": entry.aspect,
            "label": entry.label,
            "answer": entry.answer or "",
            "answered": bool(answer),
        })
    hp_sets = list(sets_map.values())
    hp_question_count = sum(len(s["questions"]) for s in hp_sets)
    hp_answered_count = sum(1 for s in hp_sets for q in s["questions"] if q["answered"])
    health_profile = {
        "set_count": len(hp_sets),
        "skill_count": len({s["skill_key"] for s in hp_sets}),
        "question_count": hp_question_count,
        "answered_count": hp_answered_count,
        "sets": hp_sets,
    }

    # ---- 随记 ----
    live_notes_filter = Note.deleted_at.is_(None)
    sticky_count = _safe_count(db, Note, uid, live_notes_filter, Note.note_type == "sticky")
    note_count = _safe_count(db, Note, uid, live_notes_filter, Note.note_type == "note")
    deleted_note_count = _safe_count(db, Note, uid, Note.deleted_at.is_not(None))
    char_sum = db.query(func.coalesce(func.sum(func.length(Note.content)), 0)).filter(
        Note.user_id == uid, live_notes_filter,
    ).scalar() or 0
    note_rows = (
        db.query(Note).filter(Note.user_id == uid, live_notes_filter)
        .order_by(Note.updated_at.desc(), Note.id.desc()).limit(8).all()
    )
    notes = {
        "sticky_count": sticky_count,
        "note_count": note_count,
        "deleted_count": deleted_note_count,
        "char_count": int(char_sum or 0),
        "chunk_count": _safe_count(db, NoteChunk, uid),
        "revision_count": _safe_count(db, NoteRevision, uid),
        "recent": [
            {
                "id": r.id, "note_type": r.note_type, "title": r.title,
                "summary": r.summary, "pinned": bool(r.pinned), "color": r.color,
                "char_count": len(r.content or ""),
                "updated_at": _ser(r.updated_at), "created_at": _ser(r.created_at),
            }
            for r in note_rows
        ],
    }

    # ---- 报告 ----
    report_rows = (
        db.query(Report).filter(Report.user_id == uid)
        .order_by(Report.created_at.desc(), Report.id.desc()).limit(8).all()
    )
    reports = {
        "total": _safe_count(db, Report, uid),
        "weekly": _safe_count(db, Report, uid, Report.period_type == "weekly"),
        "monthly": _safe_count(db, Report, uid, Report.period_type == "monthly"),
        "recent": [
            {
                "id": r.id, "period_type": r.period_type,
                "period_start": _ser(r.period_start), "period_end": _ser(r.period_end),
                "status": r.status, "mode": r.mode, "headline": r.headline,
                "created_at": _ser(r.created_at), "generated_at": _ser(r.generated_at),
            }
            for r in report_rows
        ],
    }

    # ---- 每日建议 ----
    advice_latest = (
        db.query(DailyAdvice).filter(DailyAdvice.user_id == uid)
        .order_by(DailyAdvice.advice_date.desc(), DailyAdvice.id.desc()).first()
    )
    daily_advice = {
        "total": _safe_count(db, DailyAdvice, uid),
        "latest": (
            {
                "advice_date": _ser(advice_latest.advice_date),
                "status": advice_latest.status,
                "verdict": advice_latest.verdict,
                "focus": advice_latest.focus,
                "intensity": advice_latest.intensity,
                "text": advice_latest.text,
                "generated_at": _ser(advice_latest.generated_at),
                "updated_at": _ser(advice_latest.updated_at),
            }
            if advice_latest else None
        ),
    }

    # ---- AI 助手 ----
    conversations = (
        db.query(AgentConversation).filter(AgentConversation.user_id == uid)
        .order_by(AgentConversation.last_message_at.desc(), AgentConversation.id.desc())
        .limit(10).all()
    )
    persona_ids = {c.persona_id for c in conversations if c.persona_id}
    persona_names = {}
    if persona_ids:
        persona_names = {
            p.id: p.name for p in db.query(AgentPersona).filter(AgentPersona.id.in_(persona_ids)).all()
        }
    personas = (
        db.query(AgentPersona).filter(AgentPersona.owner_user_id == uid)
        .order_by(AgentPersona.updated_at.desc(), AgentPersona.id.desc()).all()
    )
    skills = (
        db.query(AgentSkill).filter(AgentSkill.owner_user_id == uid)
        .order_by(AgentSkill.updated_at.desc(), AgentSkill.id.desc()).all()
    )
    latest_skill_run = db.query(func.max(AgentSkillRun.created_at)).filter(
        AgentSkillRun.user_id == uid,
    ).scalar()
    agent = {
        "conversation_count": _safe_count(db, AgentConversation, uid),
        "conversations": [
            {
                "id": c.id, "title": c.title, "model_name": c.model_name,
                "persona_name": persona_names.get(c.persona_id) if c.persona_id else None,
                "pinned": bool(c.pinned), "thread_id": str(c.thread_id),
                "last_message_at": _ser(c.last_message_at), "created_at": _ser(c.created_at),
            }
            for c in conversations
        ],
        "persona_count": len(personas),
        "personas": [
            {
                "id": p.id, "name": p.name, "persona_key": p.persona_key,
                "status": p.status, "updated_at": _ser(p.updated_at),
            }
            for p in personas
        ],
        "skill_count": len(skills),
        "skills": [
            {
                "id": s.id, "name": s.name, "skill_key": s.skill_key,
                "status": s.status, "updated_at": _ser(s.updated_at),
            }
            for s in skills
        ],
        "skill_run_count": _safe_count(db, AgentSkillRun, uid),
        "latest_skill_run_at": _ser(latest_skill_run),
    }

    # ---- 活动时间线（汇总最近痕迹，按时间倒序） ----
    events: list[dict] = []
    action_labels = {
        "login": "登录成功", "login_failed": "登录失败",
        "logout": "退出登录", "page": "页面访问",
    }
    for log in access_logs[:8]:
        _event(
            events, log["created_at"], "access",
            f"{action_labels.get(log['action'], log['action'])} {log['path']}",
            " · ".join(p for p in (log["ip"], f"HTTP {log['status_code']}" if log["status_code"] else "") if p),
        )
    for r in training_recent[:4]:
        _event(events, r["updated_at"] or r["created_at"], "training",
               f"健身 {r['date']} · {r['status']}", r["summary"])
    for r in swim_recent[:4]:
        _event(events, r["updated_at"] or r["created_at"], "swim",
               f"游泳 {r['date']} · {r['status']}", r["summary"])
    for r in dance_recent[:4]:
        _event(events, r["updated_at"] or r["created_at"], "dance",
               f"舞蹈 {r['date']} · {r['status']}", r["summary"])
    if body_latest.get("basic"):
        b = body_latest["basic"]
        _event(events, b.get("updated_at"), "body",
               f"身材记录 {b.get('record_date', '')}",
               " · ".join(f"{k}={v}" for k, v in (
                   ("身高", b.get("height_cm")), ("体重", b.get("weight_kg")), ("体脂", b.get("body_fat_pct")),
               ) if v is not None))
    for r in notes["recent"][:5]:
        _event(events, r["updated_at"], "notes",
               f"随记 · {r['title'] or ('便签' if r['note_type'] == 'sticky' else '笔记')}",
               f"{r['char_count']} 字")
    for s in state_records:
        if s["latest"]:
            lt = s["latest"]
            if s["key"] == "mood":
                val = "、".join(lt.get("state_labels") or []) or "未选择"
            elif s["key"] == "appetite":
                val = lt.get("level_label") or "未评"
            else:
                val = f"{lt['star']} 星" if lt.get("star") is not None else "未评"
            _event(events, lt.get("updated_at") or lt.get("date"), "state",
                   f"状态 · {s['label']} {lt.get('date', '')}", lt.get("remark") or val)
    for r in reports["recent"][:3]:
        _event(events, r["generated_at"] or r["created_at"], "report",
               f"{'周报' if r['period_type'] == 'weekly' else '月报'} {r['period_start']}",
               r["headline"] or r["status"])
    if daily_advice["latest"]:
        a = daily_advice["latest"]
        _event(events, a["updated_at"] or a["generated_at"], "advice",
               f"每日建议 {a['advice_date']} · {a['status']}",
               a.get("verdict") or "")
    for c in agent["conversations"][:4]:
        _event(events, c["last_message_at"] or c["created_at"], "agent",
               f"AI 会话 · {c['title']}", c.get("persona_name") or "")
    events.sort(key=lambda e: e["time"] or "", reverse=True)
    timeline = events[:30]

    summary = {
        "sport_total": training_stats["total"] + swim_stats["total"] + dance_stats["total"],
        "notes_total": sticky_count + note_count,
        "conversation_total": agent["conversation_count"],
        "access_total": logs_total,
        "login_count": login_count,
        "last_login": _ser(last_login),
    }

    return {
        "user": _to_dict(user, current_user_id),
        "summary": summary,
        "access": {
            "total": logs_total,
            "login_count": login_count,
            "login_failed_count": login_failed_count,
            "last_login": _ser(last_login),
            "page": log_page,
            "page_size": log_page_size,
            "pages": ceil(logs_total / log_page_size) if logs_total else 0,
            "logs": access_logs,
        },
        "body": {
            "counts": body_counts,
            "latest": body_latest,
        },
        "sports": {
            "training": training_stats,
            "swim": swim_stats,
            "dance": dance_stats,
        },
        "cycle": cycle,
        "state_records": state_records,
        "health_profile": health_profile,
        "notes": notes,
        "reports": reports,
        "daily_advice": daily_advice,
        "agent": agent,
        "timeline": timeline,
    }