-- 20261244 饮食每日目标 AI 推荐：diet_goals 增加训练日/休息日两套目标、当前生效标准与推荐元数据
-- 幂等 DDL：仅新增列与约束，并补 COMMENT；不改动原有字段与历史数据。

ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS rest_target_kcal numeric(10,1);
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS rest_protein_g numeric(10,1);
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS rest_fat_g numeric(10,1);
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS rest_carb_g numeric(10,1);
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS day_type varchar(8) NOT NULL DEFAULT 'rest';
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS goal_subtype varchar(16);
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS pal numeric(4,2);
ALTER TABLE diet_goals ADD COLUMN IF NOT EXISTS meta jsonb;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_diet_goals_day_type') THEN
        ALTER TABLE diet_goals
            ADD CONSTRAINT ck_diet_goals_day_type
            CHECK (day_type IN ('training', 'rest'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_diet_goals_subtype') THEN
        ALTER TABLE diet_goals
            ADD CONSTRAINT ck_diet_goals_subtype
            CHECK (goal_subtype IS NULL OR goal_subtype IN ('mild_lose', 'standard_lose', 'maintain', 'gain'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_diet_goals_pal') THEN
        ALTER TABLE diet_goals
            ADD CONSTRAINT ck_diet_goals_pal
            CHECK (pal IS NULL OR (pal >= 1.15 AND pal <= 1.9));
    END IF;
END $$;

COMMENT ON TABLE diet_goals IS '饮食每日目标（手动四项；AI 推荐保存训练日/休息日两套目标与当前生效标准）';
COMMENT ON COLUMN diet_goals.mode IS '目标模式：auto AI 推荐 / manual 手动设置';
COMMENT ON COLUMN diet_goals.goal_type IS '目标类型粗粒度：lose 减脂 / maintain 维持 / gain 增重（AI 精确档位见 goal_subtype）';
COMMENT ON COLUMN diet_goals.goal_subtype IS 'AI 目标档位：mild_lose 温和减脂 / standard_lose 标准减脂 / maintain 维持 / gain 增重；手动设置为空';
COMMENT ON COLUMN diet_goals.target_kcal IS '目标热量 kcal（训练日目标；不拆分时为单套目标；手动模式为手填值）';
COMMENT ON COLUMN diet_goals.protein_g IS '目标蛋白质 g（训练日目标；不拆分时为单套目标；手动模式为手填值）';
COMMENT ON COLUMN diet_goals.fat_g IS '目标脂肪 g（训练日目标；不拆分时为单套目标；手动模式为手填值）';
COMMENT ON COLUMN diet_goals.carb_g IS '目标碳水 g（训练日目标；不拆分时为单套目标；手动模式为手填值）';
COMMENT ON COLUMN diet_goals.rest_target_kcal IS '休息日目标热量 kcal（为空表示不区分训练日/休息日）';
COMMENT ON COLUMN diet_goals.rest_protein_g IS '休息日目标蛋白质 g';
COMMENT ON COLUMN diet_goals.rest_fat_g IS '休息日目标脂肪 g';
COMMENT ON COLUMN diet_goals.rest_carb_g IS '休息日目标碳水 g';
COMMENT ON COLUMN diet_goals.day_type IS '当前生效标准：training 训练日 / rest 休息日（用户切换只更新本字段）';
COMMENT ON COLUMN diet_goals.pal IS '本次 AI 推荐使用的活动系数（1.15~1.90）';
COMMENT ON COLUMN diet_goals.meta IS 'AI 推荐快照：BMR/TDEE/运动统计/活动系数来源与兜底标记/调整说明等';