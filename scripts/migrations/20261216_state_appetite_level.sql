-- 2026-12-16 状态记录 · 食欲由星级改为五档单选 level
-- 幂等：重复执行不会覆盖已迁移数据；旧 star 数据按 0/1→none、2→low、3→normal、4→slightly_high、5→high 回填后删除 star 列。

ALTER TABLE state_appetite_record
    ADD COLUMN IF NOT EXISTS level varchar(16);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'state_appetite_record'
          AND column_name = 'star'
    ) THEN
        UPDATE state_appetite_record
        SET level = CASE
            WHEN star IS NULL THEN NULL
            WHEN star <= 1 THEN 'none'
            WHEN star = 2 THEN 'low'
            WHEN star = 3 THEN 'normal'
            WHEN star = 4 THEN 'slightly_high'
            ELSE 'high'
        END
        WHERE level IS NULL AND star IS NOT NULL;

        ALTER TABLE state_appetite_record DROP COLUMN star;
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_state_appetite_level'
    ) THEN
        ALTER TABLE state_appetite_record
            ADD CONSTRAINT ck_state_appetite_level
            CHECK (level IS NULL OR level IN ('none', 'low', 'normal', 'slightly_high', 'high'));
    END IF;
END $$;

COMMENT ON TABLE state_appetite_record IS '食欲状态记录（按天，每类每天一行；五档单选）';
COMMENT ON COLUMN state_appetite_record.level IS '食欲等级：none 无食欲 / low 食欲冷淡 / normal 食欲正常 / slightly_high 食欲略高 / high 食欲亢奋，可空';