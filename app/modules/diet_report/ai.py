"""昨日饮食报告的模型调用与输出清洗。

一次结构化调用：模型只解释事实快照，不查库、不调工具、不写会话。
硬约束由 facts 生成、由 sanitize 兜底：宏量数字取代码值、库核算项以库结果为准、
条数与字数截断、禁用/功效词过滤、每个营养素附带通俗作用介绍。
"""
import json
import re
import time
from datetime import date

from app.ai.models.registry import current_alias
from app.ai.runtime.invoke import invoke_structured
from app.modules.diet_report.facts import library_micro_defs
from app.modules.diet_report.models import (
    GROUP_BENEFICIAL,
    GROUP_CONDITIONAL,
    GROUP_DESCS,
    GROUP_ESSENTIAL,
    GROUP_LABELS,
    GROUP_ORDER,
    GROUP_OTHER,
    LEVELS,
    LEVEL_TONES,
    MACRO_KEYS,
    MACRO_LABELS,
    MACRO_LEVELS,
    MACRO_ORDER,
    MACRO_UNITS,
    SOURCES,
)
from app.modules.diet_report.schemas import DietDailyReport

PROMPT_ID = "diet_daily_report.v2"
WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

SUMMARY_MAX = 50
MACRO_COMMENT_MAX = 30
ROLE_MAX = 24
NOTE_MAX = 40
VERDICT_MAX = 12
GROUP_SUMMARY_MAX = 70
AMOUNT_TEXT_MAX = 20
HIGHLIGHT_MAX = 48
SUGGESTION_TITLE_MAX = 14
SUGGESTION_DETAIL_MAX = 60
CAVEAT_MAX = 60
MAX_ITEMS_PER_GROUP = 6
MAX_ITEMS_TOTAL = 16
MAX_HIGHLIGHTS = 3
MAX_SUGGESTIONS = 4
MAX_CAVEATS = 3

# 不制造焦虑、不做医疗承诺：页面层禁用词与功效承诺词
BANNED_WORDS = ("缺乏", "不足", "必须", "应该达到", "警告", "危险", "治疗", "治愈", "确诊", "停药")
EFFICACY_WORDS = ("预防", "治疗", "治愈", "抗癌", "防癌", "降血糖", "降血压", "根治", "防病", "抗病毒")
NON_MACRO_WORDS = (
    "维生素", "矿物质", "钙", "铁", "锌", "硒", "钾", "镁", "碘", "纤维",
    "酒精", "钠", "补剂", "益生菌", "叶酸", "胆碱",
)
DEFAULT_CAVEAT = "本报告由 AI 根据饮食记录估算，存在误差，只作方向参考，不代表需要达到的标准。"
INCOMPLETE_CAVEAT = "记录不完整时，结论仅供方向参考。"

# 通俗作用介绍词典（≤24 字，只写基础生理功能，不写功效承诺）；模型缺失或命中功效词时兜底
ROLE_DICT: dict[str, str] = {
    "钙": "骨骼和牙齿的主要成分，也帮助肌肉收缩",
    "钠": "维持体液平衡，吃得多时会给血压添负担",
    "铁": "血红蛋白的原料，负责把氧气运到全身",
    "锌": "参与免疫、伤口愈合和多种酶的合成",
    "硒": "参与抗氧化酶工作，帮助保护细胞",
    "钾": "帮助维持体液平衡和肌肉、神经功能",
    "镁": "参与能量代谢，帮助肌肉放松与神经传导",
    "磷": "骨骼和牙齿的组成成分，参与能量代谢",
    "铜": "帮助铁利用，参与结缔组织和抗氧化",
    "锰": "参与能量代谢和骨骼形成",
    "碘": "合成甲状腺激素，调节身体代谢",
    "维生素 A": "维持暗光视力，帮助皮肤和黏膜健康",
    "维生素 C": "参与胶原蛋白合成，帮助铁吸收",
    "维生素 E": "脂溶性抗氧化剂，保护细胞膜",
    "维生素 D": "帮助钙吸收，维持骨骼和肌肉功能",
    "维生素 K": "参与凝血，帮助骨骼利用钙",
    "维生素 B1": "参与碳水代谢，帮身体把主食变成能量",
    "维生素 B2": "参与能量代谢，维持皮肤和黏膜健康",
    "维生素 B6": "参与蛋白质代谢和神经递质合成",
    "维生素 B12": "参与红细胞生成和神经系统功能",
    "叶酸": "参与细胞分裂和红细胞生成",
    "烟酸": "参与能量代谢，帮助细胞利用营养",
    "胆碱": "参与神经递质合成，帮助脂肪转运",
    "精氨酸": "参与蛋白质合成和一氧化氮生成",
    "谷氨酰胺": "肠道细胞和免疫细胞的重要能量来源",
    "α-亚麻酸": "一种必需脂肪酸，是 EPA、DHA 的前体",
    "EPA + DHA": "深海鱼里的 Omega-3 脂肪酸，帮助调节炎症",
    "膳食纤维": "增加饱腹感、促进排便，也是菌群的食物",
    "短链脂肪酸": "肠道菌群发酵纤维产生，滋养肠道细胞",
    "多酚类": "植物里的抗氧化成分，蔬果中较多",
    "益生菌": "酸奶里的活性菌，帮助维持肠道菌群平衡",
    "益生元": "喂养肠道好菌的纤维，帮助菌群平衡",
    "咖啡因": "提神醒脑，适量摄入有助于专注",
    "硝酸盐": "甜菜、菠菜里的成分，帮助扩张血管",
    "酒精": "每克约 7 kcal，不提供必需营养素",
}

# 名称别名归一：模型写法 → 规范名称
NAME_ALIASES: dict[str, str] = {
    "vd": "维生素 D", "维d": "维生素 D", "维生素d": "维生素 D", "维生素d3": "维生素 D", "d3": "维生素 D",
    "vc": "维生素 C", "维c": "维生素 C", "维生素c": "维生素 C",
    "ve": "维生素 E", "维e": "维生素 E", "维生素e": "维生素 E",
    "vk": "维生素 K", "维生素k": "维生素 K", "维生素k2": "维生素 K", "维生素k1": "维生素 K",
    "va": "维生素 A", "维生素a": "维生素 A", "维a": "维生素 A",
    "vb1": "维生素 B1", "维生素b1": "维生素 B1", "b1": "维生素 B1",
    "vb2": "维生素 B2", "维生素b2": "维生素 B2", "b2": "维生素 B2",
    "vb6": "维生素 B6", "维生素b6": "维生素 B6", "b6": "维生素 B6",
    "vb12": "维生素 B12", "维生素b12": "维生素 B12", "b12": "维生素 B12",
    "b3": "烟酸", "维生素b3": "烟酸", "vb3": "烟酸",
    "b9": "叶酸", "维生素b9": "叶酸", "叶酸盐": "叶酸",
    "ca": "钙", "钙ca": "钙",
    "na": "钠", "钠na": "钠", "盐": "钠",
    "fe": "铁",
    "zn": "锌",
    "se": "硒",
    "k": "钾",
    "mg": "镁",
    "p": "磷",
    "cu": "铜",
    "mn": "锰",
    "i": "碘",
    "膳食纤维": "膳食纤维", "纤维": "膳食纤维", "总膳食纤维": "膳食纤维",
    "epa": "EPA + DHA", "dha": "EPA + DHA", "epa+dha": "EPA + DHA", "epa＋dha": "EPA + DHA",
    "鱼油": "EPA + DHA", "omega-3": "EPA + DHA", "omega3": "EPA + DHA", "ω-3": "EPA + DHA",
    "多酚": "多酚类", "多酚类": "多酚类", "植物化学物": "多酚类",
    "益生元": "益生元", "益生菌": "益生菌",
    "咖啡因": "咖啡因", "硝酸盐": "硝酸盐",
    "α-亚麻酸": "α-亚麻酸", "ala": "α-亚麻酸", "亚麻酸": "α-亚麻酸",
    "酒精": "酒精", "乙醇": "酒精",
}
# 规范名称 → 食物库核算指标 key
LIBRARY_KEY_BY_NAME: dict[str, str] = {
    "钙": "calcium", "铁": "iron", "锌": "zinc", "硒": "selenium", "钾": "potassium",
    "镁": "magnesium", "磷": "phosphorus", "铜": "copper", "锰": "manganese", "碘": "iodine",
    "维生素 A": "vitamin_a", "维生素 C": "vitamin_c", "维生素 E": "vitamin_e",
    "维生素 B1": "thiamin", "维生素 B2": "riboflavin", "烟酸": "niacin", "膳食纤维": "fiber",
    "钠": "sodium",
}


def _norm_key(text: str) -> str:
    return re.sub(r"[\s\-_]+", "", (text or "").strip().lower())


def canonical_name(raw: str) -> str:
    name = re.sub(r"<[^>]+>", "", raw or "").strip()
    name = re.sub(r"\s+", " ", name)
    if name in NAME_ALIASES:
        return NAME_ALIASES[name]
    low = name.lower()
    if low in NAME_ALIASES:
        return NAME_ALIASES[low]
    compact = re.sub(r"\s+", "", low)
    if compact in NAME_ALIASES:
        return NAME_ALIASES[compact]
    of = re.sub(r"[\s\-_]+", "", low)
    if of in NAME_ALIASES:
        return NAME_ALIASES[of]
    return name


def _strip(text) -> str:
    value = re.sub(r"<[^>]+>", "", str(text or ""))
    return re.sub(r"\s+", " ", value).strip()


def _has_any(text: str, words: tuple[str, ...]) -> bool:
    return any(word in (text or "") for word in words)


def _truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in ("，", "；", "。", ",", ";", "、", " "):
        idx = cut.rfind(sep)
        if idx >= limit // 2:
            return cut[:idx].rstrip("，；,;、 ")
    return cut.rstrip("，；,;、 ")


def _clean_text(text, limit: int, *, drop_on_banned: bool = True) -> tuple[str, bool]:
    value = _strip(text)
    if not value:
        return "", False
    if _has_any(value, BANNED_WORDS):
        if drop_on_banned:
            return "", True
        value = re.sub("|".join(BANNED_WORDS), "", value).strip()
    return _truncate(value, limit), False


def _fmt_num(value: float | None, ndigits: int = 0) -> str:
    if value is None:
        return "—"
    number = round(float(value), ndigits)
    if ndigits <= 0:
        return f"{int(round(number)):,}"
    text = f"{number:,.{ndigits}f}"
    return text.rstrip("0").rstrip(".")


def _macro_levels(facts: dict) -> dict[str, tuple[str, str]]:
    """代码兜底的宏量状态与默认短评：key → (level, comment)。"""
    goal = facts.get("goal") or {}
    intake = facts.get("intake") or {}
    has_goal = all(goal.get(k) is not None for k in ("target_kcal", "protein_g", "fat_g", "carb_g"))
    result: dict[str, tuple[str, str]] = {}
    if not has_goal:
        for key in MACRO_ORDER:
            result[key] = ("无法判断", "当天没有设置饮食目标。")
        return result
    targets = {
        "energy_kcal": goal["target_kcal"],
        "protein_g": goal["protein_g"],
        "fat_g": goal["fat_g"],
        "carb_g": goal["carb_g"],
    }
    for key in MACRO_ORDER:
        target = float(targets[key] or 0)
        actual = float(intake.get(key) or 0)
        if target <= 0:
            result[key] = ("无法判断", "目标数值为 0，无法对照。")
            continue
        ratio = actual / target
        if key == "energy_kcal":
            if ratio > 1.25:
                level = "偏高"
            elif ratio > 1.10:
                level = "略高"
            elif ratio >= 0.85:
                level = "达标"
            elif ratio >= 0.60:
                level = "偏少"
            else:
                level = "偏低"
        elif key == "protein_g":
            if ratio >= 0.85:
                level = "达标"
            elif ratio >= 0.65:
                level = "偏少"
            else:
                level = "偏低"
        else:
            if ratio > 1.25:
                level = "偏高"
            elif ratio > 1.10:
                level = "略高"
            elif ratio >= 0.85:
                level = "达标"
            elif ratio >= 0.65:
                level = "偏少"
            else:
                level = "偏低"
        diff = round(actual - target, 1)
        unit = MACRO_UNITS[key]
        if abs(ratio - 1) <= 0.05:
            comment = "与目标基本持平。"
        elif diff < 0:
            comment = f"比目标少 {_fmt_num(abs(diff), 0 if key == 'energy_kcal' else 1)} {unit}。"
        else:
            comment = f"比目标多 {_fmt_num(diff, 0 if key == 'energy_kcal' else 1)} {unit}。"
        result[key] = (level, comment)
    return result


def _fallback_summary(levels: dict[str, str], facts: dict) -> str:
    goal = facts.get("goal") or {}
    if not all(goal.get(k) is not None for k in ("target_kcal", "protein_g", "fat_g", "carb_g")):
        return "当天没有设置目标，先按实际摄入做个简短观察。"
    parts = []
    for key in MACRO_ORDER:
        label = MACRO_LABELS[key]
        level = levels.get(key) or "无法判断"
        if level == "达标":
            level = "基本达标" if key == "energy_kcal" else "达标"
        parts.append(f"{label}{level}")
    return _truncate("，".join(parts) + "。", SUMMARY_MAX)


def _sanitize_summary(raw: str, macro_items: list[dict], facts: dict) -> tuple[str, list[str]]:
    warnings: list[str] = []
    levels = {item["key"]: item["level"] for item in macro_items}
    fallback = _fallback_summary(levels, facts)
    goal = facts.get("goal") or {}
    if not all(goal.get(k) is not None for k in ("target_kcal", "protein_g", "fat_g", "carb_g")):
        warnings.append("当天没有目标，总结使用兜底模板")
        return fallback, warnings
    summary = _strip(raw)
    if not summary:
        warnings.append("模型未返回总结，使用宏量兜底模板")
        return fallback, warnings
    if _has_any(summary, NON_MACRO_WORDS):
        warnings.append("总结提到宏量以外的营养素，使用宏量兜底模板")
        return fallback, warnings
    if _has_any(summary, BANNED_WORDS):
        warnings.append("总结命中禁用词，使用宏量兜底模板")
        return fallback, warnings
    if len(summary) > SUMMARY_MAX:
        warnings.append("总结超过 50 字，已截断")
        summary = _truncate(summary, SUMMARY_MAX)
    if not summary:
        return fallback, warnings
    return summary, warnings


def _format_micro_amount(key: str, facts: dict) -> str:
    defn = library_micro_defs()[key]
    micro = (facts.get("micros") or {}).get(key) or {}
    amount = micro.get("amount")
    if amount is None:
        return ""
    dec = defn["dec"]
    if dec:
        number = f"{float(amount):,.{dec}f}".rstrip("0").rstrip(".")
    else:
        number = f"{int(round(float(amount))):,}"
    return f"约 {number} {defn['unit']}"


def _format_ref_text(key: str, facts: dict) -> str:
    """食物库核算项的建议摄入参考文案；钠等上限项写「不超过」。"""
    defn = library_micro_defs().get(key)
    micro = (facts.get("micros") or {}).get(key) or {}
    if not defn or micro.get("ref") is None:
        return ""
    ref = float(micro["ref"])
    dec = defn["dec"]
    if dec:
        number = f"{ref:,.{dec}f}".rstrip("0").rstrip(".")
    else:
        number = f"{int(round(ref)):,}"
    if micro.get("direction") == "upper" or defn.get("direction") == "upper":
        return f"建议每日不超过 {number} {defn['unit']}"
    return f"建议每日摄入约 {number} {defn['unit']}"


def sanitize(raw: DietDailyReport, facts: dict) -> tuple[dict, list[str]]:
    """按硬约束清洗模型输出，返回 (结构化报告 dict, warnings)。"""
    warnings: list[str] = []
    computed = _macro_levels(facts)
    intake = facts.get("intake") or {}
    goal = facts.get("goal") or {}
    target_keys = {
        "energy_kcal": "target_kcal",
        "protein_g": "protein_g",
        "fat_g": "fat_g",
        "carb_g": "carb_g",
    }

    # ---------- 1. 热量与三大营养素（固定 4 项，数字取代码值） ----------
    raw_macro: dict[str, object] = {}
    for item in raw.macro.items if raw.macro else []:
        key = (item.key or "").strip()
        if key in MACRO_KEYS and key not in raw_macro:
            raw_macro[key] = item
    macro_items: list[dict] = []
    for key in MACRO_ORDER:
        raw_item = raw_macro.get(key)
        fallback_level, fallback_comment = computed[key]
        level = fallback_level
        if raw_item is not None and (raw_item.level or "").strip() in MACRO_LEVELS:
            candidate = raw_item.level.strip()
            # 没有目标时一律无法判断，不采信模型判断
            level = "无法判断" if computed[key][0] == "无法判断" else candidate
        comment = fallback_comment
        if raw_item is not None:
            cleaned, hit = _clean_text(raw_item.comment, MACRO_COMMENT_MAX)
            if hit:
                warnings.append(f"宏量 {key} 短评命中禁用词，改用兜底说明")
            elif cleaned:
                comment = cleaned
        target = goal.get(target_keys[key])
        macro_items.append(
            {
                "key": key,
                "label": MACRO_LABELS[key],
                "level": level,
                "level_tone": LEVEL_TONES.get(level, "gray"),
                "intake": round(float(intake.get(key) or 0), 1),
                "target": round(float(target), 1) if target is not None else None,
                "unit": MACRO_UNITS[key],
                "comment": comment,
            }
        )

    summary, summary_warnings = _sanitize_summary(raw.summary, macro_items, facts)
    warnings.extend(summary_warnings)

    # ---------- 2. 四个营养板块（自适应挑项，库核算项以代码为准） ----------
    raw_groups: dict[str, object] = {}
    for group in raw.groups or []:
        key = (group.key or "").strip()
        if key in GROUP_ORDER and key not in raw_groups:
            raw_groups[key] = group
    micros = facts.get("micros") or {}
    seen_names: set[str] = set()
    total_items = 0
    groups_out: list[dict] = []
    for group_key in GROUP_ORDER:
        group = raw_groups.get(group_key)
        verdict = ""
        summary_text = ""
        items_out: list[dict] = []
        if group is not None:
            verdict, _ = _clean_text(getattr(group, "verdict", ""), VERDICT_MAX)
            if _has_any(verdict, EFFICACY_WORDS):
                verdict = ""
            summary_text, _ = _clean_text(getattr(group, "summary", ""), GROUP_SUMMARY_MAX)
            if _has_any(summary_text, EFFICACY_WORDS):
                summary_text = ""
            for item in getattr(group, "items", None) or []:
                if len(items_out) >= MAX_ITEMS_PER_GROUP or total_items >= MAX_ITEMS_TOTAL:
                    break
                name = canonical_name(getattr(item, "name", ""))
                if not name or name in seen_names:
                    continue
                role_raw = _strip(getattr(item, "role", ""))
                if not role_raw or _has_any(role_raw, EFFICACY_WORDS) or _has_any(role_raw, BANNED_WORDS):
                    role = ROLE_DICT.get(name, "")
                    if role_raw:
                        warnings.append(f"{name} 作用介绍命中功效/禁用词，改用内置说明")
                else:
                    role = _truncate(role_raw, ROLE_MAX)
                if not role:
                    # 词典也没有且模型不可用时直接隐藏该行，不编造
                    warnings.append(f"{name} 缺少可用作用介绍，已隐藏")
                    continue
                level_raw = (getattr(item, "level", "") or "").strip()
                level = level_raw if level_raw in LEVELS else "无法判断"
                if name == "钠" and level in ("偏少", "偏低"):
                    # 钠按建议上限看，不把「吃得少」当成成绩或不足
                    level = "适中"
                    warnings.append("钠不按偏低评价，已归为适中")
                amount_text = _truncate(_strip(getattr(item, "amount_text", "")), AMOUNT_TEXT_MAX)
                note, note_hit = _clean_text(getattr(item, "note", ""), NOTE_MAX)
                if note_hit:
                    warnings.append(f"{name} 说明命中禁用词，已清空")
                source_raw = (getattr(item, "source", "") or "").strip()
                confidence_raw = getattr(item, "confidence", None)
                confidence = confidence_raw if confidence_raw in ("high", "medium", "low") else None

                lib_key = LIBRARY_KEY_BY_NAME.get(name)
                if lib_key and lib_key in micros:
                    micro = micros.get(lib_key) or {}
                    formatted = _format_micro_amount(lib_key, facts)
                    if formatted:
                        amount_text = formatted
                    source = micro.get("source") if micro.get("source") in SOURCES else "library"
                    if source in ("library", "mixed", "supplement"):
                        confidence = None
                    elif confidence is None and source == "ai":
                        confidence = "medium"
                else:
                    source = source_raw if source_raw in ("ai", "supplement", "mixed") else "ai"
                    if source == "ai":
                        confidence = confidence or "medium"
                    else:
                        confidence = confidence if confidence_raw in ("high", "medium", "low") else None
                if amount_text and _has_any(amount_text, BANNED_WORDS):
                    amount_text = ""
                if level == "未摄入":
                    amount_text = ""
                ref_text = ""
                if lib_key and lib_key in micros and source in ("library", "mixed"):
                    ref_text = _format_ref_text(lib_key, facts)

                seen_names.add(name)
                total_items += 1
                items_out.append(
                    {
                        "name": name,
                        "role": role,
                        "level": level,
                        "level_tone": LEVEL_TONES.get(level, "gray"),
                        "amount_text": amount_text,
                        "ref_text": ref_text,
                        "note": note,
                        "confidence": confidence,
                        "source": source,
                    }
                )
        groups_out.append(
            {
                "key": group_key,
                "label": GROUP_LABELS[group_key],
                "desc": GROUP_DESCS[group_key],
                "verdict": verdict,
                "summary": summary_text,
                "items": items_out,
            }
        )

    # ---------- 3. 亮点 / 建议 / 局限 ----------
    highlights: list[str] = []
    for line in raw.highlights or []:
        text, hit = _clean_text(line, HIGHLIGHT_MAX)
        if not text or hit or _has_any(text, EFFICACY_WORDS):
            continue
        highlights.append(text)
        if len(highlights) >= MAX_HIGHLIGHTS:
            break

    suggestions: list[dict] = []
    for item in raw.suggestions or []:
        title, hit_title = _clean_text(item.title, SUGGESTION_TITLE_MAX)
        detail, hit_detail = _clean_text(item.detail, SUGGESTION_DETAIL_MAX)
        if not title or hit_title or _has_any(title, EFFICACY_WORDS):
            continue
        if detail and (hit_detail or _has_any(detail, EFFICACY_WORDS)):
            detail = ""
        suggestions.append({"title": title, "detail": detail})
        if len(suggestions) >= MAX_SUGGESTIONS:
            break

    caveats: list[str] = []
    for line in raw.caveats or []:
        text, hit = _clean_text(line, CAVEAT_MAX)
        if not text or hit:
            continue
        caveats.append(text)
        if len(caveats) >= MAX_CAVEATS:
            break
    if not caveats:
        caveats.append(DEFAULT_CAVEAT)
    completeness = facts.get("completeness") or {}
    incomplete = (completeness.get("meal_count") or 0) < 3 or (completeness.get("unknown_food_count") or 0) > 0
    if incomplete and len(caveats) < MAX_CAVEATS and not any("记录" in c for c in caveats):
        caveats.append(INCOMPLETE_CAVEAT)

    content = {
        "summary": summary,
        "macro": {"items": macro_items},
        "groups": groups_out,
        "highlights": highlights,
        "suggestions": suggestions,
        "caveats": caveats,
    }
    return content, warnings


def generate_report(facts: dict, model_name: str | None = None) -> tuple[dict, dict]:
    """调用默认模型生成昨日饮食报告；失败抛 AIServiceError，由 service 记为 failed。"""
    day = date.fromisoformat(facts["date"])
    started = time.monotonic()
    raw = invoke_structured(
        feature="diet.daily_report",
        model_name=model_name,
        prompt_id=PROMPT_ID,
        schema=DietDailyReport,
        input_text=json.dumps(facts, ensure_ascii=False, separators=(",", ":")),
        variables={
            "report_date": facts["date"],
            "weekday": WEEKDAY_CN[day.weekday()],
            "gender_label": facts.get("gender") or "未填",
        },
    )
    content, warnings = sanitize(raw, facts)
    meta = {
        "model": current_alias("diet.daily_report", model_name),
        "prompt_version": PROMPT_ID,
        "elapsed_ms": int((time.monotonic() - started) * 1000),
        "warnings": warnings,
    }
    return content, meta