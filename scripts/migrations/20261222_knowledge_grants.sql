-- 2026-12-22 内置知识库角色授权列（knowledge_grants）：角色与通用对话配置
-- 幂等 DDL：只加列与 COMMENT；tool_grants 白名单补充由 scripts/migrate_agent_knowledge_tools.py 处理。
ALTER TABLE public.agent_personas
    ADD COLUMN IF NOT EXISTS knowledge_grants jsonb;

ALTER TABLE public.agent_chat_defaults
    ADD COLUMN IF NOT EXISTS knowledge_grants jsonb;

COMMENT ON COLUMN public.agent_personas.knowledge_grants IS
    '角色可用内置知识库白名单 JSON 数组（kb_key）；NULL=全部启用知识库，空数组=不使用知识库';
COMMENT ON COLUMN public.agent_chat_defaults.knowledge_grants IS
    '普通会话可用内置知识库白名单 JSON 数组（kb_key）；NULL=全部启用知识库，空数组=不使用知识库';