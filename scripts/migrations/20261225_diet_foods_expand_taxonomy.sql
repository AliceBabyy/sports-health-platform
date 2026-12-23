-- 20261225 饮食食物库分类两级化 + 新增中国疾控中心补充来源
-- 1. source 约束新增 cn_food_composition_cdc（中国疾控中心食物营养成分查询平台）
-- 2. category_l1 / category_l2 统一为 10 大类 + 小类两级分类，回填现有第 6 版系统食物
-- 说明：CDC 补充食物由部署流水线执行 scripts/import_diet_foods.py --cdc --ensure-cdc 导入，
--       导入时在 app/modules/diet/taxonomy.py 中直接映射到新分类。

ALTER TABLE diet_foods_library DROP CONSTRAINT IF EXISTS ck_diet_foods_library_source;
ALTER TABLE diet_foods_library
    ADD CONSTRAINT ck_diet_foods_library_source
    CHECK (source IN ('cn_food_composition_v6', 'cn_food_composition_cdc', 'custom'));

COMMENT ON COLUMN diet_foods_library.category_l1 IS '一级分类（大类）';
COMMENT ON COLUMN diet_foods_library.category_l2 IS '二级分类（小类）';
COMMENT ON COLUMN diet_foods_library.source IS '来源：cn_food_composition_v6 中国食物成分表第6版 / cn_food_composition_cdc 中国疾控中心食物营养成分查询平台 / custom 用户自定义';

-- 现有成分表第 6 版系统食物分类回填（幂等：重复执行不会再命中旧分类名）
    -- 乳类及其制品-其他（9 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品' WHERE category_l1 = '乳类及其制品' AND category_l2 = '其他';
    -- 乳类及其制品-奶油（10 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品' WHERE category_l1 = '乳类及其制品' AND category_l2 = '奶油';
    -- 乳类及其制品-奶粉（82 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品' WHERE category_l1 = '乳类及其制品' AND category_l2 = '奶粉';
    -- 乳类及其制品-奶酪（24 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品' WHERE category_l1 = '乳类及其制品' AND category_l2 = '奶酪';
    -- 乳类及其制品-液态乳（99 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品' WHERE category_l1 = '乳类及其制品' AND category_l2 = '液态乳';
    -- 乳类及其制品-酸奶（16 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品' WHERE category_l1 = '乳类及其制品' AND category_l2 = '酸奶';
    -- 其他类-其他（21 条）
    UPDATE diet_foods_library SET category_l1 = '其他', category_l2 = '其他' WHERE category_l1 = '其他类' AND category_l2 = '其他';
    -- 动物油脂类-动物油脂（7 条）
    UPDATE diet_foods_library SET category_l1 = '油脂调味', category_l2 = '动物油脂' WHERE category_l1 = '动物油脂类' AND category_l2 = '动物油脂';
    -- 坚果种子类-树坚果（38 条）
    UPDATE diet_foods_library SET category_l1 = '坚果种子', category_l2 = '树坚果' WHERE category_l1 = '坚果种子类' AND category_l2 = '树坚果';
    -- 坚果种子类-种子（26 条）
    UPDATE diet_foods_library SET category_l1 = '坚果种子', category_l2 = '种子' WHERE category_l1 = '坚果种子类' AND category_l2 = '种子';
    -- 干豆类及其制品-其他（12 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '豆类及制品' WHERE category_l1 = '干豆类及其制品' AND category_l2 = '其他';
    -- 干豆类及其制品-大豆（48 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '豆类及制品' WHERE category_l1 = '干豆类及其制品' AND category_l2 = '大豆';
    -- 干豆类及其制品-绿豆（3 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '豆类及制品' WHERE category_l1 = '干豆类及其制品' AND category_l2 = '绿豆';
    -- 干豆类及其制品-芸豆（6 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '豆类及制品' WHERE category_l1 = '干豆类及其制品' AND category_l2 = '芸豆';
    -- 干豆类及其制品-蚕豆（8 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '豆类及制品' WHERE category_l1 = '干豆类及其制品' AND category_l2 = '蚕豆';
    -- 干豆类及其制品-赤豆（4 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '豆类及制品' WHERE category_l1 = '干豆类及其制品' AND category_l2 = '赤豆';
    -- 植物油-植物油（19 条）
    UPDATE diet_foods_library SET category_l1 = '油脂调味', category_l2 = '植物油' WHERE category_l1 = '植物油' AND category_l2 = '植物油';
    -- 水果类及其制品-仁果类（57 条）
    UPDATE diet_foods_library SET category_l1 = '水果', category_l2 = '仁果核果' WHERE category_l1 = '水果类及其制品' AND category_l2 = '仁果类';
    -- 水果类及其制品-柑橘类（15 条）
    UPDATE diet_foods_library SET category_l1 = '水果', category_l2 = '柑橘浆果热带' WHERE category_l1 = '水果类及其制品' AND category_l2 = '柑橘类';
    -- 水果类及其制品-核果类（37 条）
    UPDATE diet_foods_library SET category_l1 = '水果', category_l2 = '仁果核果' WHERE category_l1 = '水果类及其制品' AND category_l2 = '核果类';
    -- 水果类及其制品-浆果类（27 条）
    UPDATE diet_foods_library SET category_l1 = '水果', category_l2 = '柑橘浆果热带' WHERE category_l1 = '水果类及其制品' AND category_l2 = '浆果类';
    -- 水果类及其制品-热带亚热带水果（32 条）
    UPDATE diet_foods_library SET category_l1 = '水果', category_l2 = '柑橘浆果热带' WHERE category_l1 = '水果类及其制品' AND category_l2 = '热带亚热带水果';
    -- 水果类及其制品-瓜果类（14 条）
    UPDATE diet_foods_library SET category_l1 = '水果', category_l2 = '瓜果' WHERE category_l1 = '水果类及其制品' AND category_l2 = '瓜果类';
    -- 畜肉类及其制品-其他（6 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '畜肉' WHERE category_l1 = '畜肉类及其制品' AND category_l2 = '其他';
    -- 畜肉类及其制品-牛（43 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '畜肉' WHERE category_l1 = '畜肉类及其制品' AND category_l2 = '牛';
    -- 畜肉类及其制品-猪（102 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '畜肉' WHERE category_l1 = '畜肉类及其制品' AND category_l2 = '猪';
    -- 畜肉类及其制品-羊（36 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '畜肉' WHERE category_l1 = '畜肉类及其制品' AND category_l2 = '羊';
    -- 畜肉类及其制品-马（3 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '畜肉' WHERE category_l1 = '畜肉类及其制品' AND category_l2 = '马';
    -- 畜肉类及其制品-驴（6 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '畜肉' WHERE category_l1 = '畜肉类及其制品' AND category_l2 = '驴';
    -- 禽肉类及其制品-其他（4 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '禽肉' WHERE category_l1 = '禽肉类及其制品' AND category_l2 = '其他';
    -- 禽肉类及其制品-火鸡（5 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '禽肉' WHERE category_l1 = '禽肉类及其制品' AND category_l2 = '火鸡';
    -- 禽肉类及其制品-鸡（27 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '禽肉' WHERE category_l1 = '禽肉类及其制品' AND category_l2 = '鸡';
    -- 禽肉类及其制品-鸭（29 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '禽肉' WHERE category_l1 = '禽肉类及其制品' AND category_l2 = '鸭';
    -- 禽肉类及其制品-鹅（6 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '禽肉' WHERE category_l1 = '禽肉类及其制品' AND category_l2 = '鹅';
    -- 菌藻类-菌类（55 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '菌藻类' WHERE category_l1 = '菌藻类' AND category_l2 = '菌类';
    -- 菌藻类-藻类（11 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '菌藻类' WHERE category_l1 = '菌藻类' AND category_l2 = '藻类';
    -- 蔬菜类及其制品-嫩茎叶花菜类（92 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '叶菜花菜' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '嫩茎叶花菜类';
    -- 蔬菜类及其制品-根菜类（21 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '根茎瓜茄' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '根菜类';
    -- 蔬菜类及其制品-水生蔬菜类（10 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '根茎瓜茄' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '水生蔬菜类';
    -- 蔬菜类及其制品-茄果瓜菜类（47 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '根茎瓜茄' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '茄果瓜菜类';
    -- 蔬菜类及其制品-葱蒜类（20 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '根茎瓜茄' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '葱蒜类';
    -- 蔬菜类及其制品-薯芋类（12 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '根茎瓜茄' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '薯芋类';
    -- 蔬菜类及其制品-野生蔬菜类（84 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '叶菜花菜' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '野生蔬菜类';
    -- 蔬菜类及其制品-鲜豆类（27 条）
    UPDATE diet_foods_library SET category_l1 = '蔬菜菌藻', category_l2 = '根茎瓜茄' WHERE category_l1 = '蔬菜类及其制品' AND category_l2 = '鲜豆类';
    -- 薯类淀粉及其制品-淀粉类（15 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '杂粮薯类' WHERE category_l1 = '薯类淀粉及其制品' AND category_l2 = '淀粉类';
    -- 薯类淀粉及其制品-薯类（11 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '杂粮薯类' WHERE category_l1 = '薯类淀粉及其制品' AND category_l2 = '薯类';
    -- 蛋类及其制品-鸡蛋（17 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '蛋类' WHERE category_l1 = '蛋类及其制品' AND category_l2 = '鸡蛋';
    -- 蛋类及其制品-鸭蛋（7 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '蛋类' WHERE category_l1 = '蛋类及其制品' AND category_l2 = '鸭蛋';
    -- 蛋类及其制品-鹅蛋（4 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '蛋类' WHERE category_l1 = '蛋类及其制品' AND category_l2 = '鹅蛋';
    -- 蛋类及其制品-鹌鹑蛋（2 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '蛋类' WHERE category_l1 = '蛋类及其制品' AND category_l2 = '鹌鹑蛋';
    -- 谷类及其制品-其他（14 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '杂粮薯类' WHERE category_l1 = '谷类及其制品' AND category_l2 = '其他';
    -- 谷类及其制品-大麦（4 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '杂粮薯类' WHERE category_l1 = '谷类及其制品' AND category_l2 = '大麦';
    -- 谷类及其制品-小米黄米（6 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '杂粮薯类' WHERE category_l1 = '谷类及其制品' AND category_l2 = '小米黄米';
    -- 谷类及其制品-小麦（37 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '面及面制品' WHERE category_l1 = '谷类及其制品' AND category_l2 = '小麦';
    -- 谷类及其制品-玉米（10 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '杂粮薯类' WHERE category_l1 = '谷类及其制品' AND category_l2 = '玉米';
    -- 谷类及其制品-稻米（41 条）
    UPDATE diet_foods_library SET category_l1 = '主食谷薯', category_l2 = '米及米制品' WHERE category_l1 = '谷类及其制品' AND category_l2 = '稻米';
    -- 鱼虾蟹贝类-其他（24 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '鱼虾蟹贝' WHERE category_l1 = '鱼虾蟹贝类' AND category_l2 = '其他';
    -- 鱼虾蟹贝类-虾（29 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '鱼虾蟹贝' WHERE category_l1 = '鱼虾蟹贝类' AND category_l2 = '虾';
    -- 鱼虾蟹贝类-蟹（18 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '鱼虾蟹贝' WHERE category_l1 = '鱼虾蟹贝类' AND category_l2 = '蟹';
    -- 鱼虾蟹贝类-贝（41 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '鱼虾蟹贝' WHERE category_l1 = '鱼虾蟹贝类' AND category_l2 = '贝';
    -- 鱼虾蟹贝类-鱼（137 条）
    UPDATE diet_foods_library SET category_l1 = '肉蛋奶豆', category_l2 = '鱼虾蟹贝' WHERE category_l1 = '鱼虾蟹贝类' AND category_l2 = '鱼';
