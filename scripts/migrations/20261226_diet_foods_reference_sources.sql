-- 20261226 饮食食物库新增官方参考来源（意面 / 拉面 / 奶茶等常见中西餐）
-- 1. source 约束新增 jp_mext_2020（日本文部科学省食品成分表）、usda_fdc（USDA FoodData Central）、
--    hk_cfs（香港食物安全中心营养素资料）
-- 2. 更新 source 列注释；不新增表/索引
-- 说明：精选条目由 app/modules/diet/reference_source.py 维护，部署流水线执行
--       scripts/import_diet_foods.py --reference --ensure-reference 幂等导入。

ALTER TABLE diet_foods_library DROP CONSTRAINT IF EXISTS ck_diet_foods_library_source;
ALTER TABLE diet_foods_library
    ADD CONSTRAINT ck_diet_foods_library_source
    CHECK (source IN (
        'cn_food_composition_v6',
        'cn_food_composition_cdc',
        'jp_mext_2020',
        'usda_fdc',
        'hk_cfs',
        'custom'
    ));

COMMENT ON COLUMN diet_foods_library.source IS '来源：cn_food_composition_v6 中国食物成分表第6版 / cn_food_composition_cdc 中国疾控中心食物营养成分查询平台 / jp_mext_2020 日本文部科学省食品标准成分表 / usda_fdc USDA FoodData Central / hk_cfs 香港食物安全中心 / custom 用户自定义';