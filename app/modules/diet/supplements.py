"""常用营养素 / 补剂预置目录与幂等种子写入。

目录只提供「名称 + 常见默认剂量 + 单位」作为添加时的快速选择参考，用户可在表单中自行修改；
每日记录独立保存在 diet_supplement_records，不随目录变化影响历史记录。
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.modules.diet.models import DietSupplementLibrary

SUPPLEMENT_UNITS: tuple[str, ...] = ("mg", "g", "μg", "IU", "mL", "粒", "片", "袋", "勺")
DEFAULT_SUPPLEMENT_UNIT = "mg"

# (名称, 分组, 常见默认剂量, 单位)，顺序即展示顺序
SUPPLEMENT_CATALOG: tuple[tuple[str, str, float, str], ...] = (
    # 维生素
    ("维生素 A", "维生素", 800, "μg"),
    ("维生素 C", "维生素", 100, "mg"),
    ("维生素 D3", "维生素", 1000, "IU"),
    ("维生素 E", "维生素", 10, "mg"),
    ("维生素 K2", "维生素", 90, "μg"),
    ("维生素 B1", "维生素", 1.2, "mg"),
    ("维生素 B2", "维生素", 1.4, "mg"),
    ("维生素 B6", "维生素", 1.4, "mg"),
    ("维生素 B12", "维生素", 2.4, "μg"),
    ("叶酸", "维生素", 400, "μg"),
    ("烟酸", "维生素", 14, "mg"),
    ("复合维生素", "维生素", 1, "片"),
    ("维生素 B 族", "维生素", 1, "片"),
    # 矿物质
    ("镁", "矿物质", 240, "mg"),
    ("钙", "矿物质", 500, "mg"),
    ("锌", "矿物质", 10, "mg"),
    ("铁", "矿物质", 15, "mg"),
    ("硒", "矿物质", 50, "μg"),
    ("碘", "矿物质", 150, "μg"),
    ("铜", "矿物质", 1, "mg"),
    ("锰", "矿物质", 2, "mg"),
    ("复合矿物质", "矿物质", 1, "片"),
    # 运动补剂
    ("肌酸", "运动补剂", 3, "g"),
    ("乳清蛋白粉", "运动补剂", 30, "g"),
    ("鱼油（Omega-3）", "运动补剂", 1000, "mg"),
    ("辅酶 Q10", "运动补剂", 100, "mg"),
    ("左旋肉碱", "运动补剂", 1000, "mg"),
    ("谷氨酰胺", "运动补剂", 5, "g"),
    ("支链氨基酸（BCAA）", "运动补剂", 5, "g"),
    ("电解质", "运动补剂", 1, "袋"),
    ("膳食纤维", "运动补剂", 10, "g"),
    ("胶原蛋白肽", "运动补剂", 10, "g"),
    ("葡萄糖胺", "运动补剂", 1500, "mg"),
    # 其他
    ("益生菌", "其他", 1, "袋"),
    ("褪黑素", "其他", 1, "mg"),
    ("叶黄素", "其他", 10, "mg"),
    ("番茄红素", "其他", 10, "mg"),
    ("肌醇", "其他", 2, "g"),
)


def seed_supplement_catalog(db: Session) -> int:
    """幂等补齐常用补剂目录：只插入缺失名称，不覆盖已有条目；返回新增条数。"""
    existing = {name for (name,) in db.query(DietSupplementLibrary.name).all()}
    created = 0
    for index, (name, category, amount, unit) in enumerate(SUPPLEMENT_CATALOG, start=1):
        if name in existing:
            continue
        db.add(
            DietSupplementLibrary(
                name=name,
                category=category,
                default_amount=Decimal(str(amount)),
                unit=unit,
                sort_order=index * 10,
            )
        )
        created += 1
    if created:
        db.commit()
    return created