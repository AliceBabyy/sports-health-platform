"""业务可维护字典的类型注册表与初始项。

只有「业务上可维护的选项」登记在这里；状态机、角色、餐次等代码契约枚举不放进来。
字典类型由代码声明，字典项由数据库维护，首次访问或部署时幂等写入初始项。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.modules.diet.taxonomy import CATEGORY_CODES, TAXONOMY


@dataclass(frozen=True)
class DictItemSeed:
    code: str
    label: str
    parent_code: str | None = None
    sort_order: int = 0
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class DictTypeSpec:
    key: str
    name: str
    description: str
    module: str
    hierarchical: bool = False
    max_depth: int = 1
    items: tuple[DictItemSeed, ...] = ()


def _food_category_seeds() -> tuple[DictItemSeed, ...]:
    items: list[DictItemSeed] = []
    for l1_order, (l1, children) in enumerate(TAXONOMY):
        l1_code, child_codes = CATEGORY_CODES[l1]
        items.append(DictItemSeed(code=l1_code, label=l1, sort_order=l1_order))
        for l2_order, l2 in enumerate(children):
            items.append(
                DictItemSeed(
                    code=child_codes[l2],
                    label=l2,
                    parent_code=l1_code,
                    sort_order=l2_order,
                )
            )
    return tuple(items)


def _flat(items: tuple[str, ...]) -> tuple[DictItemSeed, ...]:
    return tuple(
        DictItemSeed(code=value, label=value, sort_order=index)
        for index, value in enumerate(items)
    )


SPECS: tuple[DictTypeSpec, ...] = (
    DictTypeSpec(
        key="diet.food_category",
        name="食物分类",
        description="官方/自定义食物两级分类：大类 → 小类，用于食物库筛选与展示",
        module="饮食",
        hierarchical=True,
        max_depth=2,
        items=_food_category_seeds(),
    ),
    DictTypeSpec(
        key="diet.supplement_category",
        name="补剂分组",
        description="营养素 / 补剂的分组选项",
        module="饮食",
        items=_flat(("维生素", "矿物质", "运动补剂", "其他")),
    ),
    DictTypeSpec(
        key="diet.supplement_unit",
        name="补剂单位",
        description="营养素 / 补剂剂量单位",
        module="饮食",
        items=_flat(("mg", "g", "μg", "IU", "mL", "粒", "片", "袋", "勺")),
    ),
    DictTypeSpec(
        key="training.category",
        name="动作分类",
        description="健身动作库分类选项",
        module="运动",
        items=_flat(("力量", "热身/康复")),
    ),
    DictTypeSpec(
        key="training.body_part",
        name="动作部位",
        description="健身动作库身体部位选项",
        module="运动",
        items=_flat(("胸", "背", "肩", "手臂", "下肢", "臀部", "核心", "全身", "颈部")),
    ),
    DictTypeSpec(
        key="training.movement_pattern",
        name="动作模式",
        description="健身动作库动作模式选项",
        module="运动",
        items=_flat(("水平推", "垂直推", "水平拉", "垂直拉", "膝主导", "髋主导", "单关节", "核心", "全身")),
    ),
    DictTypeSpec(
        key="training.popularity",
        name="动作常用程度",
        description="官方健身动作库的主流程度（三颗星：3_star 最主流 / 2_star 常见 / 1_star 小众）",
        module="运动",
        items=(
            DictItemSeed("3_star", "★★★ 最主流", sort_order=0, extra={"stars": 3}),
            DictItemSeed("2_star", "★★ 常见", sort_order=1, extra={"stars": 2}),
            DictItemSeed("1_star", "★ 小众", sort_order=2, extra={"stars": 1}),
        ),
    ),
    DictTypeSpec(
        key="knowledge.category",
        name="知识库分类",
        description="内置知识库分类选项",
        module="知识库",
        items=(
            DictItemSeed("fitness", "健身原理", sort_order=0),
            DictItemSeed("exercise", "动作库", sort_order=1),
            DictItemSeed("sex_diff", "男女差异", sort_order=2),
            DictItemSeed("nutrition", "营养基础", sort_order=3),
            DictItemSeed("sports_nutrition", "运动营养", sort_order=4),
            DictItemSeed("recovery", "恢复与伤痛", sort_order=5),
            DictItemSeed("custom", "自定义", sort_order=6),
        ),
    ),
)

SPEC_MAP: dict[str, DictTypeSpec] = {spec.key: spec for spec in SPECS}