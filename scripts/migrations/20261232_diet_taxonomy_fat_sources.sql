-- 20261232 饮食食物库分类合并：坚果种子 + 油脂调味 → 脂肪来源
-- 说明：统一两级分类由 10 大类收拢为 9 大类；仅回填系统食物库已有分类名，
--       幂等（重复执行不会再命中旧大类名），自定义食物 category_l1 为空不受影响。

UPDATE diet_foods_library
SET category_l1 = '脂肪来源'
WHERE category_l1 IN ('坚果种子', '油脂调味');

COMMENT ON COLUMN diet_foods_library.category_l1 IS '一级分类（大类），9 大类：主食谷薯 / 蔬菜菌藻 / 水果 / 肉蛋奶豆 / 脂肪来源（坚果种子与油脂调味合并） / 零食甜点 / 速食快餐 / 饮料酒水 / 其他';
COMMENT ON COLUMN diet_foods_library.category_l2 IS '二级分类（小类）：主食谷薯3 / 蔬菜菌藻3 / 水果3 / 肉蛋奶豆6 / 脂肪来源5（树坚果、种子、植物油、动物油脂、调味品） / 零食甜点6 / 速食快餐4 / 饮料酒水2 / 其他2';