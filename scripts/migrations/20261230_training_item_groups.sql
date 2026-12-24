-- 健身动作负荷拆表（2026-12-24）：training_records_items 只保留动作名称 / 动作备注；
-- 重量 / 组数 / 每组个数 拆到子表 training_records_item_groups，一个动作可有多行负荷段。
-- 迁移步骤：1) 建子表；2) 现有动作按原值回填一条负荷行（sort=0）；
--          3) 同一训练内相邻同名动作合并为一个动作（多行负荷，首行为保留项）；
--          4) 删除 items 上的旧列。旧列已删除时整段跳过，可重复执行。

CREATE TABLE IF NOT EXISTS training_records_item_groups (
    id SERIAL PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES training_records_items(id) ON DELETE CASCADE,
    sort INTEGER NOT NULL DEFAULT 0,
    weight_kg NUMERIC(10, 2),
    sets INTEGER,
    reps VARCHAR(32)
);

CREATE INDEX IF NOT EXISTS ix_training_records_item_groups_item_id
    ON training_records_item_groups (item_id);

COMMENT ON TABLE training_records_item_groups IS '健身动作负荷明细（一个动作可多行：重量/组数/每组个数，均可空）';
COMMENT ON COLUMN training_records_item_groups.id IS '主键';
COMMENT ON COLUMN training_records_item_groups.item_id IS '所属动作 FK（training_records_items.id，CASCADE）';
COMMENT ON COLUMN training_records_item_groups.sort IS '同一动作内的行序';
COMMENT ON COLUMN training_records_item_groups.weight_kg IS '重量 kg（可空）';
COMMENT ON COLUMN training_records_item_groups.sets IS '组数（可空，1~99）';
COMMENT ON COLUMN training_records_item_groups.reps IS '每组个数，字符串（如 "10+8+6"、"40s"，可空）';

COMMENT ON TABLE training_records_items IS '健身训练动作明细（动作名称/动作备注；负荷行见 training_records_item_groups）';
COMMENT ON COLUMN training_records_items.exercise_name IS '动作名称（唯一必填项）';
COMMENT ON COLUMN training_records_items.remark IS '动作级备注（每行动作一句备注，可空）';

DO $$
DECLARE
    rec RECORD;
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'training_records_items'
          AND column_name = 'weight_kg'
    ) THEN
        -- 回填：三项负荷值至少一项非空的现有动作，生成一条负荷行
        INSERT INTO training_records_item_groups (item_id, sort, weight_kg, sets, reps)
        SELECT i.id, 0, i.weight_kg, i.sets, i.reps
        FROM training_records_items i
        WHERE (i.weight_kg IS NOT NULL OR i.sets IS NOT NULL OR i.reps IS NOT NULL)
          AND NOT EXISTS (SELECT 1 FROM training_records_item_groups g WHERE g.item_id = i.id);

        -- 同一训练内相邻同名动作合并：保留首行，其余行的负荷行按原顺序并入首行后删除
        FOR rec IN
            WITH base AS (
                SELECT id, training_id, exercise_name, sort,
                       ROW_NUMBER() OVER (PARTITION BY training_id ORDER BY sort, id) AS rn
                FROM training_records_items
            ),
            islands AS (
                SELECT id, training_id, exercise_name, sort,
                       rn - ROW_NUMBER() OVER (PARTITION BY training_id, exercise_name ORDER BY sort, id) AS island
                FROM base
            ),
            grouped AS (
                SELECT training_id, exercise_name, island,
                       ARRAY_AGG(id ORDER BY sort, id) AS ids
                FROM islands
                GROUP BY training_id, exercise_name, island
                HAVING COUNT(*) > 1
            )
            SELECT ids, ids[1] AS rep_id FROM grouped
        LOOP
            -- 首行动作备注为空时，取被合并行中的首个非空备注
            UPDATE training_records_items r
            SET remark = COALESCE(
                r.remark,
                (SELECT m.remark FROM training_records_items m
                 WHERE m.id = ANY(rec.ids) AND m.remark IS NOT NULL
                 ORDER BY m.sort, m.id LIMIT 1)
            )
            WHERE r.id = rec.rep_id;

            -- 把该组全部负荷行改挂到首行，并按原动作顺序重排 sort
            UPDATE training_records_item_groups g
            SET item_id = rec.rep_id,
                sort = x.new_sort
            FROM (
                SELECT gg.id,
                       ROW_NUMBER() OVER (ORDER BY ii.sort, gg.sort, gg.id) - 1 AS new_sort
                FROM training_records_item_groups gg
                JOIN training_records_items ii ON ii.id = gg.item_id
                WHERE gg.item_id = ANY(rec.ids)
            ) x
            WHERE g.id = x.id;

            DELETE FROM training_records_items WHERE id = ANY(rec.ids) AND id <> rec.rep_id;
        END LOOP;

        ALTER TABLE training_records_items DROP COLUMN IF EXISTS weight_kg;
        ALTER TABLE training_records_items DROP COLUMN IF EXISTS sets;
        ALTER TABLE training_records_items DROP COLUMN IF EXISTS reps;
    END IF;
END $$;