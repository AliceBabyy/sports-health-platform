-- 20261240 饮食食物库分类调整：饮料酒水 → 饮品，拆分饮品小类
-- 说明：
--   1. 一级分类「饮料酒水」统一更名为「饮品」；
--   2. 原小类「软饮料」按品类拆分：碳酸饮料 / 果汁饮料 / 茶饮 / 咖啡 / 乳饮及植物饮品 / 其他饮品，
--      原「酒类」保持不变；
--   3. 旧小类「软饮料」不再保留（回填后无行命中，幂等可重复执行）。

UPDATE diet_foods_library
SET category_l1 = '饮品'
WHERE category_l1 = '饮料酒水';

UPDATE diet_foods_library
SET category_l2 = '咖啡'
WHERE category_l1 = '饮品' AND category_l2 = '软饮料'
  AND (name LIKE '%咖啡%');

UPDATE diet_foods_library
SET category_l2 = '茶饮'
WHERE category_l1 = '饮品' AND category_l2 = '软饮料'
  AND (name LIKE '%茶%');

UPDATE diet_foods_library
SET category_l2 = '碳酸饮料'
WHERE category_l1 = '饮品' AND category_l2 = '软饮料'
  AND (name LIKE '%可乐%' OR name LIKE '%汽水%' OR name LIKE '%雪碧%'
       OR name LIKE '%芬达%' OR name LIKE '%苏打%' OR name LIKE '%气泡%');

UPDATE diet_foods_library
SET category_l2 = '乳饮及植物饮品'
WHERE category_l1 = '饮品' AND category_l2 = '软饮料'
  AND (name IN ('AD钙奶', '杏仁露') OR name LIKE '%奶饮料%' OR name LIKE '核桃乳%'
       OR name LIKE '%椰汁%' OR name LIKE '椰子汁%' OR name LIKE '酸乳饮料%');

UPDATE diet_foods_library
SET category_l2 = '果汁饮料'
WHERE category_l1 = '饮品' AND category_l2 = '软饮料'
  AND (name LIKE '%果汁%' OR name LIKE '%汁饮料%' OR name LIKE '%果肉饮料%'
       OR name IN ('甘蔗汁', '胡萝卜汁饮料'));

UPDATE diet_foods_library
SET category_l2 = '其他饮品'
WHERE category_l1 = '饮品' AND category_l2 = '软饮料';

COMMENT ON COLUMN diet_foods_library.category_l1 IS '一级分类（大类），9 大类：主食谷薯 / 蔬菜菌藻 / 水果 / 肉蛋奶豆 / 脂肪来源（坚果种子与油脂调味合并） / 零食甜点 / 中西餐/快餐 / 饮品 / 其他';
COMMENT ON COLUMN diet_foods_library.category_l2 IS '二级分类（小类）：主食谷薯3 / 蔬菜菌藻3 / 水果4（仁果核果、柑橘浆果热带、瓜果、其他水果） / 肉蛋奶豆6 / 脂肪来源5（树坚果、种子、植物油、动物油脂、调味品） / 零食甜点6 / 中西餐/快餐5（速冻米面、方便速食、中餐、西餐、熟食小吃） / 饮品7（碳酸饮料、果汁饮料、茶饮、咖啡、乳饮及植物饮品、其他饮品、酒类） / 其他2';