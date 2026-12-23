-- 2026-12-23 知识库拆分：营养基础拆出「运动营养与补剂」（sports_nutrition）
-- 源文件已迁移到 app/ai/knowledge/sports_nutrition，但 sync_knowledge.py 不自动删除旧库文档；
-- 这里按来源文件名清理 nutrition_basics 中的旧文档（切块随外键级联删除），随后由部署流水线
-- 重新导入营养基础（3 篇：01/02/03）与新库（7 篇），重复执行无副作用。
DELETE FROM public.knowledge_documents d
USING public.knowledge_bases b
WHERE d.kb_id = b.id
  AND b.kb_key = 'nutrition_basics'
  AND d.source IN (
      '01-能量平衡与宏量营养素基础.md',
      '02-蛋白质与肌肉合成.md',
      '03-碳水化合物、脂肪与水.md',
      '04-增肌与减脂饮食策略.md',
      '05-补剂常识与常见误区.md',
      '06-中国居民膳食指南与营养素参考.md',
      '07-地中海饮食、DASH与健康素食.md',
      '08-运动人群的蛋白质与碳水需求.md',
      '09-运动补水、电解质与能量可用性.md',
      '10-运动补剂证据分级与使用原则.md'
  );

COMMENT ON COLUMN public.knowledge_bases.category IS
    '分类：fitness/exercise/sex_diff/nutrition/sports_nutrition/recovery/custom';