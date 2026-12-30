"""全局配置：从 .env 读取（pydantic-settings）。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # AI 模型、来源、路由与密钥统一存数据库三表，不再从 .env 读取；
    # .env 只保留数据库、SECRET_KEY、导入限制、自动任务与联网搜索等运行配置。
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = (
        "postgresql+psycopg2://postgres:123456@127.0.0.1:5432/sports-health-platform"
    )
    secret_key: str = "dev-secret-key-change-me"
    host: str = "0.0.0.0"
    port: int = 8010
    session_cookie_secure: bool = False
    session_cookie_name: str = "sh_session"
    # AI 导入的图片数量、大小与文字长度限制属于运行时保护，不是模型配置
    ai_import_max_images: int = 3
    ai_import_max_image_bytes: int = 2 * 1024 * 1024
    ai_import_max_prompt_chars: int = 2000
    # 统一文件模块（/file）：本地存储目录（相对路径以项目根为基准，容器内为 /app/uploads）与单张上传上限
    upload_dir: str = "uploads"
    file_upload_max_bytes: int = 5 * 1024 * 1024
    # 公共媒体目录（官方动作库图片等全局共享资源）：相对路径以项目根为基准，容器内为 /app/media
    media_dir: str = "media"
    # AI Agent（V2.2 基础问答）：流式 SSE、上下文 token 预算、checkpointer 独立 schema
    agent_stream_enabled: bool = True
    agent_context_token_budget: int = 12000
    agent_checkpointer_schema: str = "langgraph"
    agent_max_input_chars: int = 2000
    # 会话单条消息最多附带的图片张数（图片先经 /file/upload 以 purpose=chat_image 落盘，消息只存 file_id）
    agent_max_images: int = 3
    agent_pool_min_size: int = 1
    agent_pool_max_size: int = 10
    # 多角色（V2.4）：用户私有角色配额与人设提示词长度上限
    agent_persona_max_per_user: int = 10
    agent_persona_max_chars: int = 3000
    # 技能知识库（app/ai/skills/<包>/references/）检索：开关、条数、进入上下文的字数上限
    # 技能调用时服务端会自动带一次检索，默认条数与字数额度按“够答一题”收紧
    skill_rag_enabled: bool = True
    skill_rag_default_limit: int = 3
    skill_rag_max_limit: int = 10
    skill_rag_max_chars: int = 2500
    # 同一技能 + 同一问法的检索结果短时缓存（秒）；0 表示关闭缓存
    skill_rag_cache_ttl_seconds: int = 300
    skill_rag_cache_size: int = 128
    # 内置知识库（/system/knowledge）：检索默认条数、上下文预算、缓存与总开关
    knowledge_rag_enabled: bool = True
    knowledge_rag_default_limit: int = 4
    knowledge_rag_max_limit: int = 10
    knowledge_rag_max_chars: int = 2500
    knowledge_rag_cache_ttl_seconds: int = 300
    knowledge_rag_cache_size: int = 128
    # AI 运动报告：自动触发由应用内调度器完成（见下方 scheduler_*）
    report_auto_enabled: bool = True
    report_max_attempts: int = 3
    # 侧栏每日训练建议（V2.8）：00:01 生成当天一份；启动后补跑当天缺失的行
    advice_auto_enabled: bool = True
    advice_max_attempts: int = 3
    # 启动补跑延迟秒数；0 表示不补跑（错过仍可手动刷新）
    advice_startup_catchup_seconds: int = 60
    # 昨日饮食报告（AI）：每天 01:00 为昨天有饮食记录的启用账号生成一份
    diet_report_auto_enabled: bool = True
    diet_report_max_attempts: int = 3
    # 启动补跑延迟秒数；0 表示不补跑（错过仍可在报告页手动重新生成）
    diet_report_startup_catchup_seconds: int = 60
    # 角色与管理员区（2026-11-19）：`/system` 与 `/api/system` 仅管理员可访问；
    # 无管理员时启动自动提升 user_id 最小的启用账号，配置项可按登录名追加指定管理员（逗号分隔）
    admin_usernames: str = ""
    # 联网搜索（V2.13，2026-11-24）：Tavily 检索外部网页；
    # 默认关闭，只对会话页输入框打开「联网」开关的那一轮生效
    web_search_enabled: bool = True
    tavily_api_key: str = ""
    tavily_search_url: str = "https://api.tavily.com/search"
    web_search_timeout_seconds: float = 15.0
    web_search_max_results: int = 5
    web_search_snippet_chars: int = 1200
    # 随记语义检索（V2.27，2026-12-03）：保存后异步算向量，AI 取数做关键词 + 向量混合召回；
    # 关掉后只走关键词检索，已有向量保留不删
    notes_embedding_enabled: bool = True
    # 应用内定时任务（2026-11-17）：APScheduler 后台线程 + scheduled_jobs 表
    scheduler_enabled: bool = True
    scheduler_timezone: str = "Asia/Shanghai"
    # 错过宽限：超过该秒数仍未执行则跳过并记 skipped，由页面手动补跑
    scheduler_misfire_grace_seconds: int = 300


settings = Settings()
