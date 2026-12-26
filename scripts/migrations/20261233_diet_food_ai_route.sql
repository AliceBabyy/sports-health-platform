-- 20261233 饮食自定义食物「问问 AI」：新增 AI 功能键 diet.food_ai 的默认路由
-- 说明：新功能键需在 ai_feature_routes 有一条启用路由才能调用；默认沿用 import.text
--       的模型别名与覆盖参数（同为纯文本结构化调用），幂等；若生产库没有 import.text
--       路由或想换模型，请在 /system/ai 手动为该功能键配置。

INSERT INTO ai_feature_routes (feature_key, model_alias, timeout_seconds, params_override, enabled, remark)
SELECT 'diet.food_ai', r.model_alias, 30, r.params_override, true, '饮食自定义食物 AI 估算（默认沿用 import.text 路由）'
FROM ai_feature_routes r
WHERE r.feature_key = 'import.text'
ON CONFLICT (feature_key) DO NOTHING;

COMMENT ON COLUMN ai_feature_routes.feature_key IS '功能键（唯一），取值由代码常量固定：agent.chat / agent.skill_parse / import.text / import.vision / report.weekly / report.monthly / advice.daily / diet.food_ai';