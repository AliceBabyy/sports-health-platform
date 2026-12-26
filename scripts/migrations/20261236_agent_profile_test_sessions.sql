-- 20261236 健康档案专项测试会话：会话表增加来源与专项绑定，普通 AI 会话不再承载健康档案测试
-- 说明：
--   1. source：chat=普通/角色会话（默认，AI 会话列表可见）；profile_test=健康档案专项测试页会话（不在 AI 会话列表展示）；
--   2. profile_skill_key：测试会话固定绑定的专项 skill_key；
--   3. profile_test_mode：create=首次测试填写（合并逻辑不变），retest=重新测试（保存时整体替换该专项旧档案）。

ALTER TABLE agent_conversations
  ADD COLUMN IF NOT EXISTS source VARCHAR(16) NOT NULL DEFAULT 'chat',
  ADD COLUMN IF NOT EXISTS profile_skill_key VARCHAR(48),
  ADD COLUMN IF NOT EXISTS profile_test_mode VARCHAR(16);

COMMENT ON COLUMN agent_conversations.source IS '会话来源：chat=普通/角色会话，profile_test=健康档案专项测试会话（不在 AI 会话列表展示）';
COMMENT ON COLUMN agent_conversations.profile_skill_key IS '档案测试会话绑定的专项 skill_key（仅 source=profile_test 有值）';
COMMENT ON COLUMN agent_conversations.profile_test_mode IS '档案测试模式：create=首次测试填写，retest=重新测试并整体替换旧档案（仅 source=profile_test 有值）';

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'ck_agent_conversations_source'
  ) THEN
    ALTER TABLE agent_conversations
      ADD CONSTRAINT ck_agent_conversations_source
      CHECK (source IN ('chat', 'profile_test'));
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'ck_agent_conversations_profile_test'
  ) THEN
    ALTER TABLE agent_conversations
      ADD CONSTRAINT ck_agent_conversations_profile_test
      CHECK (
        (source = 'chat' AND profile_skill_key IS NULL AND profile_test_mode IS NULL)
        OR (source = 'profile_test' AND profile_skill_key IS NOT NULL
            AND profile_test_mode IN ('create', 'retest'))
      );
  END IF;
END $$;