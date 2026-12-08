"""游泳记录 JSON 导入校验（2026-11-04 新增，与 Excel 导入语义一致：失败行跳过、不阻断其他行）。

请求格式：
    {"records": [
        {"date": "2026-11-03", "distance_m": 1500, "duration_min": 40, "duration_sec": 30,
         "main_stroke": "自由泳", "avg_heart_rate": 135, "max_heart_rate": 168,
         "total_strokes": 600, "laps": 30,
         "avg_stroke_rate": 24, "calories": 320, "remark": "今天状态不错",
         "practice_plan": "热身 200m 自由泳\n主项 4×400m 自由泳"},
        ...
    ]}
- 时长按「分钟 + 秒」填写，落库自动换算为总秒数（2026-12-05）；只填 duration_min 也兼容。
- start_time / end_time 为旧字段，仍兼容 "HH:MM" 或完整 ISO 时间；未填时长但起止齐备时按起止推导。
导入一律按记录状态保存。
"""
from datetime import date, datetime

from pydantic import BaseModel, Field, ValidationError

from app.core.constants import SWIM_STROKE_LABELS

STROZE_CN_TO_KEY = {v: k for k, v in SWIM_STROKE_LABELS.items()}

TIME_ONLY_FORMATS = ("%H:%M", "%H:%M:%S")


class JsonImportRecordIn(BaseModel):
    date: date
    start_time: datetime | None = None
    end_time: datetime | None = None
    distance_m: int = Field(ge=1)
    duration_min: float | None = Field(default=None, ge=0, le=1440)
    duration_sec: int | None = Field(default=None, ge=0, le=59)
    main_stroke: str | None = None
    avg_heart_rate: int | None = Field(default=None, ge=1, le=300)
    max_heart_rate: int | None = Field(default=None, ge=1, le=300)
    total_strokes: int | None = Field(default=None, ge=0)
    laps: int | None = Field(default=None, ge=0)
    avg_stroke_rate: float | None = Field(default=None, ge=0, le=200)
    calories: float | None = Field(default=None, ge=0)
    remark: str | None = Field(default=None, max_length=255)
    practice_plan: str | None = Field(default=None, max_length=2000)


FIELD_CN = {
    "date": "日期",
    "start_time": "开始时间",
    "end_time": "结束时间",
    "distance_m": "距离(m)",
    "duration_min": "时长(分)",
    "duration_sec": "时长(秒)",
    "main_stroke": "主泳姿",
    "avg_heart_rate": "平均心率(bpm)",
    "max_heart_rate": "最高心率(bpm)",
    "total_strokes": "总划水次数",
    "laps": "趟数",
    "avg_stroke_rate": "平均划频(次/分)",
    "calories": "活动卡路里(kcal)",
    "remark": "备注",
    "practice_plan": "练习计划",
}


def validate_json_records(raw_records: list) -> tuple[list[dict], list[dict]]:
    """逐记录校验 → (有效记录列表, 错误明细 [{sheet, row, column, reason}])。"""
    valid: list[dict] = []
    errors: list[dict] = []
    for idx, raw in enumerate(raw_records, start=1):
        if not isinstance(raw, dict):
            errors.append({"sheet": "JSON", "row": idx, "column": "记录", "reason": "记录项必须是对象"})
            continue
        raw = _normalize_time_fields(raw)
        try:
            rec = JsonImportRecordIn(**raw)
        except ValidationError as exc:
            for err in exc.errors():
                loc = err.get("loc") or ()
                column, reason = _map_error(loc, err)
                errors.append({"sheet": "JSON", "row": idx, "column": column, "reason": reason})
            continue

        # 主泳姿中文 → key
        main_stroke = None
        if rec.main_stroke:
            main_stroke = STROZE_CN_TO_KEY.get(rec.main_stroke, rec.main_stroke if rec.main_stroke in STROZE_CN_TO_KEY.values() else None)
            if main_stroke is None:
                errors.append({"sheet": "JSON", "row": idx, "column": "主泳姿",
                               "reason": "泳姿应为：自由泳/蛙泳/仰泳/蝶泳/混合"})
                continue

        if rec.start_time and rec.end_time and rec.end_time <= rec.start_time:
            errors.append({"sheet": "JSON", "row": idx, "column": "结束时间", "reason": "结束时间需晚于开始时间"})
            continue

        duration_s = None
        if rec.duration_min is not None or rec.duration_sec is not None:
            total = (rec.duration_min or 0) * 60 + (rec.duration_sec or 0)
            duration_s = int(round(total)) if total > 0 else None
        if duration_s is None and rec.start_time and rec.end_time:
            duration_s = int((rec.end_time - rec.start_time).total_seconds())

        valid.append({
            "date": rec.date,
            "start_time": rec.start_time,
            "end_time": rec.end_time,
            "distance_m": rec.distance_m,
            "duration_s": duration_s,
            "main_stroke": main_stroke,
            "avg_heart_rate": rec.avg_heart_rate,
            "max_heart_rate": rec.max_heart_rate,
            "total_strokes": rec.total_strokes,
            "laps": rec.laps,
            "avg_stroke_rate": rec.avg_stroke_rate,
            "calories": rec.calories,
            "remark": rec.remark,
            "practice_plan": rec.practice_plan,
        })
    return valid, errors


def _normalize_time_fields(raw: dict) -> dict:
    """把 "HH:MM(:SS)" 形式的起止时间与 date 拼成 ISO 时间；其它形式原样留给 pydantic 校验。"""
    out = dict(raw)
    day_txt = out.get("date")
    for key in ("start_time", "end_time"):
        value = out.get(key)
        if not isinstance(value, str):
            continue
        value = value.strip()
        if not value:
            out[key] = None
            continue
        for fmt in TIME_ONLY_FORMATS:
            try:
                t = datetime.strptime(value, fmt).time()
            except ValueError:
                continue
            try:
                day = date.fromisoformat(str(day_txt)) if day_txt else None
            except ValueError:
                day = None
            if day is not None:
                out[key] = datetime.combine(day, t).isoformat()
            break
    return out


def _map_error(loc: tuple, err: dict) -> tuple[str, str]:
    field = loc[0] if loc else ""
    column = FIELD_CN.get(field, field)
    etype = err.get("type", "")
    if etype == "missing":
        return column, "不能为空"
    if "parsing" in etype:
        return column, "日期格式应为 YYYY-MM-DD" if column == "日期" else "格式不正确"
    if etype in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
        return column, "超出合理范围"
    if etype in ("string_too_long", "too_long"):
        return column, "过长（超过上限）"
    return column, err.get("msg", "格式不正确")
