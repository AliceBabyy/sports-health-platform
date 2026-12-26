-- 每日建议未读标识：记录用户最近查看时间；新生成建议时置空，打开每日建议后写入
ALTER TABLE public.daily_advice
    ADD COLUMN IF NOT EXISTS viewed_at timestamp NULL;

COMMENT ON COLUMN public.daily_advice.viewed_at IS '用户最近查看时间；新生成建议时清空，未查看新的 ready 建议时页面显示未读标识';