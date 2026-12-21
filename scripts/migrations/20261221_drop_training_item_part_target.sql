-- 删除健身动作明细中的训练部位与目标重量；用户明确不要求保留两列数据。
ALTER TABLE training_records_items DROP COLUMN IF EXISTS body_part;
ALTER TABLE training_records_items DROP COLUMN IF EXISTS target_weight_kg;
