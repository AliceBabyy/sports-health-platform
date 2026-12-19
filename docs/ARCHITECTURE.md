# 体序 BODY ALMANAC · 架构说明

## 文档范围

本文档描述当前已实现的系统宏观架构、技术栈、业务模块、共同契约、数据层、目录结构和运维方式。AI 的详细架构、功能清单、工具注册和开发契约见 [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md)；前端规范见 [FRONTEND_GUIDELINES.md](FRONTEND_GUIDELINES.md)；运动模块规范见 [SPORT_MODULE_GUIDELINES.md](SPORT_MODULE_GUIDELINES.md)。业务字段和数据库明细见《数据库建表设计.md》，AI 版本规划和未实现设想见 [AIplan.md](AIplan.md)。

## AI 子模块概述

项目 AI 能力由模型注册与调用、提示词管理、结构化 AI 导入、AI Agent 会话、只读数据工具、按轮开启的联网搜索、受控写工具（健身计划新建/修改/删除、健身记录修改、游泳计划修改、运动记录导入、随记新建、随记元数据修改与正文局部写、健康档案）、对话中途提问和技能系统组成。相关能力位于 `app/ai/`、`app/modules/electronic_trainer/` 和 `app/modules/agent/`，使用独立的 AI 运行时与 LangGraph checkpointer；详细实现见 [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md)。AI 功能不改动既有业务表字段；Agent 消息由 `langgraph` schema 中的 checkpointer 表持久化，会话元数据由 `agent_conversations` 保存，技能定义与审计由 `agent_skills` / `agent_skill_versions` / `agent_skill_runs` 保存，多角色定义与版本由 `agent_personas` / `agent_persona_versions` 保存，普通会话的工具/技能范围由单行 `agent_chat_defaults` 保存。
## 1. 技术栈

- **后端**：FastAPI（SSR 单体）+ SQLAlchemy 2.0（Mapped 声明式）+ PostgreSQL；ORM 用 psycopg2，AI Agent checkpointer 用 psycopg3 异步 + LangGraph
- **前端**：Jinja2 服务端渲染 + 原生 JS；图表 ECharts 5.5.1（本地 vendor，无外网依赖）；彩带为自研轻量 confetti.js
- **认证**：服务端会话 Cookie（SessionMiddleware，SameSite=Lax，无 JWT）
- **配置**：pydantic-settings 读 `.env`；端口 8010（默认）

## 2. 整体架构：页面与 API 双轨

所有请求经 FastAPI 路由进入，按返回类型分两轨：

```
浏览器请求
  ├─ 页面轨  router_pages.py   GET /xxx      → Jinja2 渲染 HTML（未登录 303 /login）
  └─ API 轨  router_api.py     /api/xxx      → JSON（未登录 401）
               ↓
          service.py（业务规则、派生计算、口径校验）
               ↓
          models.py（SQLAlchemy ORM）→ PostgreSQL
```

- 页面轨负责 SSR 页面和表单提交；API 轨负责列表、增删改查、统计及导入导出。
- 每个业务模块同时提供 `router_pages` 和 `router_api` 两个 APIRouter，并由 `main.py` 统一注册。

## 3. 分层结构与目录职责

| 层 | 文件 | 职责 |
| --- | --- | --- |
| 入口/装配 | `main.py` | app 创建、SessionMiddleware、静态目录、异常注册、路由注册、`/` 重定向 |
| 配置 | `config.py` | Settings：数据库连接、密钥、端口、会话 Cookie 开关 |
| 数据库 | `database.py` | engine / SessionLocal / Base / `get_db` 请求级会话依赖 |
| 模型注册 | `models_registry.py` | 汇总 import 全部模型，供 `create_all` 建表 |
| 核心 | `app/core/` | security（bcrypt）、deps（登录门禁）、constants（口径常量）、exceptions、pagination、templating（页面公共上下文） |
| 业务模块 | `app/modules/*` | auth / body / training / swim / dance / cycle / profile / overview / state_record / notes / report / agent / system |
| 视图 | `app/templates/` `app/static/` | Jinja2 模板与 CSS/JS/vendor/img |

## 4. 业务模块职责

| 模块 | 数据表 | 核心能力 |
| --- | --- | --- |
| auth | users | 登录/注册/登出；会话读写；bcrypt 密码哈希 |
| body | 4 张身材表 | 4 组 upsert + 未填字段继承；BMI；五档趋势聚合；剪影标注；Excel 导入/导出 |
| training | training_records / training_records_items / training_notes | 训练计划/记录状态机；主表可填整条备注与热身动作 `warm_up`，动作明细（负荷可空，每个动作可带一句 `remark` 备注）；容量计算；复制到今日（保留备注、热身与动作备注）；心得；周视图常驻 + 选中日详情（ISO 周七日条带）；Excel/JSON/AI 导入（均支持热身动作与动作备注） |
| swim | swim_records / swim_notes | 游泳记录/计划两态；配速/划频派生；时长按分钟+秒录入、后端换算 duration_s；练习计划 `practice_plan`（可换行）；心得；周视图常驻 + 选中日详情（ISO 周七日条带）；Excel/JSON/AI 导入 |
| dance | dance_records / dance_notes | 舞蹈记录/计划两态；课程起止时间；心得；周视图常驻 + 选中日详情（ISO 周七日条带）；Excel/JSON 导入 |
| cycle | period_setting / period_records / period_logs | 周期参考值；月经记录增改删（起止日期）；每日疼痛（仅 recorded 经期可填并归属记录）+ 当日 note；周期日志分页与「全部记录」两段切换；按记录分段推算八阶段、双份激素文案、只延伸一段 + 逐日四档状态 |
| profile | users（复用）+ health_profile | 基本资料修改 + 修改密码；健康档案按 10 个专项 skill 分套，AI 单批 3~10 题（健身档案 6~10 题）并合并进当前套，页面手工至少 1 题且不设上限、一行一道题，页面固定可用专项卡（女性 10 个；男性与未填性别 9 个，不含生理期；未建立显示新增入口），点「新增/编辑」在弹窗中改题与回答，可逐题删除（删除后题号重排）或清空整套删除 |
| overview | 跨模块聚合（只读） | 健身/游泳/舞蹈 日/周/月聚合 + 单日详情 |
| state_record | state_appetite_record / state_myalgia_record / state_inflammation_record / state_mood_record / state_recovery_record | 食欲/肌肉疼痛/炎症/情绪/恢复按天记录；五表 CRUD + 跨表合并分页 + 当日聚合；月历复用周期阶段三档归并；跨表批量删除带类型定位；新增记录项流程见 [STATE_RECORD_GUIDELINES.md](STATE_RECORD_GUIDELINES.md) |
| notes | notes / notes_revisions / note_chunks | 随记：便签（sticky）+ 笔记（note）同表；便签墙就地编辑 / 过长收起 / 拖拽排序，笔记分页列表 + 详情 / 编辑弹窗（正文 Markdown，编辑器所见即所得，支持插入表格；详情可切块视图查看切块边界与 hash）；标题 > 摘要 > 正文优先级搜索；软删除；块级 RAG（切块 + 偏移 + sha256 + 块向量），AI 只读 `get_notes`（带 outline）/ `get_note_chunks`、新建 `create_note`、元数据写 `update_note`、正文局部写 `patch_note`（含块级 `replace_chunk` / `append_to_chunk`，改前快照落 `notes_revisions`）；对话「保存为笔记」 |
| report | reports | AI 运动周报/月报：/reports 单页周/月切换；事实层确定性计算（三运动 + 身材 + 状态 + 周期）→ 叙事层结构化输出 → 依据层；同周期快照复用、过期检测、软删除；空数据走规则文案不调模型；由 system/scheduler 子包按周一/每月 1 日 cron 触发 |
| daily_advice | daily_advice | 侧栏「今日训练建议」：/api/daily-advice 读取与重新生成；事实层确定性计算（基础信息 + 身材 + 昨日/近 7 天负荷 + 近 30 天运动类型与习惯 + 最近一次运动 + 状态含恢复 + 当天计划 + 女性周期）→ 硬约束由代码降档 → 模型只解释；先判断今天是否训练日、有计划以计划为主线，不默认每天健身；一天一条，00:01 由 system/scheduler 子包触发，启动补跑缺失行 |
| system | user_access_logs / scheduled_jobs / job_runs / agent_personas / agent_chat_defaults / agent_skills | 系统管理区：聚合页面前缀 `/system` 与 API 前缀 `/api/system`，**仅管理员可访问**（AdminGateMiddleware 按前缀拦截），子模块以相对前缀 router 挂入；当前含 `users/`（用户管理：全量用户列表筛选分页、新建、编辑资料/角色/状态、启停、重置密码、彻底删除、用户详情；保护当前登录管理员与至少一个启用管理员；`user_access_logs` 记录登录成功/失败登录/登出/已登录页面访问，供详情页访问痕迹与活动时间线展示）、`scheduler/`（定时任务）、`personas/`（内置角色 CRUD + 任意工具/技能勾选 + 通用对话配置）与 `skills/`（平台内置技能管理：代码技能元数据可编辑+启停、定义只读，提示词与声明式技能 CRUD/版本/校验/试运行/运行记录），页面 `/system/users-management`、`/system/users-management/{id}`、`/system/scheduler`、`/system/personas`、`/system/skills`、`/system/ai` |
| agent | agent_conversations / agent_personas / agent_persona_versions / agent_skills / agent_skill_versions / agent_skill_runs | LangGraph 多会话/多轮问答；工具循环（agent ⇄ ToolNode）；10 个只读工具覆盖身材/状态记录/健身/游泳/舞蹈/生理周期/个人资料/随记/随记块，范围与条数按意图可选、不传即全量；平台代码/声明式/提示词技能（普通用户只读） + 用户私有提示词技能；10 个健康档案专项技能与保存工具、`custom_fitness_plan` 等均对所有角色开放，管理员可为任意角色自由勾选；生理周期数据工具、生理期档案专项与声明式 `cycle_records` 数据源只对女性账号开放（统一按 `gender == 女` 白名单，男性与未填性别调工具 403、专项技能 403、斜杠建议与技能列表不展示）；`custom_fitness_plan` 定制健身计划技能读取档案与运动数据，确认后保存健身计划（日期可指定，默认今天）；游泳计划修改走 `update_swim_plans`，只改 planned；斜杠自然语言触发、参数解析与追问续接；按用户技能集与角色/通用对话授权装配图；多角色（营养师/电子私教/健身教练/健康档案测试内置 + 用户自定义提示词角色，角色会话创建时固定版本、不可切换，角色定义只提供提示词；工具/技能默认全部开放，管理员可写显式白名单；普通会话范围由单行 `agent_chat_defaults` 统一管理，不是角色）；SSE 流式（含工具/技能/思考事件）；会话 CRUD/置顶/归属隔离；用户角色删除确认后可级联删除该角色全部会话与 checkpointer 线程；模型下拉；最近一轮可重新生成并覆盖；生成中途可停止并保留半截回答，停止后可「继续」续写或重新生成；按轮开启的 Tavily 联网搜索（默认关闭，未开启时不装配 `web_search`）；硬删除 |

## 5. 认证与会话机制

- `SessionMiddleware`：Cookie `sh_session`，`SameSite=Lax`（防 CSRF），`Secure` 由 `.env` 的 `SESSION_COOKIE_SECURE` 控制。
- `app/core/deps.py::get_current_user` 是业务路由统一门禁：无会话或用户不存在时，页面轨抛 `RedirectRequest`（303 → /login），API 轨抛 `AppError(401)`。
- **角色与管理员区（2026-11-19）**：`users.role ∈ {管理员, 普通用户}`，注册默认普通用户。`app/core/access.py::AdminGateMiddleware` 按路径前缀 `("/system", "/api/system")` 统一拦截（含该前缀下全部现有与新增路由）：未登录页面 303 → `/login`、API 401；停用账号按未登录处理并清会话；已登录非管理员页面渲染 `error.html` 403、API 返回 `{"code":"FORBIDDEN","error":...}` 403。
- **中间件顺序**：`SessionMiddleware` 必须在外层（`AdminGateMiddleware` 与 `AccessLogMiddleware` 先 `add_middleware`，执行顺序为 Session → AccessLog → AdminGate → 路由），否则管理员门禁与访问日志读不到已解析的会话；门禁与日志中间件内不能抛 `AppError`，需直接构造响应或吞掉异常（全局异常处理器包不到中间件）。
- **访问痕迹（2026-12-16）**：`app/modules/system/users/access_log.py` 提供 `record_access(...)` 与 `AccessLogMiddleware(session_factory=SessionLocal)`，写表 `user_access_logs`（`user_id, action, method, path, query, status_code, ip, user_agent, created_at`）。登录成功写 `login`、登录失败且用户名存在写 `login_failed`、`/logout` 写 `logout`（均在 `app/modules/auth/router_pages.py`）；`AccessLogMiddleware` 只记录已登录用户的 GET 页面访问（`page`），跳过 `/api`、`/static`、`/login`、`/logout`、`/register`、`/manifest.webmanifest`、`/sw.js`、`/favicon.ico`。IP 取 `X-Forwarded-For` 首个地址或 `request.client.host`，`user_agent` 截断 300、`query` 截断 255；写入失败只记应用日志，不影响业务请求与响应。历史访问无法回溯，只展示上线后记录。
- **管理员产生**：`scripts/migrate_role.py` 在库中无管理员时把启用账号中 `id` 最小者提升为管理员；应用启动时 `app/modules/auth/admin.py::ensure_admin_accounts` 幂等兜底（只升不降），`.env` 的 `ADMIN_USERNAMES`（逗号分隔登录名）可指定追加管理员。
- **单路由管理员依赖**：`app/core/deps.py::get_admin_user` 供前缀之外仍需要管理员权限的个别路由使用；`/system` 与 `/api/system` 本身由中间件兜底，不重复挂依赖。
- 侧栏「系统设置」分组仅管理员可见（`app/core/templating.py` 注入 `is_admin` 并过滤导航），属展示层处理，安全边界只认中间件。
- 三运动主表 `user_id` 为指向 users 的数据库外键；所有业务查询仍按登录用户过滤。

## 6. 异常体系（app/core/exceptions.py）

- `AppError(status, message)`：API 轨返回包含 `code`、`error` 的 JSON；页面轨渲染 `error.html`。
- `RedirectRequest(url)`：页面轨内部 303 重定向（如未登录跳登录页）。

## 7. 数据层设计与统一契约

- 全库 **36 张业务表**（详见《数据库建表设计.md》），DDL 见 `scripts/schema.sql`，幂等迁移脚本见 `scripts/migrate_*.py`；另有调度表 `scheduled_jobs` / `job_runs` 与 `langgraph` schema 4 张 checkpointer 框架表（后者由应用 setup 管理），合计 42 张表。技能三表与角色两表为 V2.4 新增；报告表 `reports` 为 V2.5 新增；建议表 `daily_advice` 为 V2.8 新增；档案表 `health_profile` 为健康档案新增，技能定义与运行审计不再塞进 checkpointer；随记表 `notes` 为 2026-12-01 新增，随记修改快照表 `notes_revisions` 与块表 `note_chunks` 为 2026-12-04 新增；AI 模型配置三表（`ai_providers` / `ai_models` / `ai_feature_routes`）为 2026-11-27 新增，2026-11-28 接入运行时与管理页，2026-11-30 起运行时不读 `.env` 模型配置：模型解析按「功能键 → 别名 → 来源」读库，7 个功能点各配一个模型，可配多个来源与各自地址/密钥；缺路由或别名未登记直接报错。
- **中文注释元数据**：全量建表脚本在 `scripts/schema.sql` 中维护列注释；既有库由迁移脚本同步。
- **外键**：三运动主表与状态记录五表 `user_id` 引用 `users.id ON DELETE CASCADE`；动作与心得外键引用各自主表。其他业务表沿用原有归属策略。
- **派生值不落库**：BMI、配速、划频、趋势聚合、周期阶段、经期长度与周期长度均由 service 实时计算。
- **唯一约束支撑 upsert**：body 4 表按 `(user_id, record_date)` 唯一；`period_logs` 按 `(user_id, log_date)` 唯一；状态记录五表按 `(user_id, date)` 唯一（同类一天一行）。三运动同日可多条，按主表 id 定位。
- **统一两态**：健身/游泳/舞蹈均为 `status ∈ {planned, recorded}`；健身「完成训练」一键转 recorded；统计口径只计 recorded 行。
- **状态记录（非运动模块）**：`state_appetite_record` / `state_myalgia_record` / `state_inflammation_record` / `state_mood_record` / `state_recovery_record` 五表共用 id/user_id/date/remark/时间字段，不套统一运动契约（无计划态、起止时间、时长、心率、热量）。评级按记录项区分：食欲为 `level`（varchar(16)，五档单选：`none` 无食欲 / `low` 食欲冷淡 / `normal` 食欲正常 / `slightly_high` 食欲略高 / `high` 食欲亢奋，可空，CHECK `ck_state_appetite_level`，食欲表已无 `star`）；肌肉疼痛、炎症、恢复为 `star`（0~5 可空；0=最低分，null=未评）；情绪为 `state`（jsonb，四象限多选：`positive_high` 积极高唤醒 / `positive_low` 积极低唤醒 / `negative_high` 消极高唤醒 / `negative_low` 消极低唤醒，可空），情绪表已无 `star`。类型键、中文标签、模型映射集中在 `models.py` 的 `STATE_TYPES` / `STATE_TYPE_LABELS` / `STATE_MODELS`；食欲字典为 `APPETITE_LEVELS` / `APPETITE_LEVEL_KEYS`，情绪字典与「消极项」判定同源为 `MOOD_STATES` / `MOOD_STATE_HINTS` / `NEGATIVE_MOOD_STATES`，消费方不得另写键数组。页面通过 `state_types` / `state_type_labels` / `mood_states` / `appetite_levels` 注入模板，前端不再另写类型数组。跨表列表在 service 内存合并分页；月历阶段复用 `cycle.service.calendar_month` 推算结果并归并经期/卵泡期·排卵期/黄体三档，非女性账号或无周期记录时阶段置空；月历响应带 `cycle_enabled`（仅女性为 true），页面说明中的周期措辞与阶段图例按它显示。接口前缀 `/api/state-record`：列表（分页 + type 筛选）、`/daily`、`/calendar`、新建、按 id 编辑（body 带 type）、`DELETE /{id}?type=`、`/batch-delete`（items 自带 type）；新增记录项不新增接口，流程见 [STATE_RECORD_GUIDELINES.md](STATE_RECORD_GUIDELINES.md)。
- **账号状态与注销**：`users.status ∈ {启用, 停用}`，注册默认启用；登录和请求门禁拦截停用账号。`DELETE /api/profile/account` 要求当前密码，`retain` 停用并清会话，`purge` 在事务中删除用户及全部关联数据后清会话。停用账号通过注册页显式选择恢复、验证原密码后复用原 user_id。角色见第 5 节（管理员 / 普通用户，仅管理员可进 `/system` 与 `/api/system`）；仍无管理员重置他人密码或恢复停用账号的接口，管理员账号由迁移与启动保障产生。
- **随记（notes，2026-12-01）**：单表 `notes`，`note_type ∈ {sticky, note}`，便签与笔记共用字段 `id / user_id / title / summary / content / color / pinned / sort / embedding / embedding_model / embedding_at / deleted_at / created_at / updated_at`。`content` 统一存 Markdown 源码（编辑器产出 HTML，由 `static/js/markdown.js` 序列化）；`summary` 只给笔记用、用户手填可空；便签标题可空、正文必填，笔记标题必填；`color` 只给便签（`paper` 纸白 / `butter` 奶油黄 / `mint` 薄荷绿 / `sky` 雾霾蓝 / `blossom` 樱粉 / `lilac` 香芋紫 / `peach` 蜜桃橙），笔记恒为 `paper`，页面把色值映射成 `is-color-*` 浅底；`pinned` 只影响展示优先级，不改变归属与状态。排序规则：`pinned DESC` → `sort` 升序（`NULL` 排最后）→ `updated_at` 倒序 → `id` 倒序；新便签自动取当前最大 `sort + 1`，拖拽重排后按 `1..N` 落库；笔记的 `sort` 在编辑弹窗手填、可留空，留空即落到时间排序。搜索 `q` 按「标题 > 摘要 > 正文」的命中优先级用 `CASE` 参与排序，并用 `LIKE` 转义 `%` `_`；正文后续上量可加 `pg_trgm` GIN 索引。删除只写 `deleted_at`（软删），分页 count、`get_notes` 与便签重排都必须带 `deleted_at IS NULL`；页面暂不提供回收站入口。接口前缀 `/api/notes`：便签列表、拖拽排序、笔记分页、详情、新建、编辑（含置顶切换）、删除。AI 侧：只读工具 `get_notes` 复用同一搜索与排序口径，按单条 1500 字、整次 12000 字预算截断；2026-12-03 起加了语义召回——`notes.embedding vector(1024)`（pgvector + HNSW 余弦索引）存标题/摘要/正文的向量，保存后异步算、历史数据用 `scripts/backfill_notes_embedding.py` 回填；检索顺序为关键词优先：关键词命中够 `limit` 时不再调向量接口，命中为空或不够时才用向量补差额并排在关键词之后，返回 `matched_by`，向量不可用自动退回关键词，页面搜索仍是纯关键词。写侧拆成三个受控工具：`create_note` 从无到有保存（`note_type` 区分 note / sticky，笔记缺标题时取正文首个标题行或首行，便签可空标题、不可带摘要，复用 `service.create_note` 并自动切块 / 排队向量），`update_note` 只改元数据（标题 / 摘要 / 便签底色 / 置顶，不接受正文），`patch_note` 只做正文局部写（`append` / `insert_after_section` / `replace_section` / `replace_text`，标题与偏移由服务端在锁内重算），带 `expected_updated_at` 版本校验、改前写 `notes_revisions` 快照、无实际变化返回 `no_change`；这样即使 `get_notes` 的正文被截断，也不会整篇覆盖丢尾部。2026-12-04 再加块级 RAG：正文按 Markdown 标题切成 `note_chunks`（`ordinal / heading_path / start_offset / end_offset / text / text_hash`，单块目标 ≤800 字、块间不重叠、`text_hash=sha256(text)`，块内标题行保留，超长表格按行且首块保留表头、超长代码按完整行），写入时按 `text_hash` 增量重建并保留未变块的 `id / 向量`；`get_note_chunks` 支持按 `chunk_ids` 精确取块或按 `keyword` 先关键词后块向量召回，`get_notes` 每条附 `outline`；`patch_note` 的 `replace_chunk` / `append_to_chunk` 用 `chunk_id + expected_text_hash` 定位，块 hash 或偏移不符 409，块操作与文本操作不能混用；详情弹窗提供只读块视图（`GET /api/notes/{id}/chunks`）。整篇向量功能键 `embed.notes`、块向量 `embed.note_chunks`（未配置回落 `embed.notes`）。对话页「保存为笔记」按钮走 `POST /api/notes` 建 `note_type=note` 的笔记（标题取首个标题行或首行，摘要取正文前 80 字，均可后改）。
- **健康档案（profile）**：`health_profile` 是单表行式存储，`id` 为主键、`user_id` 普通外键 + `(user_id, skill_key, set_generated_at)` 索引，每行是一套专项问题中的一道题。专项固定为 10 个：测试-目标档案、测试-饮食档案、测试-运动档案、测试-健身档案、测试-睡眠档案、测试-生活方式、测试-生理期档案、测试-形体矫正、测试-伤病档案、测试-档案补充，元数据与允许 aspect 集中在 `app/modules/profile/aspect_skills.py`。题目不是固定注册表：每个专项由 AI 在 `app/ai/skills/<skill_key>/SKILL.md` 的专项指令约束下每次生成 3~10 题（健身档案 6~10 题），`set_id` 分组、`local_key` 为 `q1、q2...`；服务端只校验“题目属于该专项、同套题号唯一、至少 1 题有答案”，不限制具体问法，也不限制套内总题数。已有专项时保存层把本批题合并进当前套：标题相同覆盖旧题，新标题追加为 qN+1，保存后的总题数可超过 10；旧套不自动删除。页面、API 与 Agent 只展示每个专项最近一套；`get_profile_info` 返回女性 10 个、男性与未填性别 9 个专项（不含生理期）的最近一套与兼容保留历史（最多 3 套）。专项 `profile_cycle` 的 `female_only=True`：代码技能运行、保存与页面新增均要求 `gender == 女`，其他账号直接 403/400；`/api/profile/health-profile` 也不返回生理期套。保存工具 `save_health_profile_aspect` 由条件边进入 `finalize_profile_save` 固定结束，不自动开始下一个专项。10 个专项技能与保存工具默认对所有角色开放（V2.22 起取消“只给 `health_profile_test`”的硬边界），管理员可在任意角色中自由勾选；`NULL` 表示全量，显式白名单才裁剪。文本不做结构化解析：每日训练建议只把它作为模型参考（不参与 `hard_limits` 硬约束）。
- **时长存秒、距离存米**，界面按分钟/米展示，派生展示值实时换算。

## 8. 关键业务口径（常量集中在 app/core/constants.py）

- 身材：4 组（basic/goal/girth/target）映射 4 表；新增记录未填字段沿用该维度最近一次非空值；趋势五档（d30/month/d45/half_year/year）窗口与锚点见常量（`TREND_RANGES`、`TREND_DAYS_30`、`TREND_DAYS_45`）：d30=最近 30 天（含今天）逐日当日值、month=本月 1 号至今天逐日当日值、d45=最近 45 天（含今天）逐日当日值、half_year=每月 1/10/20 号 11 天窗口均值、year=每月 1/15 号 16 天窗口均值；无记录为 null。
- 周期分段（2026-11-12）：`period_records` 只存起止日期；经期长度 = 结束 − 开始 + 1（未填结束日为 null），周期长度 = 下一条开始 − 本条开始（无下一条为 null），两者仅展示、不落库。阶段以「段」为唯一单元：段内排卵日 = 段长 − 14（黄体固定 14 天）；经期后到排卵前第 4 天为卵泡期，排卵前 3 天为排卵前期，排卵日 1 天，排卵后 1~2 / 3~6 / 7~10 / 11~14 天依次为排卵后期 / 黄体前期 / 中期 / 后期。八阶段中文名由 `PHASE_LABELS` 单一维护，月历、侧栏、状态记录与报告统一引用。四档状态按阶段内日序判定（黄体中期前 2 天良好、余下一般；黄体后期前 2 天一般、余下休息；经期前 3 天休息、第 4 天一般、第 5 天起良好），疼痛 ≥2 覆盖为休息。
- 段长与预测：相邻首日间隔 < max(22, 参考周期 + 15) 拒绝保存；22~45 为真实段；46~90 判漏记，按参考周期等分补推（余数摊前几段）；>90 不补推并留白。只推最新记录后的当前段与一个预测段，再往后留白；逾期 7 天内仍标预测，超过转「未推算 + 建议补录」；0 条记录完全不推，1 条按参考值铺当前段 + 预测段。
- 阶段激素文案（2026-11-17）：`app/core/constants.py` 的 `PHASE_HORMONE` 为八阶段各备两份文案；阶段天数为 n 时，前 `floor(n/2)` 天用前段、剩余天数用后段（n=1 只用前段），由 `service.hormone_text_for` 按段内日序取用并随月历逐日返回 `hormone_text`。单份 ≤70 字，固定两句话各占一行：上行客观激素状态，下行对心情 / 食欲 / 运动表现的影响。详情页只保留「激素水平」，已移除「运动建议」；疼痛填写入口只在 recorded 经期（`period_state == recorded`）出现，推算经期与预测经期不展示入口。
- 周期日志（2026-11-17）：`period_logs` 按 `(user_id, log_date)` 一天一行；`pain_level` 可空且仅 recorded 经期可写，写入时同时归属 `period_id`（对应 `period_records.id`）；`note` 每天可写，数据来源与存储均为该表。非经期日写 note 时把 `pain_level` / `period_id` 置为 null；经期日写 note 保留已有疼痛并刷新归属。页面右侧详情下方新增「今日 note」小卡（固定今天，Ctrl/⌘+Enter 快捷保存）。
- 参考值与三态：`period_setting` 单行仅作参考值（周期 22~45 默认 28、经期 2~8 默认 5，且 经期 + 15 ≤ 周期），只服务当前段、预测段、补推段与未填结束日的记录，页面「周期参数」单独修改。period_state 三态：recorded（真实记录窗口）/ inferred（漏记补推段）/ predicted（未来段），月历以边框样式区分，详情注明推算来源。
- 周期颜色由 `app/static/css/tokens.css` 统一提供：月历单元格底色只按四档状态显示浅蓝绿、浅绿、浅黄、浅粉；移动端（≤640px）月历隐藏阶段/运动文字，改为日号 + 阶段色点（周期取 `--tag-dot`，状态记录取 `--ph-dot`）并保留图例，桌面仍显示两字状态名；周期静态资源带版本号以避免旧样式缓存。四档底色 2026-11-11 统一向白混合 50% 再浅一档（`--tag-*-bg`），对应圆点/文字深阶不变。
- 运动类型编码色同由 tokens.css 提供：`--ov-fit`（健身·灰）、`--ov-swim`（游泳·蓝）、`--ov-dance`（舞蹈·粉），日视图色条、图例圆点、汇总卡 chip 共用；chip 底色为 `--ov-fit-soft/--ov-swim-soft/--ov-dance-soft`（同基色独立透明度）。ECharts 读不到 CSS 变量，`app/static/js/overview.js` 的 `COLORS` 与 `body.js` 的图表配色一律通过 `App.cssVar('--令牌名')` 运行时读取，不再维护手工副本。
- 记录 / 计划态标记统一取 `--state-plan`（计划·蓝绿）与 `--state-record`（记录·深灰）：总览页列表圆点、chip 圆点，以及 `App.statusTag` 输出的「计划 / 记录」标签同一口径，不得各自取色。
- 字体与渲染：`base.css` 的 `html, body` 逐字照搬 GitHub 原栈（`-apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji"`）。原栈不含中文字体，中文与中文标点走浏览器默认兜底：本机默认中文即微软雅黑（实测与显式雅黑宽度仅差约 1.5%，肉眼无差），但若换到默认中文为宋体的环境会明显发灰变虚，届时须在 `sans-serif` 之前插入 `"PingFang SC", "Microsoft YaHei", "Noto Sans SC"`（通用族一出现，其后的字体即失效）。按钮/输入框显式 `font-family: inherit`；JSON 导入文本框保留等宽 `ui-monospace/monospace`（代码语义，不并入 UI 字体）。`html, body` 设置 `letter-spacing: .03em` 放宽字距（雅黑下中文偏挤显扁），局部需要更紧的文案可自行覆盖。同时不设置 `-webkit-font-smoothing: antialiased`：该值在 Windows 会关闭 ClearType 次像素抗锯齿，10~12px 小字会发虚。
- 配色规范：颜色唯一来源是 `app/static/css/tokens.css`。CSS 与 Jinja 模板一律用 `var(--令牌)`；**SVG 不能把 `var()` 写进 `fill` / `stroke` 属性**（presentation attribute 不解析变量），必须改写 `style="fill:var(--…)"`。JS / ECharts 用 `App.cssVar(name, fallback)`。
- 同值但语义不同、**禁止合并**的令牌对（合并会让两条业务线绑死）：`#6b7280` = 次要文字 / 记录态 / 健身编码；`#17b3a6` = 品牌强调 / 计划态；`rgba(23,179,166,.10)` = hover 浅底 / 计划标签底；`rgba(27,36,52,.08)` = 焦点环 / 轻投影；`rgba(107,114,128,.10)` = 中性标签底 / 健身 chip 底。要“当前同值、将来可分”，用 `var()` 别名而非删令牌。
- 总览：`/api/overview` 按 day/week/month 聚合，逐日 per-sport 计数 + 汇总卡 + 图表序列；健身时长优先 duration_s，缺失时按 recorded 的 end_time−start_time 推导，游泳/舞蹈= duration_s；热量按记录字段汇总。
- 运动模块周视图（2026-12-05，2026-12-05 日/周合并）：三个运动页固定为「周视图在上 + 选中日详情在下」。`date` 为选中日，页面始终展示该日所在 ISO 周（周一~周日）七日条带；点击任一天切换 `?date=` 并刷新下方日卡片，页头周步进 ±7 天且保留当前星期。`GET /api/{sport}/week?date=` 按七日逐日返回该运动全部计划/记录（完整对象，可直接编辑），`stats` 中 planned 只计数，minutes/kcal 只累计 recorded。周窗口与聚合集中在 `app/core/sport_week.py`（`week_bounds` / `build_week` / `page_period`），三模块只注入各自的序列化函数与时长、热量口径，禁止各写一套周聚合。
- AI 运动报告（2026-11-17）：周报=周一~周日（`monday_of`），月报=自然月 1 日~月末；未结束周期 `period_end` 仍存周日/月末，事实截至 `as_of=min(end,today)` 并标 `partial`，未来周期禁止生成；进行中周期的环比只取上期同期天数（标「较上期同期」），不与整期直接比较。统计只计 `recorded`，计划单独计数；不做「计划完成率」（planned→recorded 原地改状态、无溯源）。热量沿用总览口径只汇总游泳+舞蹈，健身热量单列。事实快照 `facts` 存 JSON，`data_hash` = facts（剔除 `as_of`/`partial`）的 SHA-256，用于同周期过期检测；`narrative` 为结构化叙事，`evidence` 只能引用 `facts.metrics` 中真实存在的键，服务端二次过滤。生成状态机 `generating → ready/failed`，唯一约束 `(user_id, period_type, period_start)` 兜底并发；删除为软删除（`status=deleted`），扫描任务跳过 deleted，避免把用户删掉的报告重新生成；若报告是在周期未结束时生成的（快照 `facts.partial=true`），周期结束后扫描会带 `force` 重写，避免月报停留在半程数据。空数据周期走 `mode=rule` 规则文案，不调用模型。周期分析仅对 `gender == 女` 且存在月经记录的账号生成，真实/推算/预测分开统计，预测段不得当事实；报告页判断依据中的「生理周期」块仅在 `facts.cycle` 存在时渲染，无周期数据不显示空块。自动生成由应用内调度器触发：`scheduled_jobs` 里 `report.weekly`（cron `0 8 * * mon`）生成上周周报、`report.monthly`（cron `0 8 1 * *`）生成上月月报，两者共用 `report.service.generate_due` 并靠 `ready`/软删除跳过保证幂等；错过执行窗口不补跑，用户在 `/system/scheduler` 页面手动执行或跑 `report.scan` 兜底。报告是非流式结构化调用，模型在整段 JSON 完成前不返回字节，长思考会顶满路由超时，因此种子在 `report.weekly` / `report.monthly` 路由写入 `params_override.extra_body.enable_thinking=false`（仅对 `qwen*` 生效，换厂商时可在 `/system/ai` 调整）；报告页 hero 只显示生成时间与操作，不展示模型名。
- 训练容量：Σ 重量 × 组数 × 每组个数首段数字（reps 为字符串，如 `"10+8+6"` 按 10 计），负荷任一为空跳过。
- 每日训练建议（2026-11-17，V2.8；2026-11-27 表达升级与健康档案接入；2026-12-02 按习惯与计划判断是否训练日）：一天一条，`UNIQUE (user_id, advice_date)`，不设软删除。事实层全部由代码算：基础信息（性别/年龄）、身材快照与近 30 天体重差、健康档案 10 个专项最近一套的已答 QA、昨日三运动、近 3/7 天负荷与近 7 天部位分布、近 30 天运动类型次数（`recent_load.window_30d`）与习惯统计（`recent_load.habit`：每周运动天数/条数、各类型天数与次数、常做类型、单次时长、一天一种/两种、力量与有氧是否同日、本周已练）、最近一次健身（`recent_load.last_fitness` 的日期/间隔/时长/容量/部位/动作数）、最近一次任意类型运动（`recent_load.last_session` 的类型/日期/间隔/时长/摘要）、最近 3 天已生成建议（`recent_advice`，用于换提示角度）、今天/昨天/近 3 天状态（含恢复）、当天计划、女性周期（仅 `gender != 男` 且有月经记录，真实/补推/预测分开标注）。只计 `recorded`，`planned` 只标计划。提示词先判断今天是不是训练日：`habit.day_hint` 按频率给出默认提示（rest / train / unknown），有计划时以计划为主线，没有计划且提示 rest 时不再安排正式训练，只允许轻活动或休息；提示 train 时按常做类型与单次时长安排，习惯一次一种或力量/有氧分日时不强行合并；频率只是取舍依据，不突破硬约束。硬约束（经期疼痛 ≥2、周期四档=休息/状态一般、炎症 ≥3/≥4、恢复 ≤1/=2、昨日容量 ≥8000 或时长 ≥120 分钟、昨日 ≥5000 或 ≥90 分钟、今日已练力量、情绪含消极高唤醒或消极低唤醒）由代码判定并作为上限；炎症 0~2（没有或很轻）不因炎症降档；单纯肌肉酸痛不触发硬约束，只用 `recent_load.recent_parts_2d` 做部位避让，由提示词解释为正常训练反应。模型输出后 `sanitize` 二次降档（强度 很低<低<中<高<很高、结论 休息<克制<适合但收敛<适合），保留前缀后的条件说明；休息时方向改恢复并清空部位、力量被禁时改为不排力量并清空部位、最近 2 天练过的部位从建议部位移除、部位去重≤2 个；正文整理为五句自然表达（今天练不练与强度 / 按计划或习惯的训练安排 / 最近一次运动播报 / 健康档案与状态提示 / 鼓励，服务端按 30/36/32/40/16 字上限收口，每行以「- 」开头、句末不带句号）。模型由 `advice.daily` 路由决定，一次 `invoke_structured`，不查库、不调工具、不写会话；无任何记录走 `mode=rule` 固定文案不调模型。`00:01` 由 `advice.daily` 生成，`ready` 即跳过；启动后按 `advice_startup_catchup_seconds` 补跑当天缺失行（直接调 service，不写 `job_runs`）。当天新建计划不自动重算，只有侧栏刷新按钮（`force`，60 秒冷却）；因此 00:01 后新增的计划要在生成前或刷新后才进入建议。要点正文并进 `.today-card`，占 `.d3` 与周期四档标签之间的位置，刷新图标在「今天」标题行右侧。
- 数值精度口径（2026-11-10 统一）：重量类字段 `weight_kg` / `target_weight_kg`（健身动作重量、身材体重/目标体重）统一 `numeric(10,2)`——任意数值、保留两位小数；Pydantic 不再设 `ge/le`，Excel/JSON 导入不做范围限值，前端 `step="0.01"` 且不设 `min`。仅组数保留 1~99 校验。

## 9. 导入导出

- **Excel**：body / training / swim / dance 均提供模板下载（`/template`）+ 导入（`/import`，openpyxl 解析、行级校验、错误明细回传）；body 另提供 `/export` 导出。Excel 列与校验规则集中在各模块 `excel_io.py`。
- **JSON**：training / swim / dance 提供 `/import-json`（字段校验、批量入库），逻辑在 `json_import.py`。
- **AI 导入**：三运动提供 `/ai-import`；具体输入约束、结构化校验、复用的落库链路和结果处理见 [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md)。
- 健身 Excel 新模板以 `(日期, 训练组编号)` 归属一条主表记录，组内各行是动作；不兼容旧模板。模板含「开始时间 / 结束时间」「平均心率 bpm / 最大心率 bpm / 热量 kcal」三列可选训练级字段，与备注同规则：同组多行取首个非空值；心率 1~300、热量 ≥0。JSON 导入的 plan 对象支持同名字段（`avg_heart_rate`/`max_heart_rate`/`calories`）。三处导入未填结束时间时 `end_time` 留空，不写当前时刻（2026-11-10）。
- 游泳时长与心率（2026-12-05）：页面、详情与全部记录只展示时长，不展示开始/结束时间；表单按「分钟 + 秒」录入，`duration_min` / `duration_sec` 经 `SwimRecordIn` 校验后由后端换算为 `duration_s` 整数秒落库，`duration_s` 不再由前端计算。Excel 新模板为「时长(分) / 时长(秒)」两列，JSON 接受 `duration_min` / `duration_sec`；旧模板的起止时间列、旧 JSON 的 `start_time` / `end_time` 以及数据库列保留兼容，只在未填时长时用于推导 `duration_s`，页面不再展示。游泳 `max_heart_rate`（最高心率）已贯通数据库 `swim_records.max_heart_rate`、接口、Excel/JSON/AI/Agent 导入、表单、全部记录、当日详情、查看详情与总览；`/stats` 返回记录态历史最高值并显示在游泳档案。

## 10. 前端组织

- 页面模板 `app/templates`：`base.html` 提供公共布局、`<body data-active>` 与 `#modalDetail` 详情弹窗，并在 `.app-shell` 内包含移动端底部导航 `layout/bottom_tabs.html`（今日/运动/记录/便签/我的 5 项，运动项点击弹出 `#sheetSport` 切换健身/游泳/舞蹈/周月报告）；`layout/sidebar.html` 为分组导航（身材数据 / 状态记录 / 运动训练·计划[健身/游泳/舞蹈/随记/报告] / 生理周期 / 个人信息 / 系统设置[用户管理/定时任务/内置角色/内置技能/AI 配置]，仅女性账号显示周期入口；状态记录对男女开放，不做男性重定向）。
- 移动端底部导航与弹窗（2026-12-19 V2.50）：≤768px 底部固定 5 项 Tab，`active` 键映射见 `FRONTEND_GUIDELINES.md`；`<html class="modal-open">` 时锁背景滚动，`<html class="kb-open">` 时底栏收起，AI 页（`data-active=agent_chat`）不显示底栏。所有 `.modal-mask > .modal` 在移动端以底部抽屉形态呈现（`common.js` 的 `openModal/closeModal` 维护 `modal-open`），列表类表格通过 `mobile-cards` 转为卡片，运动「全部记录」通过 `compact-*` 精简为关键列卡片。 **V2.51 修正**：以上所有规则仅在 ≤768px / ≤640px 生效，桌面端配色（`#fbfbfb` 背景）、圆角、字重、边框、侧栏导航 emoji、状态记录六列表格与便签图标均保持原样；`tokens.css` 仅新增移动端专用变量，不再修改桌面令牌；`html.modal-open` 滚动锁也只作用于移动端。
- `app/core/templating.py::render_page` 统一注入登录用户、导航高亮、面包屑、侧栏「今日」信息与常量；`today` 按请求取当天（`date.today()`），进程长跑跨天不会停留在启动日。侧栏「今日训练建议」以 `daily_advice` 轻量对象注入（一次索引查询，异常降级 `None` 不阻塞页面），卡片位于 `.today-card` 下方，收起侧栏时一并隐藏；`.sidebar-nav` 为 `flex:1 1 auto; min-height:0; overflow-y:auto`，避免小高度屏导航被卡片挤出。
- 静态资源 `app/static`：css（`tokens.css` 设计令牌、`base.css` 基础组件、`layout.css` 页面外壳与移动端外壳/底栏/底部抽屉/卡片化表格、`pages/*`，含三运动共用的 `pages/sport_week.css`）、js（common.js 共享弹窗/滚动锁/底栏开关与工具函数 + 三运动共用的 `sport_week.js` + 各模块页面脚本）、vendor（echarts）、img。
- 三运动页顶部都有新建计划、新增记录、Excel/JSON/AI 导入（AI 弹窗为第三个面板：文字 + 图片 + 识别结果）；主体第一块为周视图（ISO 周七日条带，常驻在上，2026-12-05 日/周合并），第二块为选中日详情，其后是档案、全部记录。周视图每条计划/记录独立 chip、点击打开原编辑弹窗；点击某天选中该日并高亮，下方日卡片切换为当天详情；每天「＋」按该日新建计划；`sport_week.js` / `sport_week.css` 为三模块共用。全部记录首列日期、次列类型、末列操作，含查看详情、编辑、删除及批量删除；健身全部记录列出类型/备注/时长/动作/容量（备注列 2026-11-10 由「训练内容」替换，训练内容仍在详情展示）。共用双栏使用可收缩网格列，宽表在卡片内部横向滚动；健身动作表和编辑动作区单独滚动。
- 身材页 `/body`：顶部 4 个分类添加入口、4 张基础指标卡（当前体重/身高/BMI/体脂率）与一排 6 张围度卡（胸围/臂围/腰围/臀围/大腿围/小腿围，取各维度最新值与较上次差值，有目标值时显示目标）；卡片分上下两部分——「趋势」卡内左右并列两张图（趋势折线绝对读数 + 相对变化率多指标对比），中间 1px 竖线分隔，区间五档控件放在卡头对两张图同时生效；下方「身材维度」剪影（380px）与「达成成就」等高，与趋势卡间距 30px；「全部记录」用分段控件在「基础数据 / 围度」两段切换，各段只读对应表（基础 `body_basic_records`、围度 `body_dimensions_records`）并各自独立分页，某日只记一组时另一段不出现该日期；基础段列为日期、身高、体重、体脂率、操作，围度段列为日期、臂围、胸围、腰围、臀围、大腿围、小腿围、操作，行内编辑/删除只作用于当前段所属表（`PUT/DELETE /api/body-metrics/{group}/{record_date}`）。当前段与页码写入 URL hash（`#basic/2`），保存或刷新后仍停在原段原页；宽表在卡片内横向滚动。相对变化率趋势把 8 个趋势指标归一化为「相对区间首个非空记录的变化率 %」后同轴叠加，可按需勾选任意多条（默认体重 + 腰围，可全不选），与左侧趋势折线共用同一档位、同批日期点，Y 轴对称包含 0 基线且最小可视范围 ±2%，只表达涨跌步调、不比较绝对数值。两张图共用卡头的前后翻页（`anchor` 为窗口末日，接口回传 `label`、`prev_anchor`、`next_anchor`），五档都可逐段回看历史、`next_anchor` 为空即最新窗口。页级脚本 `app/static/js/body.js`，样式 `css/pages/body.css`。
- 生理周期页 `/cycle`：左列月历 + 「全部记录」，右列当日详情（激素文案固定两行、疼痛仅 recorded 经期可填、周期概览）与「今日 note」小卡；「全部记录」用分段控件在月经记录 / 周期日志两段切换，均为表格 + 分页，日志行展示日期、疼痛、所属经期与 note，详情复用公共 `#modalDetail`。note 固定今天，读写 `period_logs.note`，非经期日保存时同时清空疼痛等级与 `period_id`。页级脚本 `app/static/js/cycle.js`，样式 `css/pages/cycle.css`。
- 状态记录页 `/state-record`：三卡片自上而下纵向堆叠（`three-row-stack`，内容随卡片宽度自适应铺满），依次为月历（仅女性显示阶段三档圆点，男性与未填性别不显示阶段说明与图例；有记录标记、翻月/选日联动）、「当日状态」五类块（食欲/肌肉疼痛/炎症/情绪/恢复，按 `STATE_TYPES` 顺序渲染，桌面双列每行 2 项、≤760px 单列）就地填写——食欲块为五档单选 chip（无食欲 / 食欲冷淡 / 食欲正常 / 食欲略高 / 食欲亢奋，再次点击已选项取消回到未评）+ 描述；肌肉疼痛、炎症、恢复块内联五星（含「0」最低分按钮，未评存空）+ 描述；情绪块为 2×2 四象限 chip 多选（积极高/积极低/消极高/消极低，选中按象限配色）+ 描述；输入停顿 800ms 自动保存、点评级/「0」/chip 即时保存，无「保存」按钮，块内仅有极小状态提示（保存中 / 「已保存」1.6s 消失 / 失败可点击重试），保存成功只回写本块、不重绘当日块；切日、翻月、失焦与离页前补存。有记录时块内可删除，不再弹新增表单、「全部记录」列表（类型分段筛选 + 勾选跨表批量删除 + 分页，「状态 / 程度」列对食欲渲染五档标签、情绪渲染状态标签、其余渲染星级，操作列查看详情/编辑/删除，行内「编辑」才弹出表单弹窗，编辑弹窗评级区随类型切换）。类型标签：食欲橙 / 肌肉疼痛灰 / 炎症红 / 情绪紫 / 恢复蓝；情绪四象限另有积极高橙、积极低青绿、消极高红、消极低蓝灰。详情复用公共 `#modalDetail`；无 Excel/JSON/AI 导入入口。页级脚本 `app/static/js/state_record.js`，页级样式 `css/pages/state_record.css`。
- 随记页 `/notes`：单页两块纵向排列，不切换视图，两块标题右侧紧跟「＋ 新建便签」「＋ 新建笔记」（按钮靠左，不贴右边缘）。上块「便签」3 列便签墙（≤1100px 两列、≤760px 单列），置顶便签单独成「置顶便签」栏排在最上方、不参与拖拽（栏头显示强调圆点与条数，栏底虚线分隔并留 24px 间距，卡片左上角为「图钉 + 置顶」胶囊徽标），其余便签按 `sort` 排列；卡片按 `color` 铺马卡龙浅底、hover 出复制/置顶/编辑/删除、左上手柄拖拽排序；复制取「标题 + 正文」Markdown 纯文本，非安全上下文用 `execCommand("copy")` 兜底；默认只铺 9 条、超过时出「查看全部 N 条」；正文 Markdown 渲染，约 6 行以上用 `max-height` + 同底色渐隐收起并给「展开 / 收起」；就地编辑态含标题输入、7 色色板、工具条（加粗 / 斜体 / 下划线 / 删除线 / 列表化）与所见即所得编辑区。下块「全部笔记」分页表（标题 / 摘要 / 更新时间 / 操作），置顶笔记排在首行并整行加浅强调底色、左侧强调线与「置顶」标签，标题前的图钉按钮可置顶 / 取消置顶；右上搜索框按标题 > 摘要 > 正文模糊匹配（输入 300ms 防抖、回车即搜）；行内「查看详情」与「编辑」分别打开 880 / 980 宽弹窗，正文以 Markdown 渲染、编辑器为所见即所得（标题 / 斜体 / 删除线 / H2 / 引用 / 行内代码 / 列表 / 分割线 / 链接 / 插入 3×3 表格）；表格工具条常驻，光标进表格后可用「↑/↓ 插行、删行、←/→ 插列、删列、删表格」，Tab / Shift+Tab 在单元格间跳格、末格 Tab 自动补一行；两个弹窗都带 `data-static`，点击遮罩不关闭，编辑未保存关闭时二次确认（继续编辑 / 放弃修改）。页级脚本 `app/static/js/notes.js` + 共享转换器 `app/static/js/markdown.js`，页级样式 `css/pages/notes.css`。编辑器内段落用 `div` 容器渲染（阅读态仍为 `p`），`markdown.js` 对 `p` / `div` 内嵌的块级结构按块递归序列化，保证列表与换行在保存后不丢；行内序列化由 `inlineNode` 处理节点自身标签、`inlineOf` 只遍历子节点，顶层 `<i><u>…</u></i>` 不会丢外层斜体，`<u>` / `<i>` / `<b>` / `~~` 与阅读态双向一致。手机触屏（`hover: none` 或 ≤768px）便签工具条常显且按钮加大，点标题/正文直接进入就地编辑；工具条按钮用 `pointerdown` 保住编辑器选区，触屏选中文字后仍可加粗/斜体/下划线/删除线/列表化。
- 总览页周期切换（2026-11-08）：顶部 `‹ ›` 按当前视图步进锚点并重拉 `/api/overview`（日 ±1 天、周 ±7 天、月 ±1 月；跨月在目标月把日号夹到最后一天，如 1/31 → 2/28）。右上标签显示当前区间（日=`月日 周几`、周=`起止月日`、月=`年月`，跨年补年份），区间不含今天时显示「回到今天」。周视图每日卡在周几右侧带灰色「月/日」（`11/2`）。切视图不改锚点，`?mode=&date=` 始终同步；「今天」取浏览器本地日期，不依赖服务端启动日。
- 总览页单条详情与原地编辑（2026-12-10）：周/月每日卡的每条计划/记录标签、日视图的每条条目都可直接点开「单条详情」弹窗（`#modalOvItem`），页面不跳转；弹窗内「编辑」把同一弹窗原地切成编辑表单——健身为日期/备注/热身/起止时间/时长/心率热量 + 动作多行，游泳为日期/距离/主泳姿/分秒时长/备注/练习计划（记录态再加心率、划水、趟数、划频、热量），舞蹈为日期/舞种/星级/老师/起止时刻/时长（记录态再加风格、心率、热量）。保存走各模块原有 `PUT`（`/api/training/{id}`、`/api/swim-records/{id}`、`/api/dance-records/{id}`），成功后回到查看态并按当前视图重拉；「删除」走各自 `DELETE` 并二次确认。详情内容由 `common.js` 的 `App.detailHtml(kind, row)` 统一生成，`App.openDetail` 与总览弹窗共用同一套渲染，不另写一份详情模板。点击优先级：标签/条目 → 单条详情，周几/日号 → 当日全部（原单日详情弹窗），格子其余空白 → 新建计划选择器。游泳与舞蹈的起止时间不在总览编辑，保存时回传历史值，避免被清空。
- 弹窗多行文本框自适应（2026-11-10）：`base.css` 给 `.modal textarea` 统一 `resize:none`、`overflow-y:auto`、`max-height:min(300px,42vh)`；`common.js` 的 `autoGrowTextareas` 以 `rows` 撑起的初始高度为下限、CSS `max-height` 为上限，在输入（含中文输入法组字结束）、弹窗打开、弹窗内动态插入条目时重算高度。个别字段用更具体的 `max-height` 收窄上限（如总览单日详情备注框 84px）。新增弹窗无需额外代码，只要把多行输入用 `textarea` 写进 `.modal`。
- 个人信息：侧栏「个人信息」为分组，子项「账号资料」（`/profile`）与「健康档案」（`/profile/health-profile`）。账号资料页保持左栏只读概览 + 右栏基本资料/修改密码；健康档案页固定展示可用专项卡（女性 10 个；男性与未填性别 9 个，不含生理期），页面顶部显示已建立专项/累计问题/已填写回答/最近更新四项概况；已建立卡展示最近一套题目与答案全文（未答显示「—」），未建立卡展示专项说明与新增入口。卡头按钮统一为「新增/编辑」，点击后在弹窗中编辑：问题文字和回答都可修改，每道题右侧「删除」可移除单题（保存后生效，题号从 q1 重排），末尾「+ 添加一个问题」可自定义追加，题数不设上限；全部删空并确认保存则删除该专项整套档案；取消/关闭放弃本次修改，保存提交整卡后原地刷新。题目由「健康档案测试」角色在对话中按专项生成，页面也可直接新增或编辑；`POST /api/profile/health-profile/sets` 负责新增/无套时直接编辑（至少 1 题），`PUT /api/profile/health-profile/sets/{set_id}` 负责已有套改题、追加与删除（提交的 q1..qN 整体覆盖该套，未提交的旧题行会被删除；`questions` 为空数组时删除整套并返回 `status=deleted`），不创建重复套；页面手工至少 1 题且不设上限（AI 单批仍 3~10 题），题号从 q1 连续。旧 `PUT /api/profile/health-profile` 逐题保存保留兼容。DELETE 清空全部。专项元数据由 `aspect_skills.py` 维护，页面手工套由 `questionnaire.normalize_page_questions` 校验；页级脚本 `health_profile.js`、样式 `pages/health_profile.css`。
- AI 助手页 `/agent`：提供多会话、多轮问答、工具/技能调用和 SSE 流式交互；开始生成时只做一次定位，临时补足底部空间，把本轮用户提问气泡顶边对齐消息区顶部，结束后移除，之后不自动定位、不跟随新内容下移，发送、重新生成、就地编辑和续写都不再调整视口，消息区可自由滚轮滚动；消息区右侧问题定位条默认只显示细横标记，悬浮展开问题文本，点击平滑定位到对应提问；回答顶部显示阶段思考提示，正文开始后收起为「已思考 N 秒」，提示不进入消息正文或 checkpointer；生成中发送按钮切换为停止按钮，可随时中断，中断后可就地「继续」续写；顶部「新建会话」与「新建角色会话」，后者点击弹出角色选择弹窗，创建后整段会话固定该角色、不可切换，侧栏会话显示「人形图标 + 角色名」徽标；「新建会话」只回到空白新建态、不落库，首条消息才创建会话（同类会话服务端最多保留一个空会话）；输入框草稿按会话 id 分键持久化到 localStorage，切换会话或往返其他菜单页后自动恢复已输入内容，发送成功即清除；逐题提问的问答卡片带题号并可「上一题/修改」回改答案；输入框支持 `/技能名 自然语言`，输入 `/` 会浮出可用技能建议并支持键盘选择；输入框底行左端是「联网」开关（默认关闭，开启后本轮才可检索外部网页，未配置密钥时置灰）；手机端工作台高度跟随 `visualViewport`，软键盘弹起时输入框随键盘上浮不被遮挡；详细页面交互、事件协议和工具状态展示见 [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md)。
- 技能管理页 `/agent/skills`：整页白底铺满、左侧平台/我的技能列表 + 右侧编辑区；用户技能只提供提示词文本域，平台代码/声明式/提示词技能只读展示；校验/保存/发布/停用/删除/试运行/运行记录；平台技能只读；男性与未填性别不展示「测试-生理期档案」。页面挂在侧栏「AI助手」分组下，`active=agent_skills`。
- 角色管理页 `/agent/personas`：挂在侧栏「AI助手 → 角色管理」（`active=agent_personas`），布局与技能页一致；左侧平台角色（营养师/电子私教/健身教练/健康档案测试）与我的角色，右侧角色名、角色键、定位与提示词编辑区；平台角色普通用户只读，用户角色保存即生成新版本并生效，支持启停与删除（被会话引用时提示先删会话）。
- 内置角色管理页 `/system/personas`：挂在侧栏「系统设置 → 内置角色」（`active=system_personas`），仅管理员可见；左侧固定「通用对话」条目 + 内置角色列表，右侧默认配置或角色的工具/技能编辑。通用对话不是角色，只管理所有未绑定角色的普通会话范围，隐藏角色名/键/排序/状态/提示词与删除，保存走 `GET/PUT /api/system/system-personas/default-chat`；正式角色仍可编辑角色名/键/排序/状态/提示词，以及按只读、交互、写入分组的工具勾选和按代码/声明式/提示词分组的平台技能勾选，所有工具与技能均可自由选择。支持新建、保存、删除、恢复默认范围；被会话引用删除返回 409。页级脚本 `app/static/js/system_personas.js`，样式 `css/pages/system_personas.css`，模板 `app/templates/system/personas.html`。
- 内置技能管理页 `/system/skills`：挂在侧栏「系统设置 → 内置技能」（`active=system_skills`），仅管理员可见；左侧按提示词/声明式/代码技能分组，进入页面优先选中提示词/声明式技能，没有时选中首个代码技能；右侧技能名/键/别名/分类/状态/能力描述与内容编辑。代码技能定义只读，名称/别名/描述/分类/状态可调整；提示词技能用纯文本域编辑提示词；声明式技能编辑 DSL。提示词与声明式技能均支持新建、版本化保存、校验、试运行、启停与删除；被内置角色显式白名单引用时删除返回 409。保存/启停/删除后重建常驻系统图并清空按用户图缓存，立即生效。页级脚本 `app/static/js/system_skills.js`，样式 `css/pages/system_skills.css`，模板 `app/templates/system/skills.html`。
- 报告页 `/reports`：周报/月报单页（`?type=weekly|monthly&anchor=YYYY-MM-DD`），侧栏「运动训练/计划」第四项；顶部周期步进 + 进行中标记 + 生成/重新生成；4 张事实卡 → 叙事（亮点/留意/建议/周期视角/数据说明）→ 判断依据（运动/身体/状态/周期/完整度，周期块仅在有周期数据时渲染）→ 历史报告（软删除）。总览页顶部提供「周报」「月报」入口。页级脚本 `app/static/js/report.js`，样式 `css/pages/report.css`。
- 定时任务页 `/system/scheduler`：挂在侧栏「系统设置」分组下（`active=scheduler`）；任务卡列表（任务名与说明、表达式中文化、下次执行、上次结果与累计次数、启用状态）+ 新建/编辑弹窗（触发类型 cron/interval/date、表达式、时区、参数）+ 执行历史（时间/来源/结果/耗时/摘要，分页）；卡片操作「立即执行 / 编辑 / 停用启用 / 删除」。页级脚本 `app/static/js/system_scheduler.js`，样式 `css/pages/system_scheduler.css`，模板 `app/templates/system/scheduler.html`。
- 用户管理页 `/system/users-management`：挂在侧栏「系统设置 → 用户管理」（`active=users_management`），仅管理员可见；`app/modules/system/users/` 独立子包（`schemas.py` / `service.py` / `models.py` / `access_log.py` / 两个 router），API 统一 `/api/system/users-management`。页面顶部四格统计（全部/启用/停用/管理员），下方关键词+角色+状态筛选与用户表格（用户与 ID、性别/年龄、角色、状态、注册时间、操作：详情 / 编辑 / 重置密码 / 停用启用 / 删除），新建与编辑共用弹窗（用户名创建后只读、初始密码仅新建可填、昵称/性别/年龄/角色/状态；编辑当前登录账号时角色和状态置灰并提示），重置密码独立弹窗（新密码+确认），删除走公共确认弹窗并提示不可恢复。页级脚本 `app/static/js/system_users_management.js`，样式 `css/pages/system_users_management.css`，模板 `app/templates/system/users_management.html`。手机端（≤768px）表格转为逐行卡片（`data-label` 左侧字段名、右侧值、操作按钮两列网格），筛选控件两列换行，统计条两列，弹窗单列铺满。服务端保护：不能修改当前登录管理员自己的角色、不能停用/删除当前登录账号，任何降级/停用/删除操作至少保留一个启用管理员；删除为彻底清理该用户在所有业务表（含 `user_access_logs`）、AI 会话/checkpointer 线程、私有角色与技能中的关联数据，其他用户不受影响。
- 用户详情页 `/system/users-management/{user_id}`：列表行「详情」入口跳转，仅管理员可见（受 `/system` 门禁保护）。服务端 `GET /api/system/users-management/users/{user_id}?log_page=&log_page_size=`（`service.get_user_detail`）一次聚合：账号信息、概览统计（访问/登录次数/最近登录/运动/随记与会话）、分页访问记录（登录成功/登录失败/登出/页面访问，含时间/动作/请求/状态/IP/User-Agent）、最近 30 条活动时间线，以及身材数据（4 表计数+最新值）、健身/游泳/舞蹈（总数/计划/记录/累计时长与热量/最近 8 条）、生理周期、五类状态记录、健康档案（按专项成套展示全部问题与回答）、随记、AI 报告、每日训练建议、AI 助手（会话/私有角色/技能/技能运行）。页面主体默认只直接展示「账号信息」与「身材数据」两块，其余数据以「更多数据」按钮网格呈现，点击后打开统一区块弹窗展示（访问记录弹窗内可翻页，健康档案按专项折叠）。页头支持编辑资料、重置密码、启停、删除（复用列表页两个弹窗，不能对自己显示停用/删除，编辑自己禁用角色/状态），操作后刷新详情或删除后返回列表。页级脚本 `app/static/js/system_user_detail.js`，样式 `css/pages/system_user_detail.css`（复用 `system_users_management.css` 的弹窗与字段样式），模板 `app/templates/system/user_detail.html`；窄屏 ≤900/768px 按钮网格两列、区块单列堆叠、宽表在 `.table-wrap` 内横向滚动、弹窗近全屏，≤480px 按钮单列。访问日志在 `docs/ARCHITECTURE.md` 第 5 节与 `docs/数据库建表设计.md` 2.25 有说明。
- AI 配置页 `/system/ai`：挂在侧栏「系统设置 → AI 配置」（`active=system_ai`），仅管理员可见；左侧按来源/模型清单/功能路由三组列出，右侧为对应编辑表单。来源可配 `base_url`、密钥变量名或加密写库、超时、重试与附加请求头；模型可配别名、上游模型名、能力、结构化方式、`extra_body`/通用参数、是否进对话下拉；功能路由固定 7 个键（`agent.chat`、`agent.skill_parse`、`import.text`、`import.vision`、`report.weekly`、`report.monthly`、`advice.daily`），每键只配一个模型。三表是唯一运行时来源，`.env` 不保存模型配置；保存后服务端清空运行时快照，下一次模型调用即按新配置执行，缺路由或别名未登记会直接报错。页面提供「测试连接」与「应用配置」。页级脚本 `app/static/js/system_ai.js`，样式 `css/pages/system_ai.css`，模板 `app/templates/system/ai.html`。

## 专项规范索引

前端规范见 [FRONTEND_GUIDELINES.md](FRONTEND_GUIDELINES.md)。
运动模块规范见 [SPORT_MODULE_GUIDELINES.md](SPORT_MODULE_GUIDELINES.md)。

## 11. 目录结构

```
sports-health-platform/
├─ main.py / config.py / database.py / models_registry.py
├─ app/
│  ├─ core/            # security / deps / constants / exceptions / pagination / templating / sport_week（运动周视图窗口与聚合）
│  ├─ modules/
│  │  ├─ auth/         # 登录/注册/登出/会话（users）
│  │  ├─ body/         # 身材 4 表 + 趋势 + Excel 导入导出
│  │  ├─ training/     # 健身计划/记录状态机 + 心得 + 周视图/选中日详情 + Excel/JSON 导入
│  │  ├─ swim/         # 游泳记录/计划 + 心得 + 周视图/选中日详情 + Excel/JSON 导入
│  │  ├─ dance/        # 舞蹈记录/计划 + 心得 + 周视图/选中日详情 + Excel/JSON 导入
│  │  ├─ cycle/        # 生理周期八阶段 + 疼痛 + 运动等级
│  │  ├─ profile/      # 个人资料 + 修改密码
│  │  ├─ overview/     # 跨运动总览聚合（日/周/月）+ 单日详情
│  │  ├─ state_record/ # 状态记录：食欲/肌肉疼痛/炎症/情绪/恢复五表 CRUD + 月历阶段归并
│  │  ├─ notes/        # 随记：便签 + 笔记单表 CRUD / 软删 / 排序 / 分页搜索 + AI 取数口径
│  │  ├─ report/       # AI 运动报告：reports 表 + 事实快照 + 叙事 + 自动生成
│  │  ├─ daily_advice/ # 侧栏每日训练建议：facts + sanitize + service + /api/daily-advice
│  │  ├─ system/       # 系统管理区：聚合 /system 页面与 /api/system API；users/ 用户管理、scheduler/ 定时任务、personas/ 内置角色、skills/ 内置技能、ai_config/ 模型配置
│  │  └─ agent/        # AI 助手：LangGraph 图 + checkpointer + 会话/SSE + skills 技能子系统
│  ├─ templates/       # Jinja2 页面
│  └─ static/          # css / js / vendor(echarts) / img
├─ scripts/
│  ├─ init_db.py       # 建表 + 初始化账号（幂等）
│  ├─ migrate_*.py     # 2026-10/11 增量迁移（幂等，可重复执行）
│  └─ schema.sql       # 全量建表 DDL（与《数据库建表设计.md》一致，含中文 COMMENT 段）
└─ tests/              # pytest 单元测试
```

## 12. 测试与运维

- 单元测试：`pytest tests/ -q`（趋势聚合、配速划频、周期阶段、训练状态机、个人信息、总览聚合、运动周视图、状态记录五表 CRUD/合并分页/跨表批量删除、随记 CRUD/软删/排序/搜索优先级/AI 预算/关键词优先检索与向量补位/随记修改工具、报告周期归一/事实快照/生成/软删除/扫描/evidence 校验、每日建议事实/硬约束/清洗/生成状态机/扫描/任务表达式、内置技能的声明式/提示词 CRUD/版本/代码技能元数据编辑与定义只读/引用保护/试运行等）。
- 建库/初始化：`python scripts/init_db.py`（幂等）；结构迁移按需执行 `scripts/migrate_*.py`；报告表迁移 `python scripts/migrate_reports.py`，建议表迁移 `python scripts/migrate_daily_advice.py`，随记表迁移 `python scripts/migrate_user_notes.py`，随记向量迁移 `python scripts/migrate_notes_embedding.py`（含 pgvector）与 `python scripts/migrate_ai_models_embedding.py`，随记快照表迁移 `python scripts/migrate_note_revisions.py`，历史向量回填 `python scripts/backfill_notes_embedding.py`。
- 报告自动生成：应用内调度器按 cron 触发（`report.weekly` 周一 08:00、`report.monthly` 每月 1 日 08:00，时区 Asia/Shanghai）；管理页 `/system/scheduler` 可改表达式、启停与立即执行；日志 `logs/scheduler.log`（命令行补跑）与 `job_runs` 表（所有触发来源）；`python scripts/generate_reports.py --scan --dry-run` 只列到期周期，`--type/--anchor/--user` 可手动生成单个周期。
- 启动：`python main.py`（推荐；Windows 下 psycopg3 异步要求 SelectorEventLoop，命令行 `uvicorn main:app` 会在 import 本模块前用默认 ProactorEventLoop 建好 loop、导致启动失败，main.py 已内置显式 selector loop 的编程式启动）。
- 依赖：`uv sync --extra dev` 或 `pip install -r requirements.txt`。
- 容器化运行（2026-12-10）：`Dockerfile`（Python 3.12-slim + uv 按 `uv.lock` 装依赖，`CMD` 为 `main.py`）与 `docker-compose.yml`（`app` + `db` 两个服务，`db` 用 `pgvector/pgvector:pg16`，应用通过 `depends_on.condition: service_healthy` 等库就绪）。容器内数据库主机为服务名 `db`，配置由 `.env.docker` 经 `env_file` 注入、不进镜像；`SECRET_KEY` 须与 `.env` 一致，否则库内 AI 密钥无法解密。数据落命名卷 `sports-health-platform_pgdata`，`down` 不清、`down -v` 才删；日志目录 `./logs` 挂载到容器；宿主机 8010 映射应用、15432 映射数据库（避开本机 5432）。迁移脚本 `scripts/db_dump.ps1`（默认连宿主机 15432 备份容器库，迁移前用 `-Port 5432` 导出旧本机库，输出到 `backups/`，含 `public` 与 `langgraph`）与 `scripts/db_restore.ps1`（`docker cp` 进容器后 `psql -f` 恢复，目标库有表需 `-Force`）。`pyproject.toml` 的 uv index 指向腾讯云镜像，`Dockerfile` 以 `UV_DEFAULT_INDEX` 同步固定。
- 线上部署（2026-12-12；2026-12-16 接入 GitHub Actions）：云主机单机 Docker Compose 三服务 `app` + `db` + `caddy`。Caddy 以 `<公网IP>.sslip.io` 自动签发并续期 Let's Encrypt 证书，反代 `app:8010`，`flush_interval -1` 关闭缓冲保证 AI 对话 SSE 逐字输出，`encode zstd gzip`，请求体上限 20MB；`app` 与 `db` 端口仅绑 `127.0.0.1`，公网只放行 80/443。日常主通道为 GitHub Actions `.github/workflows/deploy.yml`：push `master` 或手动触发（连续 push 取消进行中的旧任务）→ `appleboy/ssh-action` 登录服务器 → `cd /opt/sh && git fetch origin master && git reset --hard origin/master` → `docker compose up -d db` → `bash scripts/apply_migrations.sh` → `docker compose up -d --build` → 轮询 `http://127.0.0.1:8010/login` 直到 200（失败输出 app 日志并让任务失败）→ 飞书通知（成功/失败，未配置 `FEISHU_WEBHOOK` 跳过）。仓库 Secrets 为 `SSH_HOST` / `SSH_USER` / `SSH_KEY` / 可选 `FEISHU_WEBHOOK`，不在仓库保存。`scripts/deploy_update.ps1` 保留为本地手动通道：tar 打包（排除 `.venv`/`.git`/`backups`/`logs`/`.env.docker`）→ scp 上传 → 服务器解压 → `docker compose up -d db` → `bash scripts/apply_migrations.sh` → `docker compose up -d --build app` → 验证 `/login` → `scripts/dump_schema.ps1` 刷新结构快照。两条通道迁移都在重建容器之前执行，失败即中断；GitHub Actions 不回写 `schema.sql`，结构变更后需在本机执行 `dump_schema.ps1` 并提交。
- 数据库结构变更（2026-12-12）：增量迁移放 `scripts/migrations/*.sql`（幂等 DDL，文件名日期序），`scripts/apply_migrations.sh` 在部署时按序执行未应用文件，成功后记入 `/opt/sh/.applied_migrations`；`ON_ERROR_STOP=1` 加 `set -euo pipefail` 保证任一迁移失败即中断部署、不重建容器，线上维持旧镜像加旧库继续服务。`scripts/schema.sql` 改为由 `scripts/dump_schema.ps1` 从线上 `pg_dump --schema-only --schema=public` 导出（过滤 `\restrict` 随机串与 `CREATE SCHEMA public`，补 `CREATE EXTENSION vector`，只导 public 以排除 langgraph 框架表），文件头标注 `[AUTO-GENERATED]`、不再手工维护；空库重建已验证 40 表 / 436 列 / 121 索引。
- 备份与本地副本（2026-12-12）：服务端 cron 每日 03:30 执行 `scripts/backup_db.sh`（`pg_dump | gzip -6` 到 `/root/backups`，校验压缩完整性与最小体积，`find -mtime +7 -delete` 保留 7 天）；本机 `scripts/pull_backup.ps1` 拉取最新副本保留 8 份，`scripts/sync_local_db.ps1` 以「恢复临时库 → 校验表数 → 改名替换正式库」的方式重建本机只读副本，失败时保留原库；Windows 计划任务每 2 天 10:00 自动执行（2026-12-18 修复 PowerShell 5.1 下 SQL 双引号被吞导致的替换失败：Invoke-Sql 改走标准输入，失败写入 sync.log）。飞书结果通知（2026-12-18）：服务器 `/opt/sh/.feishu_backup_webhook` 与 `/opt/sh/.feishu_sync_webhook` 两个本地文件（600，不入库）分别对应两个群机器人；`backup_db.sh` 成功/失败各推一条到备份机器人，`sync_local_db.ps1` 通过 SSH 读取 sync 文件推送同步结果，文件不存在时静默跳过；部署通知仍由 `deploy.yml` 直接用 Secret `FEISHU_WEBHOOK` 发送。本机副本自 2026-12-12 起恢复进**原生 PostgreSQL 16（`127.0.0.1:5432`，pgvector 0.8.2）**而非 Docker 容器：脚本自动检查 `postgresql-x64-16` 服务状态、用 `psql` 直连恢复，临时库额外校验 `vector` 扩展存在后才替换；目的是一次性去掉「看数据要先启 Docker」的额外开销，Navicat 等工具可直连 5432。Docker 容器库（15432）仅在使用 `docker compose up` 做容器化调试时才需要。


## 13. 应用内定时任务（V2.7，2026-11-17）

- **位置**：`app/modules/system/scheduler/`（`models` / `schemas` / `triggers` / `registry` / `runner` / `engine` / `service` / 两个 router），`main.py` 的 lifespan 内启停。替代原「Windows 任务计划程序每 30 分钟跑一次 CLI」的方案，`scripts/register_report_task.ps1` 已移除。
- **三种触发**：`cron`（标准五段式「分 时 日 月 星期」）、`date`（某时刻只跑一次，必须晚于当前时间）、`interval`（`30s`/`10m`/`2h`/`1d`，最小 60 秒）。cron 的星期字段**只接受 mon~sun 英文缩写**：APScheduler 的 `day_of_week` 以 0=周一，与 crontab 的 0=周日 差一位，数字写法会被静默错一天，因此 `triggers.parse_trigger` 直接拒绝数字。
- **唯一事实源**：任务定义存 `scheduled_jobs`，内存作业不持久化。启动时 `service.bootstrap()` 先 `seed_defaults`（注册表里带默认排期的任务，库里没有就补一条，幂等），再 `reconcile()` 按表全量重建内存作业并移除已不存在的作业。不使用 APScheduler 自带的 `SQLAlchemyJobStore`，避免 job store 与业务表两套状态互相覆盖。
- **不存 callable**：库里只存 `job_key` 与表达式，执行时由 `registry.REGISTRY` 查到函数；重构函数名、挪模块都不会让已存任务失效。参数由注册表的 pydantic schema 校验（`extra=forbid`），页面不能传任意字段。
- **错过不补**：`misfire_grace_time` 默认 300 秒（`SCHEDULER_MISFIRE_GRACE_SECONDS`），超时触发由 `EVENT_JOB_MISSED` 记为 `job_runs.status=skipped`，任务状态同步为 skipped；补跑由用户在 `/system/scheduler` 点「立即执行」，不自动重试。
- **互斥**：`runner.run_task` 用 PostgreSQL advisory lock `pg_try_advisory_lock(hashtext(lock_scope))` 串行化同域任务；三条报告任务共用 `lock_scope="report"`，周报、月报、兜底扫描不会同时生成。演示/测试环境（非 PostgreSQL）自动跳锁。
- **执行记录**：定时触发、页面手动、命令行三个来源都写入 `job_runs`（来源、状态、耗时、摘要、明细），并回写 `scheduled_jobs` 的 `last_run_at / last_status / last_duration_ms / run_count`。异常在 `run_task` 内收敛为 `failed`，不抛回调度线程。
- **报表接入**：`report.service.generate_due(db, period_types=...)` 是调度器与 CLI 的共用入口，内部复用 `scan_due` 的幂等判断（已 `ready`、软删除、`attempts` 超限、注册前周期、进行中报告到期重写）。默认任务：`report.weekly`（`0 8 * * mon`）、`report.monthly`（`0 8 1 * *`）；`report.scan` 不排期，供页面/CLI 手动兜底（忽略 `report_auto_enabled`）。
- **每日建议接入（V2.8）**：`advice.daily`（cron `1 0 * * *`，`lock_scope="advice"`，`EmptyParams`）调 `daily_advice.service.generate_due`，跳过已 `ready`、`failed` 达 `advice_max_attempts`、生成中未超 5 分钟的卡死行；`advice.scan` 不排期，供手动补跑（忽略 `advice_auto_enabled`）。启动补跑是「错过不补」的显式例外：`engine.start_scheduler()` 在 `bootstrap()` 后用内存一次性 `date` 触发器（`now + advice_startup_catchup_seconds`）调 `generate_due`，不经过 `run_task`，因此不写 `job_runs`；作业 id `advice-catchup` 不在注册表，`pk_of` 返回 `None`，事件自动忽略。
- **页面与接口**：`/system/scheduler`（侧栏「系统设置」分组下的「定时任务」）任务卡列表 + 新建/编辑弹窗 + 执行历史；API 见 `docs/API_REFERENCE.md` 第 16 节。任务表是实例级配置，不挂 `user_id`：任务对所有启用账号生效，归属口径在各业务函数内部（如报告只处理 `status=启用` 的用户）。
- **部署约束**：调度器在进程内，只在单进程成立。`uvicorn --workers > 1` 或多实例部署会重复注册作业，此时要么单独跑一个调度进程，要么依赖 advisory lock + 业务幂等兜底；不要用多 worker 跑同一套定时任务。
- **旧方案卸载**：若某台机器仍注册过系统计划任务，执行 `Unregister-ScheduledTask -TaskName "SH-Report-Auto" -Confirm:$false` 卸载，注册脚本已随本次改动删除。

