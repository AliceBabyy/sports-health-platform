-- 20261245 饮食每日目标活动系数 AI 微调：新增功能键 diet.goal_pal 的默认路由
-- 说明：新功能键需在 ai_feature_routes 有一条启用路由才能调用；默认沿用 import.text
--       的模型别名与覆盖参数（纯文本结构化调用），幂等；若生产库没有 import.text
--       路由或想换模型，请在 /system/ai 手动为该功能键配置。

INSERT INTO ai_feature_routes (feature_key, model_alias, timeout_seconds, params_override, enabled, remark)
SELECT 'diet.goal_pal', r.model_alias, 20, r.params_override, true, '饮食每日目标 AI 活动系数微调（默认沿用 import.text 路由）'
FROM ai_feature_routes r
WHERE r.feature_key = 'import.text'
ON CONFLICT (feature_key) DO NOTHING;

COMMENT ON COLUMN ai_feature_routes.feature_key IS '功能键（唯一），取值由代码常量固定：agent.chat / agent.skill_parse / import.text / import.vision / report.weekly / report.monthly / advice.daily / diet.food_ai / diet.goal_pal / embed.notes / embed.note_chunks';