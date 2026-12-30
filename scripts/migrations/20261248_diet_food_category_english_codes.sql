-- 20261248 食物分类字典编码改为英文：dict_items(diet.food_category) 与 diet_foods_library 存量同步
-- 说明：业务表只存稳定英文 code，展示名称继续由 dict_items.label 提供；全部语句幂等。

-- 1. 字典项小类编码（旧 code 中文 → 英文）
WITH mapping(l1_old, l2_old, l1_new, l2_new) AS (
    VALUES
        ('主食谷薯', '米及米制品', 'staple_grains', 'rice_products'),
        ('主食谷薯', '面及面制品', 'staple_grains', 'flour_products'),
        ('主食谷薯', '杂粮薯类', 'staple_grains', 'coarse_grains_tubers'),
        ('蔬菜菌藻', '叶菜花菜', 'vegetables_fungi', 'leafy_cruciferous'),
        ('蔬菜菌藻', '根茎瓜茄', 'vegetables_fungi', 'root_gourd_solanum'),
        ('蔬菜菌藻', '菌藻类', 'vegetables_fungi', 'fungi_algae'),
        ('水果', '仁果核果', 'fruits', 'pome_stone_fruits'),
        ('水果', '柑橘浆果热带', 'fruits', 'citrus_berries_tropical'),
        ('水果', '瓜果', 'fruits', 'melons'),
        ('水果', '其他水果', 'fruits', 'other_fruits'),
        ('肉蛋奶豆', '畜肉', 'meat_egg_dairy_legumes', 'red_meat'),
        ('肉蛋奶豆', '禽肉', 'meat_egg_dairy_legumes', 'poultry'),
        ('肉蛋奶豆', '鱼虾蟹贝', 'meat_egg_dairy_legumes', 'fish_shrimp_shellfish'),
        ('肉蛋奶豆', '蛋类', 'meat_egg_dairy_legumes', 'eggs'),
        ('肉蛋奶豆', '乳类及制品', 'meat_egg_dairy_legumes', 'dairy'),
        ('肉蛋奶豆', '豆类及制品', 'meat_egg_dairy_legumes', 'legumes_products'),
        ('脂肪来源', '树坚果', 'fats', 'tree_nuts'),
        ('脂肪来源', '种子', 'fats', 'seeds'),
        ('脂肪来源', '植物油', 'fats', 'vegetable_oils'),
        ('脂肪来源', '动物油脂', 'fats', 'animal_fats'),
        ('脂肪来源', '调味品', 'fats', 'condiments'),
        ('零食甜点', '烘焙糕点', 'snacks_desserts', 'bakery'),
        ('零食甜点', '饼干膨化', 'snacks_desserts', 'biscuits_extruded'),
        ('零食甜点', '糖果巧克力', 'snacks_desserts', 'candy_chocolate'),
        ('零食甜点', '蜜饯果冻', 'snacks_desserts', 'candied_jelly'),
        ('零食甜点', '糖与蜂蜜', 'snacks_desserts', 'sugar_honey'),
        ('零食甜点', '冰品甜点', 'snacks_desserts', 'frozen_desserts'),
        ('中西餐/快餐', '速冻米面', 'chinese_western_fastfood', 'frozen_rice_flour'),
        ('中西餐/快餐', '方便速食', 'chinese_western_fastfood', 'instant_food'),
        ('中西餐/快餐', '中餐', 'chinese_western_fastfood', 'chinese_food'),
        ('中西餐/快餐', '西餐', 'chinese_western_fastfood', 'western_food'),
        ('中西餐/快餐', '熟食小吃', 'chinese_western_fastfood', 'deli_snacks'),
        ('饮品', '碳酸饮料', 'beverages', 'carbonated_drinks'),
        ('饮品', '果汁饮料', 'beverages', 'juice_drinks'),
        ('饮品', '茶饮', 'beverages', 'tea_drinks'),
        ('饮品', '咖啡', 'beverages', 'coffee'),
        ('饮品', '乳饮及植物饮品', 'beverages', 'dairy_plant_drinks'),
        ('饮品', '其他饮品', 'beverages', 'other_drinks'),
        ('饮品', '酒类', 'beverages', 'alcoholic_drinks'),
        ('其他', '婴幼儿食品', 'other', 'baby_food'),
        ('其他', '其他', 'other', 'miscellaneous')
)
UPDATE dict_items AS child
SET code = mapping.l2_new,
    updated_at = now()
FROM mapping, dict_types AS t, dict_items AS parent
WHERE child.type_id = t.id
  AND t.type_key = 'diet.food_category'
  AND child.parent_id = parent.id
  AND parent.type_id = t.id
  AND parent.parent_id = 0
  AND parent.code = mapping.l1_old
  AND child.code = mapping.l2_old;

-- 2. 字典项大类编码（旧 code 中文 → 英文）
WITH mapping(l1_old, l1_new) AS (
    VALUES
        ('主食谷薯', 'staple_grains'),
        ('蔬菜菌藻', 'vegetables_fungi'),
        ('水果', 'fruits'),
        ('肉蛋奶豆', 'meat_egg_dairy_legumes'),
        ('脂肪来源', 'fats'),
        ('零食甜点', 'snacks_desserts'),
        ('中西餐/快餐', 'chinese_western_fastfood'),
        ('饮品', 'beverages'),
        ('其他', 'other')
)
UPDATE dict_items AS item
SET code = mapping.l1_new,
    updated_at = now()
FROM mapping, dict_types AS t
WHERE item.type_id = t.id
  AND t.type_key = 'diet.food_category'
  AND item.parent_id = 0
  AND item.code = mapping.l1_old;

-- 3. 食物库存量分类编码（旧中文 → 英文）
WITH mapping(l1_old, l2_old, l1_new, l2_new) AS (
    VALUES
        ('主食谷薯', '米及米制品', 'staple_grains', 'rice_products'),
        ('主食谷薯', '面及面制品', 'staple_grains', 'flour_products'),
        ('主食谷薯', '杂粮薯类', 'staple_grains', 'coarse_grains_tubers'),
        ('蔬菜菌藻', '叶菜花菜', 'vegetables_fungi', 'leafy_cruciferous'),
        ('蔬菜菌藻', '根茎瓜茄', 'vegetables_fungi', 'root_gourd_solanum'),
        ('蔬菜菌藻', '菌藻类', 'vegetables_fungi', 'fungi_algae'),
        ('水果', '仁果核果', 'fruits', 'pome_stone_fruits'),
        ('水果', '柑橘浆果热带', 'fruits', 'citrus_berries_tropical'),
        ('水果', '瓜果', 'fruits', 'melons'),
        ('水果', '其他水果', 'fruits', 'other_fruits'),
        ('肉蛋奶豆', '畜肉', 'meat_egg_dairy_legumes', 'red_meat'),
        ('肉蛋奶豆', '禽肉', 'meat_egg_dairy_legumes', 'poultry'),
        ('肉蛋奶豆', '鱼虾蟹贝', 'meat_egg_dairy_legumes', 'fish_shrimp_shellfish'),
        ('肉蛋奶豆', '蛋类', 'meat_egg_dairy_legumes', 'eggs'),
        ('肉蛋奶豆', '乳类及制品', 'meat_egg_dairy_legumes', 'dairy'),
        ('肉蛋奶豆', '豆类及制品', 'meat_egg_dairy_legumes', 'legumes_products'),
        ('脂肪来源', '树坚果', 'fats', 'tree_nuts'),
        ('脂肪来源', '种子', 'fats', 'seeds'),
        ('脂肪来源', '植物油', 'fats', 'vegetable_oils'),
        ('脂肪来源', '动物油脂', 'fats', 'animal_fats'),
        ('脂肪来源', '调味品', 'fats', 'condiments'),
        ('零食甜点', '烘焙糕点', 'snacks_desserts', 'bakery'),
        ('零食甜点', '饼干膨化', 'snacks_desserts', 'biscuits_extruded'),
        ('零食甜点', '糖果巧克力', 'snacks_desserts', 'candy_chocolate'),
        ('零食甜点', '蜜饯果冻', 'snacks_desserts', 'candied_jelly'),
        ('零食甜点', '糖与蜂蜜', 'snacks_desserts', 'sugar_honey'),
        ('零食甜点', '冰品甜点', 'snacks_desserts', 'frozen_desserts'),
        ('中西餐/快餐', '速冻米面', 'chinese_western_fastfood', 'frozen_rice_flour'),
        ('中西餐/快餐', '方便速食', 'chinese_western_fastfood', 'instant_food'),
        ('中西餐/快餐', '中餐', 'chinese_western_fastfood', 'chinese_food'),
        ('中西餐/快餐', '西餐', 'chinese_western_fastfood', 'western_food'),
        ('中西餐/快餐', '熟食小吃', 'chinese_western_fastfood', 'deli_snacks'),
        ('饮品', '碳酸饮料', 'beverages', 'carbonated_drinks'),
        ('饮品', '果汁饮料', 'beverages', 'juice_drinks'),
        ('饮品', '茶饮', 'beverages', 'tea_drinks'),
        ('饮品', '咖啡', 'beverages', 'coffee'),
        ('饮品', '乳饮及植物饮品', 'beverages', 'dairy_plant_drinks'),
        ('饮品', '其他饮品', 'beverages', 'other_drinks'),
        ('饮品', '酒类', 'beverages', 'alcoholic_drinks'),
        ('其他', '婴幼儿食品', 'other', 'baby_food'),
        ('其他', '其他', 'other', 'miscellaneous')
)
UPDATE diet_foods_library AS food
SET category_l1 = mapping.l1_new,
    category_l2 = mapping.l2_new
FROM mapping
WHERE food.category_l1 = mapping.l1_old
  AND food.category_l2 = mapping.l2_old;

COMMENT ON COLUMN diet_foods_library.category_l1 IS '一级分类 code，取自业务字典 diet.food_category（英文 code，展示名称读字典 label）';
COMMENT ON COLUMN diet_foods_library.category_l2 IS '二级分类 code，取自业务字典 diet.food_category（英文 code，展示名称读字典 label）';
COMMENT ON COLUMN dict_items.code IS '稳定编码，创建后不可修改，供业务表存储与校验（食物分类为英文 code）';