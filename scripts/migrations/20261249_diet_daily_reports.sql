-- 昨日饮食报告（AI）：报告主表 + 饮食记录微量营养快照列
-- 幂等：可重复执行；所有新表/新列附 COMMENT。

CREATE TABLE IF NOT EXISTS diet_daily_reports (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    report_date DATE NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'generating',
    content JSONB,
    facts JSONB NOT NULL DEFAULT '{}'::jsonb,
    data_hash VARCHAR(64) NOT NULL DEFAULT '',
    model_name VARCHAR(64),
    prompt_version VARCHAR(48),
    generation_ms INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    error_code VARCHAR(48),
    error_message VARCHAR(500),
    generated_at TIMESTAMPTZ,
    viewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_diet_daily_reports_user_date UNIQUE (user_id, report_date),
    CONSTRAINT ck_diet_daily_reports_status CHECK (status IN ('generating', 'ready', 'failed'))
);

COMMENT ON TABLE diet_daily_reports IS '昨日饮食报告（AI；一天一条，事实快照 + 结构化报告）';
COMMENT ON COLUMN diet_daily_reports.id IS '主键';
COMMENT ON COLUMN diet_daily_reports.user_id IS '用户 FK，删除账号时级联删除';
COMMENT ON COLUMN diet_daily_reports.report_date IS '被分析的饮食日（通常为生成日的昨天）';
COMMENT ON COLUMN diet_daily_reports.status IS '状态：generating / ready / failed';
COMMENT ON COLUMN diet_daily_reports.content IS '清洗后的结构化报告 JSON（summary / macro / groups / highlights / suggestions / caveats）';
COMMENT ON COLUMN diet_daily_reports.facts IS '生成时的确定性事实快照（目标、摄入、餐次明细、补剂、食物库核算微量池、参考值）';
COMMENT ON COLUMN diet_daily_reports.data_hash IS 'facts 的 SHA-256，用于幂等与陈旧检测';
COMMENT ON COLUMN diet_daily_reports.model_name IS '生成所用模型别名';
COMMENT ON COLUMN diet_daily_reports.prompt_version IS '提示词版本 ID（如 diet_daily_report.v1）';
COMMENT ON COLUMN diet_daily_reports.generation_ms IS '模型耗时 ms';
COMMENT ON COLUMN diet_daily_reports.attempts IS '生成尝试次数（失败重试上限用）';
COMMENT ON COLUMN diet_daily_reports.error_code IS '失败错误码';
COMMENT ON COLUMN diet_daily_reports.error_message IS '失败信息';
COMMENT ON COLUMN diet_daily_reports.generated_at IS '生成完成时间';
COMMENT ON COLUMN diet_daily_reports.viewed_at IS '用户最近查看时间；新生成时清空，未查看新报告时页面显示未读标识';
COMMENT ON COLUMN diet_daily_reports.created_at IS '创建时间';
COMMENT ON COLUMN diet_daily_reports.updated_at IS '更新时间（ORM onupdate 自动刷新；也用于判断 generating 是否卡死）';

CREATE INDEX IF NOT EXISTS ix_diet_daily_reports_user_date
    ON diet_daily_reports (user_id, report_date);

ALTER TABLE diet_records
    ADD COLUMN IF NOT EXISTS extra_nutrients JSONB NOT NULL DEFAULT '{}'::jsonb;

COMMENT ON COLUMN diet_records.extra_nutrients IS '本次摄入的其余营养成分快照（食物库 extra_nutrients 按食用量折算）jsonb';
-- 昨日饮食报告（AI）：为新功能键 diet.daily_report 建一条默认路由，沿用 import.text 的模型别名与覆盖参数；幂等。
-- 若生产库没有 import.text 路由或想换模型，请在 /system/ai 手动为该功能键配置。
INSERT INTO ai_feature_routes (feature_key, model_alias, timeout_seconds, params_override, enabled, remark)
SELECT 'diet.daily_report', r.model_alias, 30, r.params_override, true, '昨日饮食报告（默认沿用 import.text 路由）'
FROM ai_feature_routes r
WHERE r.feature_key = 'import.text'
ON CONFLICT (feature_key) DO NOTHING;

COMMENT ON COLUMN ai_feature_routes.feature_key IS '功能键（唯一），取值由代码常量固定：agent.chat / agent.skill_parse / import.text / import.vision / report.weekly / report.monthly / advice.daily / diet.food_ai / diet.goal_pal / diet.daily_report / embed.notes / embed.note_chunks';
