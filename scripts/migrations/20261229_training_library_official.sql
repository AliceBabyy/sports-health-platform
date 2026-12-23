-- 健身动作库重构：官方动作全局一份（owner_user_id IS NULL，管理员维护）
-- + 用户启用/收藏状态（training_library_user_state）+ 官方动作多图（images）+ 动作库图片公共目录
-- 幂等：可重复执行。旧数据中每个用户各有一份的 initial 副本会收敛为一份官方动作，
-- 各用户的 enabled=false 状态与原有自定义动作原样保留。

-- 1) 用户状态表：记录每个用户对单个动作的启用/收藏状态（无记录按 enabled=true、favorited=false）
CREATE TABLE IF NOT EXISTS public.training_library_user_state (
    id          SERIAL PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    item_id     INTEGER NOT NULL REFERENCES public.training_library(id) ON DELETE CASCADE,
    enabled     BOOLEAN NOT NULL DEFAULT true,
    favorited   BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    updated_at  TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_training_library_user_state
    ON public.training_library_user_state (user_id, item_id);
CREATE INDEX IF NOT EXISTS ix_training_library_user_state_item
    ON public.training_library_user_state (item_id);
COMMENT ON TABLE public.training_library_user_state IS
    '健身动作库用户状态（启用 / 收藏），无记录按 enabled=true、favorited=false 处理';
COMMENT ON COLUMN public.training_library_user_state.id IS '主键';
COMMENT ON COLUMN public.training_library_user_state.user_id IS '用户 FK，删除账号时级联删除';
COMMENT ON COLUMN public.training_library_user_state.item_id IS '动作 FK（官方或自定义动作），删除动作时级联删除';
COMMENT ON COLUMN public.training_library_user_state.enabled IS '是否启用；默认启用';
COMMENT ON COLUMN public.training_library_user_state.favorited IS '是否收藏；默认未收藏';
COMMENT ON COLUMN public.training_library_user_state.created_at IS '创建时间';
COMMENT ON COLUMN public.training_library_user_state.updated_at IS '更新时间（ORM onupdate 自动刷新）';

-- 2) training_library 结构调整：user_id → owner_user_id（可空：NULL=官方动作），新增 images
ALTER TABLE public.training_library
    ADD COLUMN IF NOT EXISTS images jsonb NOT NULL DEFAULT '[]'::jsonb;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = 'training_library' AND column_name = 'user_id'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = 'training_library' AND column_name = 'owner_user_id'
    ) THEN
        ALTER TABLE public.training_library RENAME COLUMN user_id TO owner_user_id;
    END IF;
END $$;

ALTER TABLE public.training_library ALTER COLUMN owner_user_id DROP NOT NULL;

DO $$
DECLARE
    has_enabled boolean;
BEGIN
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = 'training_library' AND column_name = 'enabled'
    ) INTO has_enabled;

    IF has_enabled THEN
        -- 2.1 每个动作名保留最早一条 initial 行并升级为官方动作；若原归属用户停用了它，先记下停用状态
        INSERT INTO public.training_library_user_state (user_id, item_id, enabled, favorited)
        SELECT t.owner_user_id, t.id, false, false
          FROM public.training_library t
         WHERE t.source = 'initial'
           AND t.owner_user_id IS NOT NULL
           AND t.enabled = false
           AND t.id = (
               SELECT MIN(t2.id) FROM public.training_library t2
                WHERE t2.source = 'initial' AND t2.name = t.name
           )
        ON CONFLICT (user_id, item_id) DO NOTHING;

        UPDATE public.training_library t
           SET owner_user_id = NULL,
               source = 'official'
         WHERE t.source = 'initial'
           AND t.id = (
               SELECT MIN(t2.id) FROM public.training_library t2
                WHERE t2.source = 'initial' AND t2.name = t.name
           );

        -- 2.2 其余用户的 initial 副本：把停用状态挂到官方动作上
        INSERT INTO public.training_library_user_state (user_id, item_id, enabled, favorited)
        SELECT t.owner_user_id, c.id, false, false
          FROM public.training_library t
          JOIN public.training_library c
            ON c.name = t.name AND c.source = 'official' AND c.owner_user_id IS NULL
         WHERE t.source = 'initial'
           AND t.owner_user_id IS NOT NULL
           AND t.enabled = false
        ON CONFLICT (user_id, item_id) DO NOTHING;

        -- 2.3 删除重复的 initial 副本
        DELETE FROM public.training_library t
         WHERE t.source = 'initial'
           AND t.owner_user_id IS NOT NULL;

        -- 2.4 用户自定义动作的停用状态
        INSERT INTO public.training_library_user_state (user_id, item_id, enabled, favorited)
        SELECT t.owner_user_id, t.id, false, false
          FROM public.training_library t
         WHERE t.owner_user_id IS NOT NULL
           AND t.source <> 'initial'
           AND t.enabled = false
        ON CONFLICT (user_id, item_id) DO NOTHING;

        -- 2.5 enabled 列改由 training_library_user_state 维护
        ALTER TABLE public.training_library DROP COLUMN enabled;
    END IF;
END $$;

-- 3) 约束与索引：去掉旧的 (user_id, name) 唯一约束，改为官方动作 / 用户自定义动作各自部分唯一
ALTER TABLE public.training_library DROP CONSTRAINT IF EXISTS uq_training_library_user_name;
DROP INDEX IF EXISTS public.uq_training_library_user_name;
CREATE UNIQUE INDEX IF NOT EXISTS uq_training_library_official_name
    ON public.training_library (name) WHERE owner_user_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_training_library_owner_name
    ON public.training_library (owner_user_id, name) WHERE owner_user_id IS NOT NULL;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ix_training_library_user_part')
       AND NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ix_training_library_owner_part') THEN
        ALTER INDEX public.ix_training_library_user_part RENAME TO ix_training_library_owner_part;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS ix_training_library_owner_part
    ON public.training_library (owner_user_id, body_part);

-- 4) 注释
COMMENT ON TABLE public.training_library IS
    '健身动作库（owner_user_id 为空=官方动作，非空=用户自定义动作）';
COMMENT ON COLUMN public.training_library.owner_user_id IS
    '归属用户 FK；NULL=官方动作（全员可见，管理员维护），非空=用户自定义动作';
COMMENT ON COLUMN public.training_library.name IS
    '动作名称（官方动作内唯一 / 同一用户自定义动作内唯一）';
COMMENT ON COLUMN public.training_library.images IS
    '动作图片有序 key 数组（最多 6 张，形如 exercises/<32位hex>.webp，对应 /media/<key>）';
COMMENT ON COLUMN public.training_library.source IS
    '来源：official 官方动作 / user 页面新建 / ai 助手新建';