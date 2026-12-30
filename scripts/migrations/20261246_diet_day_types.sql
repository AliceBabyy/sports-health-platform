-- 饮食目标设定：训练日 / 休息日改为按日期记录当天生效标准；diet_goals.day_type 保留为未指定日期时的默认值
-- 幂等：CREATE TABLE IF NOT EXISTS / COMMENT ON

CREATE TABLE IF NOT EXISTS diet_day_types (
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_date date NOT NULL,
    day_type varchar(8) NOT NULL DEFAULT 'rest',
    updated_at timestamp NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, target_date),
    CONSTRAINT ck_diet_day_types_day_type CHECK (day_type IN ('training', 'rest'))
);

COMMENT ON TABLE diet_day_types IS '饮食每日生效标准（按日期覆盖默认标准）';
COMMENT ON COLUMN diet_day_types.user_id IS '用户 PK/FK';
COMMENT ON COLUMN diet_day_types.target_date IS '日期';
COMMENT ON COLUMN diet_day_types.day_type IS '当天生效标准：training 训练日 / rest 休息日';
COMMENT ON COLUMN diet_day_types.updated_at IS '更新时间';

COMMENT ON TABLE diet_goals IS '饮食目标设定';
COMMENT ON COLUMN diet_goals.day_type IS '默认生效标准：training 训练日 / rest 休息日（未单独指定日期的默认值）';
COMMENT ON COLUMN diet_goals.goal_subtype IS '推荐目标档位：mild_lose/standard_lose/maintain/gain';
COMMENT ON COLUMN diet_goals.meta IS '推荐快照（BMR/TDEE/统计/兜底标记等）';