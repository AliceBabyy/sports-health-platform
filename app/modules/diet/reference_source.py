"""常见中西餐官方参考食物（意面 / 拉面 / 奶茶等）精选快照。

来源与许可：
- 日本文部科学省《日本食品標準成分表2020年版（八訂）》：政府標準利用規約（第2.0版，CC BY 4.0 兼容），
  需署名「文部科学省『日本食品標準成分表2020年版（八訂）』」；本模块使用其官方公开数据（经
  open-food-composition-zh 中文名称/字段整理校对），每 100g 数值。
- 美国 USDA FoodData Central（FNDDS）：美国政府作品，公有领域；按 FDC ID 记录，每 100g 数值。
- 香港食物安全中心《本地食物的营养素含量（以每 100 克计）》附件 IV：官方化验数据；原资料注明
  仅供个人参考、不得作商业用途，本平台按个人非商业用途收录并保留出处；饮料数值为每 100g，
  原文另附密度（D=每毫升克数），raw_values.note 中保留。

本模块只收录少量高频条目用于补齐「意面 / 拉面 / 奶茶」缺口，不整包导入外部数据。
"""
from __future__ import annotations

from typing import Any

from app.modules.diet.constants import SOURCE_HK_CFS, SOURCE_MEXT, SOURCE_USDA

MEXT_URL = "https://www.mext.go.jp/a_menu/syokuhinseibun/mext_01110.html"
USDA_DETAIL_URL = "https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients"
HK_CFS_URL = "https://www.cfs.gov.hk/sc_chi/programme/programme_rafs/files/ra38/annex4.pdf"

REFERENCE_SOURCES: tuple[str, ...] = (SOURCE_MEXT, SOURCE_USDA, SOURCE_HK_CFS)


def _row(
    *,
    source: str,
    food_code: str,
    name: str,
    english_name: str,
    category: str,
    energy_kcal: str,
    protein: str,
    fat: str,
    carb: str,
    fiber: str = "",
    sodium: str = "",
    energy_kj: str = "",
    water: str = "",
    ash: str = "",
    calcium: str = "",
    phosphorus: str = "",
    potassium: str = "",
    magnesium: str = "",
    iron: str = "",
    detail_url: str,
    note: str = "",
) -> dict[str, Any]:
    return {
        "source": source,
        "foodCode": food_code,
        "foodName": name,
        "englishName": english_name,
        "category": category,
        "edible": "100",
        "energyKCal": energy_kcal,
        "energyKJ": energy_kj,
        "protein": protein,
        "fat": fat,
        "CHO": carb,
        "dietaryFiber": fiber,
        "Na": sodium,
        "water": water,
        "ash": ash,
        "Ca": calcium,
        "P": phosphorus,
        "K": potassium,
        "Mg": magnesium,
        "Fe": iron,
        "detailUrl": detail_url,
        "note": note,
    }


def _mext(food_id: str, **kwargs: Any) -> dict[str, Any]:
    return _row(
        source=SOURCE_MEXT,
        food_code=f"mext_{food_id}",
        detail_url=MEXT_URL,
        note=f"日本食品標準成分表2020年版（八訂）食品番号{food_id}；每100g；中文名为该库翻译",
        **kwargs,
    )


def _usda(fdc_id: str, **kwargs: Any) -> dict[str, Any]:
    return _row(
        source=SOURCE_USDA,
        food_code=f"usda_{fdc_id}",
        detail_url=USDA_DETAIL_URL.format(fdc_id=fdc_id),
        note=f"USDA FoodData Central FDC {fdc_id}；每100g",
        **kwargs,
    )


def _hk(*, density: str = "", **kwargs: Any) -> dict[str, Any]:
    note = "香港食物安全中心 annex4；每100g；原资料注明仅供个人参考、不得作商业用途"
    if density:
        note = f"香港食物安全中心 annex4；每100g；D=每毫升{density}克；原资料注明仅供个人参考、不得作商业用途"
    return _row(
        source=SOURCE_HK_CFS,
        detail_url=HK_CFS_URL,
        note=note,
        **kwargs,
    )


REFERENCE_FOODS: tuple[dict[str, Any], ...] = (
    # ---- 日本文部科学省：意面 / 拉面 / 方便面 / 乌冬 ----
    _mext(
        "1063",
        name="意大利面（干制）［意面、通心粉］",
        english_name="Macaroni and spaghetti, dried",
        category="主食谷薯-面及面制品",
        energy_kcal="347",
        energy_kj="1476",
        protein="12.9",
        fat="1.8",
        carb="68.9",
        fiber="5.4",
        sodium="1",
        water="11.3",
        ash="0.8",
        calcium="18",
        phosphorus="130",
        potassium="200",
        magnesium="55",
        iron="1.4",
    ),
    _mext(
        "1064",
        name="意大利面（水煮）［意面、通心粉］",
        english_name="Macaroni and spaghetti, boiled",
        category="主食谷薯-面及面制品",
        energy_kcal="150",
        energy_kj="636",
        protein="5.8",
        fat="0.9",
        carb="29.7",
        fiber="3.0",
        sodium="460",
        water="60",
        ash="1.2",
        calcium="8",
        phosphorus="53",
        potassium="14",
        magnesium="20",
        iron="0.7",
    ),
    _mext(
        "1173",
        name="意大利面（炒制）［意面、通心粉］",
        english_name="Macaroni and spaghetti, fried",
        category="主食谷薯-面及面制品",
        energy_kcal="186",
        energy_kj="785",
        protein="5.5",
        fat="5.8",
        carb="28.3",
        fiber="2.9",
        sodium="440",
        water="57",
        ash="1.2",
        calcium="8",
        phosphorus="50",
        potassium="13",
        magnesium="19",
        iron="0.7",
    ),
    _mext(
        "1149",
        name="新鲜意面（生）［意面］",
        english_name="Fresh pasta, raw",
        category="主食谷薯-面及面制品",
        energy_kcal="232",
        energy_kj="982",
        protein="7.8",
        fat="1.9",
        carb="45.9",
        fiber="1.5",
        sodium="470",
        water="42",
        ash="1.4",
        calcium="12",
        phosphorus="73",
        potassium="76",
        magnesium="18",
    ),
    _mext(
        "1048",
        name="拉面（中华面，水煮）［拉面、中华面］",
        english_name="Chinese noodles, boiled",
        category="主食谷薯-面及面制品",
        energy_kcal="133",
        energy_kj="564",
        protein="4.9",
        fat="0.6",
        carb="26.5",
        fiber="2.8",
        sodium="70",
        water="65",
        ash="0.3",
        calcium="20",
        phosphorus="29",
        potassium="60",
        magnesium="7",
    ),
    _mext(
        "1198",
        name="方便面（油炸，含调料，煮后）［方便面、泡面］",
        english_name="Instant noodles, fried, prepared with seasoning",
        category="中西餐/快餐-方便速食",
        energy_kcal="100",
        energy_kj="421",
        protein="2.3",
        fat="4.4",
        carb="12.8",
        fiber="0.5",
        sodium="430",
        water="78.5",
        ash="1.3",
        calcium="28",
        phosphorus="20",
        potassium="33",
        magnesium="6",
        iron="0.2",
    ),
    _mext(
        "1039",
        name="乌冬面（水煮）［乌冬、乌龙面］",
        english_name="Udon, boiled",
        category="主食谷薯-面及面制品",
        energy_kcal="95",
        energy_kj="402",
        protein="2.6",
        fat="0.4",
        carb="20.7",
        fiber="1.3",
        sodium="120",
        water="75",
        ash="0.4",
        calcium="6",
        phosphorus="18",
        potassium="9",
        magnesium="6",
    ),
    # ---- USDA FoodData Central：拉面汤面（牛肉 / 鸡肉） ----
    _usda(
        "2709154",
        name="拉面（牛肉汤面）［拉面、牛肉拉面］",
        english_name="Ramen bowl with beef",
        category="中西餐/快餐-中餐",
        energy_kcal="137",
        protein="6.81",
        fat="5.19",
        carb="15.4",
        fiber="1.0",
        sodium="353",
        calcium="16",
        potassium="92",
    ),
    _usda(
        "2709155",
        name="拉面（鸡肉汤面）［拉面、鸡肉拉面］",
        english_name="Ramen bowl with chicken",
        category="中西餐/快餐-中餐",
        energy_kcal="126",
        protein="7.04",
        fat="3.86",
        carb="15.4",
        fiber="1.0",
        sodium="354",
        calcium="14",
        potassium="91",
    ),
    # ---- 香港食物安全中心：港式奶茶 / 珍珠奶茶 / 焗肉酱意粉 ----
    _hk(
        food_code="hk_cfs_milk_tea",
        name="港式奶茶［奶茶］",
        english_name="Milk tea",
        category="饮料酒水-软饮料",
        energy_kcal="44",
        protein="2.2",
        fat="1.3",
        carb="3.1",
        fiber="0",
        sodium="38",
        calcium="74",
        density="1.047",
    ),
    _hk(
        food_code="hk_cfs_pearl_milk_tea",
        name="珍珠奶茶［波霸奶茶］",
        english_name="Milk tea with pearl tapioca",
        category="饮料酒水-软饮料",
        energy_kcal="72",
        protein="0.3",
        fat="2.4",
        carb="11.0",
        fiber="0",
        sodium="24",
        calcium="2.5",
        density="1.043",
    ),
    _hk(
        food_code="hk_cfs_baked_spaghetti",
        name="焗肉酱意粉［肉酱意面、意式肉酱面］",
        english_name="Baked spaghetti with meat sauce",
        category="中西餐/快餐-西餐",
        energy_kcal="140",
        protein="7.7",
        fat="5.5",
        carb="16.0",
        fiber="1.7",
        sodium="410",
        calcium="16",
    ),
)


def get_reference_foods() -> list[dict[str, Any]]:
    """返回可交给 importer.import_foods 的精选官方参考食物行副本。"""
    return [dict(row) for row in REFERENCE_FOODS]