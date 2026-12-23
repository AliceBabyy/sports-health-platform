"""中国疾控中心营养与健康所「食物营养成分查询平台」补充食物抓取。

平台地址：https://nlc.chinanutri.cn/fq/
数据来源：中国疾病预防控制中心营养与健康所建立的中国食物成分表（仅用于个人学习研究，不得商用）。

抓取范围：成分表第 6 版 GitHub 汇总未覆盖的 9 个类目（categoryOne 21~29）：
婴幼儿食品、小吃甜点、速食食品、饮料类、含酒精饮料、糖/果脯/蜜饯/蜂蜜、
油脂类、调味品类、其它。用于补齐水饺、包子、蛋糕、面包、汉堡、三明治、
比萨、方便面、薯片、巧克力、冰淇淋、饮料、调味品等常见食物。
"""
from __future__ import annotations

import concurrent.futures
import html as html_lib
import json
import logging
import re
import time
import urllib.parse
import urllib.request
from typing import Any

from app.modules.diet.constants import SOURCE_CDC

logger = logging.getLogger(__name__)

CDC_BASE_URL = "https://nlc.chinanutri.cn/fq/"
CDC_LIST_URL = CDC_BASE_URL + "FoodInfoQueryAction!queryFoodInfoList.do"
CDC_DETAIL_URL = CDC_BASE_URL + "foodinfo/{food_id}.html"
CDC_CATEGORY_IDS: tuple[int, ...] = tuple(range(21, 30))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

_MISSING_MARKS = {"", "—", "–", "-", "--", "/", "…", "...", "un", "UN"}
_TRACE_MARKS = {"tr", "trace", "微量"}


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": CDC_BASE_URL,
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if extra:
        headers.update(extra)
    return headers


def _request(url: str, data: dict[str, Any] | None = None, timeout: int = 25, retries: int = 3) -> bytes:
    last_error: Exception | None = None
    body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
    extra = {"X-Requested-With": "XMLHttpRequest"} if data is not None else None
    if body is not None:
        extra = {**(extra or {}), "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=_headers(extra))
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - 网络错误重试后统一抛出
            last_error = exc
            if attempt < retries:
                time.sleep(1.2 * attempt)
    raise RuntimeError(f"请求失败：{url}（{last_error}）")


def fetch_category_list_rows(category_id: int, timeout: int = 25) -> list[list[Any]]:
    """抓取某个一级类目下的全部分页列表行。"""
    rows: list[list[Any]] = []
    page = 1
    total_pages = 1
    while page <= total_pages and page <= 200:
        payload = {
            "categoryOne": str(category_id),
            "categoryTwo": "0",
            "foodName": "0",
            "pageNum": str(page),
            "field": "0",
            "flag": "0",
        }
        raw = _request(CDC_LIST_URL, payload, timeout=timeout)
        data = json.loads(raw.decode("utf-8", "ignore"))
        total_pages = int(data.get("totalPages") or 1)
        page_rows = data.get("list") or []
        if not page_rows:
            break
        rows.extend(page_rows)
        page += 1
    return rows


def parse_quantity(raw: Any) -> float | None:
    """解析带单位的营养值文本：Tr/微量→0，—/空/un→None，其余去单位转 float。"""
    text = str(raw if raw is not None else "").strip().replace(",", "")
    if not text:
        return None
    low = text.lower()
    if low in _TRACE_MARKS:
        return 0.0
    if low in _MISSING_MARKS:
        return None
    cleaned = re.sub(r"\s*(?:kcal|kj|mg|μg|µg|g|%)\s*$", "", text, flags=re.IGNORECASE).strip()
    cleaned = cleaned.rstrip("*").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _num_text(value: float | None) -> str:
    if value is None:
        return ""
    rounded = round(float(value), 4)
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.4f}".rstrip("0").rstrip(".")


def _plain_text(raw_html: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw_html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "|", text)
    text = html_lib.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"\s*\|\s*", "|", text)
    text = re.sub(r"\|{2,}", "|", text)
    return text


def _detail_value(text: str, label: str) -> str:
    match = re.search(r"(?:^|\|)" + re.escape(label) + r"\|([^|]+)", text)
    return match.group(1).strip() if match else ""


def parse_detail_html(raw_html: str, food_id: int | str, fallback_name: str = "") -> dict[str, Any]:
    """解析详情页 HTML 为 importer 可消费的行（数值统一为不带单位的字符串）。"""
    text = _plain_text(raw_html)
    l1_match = re.search(r"食物类：\s*([^|]+)", text)
    l2_match = re.search(r"亚\s*类：\s*([^|]+)", text)
    l1 = (l1_match.group(1).strip() if l1_match else "").strip()
    l2 = (l2_match.group(1).strip() if l2_match else "").strip()

    def value(label: str) -> float | None:
        return parse_quantity(_detail_value(text, label))

    energy_kj = value("能量(Energy)")
    energy_kcal = round(energy_kj / 4.184, 2) if energy_kj is not None else None
    category = f"{l1}-{l2}" if l2 else l1
    detail_url = CDC_DETAIL_URL.format(food_id=food_id)

    def raw(label: str) -> str:
        return _num_text(value(label))

    return {
        "source": SOURCE_CDC,
        "foodCode": f"cdc_{food_id}",
        "foodName": fallback_name,
        "category": category,
        "englishName": "",
        "detailUrl": detail_url,
        # 核心字段
        "edible": raw("食部(Edible)"),
        "energyKJ": _num_text(energy_kj),
        "energyKCal": _num_text(energy_kcal),
        "protein": raw("蛋白质(Protein)"),
        "fat": raw("脂肪(Fat)"),
        "CHO": raw("碳水化合物(CHO)"),
        "dietaryFiber": raw("总膳食纤维(Dietary fiber)"),
        "Na": raw("钠(Na)"),
        # 其余营养成分（与成分表 CSV 字段同名，写入 extra_nutrients）
        "water": raw("水分(Water)"),
        "cholesterol": raw("胆固醇(Cholesterol)"),
        "ash": raw("灰分(Ash)"),
        "vitaminA": raw("维生素A(Vitamin)"),
        "carotene": raw("胡萝卜素(Carotene)"),
        "thiamin": raw("硫胺素(Thiamin)"),
        "riboflavin": raw("核黄素(Riboflavin)"),
        "niacin": raw("烟酸(Niacin)"),
        "vitaminC": raw("维生素C(Vitamin C)"),
        "vitaminETotal": raw("α-TE"),
        "Ca": raw("钙(Ca)"),
        "P": raw("磷(P)"),
        "K": raw("钾(K)"),
        "Mg": raw("镁(Mg)"),
        "Fe": raw("铁(Fe)"),
        "Zn": raw("锌(Zn)"),
        "Se": raw("硒(Se)"),
        "Cu": raw("铜(Cu)"),
        "Mn": raw("锰(Mn)"),
        "iodine": raw("碘(I)"),
    }


def _fetch_detail(food_id: int | str, name: str, timeout: int = 25) -> dict[str, Any]:
    url = CDC_DETAIL_URL.format(food_id=food_id)
    raw_html = _request(url, timeout=timeout).decode("utf-8", "ignore")
    return parse_detail_html(raw_html, food_id, fallback_name=name)


def fetch_cdc_foods(
    category_ids: tuple[int, ...] | list[int] = CDC_CATEGORY_IDS,
    *,
    max_workers: int = 6,
    timeout: int = 25,
) -> list[dict[str, Any]]:
    """抓取补充类目全部食物并解析为 importer 行。"""
    list_items: list[tuple[Any, str]] = []
    seen_ids: set[Any] = set()
    for category_id in category_ids:
        for row in fetch_category_list_rows(category_id, timeout=timeout):
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                continue
            food_id = row[0]
            name = str(row[2] or "").strip()
            if not food_id or not name or food_id in seen_ids:
                continue
            seen_ids.add(food_id)
            list_items.append((food_id, name))

    rows: list[dict[str, Any]] = []
    failed: list[tuple[Any, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(_fetch_detail, food_id, name, timeout): (food_id, name)
            for food_id, name in list_items
        }
        for future in concurrent.futures.as_completed(future_map):
            food_id, name = future_map[future]
            try:
                rows.append(future.result())
            except Exception as exc:  # noqa: BLE001 - 单个详情失败不阻塞整体导入
                failed.append((food_id, name))
                logger.warning("CDC 食物详情抓取失败 %s %s：%s", food_id, name, exc)
    if failed:
        logger.warning("CDC 食物抓取共失败 %d 条：%s", len(failed), failed[:5])
    if not rows:
        raise RuntimeError("未获取到任何中国疾控中心食物数据")
    return rows