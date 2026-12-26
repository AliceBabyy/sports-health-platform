-- 手机端状态快捷入口（食欲 / 心情 / 肌肉疼痛）当天未填未点开提示：
-- 点开弹窗即写入一行（按 user_id + type + date 唯一），不存放业务评分内容。
CREATE TABLE IF NOT EXISTS public.state_quick_view (
    id          serial       PRIMARY KEY,
    user_id     integer      NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    type        varchar(16)  NOT NULL,
    date        date         NOT NULL,
    viewed_at   timestamp    NOT NULL DEFAULT now(),
    CONSTRAINT uq_state_quick_view_user_type_date UNIQUE (user_id, type, date)
);

CREATE INDEX IF NOT EXISTS ix_state_quick_view_user_id ON public.state_quick_view (user_id);
CREATE INDEX IF NOT EXISTS ix_state_quick_view_user_date ON public.state_quick_view (user_id, date);

COMMENT ON TABLE public.state_quick_view IS '状态快捷记录入口查看记录（点开即视为已查看，不再提示当天未记录）';
COMMENT ON COLUMN public.state_quick_view.id IS '主键';
COMMENT ON COLUMN public.state_quick_view.user_id IS '用户 FK，删除账号时级联删除';
COMMENT ON COLUMN public.state_quick_view.type IS '快捷记录类型：appetite 食欲 / mood 心情 / myalgia 肌肉疼痛';
COMMENT ON COLUMN public.state_quick_view.date IS '查看日期（按天，仅当天有效）';
COMMENT ON COLUMN public.state_quick_view.viewed_at IS '最近点开快捷记录弹窗时间';