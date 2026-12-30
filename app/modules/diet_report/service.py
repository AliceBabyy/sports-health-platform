"""昨日饮食报告服务：生成状态机、同日复用、到期生成、陈旧检测与入口读取。

状态机：generating → ready / failed；同一用户同一饮食日唯一约束兜底并发。
定时任务按「昨天没有饮食记录直接跳过、已 ready 即跳过」保证幂等。
"""
import hashlib
import json
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.runtime.invoke import AIServiceError
from app.core.constants import today_local
from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.diet.models import DietRecord
from app.modules.diet_report import ai
from app.modules.diet_report.facts import build_facts
from app.modules.diet_report.models import (
    STATUS_FAILED,
    STATUS_GENERATING,
    STATUS_READY,
    DietDailyReport as DietReportRow,
)
from config import settings

logger = logging.getLogger(__name__)

GENERATING_STALE_MINUTES = 5
# 手动重新生成连点保护：同一行在该窗口内不重复调模型
MANUAL_REUSE_SECONDS = 60


def yesterday_of(day: date | None = None) -> date:
    return (day or today_local()) - timedelta(days=1)


def _now() -> datetime:
    """统一使用带时区的 UTC 时间（数据库列为 TIMESTAMPTZ）。"""
    return datetime.now(timezone.utc)


def _since(then: datetime | None) -> timedelta:
    """距现在的时长；兼容无时区的历史值/测试库（按本地时间理解）。"""
    if then is None:
        return timedelta.max
    if then.tzinfo is None:
        return datetime.now() - then
    return _now() - then


def data_hash(facts: dict) -> str:
    """facts 的稳定哈希：用于同日复用与陈旧检测。"""
    raw = json.dumps(facts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_row(db: Session, user_id: int, day: date) -> DietReportRow | None:
    return (
        db.query(DietReportRow)
        .filter(DietReportRow.user_id == user_id, DietReportRow.report_date == day)
        .first()
    )


def _has_records(db: Session, user_id: int, day: date) -> bool:
    return (
        db.query(DietRecord.id)
        .filter(DietRecord.user_id == user_id, DietRecord.record_date == day)
        .first()
        is not None
    )


def _is_stale_generating(row: DietReportRow) -> bool:
    if not row.updated_at:
        return True
    return _since(row.updated_at) > timedelta(minutes=GENERATING_STALE_MINUTES)


def _is_unread(row: DietReportRow) -> bool:
    """新生成的报告尚未被查看（新生成时 viewed_at 清空）。"""
    if row.status != STATUS_READY or not row.content:
        return False
    if row.viewed_at is None:
        return True
    return bool(row.generated_at and row.viewed_at < row.generated_at)


def _facts_summary(facts: dict) -> dict:
    completeness = facts.get("completeness") or {}
    goal = facts.get("goal") or {}
    return {
        "goal": {
            "target_kcal": goal.get("target_kcal"),
            "protein_g": goal.get("protein_g"),
            "fat_g": goal.get("fat_g"),
            "carb_g": goal.get("carb_g"),
            "day_type": goal.get("day_type"),
            "goal_label": goal.get("goal_label"),
        }
        if goal
        else None,
        "intake": facts.get("intake") or {},
        "meal_count": completeness.get("meal_count") or 0,
        "meal_labels": completeness.get("meal_labels") or [],
        "food_count": completeness.get("food_count") or 0,
        "supplement_count": completeness.get("supplement_count") or 0,
        "has_record": bool(completeness.get("has_record")),
    }


def _empty_payload(day: date, facts_summary: dict) -> dict:
    return {
        "date": day.isoformat(),
        "status": "none",
        "stale": False,
        "unread": False,
        "report": None,
        "facts_summary": facts_summary,
        "generated_at": None,
        "error": None,
    }


def _payload(db: Session, user_id: int, row: DietReportRow, current_hash: str, facts_summary: dict) -> dict:
    return {
        "date": row.report_date.isoformat(),
        "status": row.status,
        "stale": bool(row.status == STATUS_READY and current_hash and row.data_hash != current_hash),
        "unread": _is_unread(row),
        "report": row.content if row.status == STATUS_READY else None,
        "facts_summary": facts_summary,
        "generated_at": row.generated_at.isoformat(timespec="seconds") if row.generated_at else None,
        "error": (
            {"code": row.error_code, "message": row.error_message}
            if row.status == STATUS_FAILED
            else None
        ),
    }


def read(db: Session, user, day: date | None = None) -> dict:
    """读取某天的报告（只读，不改变未读状态）；无行返回 status=none。"""
    day = day or today_local()
    facts = build_facts(db, user, day)
    facts_summary = _facts_summary(facts)
    row = _get_row(db, user.id, day)
    if not row:
        return _empty_payload(day, facts_summary)
    return _payload(db, user.id, row, data_hash(facts), facts_summary)


def mark_viewed(db: Session, user, day: date | None = None) -> dict:
    """标记某天的报告为已查看；幂等，不重复刷新 viewed_at。"""
    day = day or today_local()
    facts = build_facts(db, user, day)
    facts_summary = _facts_summary(facts)
    row = _get_row(db, user.id, day)
    if not row:
        return _empty_payload(day, facts_summary)
    if _is_unread(row):
        row.viewed_at = _now()
        db.commit()
        db.refresh(row)
    return _payload(db, user.id, row, data_hash(facts), facts_summary)


def generate(
    db: Session,
    user,
    day: date | None = None,
    force: bool = False,
    model_name: str | None = None,
) -> dict:
    """生成（或复用）某天的饮食报告；仅允许昨天及更早、且当天有饮食记录。"""
    day = day or yesterday_of()
    if day >= today_local():
        raise AppError(400, "只能生成昨天及更早的饮食报告")
    facts = build_facts(db, user, day)
    facts_summary = _facts_summary(facts)
    if not facts_summary["has_record"]:
        raise AppError(400, "当天没有饮食记录，无法生成报告")
    facts_hash = data_hash(facts)
    row = _get_row(db, user.id, day)

    if row and row.status == STATUS_READY and row.data_hash == facts_hash and not force:
        return _payload(db, user.id, row, facts_hash, facts_summary)
    if (
        row
        and row.status == STATUS_READY
        and force
        and row.data_hash == facts_hash
        and row.generated_at
        and _since(row.generated_at).total_seconds() < MANUAL_REUSE_SECONDS
    ):
        return _payload(db, user.id, row, facts_hash, facts_summary)
    if row and row.status == STATUS_GENERATING and not _is_stale_generating(row):
        raise AppError(409, "昨日饮食报告正在生成中，请稍后再试")

    if row is None:
        now = _now()
        row = DietReportRow(
            user_id=user.id,
            report_date=day,
            status=STATUS_GENERATING,
            facts=facts,
            data_hash=facts_hash,
            attempts=1,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.status = STATUS_GENERATING
        row.facts = facts
        row.data_hash = facts_hash
        row.attempts = (row.attempts or 0) + 1
        row.error_code = None
        row.error_message = None
        row.updated_at = _now()
    row.viewed_at = None  # 每次新生成都重新计为未查看
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "昨日饮食报告正在生成中，请稍后再试") from None
    db.refresh(row)

    started = _now()
    try:
        content, meta = ai.generate_report(facts, model_name)
    except AIServiceError as exc:
        row.status = STATUS_FAILED
        row.error_code = "AI_FAILED"
        row.error_message = str(exc)[:500]
        row.generation_ms = int((_now() - started).total_seconds() * 1000)
        db.commit()
        logger.warning(
            "diet daily report generation failed: user=%s day=%s err=%s", user.id, day, exc
        )
        raise AppError(502, f"昨日饮食报告生成失败：{exc}") from exc

    row.status = STATUS_READY
    row.content = content
    row.model_name = meta.get("model")
    row.prompt_version = meta.get("prompt_version")
    row.generation_ms = int((_now() - started).total_seconds() * 1000)
    row.generated_at = _now()
    row.error_code = None
    row.error_message = None
    db.commit()
    db.refresh(row)
    return _payload(db, user.id, row, facts_hash, facts_summary)


def generate_due(
    db: Session,
    day: date | None = None,
    limit: int | None = None,
    check_switch: bool = True,
    model_name: str | None = None,
) -> dict:
    """为启用账号生成指定日（默认昨天）的饮食报告；无记录/已 ready/失败达上限/生成中均跳过。"""
    day = day or yesterday_of()
    if check_switch and not settings.diet_report_auto_enabled:
        return {"day": day.isoformat(), "scanned": 0, "generated": 0, "skipped": 0,
                "failed": 0, "items": []}

    users = db.query(User).filter(User.status == "启用").all()
    if limit:
        users = users[:limit]

    result = {"day": day.isoformat(), "scanned": len(users), "generated": 0, "skipped": 0,
              "failed": 0, "items": []}
    for user in users:
        if not _has_records(db, user.id, day):
            result["skipped"] += 1
            continue
        row = _get_row(db, user.id, day)
        if row and row.status == STATUS_READY:
            result["skipped"] += 1
            continue
        if row and row.status == STATUS_FAILED and (row.attempts or 0) >= settings.diet_report_max_attempts:
            result["skipped"] += 1
            continue
        if row and row.status == STATUS_GENERATING and not _is_stale_generating(row):
            result["skipped"] += 1
            continue
        try:
            payload = generate(db, user, day, model_name=model_name)
            result["generated"] += 1
            result["items"].append({"user_id": user.id, "status": payload["status"]})
        except Exception as exc:  # 单个用户失败不阻断其余用户
            db.rollback()
            result["failed"] += 1
            result["items"].append({"user_id": user.id, "status": "failed", "error": str(exc)[:120]})
            logger.warning("diet daily report due failed: user=%s day=%s err=%s", user.id, day, exc)
    return result


def _format_entry_subtitle(day: date, status: str, has_record: bool, summary: str | None, intake_kcal: float | None) -> str:
    if not has_record:
        return "昨天没有饮食记录"
    if status == STATUS_READY:
        kcal = int(round(float(intake_kcal or 0)))
        prefix = f"{day.month}月{day.day}日 · 热量 {kcal:,} kcal"
        return f"{prefix}｜{summary}" if summary else prefix
    if status == STATUS_FAILED:
        return "昨天报告生成失败，点击查看"
    if status == STATUS_GENERATING:
        return "正在生成昨日饮食报告…"
    return "今天的报告将在 01:00 自动生成"


def entry(db: Session, user, day: date | None = None) -> dict:
    """饮食页最底部入口卡片数据：昨日报告状态、未读与副文案（服务端注入，不额外发请求）。"""
    day = day or yesterday_of()
    facts = build_facts(db, user, day)
    facts_summary = _facts_summary(facts)
    row = _get_row(db, user.id, day)
    status = row.status if row else "none"
    summary = None
    if row and row.status == STATUS_READY and isinstance(row.content, dict):
        summary = row.content.get("summary")
    return {
        "date": day.isoformat(),
        "status": status,
        "unread": _is_unread(row) if row else False,
        "summary": summary,
        "intake_kcal": facts_summary["intake"].get("energy_kcal"),
        "has_record": facts_summary["has_record"],
        "generated_at": row.generated_at.isoformat(timespec="seconds") if (row and row.generated_at) else None,
        "subtitle": _format_entry_subtitle(
            day, status, facts_summary["has_record"], summary, facts_summary["intake"].get("energy_kcal")
        ),
    }