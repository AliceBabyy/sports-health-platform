"""饮食食物库两级分类体系与来源类目映射。

分类口径：9 个大类（category_l1）+ 若干小类（category_l2），
前端按「先选大类、再选小类」浏览。
坚果种子与油脂调味合并为「脂肪来源」大类（含树坚果、种子、植物油、动物油脂、调味品）。

两类数据来源统一映射到本体系：
- Sanotsu/china-food-composition-data（中国食物成分表第 6 版）：原 15 个一级类目 + 61 个二级类目；
- 中国疾控中心营养与健康所「食物营养成分查询平台」补充类目：
  原 9 个一级类目（婴幼儿食品、小吃甜饼、速食食品、饮料类、含酒精饮料、
  糖/果脯/蜜饯/蜂蜜、油脂类、调味品类、其它）。
"""
from __future__ import annotations

# 有序分类：(大类, (小类, ...))
TAXONOMY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("主食谷薯", ("米及米制品", "面及面制品", "杂粮薯类")),
    ("蔬菜菌藻", ("叶菜花菜", "根茎瓜茄", "菌藻类")),
    ("水果", ("仁果核果", "柑橘浆果热带", "瓜果", "其他水果")),
    (
        "肉蛋奶豆",
        ("畜肉", "禽肉", "鱼虾蟹贝", "蛋类", "乳类及制品", "豆类及制品"),
    ),
    ("脂肪来源", ("树坚果", "种子", "植物油", "动物油脂", "调味品")),
    (
        "零食甜点",
        ("烘焙糕点", "饼干膨化", "糖果巧克力", "蜜饯果冻", "糖与蜂蜜", "冰品甜点"),
    ),
    ("中西餐/快餐", ("速冻米面", "方便速食", "中餐", "西餐", "熟食小吃")),
    ("饮品", ("碳酸饮料", "果汁饮料", "茶饮", "咖啡", "乳饮及植物饮品", "其他饮品", "酒类")),
    ("其他", ("婴幼儿食品", "其他")),
)

# 英文稳定编码：大类中文名 -> (大类 code, {小类中文名: 小类 code})
# 业务表与业务字典只存英文 code，展示名称由字典 label 提供；新增分类后由管理页维护。
CATEGORY_CODES: dict[str, tuple[str, dict[str, str]]] = {
    "主食谷薯": (
        "staple_grains",
        {
            "米及米制品": "rice_products",
            "面及面制品": "flour_products",
            "杂粮薯类": "coarse_grains_tubers",
        },
    ),
    "蔬菜菌藻": (
        "vegetables_fungi",
        {
            "叶菜花菜": "leafy_cruciferous",
            "根茎瓜茄": "root_gourd_solanum",
            "菌藻类": "fungi_algae",
        },
    ),
    "水果": (
        "fruits",
        {
            "仁果核果": "pome_stone_fruits",
            "柑橘浆果热带": "citrus_berries_tropical",
            "瓜果": "melons",
            "其他水果": "other_fruits",
        },
    ),
    "肉蛋奶豆": (
        "meat_egg_dairy_legumes",
        {
            "畜肉": "red_meat",
            "禽肉": "poultry",
            "鱼虾蟹贝": "fish_shrimp_shellfish",
            "蛋类": "eggs",
            "乳类及制品": "dairy",
            "豆类及制品": "legumes_products",
        },
    ),
    "脂肪来源": (
        "fats",
        {
            "树坚果": "tree_nuts",
            "种子": "seeds",
            "植物油": "vegetable_oils",
            "动物油脂": "animal_fats",
            "调味品": "condiments",
        },
    ),
    "零食甜点": (
        "snacks_desserts",
        {
            "烘焙糕点": "bakery",
            "饼干膨化": "biscuits_extruded",
            "糖果巧克力": "candy_chocolate",
            "蜜饯果冻": "candied_jelly",
            "糖与蜂蜜": "sugar_honey",
            "冰品甜点": "frozen_desserts",
        },
    ),
    "中西餐/快餐": (
        "chinese_western_fastfood",
        {
            "速冻米面": "frozen_rice_flour",
            "方便速食": "instant_food",
            "中餐": "chinese_food",
            "西餐": "western_food",
            "熟食小吃": "deli_snacks",
        },
    ),
    "饮品": (
        "beverages",
        {
            "碳酸饮料": "carbonated_drinks",
            "果汁饮料": "juice_drinks",
            "茶饮": "tea_drinks",
            "咖啡": "coffee",
            "乳饮及植物饮品": "dairy_plant_drinks",
            "其他饮品": "other_drinks",
            "酒类": "alcoholic_drinks",
        },
    ),
    "其他": (
        "other",
        {
            "婴幼儿食品": "baby_food",
            "其他": "miscellaneous",
        },
    ),
}

L1_CODE_BY_LABEL: dict[str, str] = {label: code for label, (code, _children) in CATEGORY_CODES.items()}
L1_LABEL_BY_CODE: dict[str, str] = {code: label for label, (code, _children) in CATEGORY_CODES.items()}
L2_CODE_BY_LABEL: dict[tuple[str, str], str] = {
    (l1, l2): code
    for l1, (_l1_code, children) in CATEGORY_CODES.items()
    for l2, code in children.items()
}
L2_LABEL_BY_CODE: dict[str, str] = {code: label for code, label in ((c, l2) for (_l1, l2), c in L2_CODE_BY_LABEL.items())}


def category_codes(category_l1: str, category_l2: str = "") -> tuple[str, str]:
    """中文分类名/英文 code → (大类英文 code, 小类英文 code)，未知值保持原样。"""
    l1 = (category_l1 or "").strip()
    l2 = (category_l2 or "").strip()
    l1_code = L1_CODE_BY_LABEL.get(l1, l1)
    l2_code = L2_CODE_BY_LABEL.get((l1, l2), l2)
    return l1_code, l2_code


def category_labels(category_l1: str, category_l2: str = "") -> tuple[str, str]:
    """英文 code/中文名 → (大类中文 label, 小类中文 label)。"""
    l1 = (category_l1 or "").strip()
    l2 = (category_l2 or "").strip()
    l1_label = L1_LABEL_BY_CODE.get(l1, l1)
    l2_label = L2_LABEL_BY_CODE.get(l2, l2)
    return l1_label, l2_label


_L1_ORDER: dict[str, int] = {l1: index for index, (l1, _children) in enumerate(TAXONOMY)}
_L2_ORDER: dict[tuple[str, str], int] = {
    (l1, l2): index
    for l1, children in TAXONOMY
    for index, l2 in enumerate(children)
}
_L1_BY_L2: dict[str, str] = {
    l2: l1
    for l1, children in TAXONOMY
    for l2 in children
}

# Sanotsu CSV 原分类：一级类目 -> (目标小类映射, 兜底小类)
_SANOTSU_L1_FALLBACK: dict[str, str] = {
    "谷类及其制品": "杂粮薯类",
    "薯类淀粉及其制品": "杂粮薯类",
    "蔬菜类及其制品": "根茎瓜茄",
    "菌藻类": "菌藻类",
    "水果类及其制品": "瓜果",
    "坚果种子类": "种子",
    "畜肉类及其制品": "畜肉",
    "禽肉类及其制品": "禽肉",
    "鱼虾蟹贝类": "鱼虾蟹贝",
    "蛋类及其制品": "蛋类",
    "乳类及其制品": "乳类及制品",
    "干豆类及其制品": "豆类及制品",
    "植物油": "植物油",
    "动物油脂类": "动物油脂",
    "其他类": "其他",
}

_SANOTSU_L2_MAP: dict[tuple[str, str], str] = {
    ("谷类及其制品", "稻米"): "米及米制品",
    ("谷类及其制品", "小麦"): "面及面制品",
    ("谷类及其制品", "大麦"): "杂粮薯类",
    ("谷类及其制品", "小米黄米"): "杂粮薯类",
    ("谷类及其制品", "玉米"): "杂粮薯类",
    ("谷类及其制品", "其他"): "杂粮薯类",
    ("薯类淀粉及其制品", "薯类"): "杂粮薯类",
    ("薯类淀粉及其制品", "淀粉类"): "杂粮薯类",
    ("蔬菜类及其制品", "嫩茎叶花菜类"): "叶菜花菜",
    ("蔬菜类及其制品", "野生蔬菜类"): "叶菜花菜",
    ("蔬菜类及其制品", "根菜类"): "根茎瓜茄",
    ("蔬菜类及其制品", "薯芋类"): "根茎瓜茄",
    ("蔬菜类及其制品", "茄果瓜菜类"): "根茎瓜茄",
    ("蔬菜类及其制品", "水生蔬菜类"): "根茎瓜茄",
    ("蔬菜类及其制品", "葱蒜类"): "根茎瓜茄",
    ("蔬菜类及其制品", "鲜豆类"): "根茎瓜茄",
    ("菌藻类", "菌类"): "菌藻类",
    ("菌藻类", "藻类"): "菌藻类",
    ("水果类及其制品", "仁果类"): "仁果核果",
    ("水果类及其制品", "核果类"): "仁果核果",
    ("水果类及其制品", "柑橘类"): "柑橘浆果热带",
    ("水果类及其制品", "浆果类"): "柑橘浆果热带",
    ("水果类及其制品", "热带亚热带水果"): "柑橘浆果热带",
    ("水果类及其制品", "瓜果类"): "瓜果",
    ("坚果种子类", "树坚果"): "树坚果",
    ("坚果种子类", "种子"): "种子",
    ("植物油", "植物油"): "植物油",
    ("动物油脂类", "动物油脂"): "动物油脂",
    ("其他类", "其他"): "其他",
}
# 畜肉 / 禽肉 / 鱼虾蟹贝 / 蛋 / 乳 / 干豆：原二级类目全部归入同一目标小类
_SANOTSU_UNIFORM_L2: dict[str, str] = {
    "畜肉类及其制品": "畜肉",
    "禽肉类及其制品": "禽肉",
    "鱼虾蟹贝类": "鱼虾蟹贝",
    "蛋类及其制品": "蛋类",
    "乳类及其制品": "乳类及制品",
    "干豆类及其制品": "豆类及制品",
}

# CDC 平台「小吃」里传统糕点/甜食归到零食甜点，其余归到熟食小吃
_TRADITIONAL_PASTRY_NAMES: tuple[str, ...] = (
    "艾窝窝",
    "驴打滚",
    "豌豆黄",
    "京八件",
    "密三刀",
    "栗羊羹",
    "炸糕",
    "焦圈",
    "油茶",
)
_QUICK_FROZEN_KEYWORDS: tuple[str, ...] = ("水饺", "包子", "馄饨", "汤圆", "春卷", "韭菜合子", "粽子")
# 快餐食品按名称区分中餐 / 西餐：命中中式快餐关键词归「中餐」，其余归「西餐」
_FASTFOOD_CHINESE_KEYWORDS: tuple[str, ...] = (
    "拉面",
    "汤面",
    "拌面",
    "炒面",
    "牛肉面",
    "米线",
    "米粉",
    "炒饭",
    "盖饭",
    "米饭",
    "粥",
    "包子",
    "馒头",
    "饺子",
    "馄饨",
    "煎饼",
    "肉夹馍",
    "麻辣烫",
    "串串",
    "冒菜",
    "黄焖鸡",
)


def _fastfood_l2(name: str) -> str:
    return "中餐" if any(key in name for key in _FASTFOOD_CHINESE_KEYWORDS) else "西餐"


def _beverage_l2(name: str, l2: str = "") -> str:
    """把旧「饮料类 / 软饮料」按名称拆分到饮品小类。"""
    text = f"{name} {l2}"
    if "酒" in l2:
        return "酒类"
    if any(key in name for key in ("咖啡",)):
        return "咖啡"
    if any(key in name for key in ("茶", "奶茶", "柠檬水")):
        return "茶饮"
    if any(key in text for key in ("可乐", "汽水", "雪碧", "芬达", "苏打", "气泡")):
        return "碳酸饮料"
    if any(key in text for key in ("椰汁", "椰子汁", "豆奶", "燕麦奶", "杏仁", "核桃乳", "奶", "乳饮料", "豆浆")):
        return "乳饮及植物饮品"
    if any(key in text for key in ("果汁", "汁饮料", "果肉饮料", "甘蔗汁", "胡萝卜汁")):
        return "果汁饮料"
    return "其他饮品"


def _result(l1: str, l2: str) -> tuple[str, str]:
    # 保证映射结果一定落在 TAXONOMY 中，避免脏类目写入数据库
    if (l1, l2) in _L2_ORDER:
        return l1, l2
    return "其他", "其他"


def classify_category(category_l1: str, category_l2: str, name: str = "") -> tuple[str, str]:
    """把来源一级/二级类目映射到统一两级分类。"""
    l1 = (category_l1 or "").strip()
    l2 = (category_l2 or "").strip()
    nm = (name or "").strip()

    # 旧分类名兼容：速食快餐 → 中西餐/快餐，旧小类中西快餐按名称拆分中餐/西餐
    if l1 == "速食快餐":
        l1 = "中西餐/快餐"
    if l1 == "中西餐/快餐" and l2 == "中西快餐":
        l2 = _fastfood_l2(nm)
    # 旧大类「饮料酒水」与旧小类「软饮料」兼容拆分到饮品各小类
    if l1 == "饮料酒水":
        l1 = "饮品"
    if l1 == "饮品" and l2 == "软饮料":
        l2 = _beverage_l2(nm, l2)

    # 官方参考来源直接使用本体系的两级分类名
    if (l1, l2) in _L2_ORDER:
        return _result(l1, l2)

    # ---- Sanotsu 中国食物成分表第 6 版 ----
    if l1 in _SANOTSU_UNIFORM_L2:
        return _result("肉蛋奶豆", _SANOTSU_UNIFORM_L2[l1])
    if l1 in _SANOTSU_L1_FALLBACK:
        if (l1, l2) in _SANOTSU_L2_MAP:
            target_l2 = _SANOTSU_L2_MAP[(l1, l2)]
            return _result(_L1_BY_L2[target_l2], target_l2)
        if l1 == "谷类及其制品":
            if any(key in l2 for key in ("米", "稻", "饭")):
                return _result("主食谷薯", "米及米制品")
            if any(key in l2 for key in ("麦", "面", "粉")):
                return _result("主食谷薯", "面及面制品")
        if l1 == "水果类及其制品":
            return _result("水果", "瓜果")
        target_l2 = _SANOTSU_L1_FALLBACK[l1]
        return _result(_L1_BY_L2[target_l2], target_l2)

    # ---- 中国疾控中心食物营养成分查询平台 ----
    if l1 == "婴幼儿食品":
        return _result("其他", "婴幼儿食品")
    if l1 in ("其它", "其他"):
        return _result("其他", "其他")
    if l1 == "油脂类":
        if "动物" in l2:
            return _result("脂肪来源", "动物油脂")
        return _result("脂肪来源", "植物油")
    if l1 == "调味品类":
        return _result("脂肪来源", "调味品")
    if l1 == "含酒精饮料":
        return _result("饮品", "酒类")
    if l1 == "饮料类":
        if "冰" in l2 or "棒冰" in l2:
            return _result("零食甜点", "冰品甜点")
        return _result("饮品", _beverage_l2(nm, l2))
    if l1 == "糖、果脯和蜜饯、蜂蜜":
        if l2 in ("糖果",):
            return _result("零食甜点", "糖果巧克力")
        if l2 in ("果脯和蜜饯",):
            return _result("零食甜点", "蜜饯果冻")
        return _result("零食甜点", "糖与蜂蜜")
    if l1 == "小吃、甜饼":
        if l2 in ("蛋糕、甜点",):
            return _result("零食甜点", "烘焙糕点")
        if any(key in nm for key in _TRADITIONAL_PASTRY_NAMES):
            return _result("零食甜点", "烘焙糕点")
        return _result("中西餐/快餐", "熟食小吃")
    if l1 == "速食食品":
        if l2 == "快餐食品":
            return _result("中西餐/快餐", _fastfood_l2(nm))
        if l2 == "休闲食品":
            return _result("零食甜点", "饼干膨化")
        # 方便食品：按名称拆分速冻米面 / 烘焙饼干 / 方便速食
        if any(key in nm for key in _QUICK_FROZEN_KEYWORDS):
            return _result("中西餐/快餐", "速冻米面")
        if any(key in nm for key in ("饼干", "曲奇")):
            return _result("零食甜点", "饼干膨化")
        if "面包" in nm or "牛角包" in nm:
            return _result("零食甜点", "烘焙糕点")
        return _result("中西餐/快餐", "方便速食")

    # 未知来源：尽量按语义兜底
    if "酒" in l1 or "酒" in l2:
        return _result("饮品", "酒类")
    if "油" in l1 or "油" in l2:
        return _result("脂肪来源", "植物油")
    return "其他", "其他"


def taxonomy_rank(category_l1: str, category_l2: str = "") -> tuple[int, int]:
    """分类展示排序键：大类顺序 → 小类顺序 → 未知靠后（兼容中文名与英文 code）。"""
    l1_label = L1_LABEL_BY_CODE.get((category_l1 or "").strip(), (category_l1 or "").strip())
    l2_label = L2_LABEL_BY_CODE.get((category_l2 or "").strip(), (category_l2 or "").strip())
    l1_rank = _L1_ORDER.get(l1_label, len(TAXONOMY) + 1)
    l2_rank = _L2_ORDER.get((l1_label, l2_label), 99 if l2_label else -1)
    return l1_rank, l2_rank


def taxonomy_l1_names() -> tuple[str, ...]:
    return tuple(l1 for l1, _children in TAXONOMY)