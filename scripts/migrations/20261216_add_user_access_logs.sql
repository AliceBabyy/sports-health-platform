-- 2026-12-16 用户访问/登录痕迹表（系统设置 → 用户管理详情页展示）
-- 幂等 DDL：可重复执行；不修改既有表与数据。
CREATE TABLE IF NOT EXISTS public.user_access_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    action VARCHAR(16) NOT NULL,
    method VARCHAR(8) NOT NULL DEFAULT 'GET',
    path VARCHAR(255) NOT NULL DEFAULT '',
    query VARCHAR(255),
    status_code INTEGER,
    ip VARCHAR(64),
    user_agent VARCHAR(300),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_user_access_logs_user_created
    ON public.user_access_logs (user_id, created_at);

CREATE INDEX IF NOT EXISTS ix_user_access_logs_created
    ON public.user_access_logs (created_at);

COMMENT ON TABLE public.user_access_logs IS '用户访问/登录痕迹（登录、失败登录、登出与页面访问）';
COMMENT ON COLUMN public.user_access_logs.id IS '主键';
COMMENT ON COLUMN public.user_access_logs.user_id IS '用户 FK，删除账号时级联删除';
COMMENT ON COLUMN public.user_access_logs.action IS '动作：login 登录成功 / login_failed 登录失败 / logout 登出 / page 页面访问';
COMMENT ON COLUMN public.user_access_logs.method IS 'HTTP 方法';
COMMENT ON COLUMN public.user_access_logs.path IS '请求路径';
COMMENT ON COLUMN public.user_access_logs.query IS '查询字符串（可空，截断 255）';
COMMENT ON COLUMN public.user_access_logs.status_code IS '响应状态码（登录失败记 401）';
COMMENT ON COLUMN public.user_access_logs.ip IS '客户端 IP（取 X-Forwarded-For 首个）';
COMMENT ON COLUMN public.user_access_logs.user_agent IS 'User-Agent（截断 300）';
COMMENT ON COLUMN public.user_access_logs.created_at IS '发生时间';