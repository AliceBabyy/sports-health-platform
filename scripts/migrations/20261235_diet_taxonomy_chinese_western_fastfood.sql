-- 20261235 饮食食物库分类调整：速食快餐 → 中西餐/快餐，拆分中西快餐为「中餐」「西餐」
-- 说明：
--   1. 一级分类「速食快餐」统一更名为「中西餐/快餐」；
--   2. 原小类「中西快餐」按食物名称拆分：拉面/汤面/炒饭/米线等中式快餐归「中餐」，其余西式快餐归「西餐」；
--   3. 旧小类「中西快餐」不再保留（回填后无行命中，幂等可重复执行）。

UPDATE diet_foods_library
SET category_l1 = '中西餐/快餐'
WHERE category_l1 = '速食快餐';

UPDATE diet_foods_library
SET category_l2 = CASE
    WHEN name ~ '(拉面|汤面|拌面|炒面|牛肉面|米线|米粉|炒饭|盖饭|米饭|粥|包子|馒头|饺子|馄饨|煎饼|肉夹馍|麻辣烫|串串|冒菜|黄焖鸡)'
        THEN '中餐'
    ELSE '西餐'
END
WHERE category_l1 = '中西餐/快餐' AND category_l2 = '中西快餐';

COMMENT ON COLUMN diet_foods_library.category_l1 IS '一级分类（大类），9 大类：主食谷薯 / 蔬菜菌藻 / 水果 / 肉蛋奶豆 / 脂肪来源（坚果种子与油脂调味合并） / 零食甜点 / 中西餐/快餐 / 饮料酒水 / 其他';
COMMENT ON COLUMN diet_foods_library.category_l2 IS '二级分类（小类）：主食谷薯3 / 蔬菜菌藻3 / 水果3 / 肉蛋奶豆6 / 脂肪来源5（树坚果、种子、植物油、动物油脂、调味品） / 零食甜点6 / 中西餐/快餐5（速冻米面、方便速食、中餐、西餐、熟食小吃） / 饮料酒水2 / 其他2';