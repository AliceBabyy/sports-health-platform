# 体序 BODY ALMANAC · 个人健康管理平台（V1）

## V2.0 AI 基础骨架

V2 路线以 `docs/AIplan.md` 为准。已完成模型骨架、三运动的一次性 AI 导入、
**V2.2 基础问答**与 **V2.3 数据问答**。Agent 独立模块 `app/modules/agent/`，页面
`/agent`、API `/api/agent`，基于 LangGraph `StateGraph` + `AsyncPostgresSaver`
checkpointer，支持多会话、多轮对话、SSE 流式与 PostgreSQL 持久化、登录用户隔离；开始生成时只把本轮提问气泡对齐消息区顶部一次，为此临时补足底部空间并在结束后移除，之后不自动定位、不跟随新内容滚动，消息区右侧提供问题定位条（默认细标记，悬浮展开问题，点击平滑定位）；回答顶部显示阶段思考提示，正文开始后收起，提示只走 SSE、不写入 checkpointer。
V2.3 把图升级为工具循环（`agent ⇄ tools`），模型按需调用 8 个**只读工具**查询现有
业务表后基于事实回答，不新建表、不写数据。**V2.4 技能系统**已实现平台代码/声明式/提示词技能、用户私有
提示词技能、斜杠自然语言触发、参数解析与追问续接、技能管理页和运行审计；**V2.4 多角色**已实现
平台内置角色（营养师、电子私教、健身教练及健身教练·行动版/问答版、健康档案测试）与用户自定义提示词角色，按「一整个会话归属一种角色」创建，
会话内不可切换；管理员可在「系统设置 → 内置角色」中增删改查内置角色并勾选工具/技能。后续建设 LangGraph Store 跨会话画像（V2.5）和暂停追问后恢复（V2.6）。

AI 基础设施已接入 LangChain 与 OpenAI 兼容协议。V2.0 最初在代码内置
`deepseek-v4.1-flash`、`qwen3.8-flash`、`qwen3.8-2.4t-a95b`、`qwen3-vl-plus` 等模型清单；
2026-11-28 起运行时已改由数据库三表解析，2026-11-30 进一步移除 `.env` 与代码清单回落，
模型名、来源地址、密钥、超时全部只在表里维护。示例见 `.env.example`；`.env` 只保留数据库连接、
`SECRET_KEY`、导入限制、自动任务与联网搜索等运行配置。OpenAI 兼容地址统一使用
`/compatible-mode/v1`；`/api/v1` 是原生接口地址，不能直接作为兼容客户端 `base_url`。

`app/ai/models/` 管数据库配置快照、密钥解析与模型选型，`app/ai/prompts/` 管版本化文件提示词，
`app/ai/skills/` 管技能包（`<包>/SKILL.md` + `references/`，一个技能一个目录），
`app/modules/skills_knowledge/` 负责技能参考文档的切块索引与块级检索（与随记共用 `app/core/markdown_chunks.py`），
`app/modules/knowledge/` 负责管理员维护的内置知识库（`/system/knowledge` 页面、`/api/knowledge` 接口，只收 Markdown，复用同一套切块与关键词口径；源文件统一放 `app/ai/knowledge/<kb_key>/`，由 `scripts/sync_knowledge.py` 同步），
`app/modules/training_library/` 负责健身动作库（官方动作全局一份 `owner_user_id IS NULL` + 用户自定义动作 + 用户启用/收藏状态表 `training_library_user_state`；动作库保留力量与热身/康复两类动作，分类枚举 `力量 / 热身/康复`，页面提供部位/分类/主流程度/器械类型/状态筛选；`/training-library` 用户页面与 `/api/training-library` 接口，三类视图「全部动作 / 收藏动作 / 我的自定义动作」，官方动作只读可启停收藏，自定义可增删改查；初始 399 条官方动作（385 条力量 + 14 条热身/康复）由 `scripts/seed_training_library.py --ensure` 部署时幂等补齐；管理员维护入口 `/system/training-library` 与 `/api/system/training-library`，每动作最多 6 张图，图片存宿主机 `media/exercises/`、经 `/media/exercises/{filename}` 公开只读；桌面入口「个人信息与档案 → 健身动作库管理」，手机「我的 → 健身工具」），
`app/modules/diet/` 负责饮食管理 P0+P1（`/diet` 页面、`/api/diet` 接口，10 张 `diet_*` 表：官方/系统食物库 `diet_foods_library` + 自定义食物、别名、常用份量、食物收藏 `diet_food_favorites`、饮食记录、目标设定 `diet_goals` 与按日期生效标准 `diet_day_types`、常用补剂预置目录 `diet_supplements_library`、补剂收藏 `diet_supplement_favorites`、每日营养素/补剂记录 `diet_supplement_records`；只做吃的记录，支持拼音/首字母搜索、两级分类浏览、常用份量按钮 + 克数输入、目标设定（手动设置 / 智能推荐纯规则兜底 / AI 推荐四档目标，BMR/PAL/TDEE/三大营养素规则计算 + 可选 LLM 仅对 PAL 做 ±0.10 以内微调与异常回退；有运动习惯时保存训练日/休息日两套目标，支持按日期切换与默认生效标准，不运动为单套目标）、四餐之外的「营养素 / 补剂」纯剂量记录；桌面侧栏「运动」下方独立「饮食」，手机底栏独立「饮食」Tab；系统食物库由 `scripts/import_diet_foods.py --from-remote --ensure` 导入第 6 版 1677 条，另由 `--cdc --ensure-cdc` 导入中国疾控中心补充类目约 459 条、由 `--reference --ensure-reference` 导入日本 MEXT / USDA FDC / 香港 CFS 精选 12 条意面/拉面/奶茶等参考食物，统一为 9 大类 + 小类两级分类；管理员在 `/system/diet` 维护 `owner_user_id IS NULL` 官方食物并支持「问问 AI」单次估算；食物收藏落 `diet_food_favorites`，接口 `POST/DELETE /api/diet/foods/{food_id}/favorite` 与 `scope=favorite`；常用补剂/维生素预置目录由 `scripts/seed_diet_supplements.py --ensure` 幂等补齐）；`app/modules/diet_report/` 负责「昨日饮食报告（AI）」：每天 01:00 一次结构化调用，按昨日饮食记录与补剂估算营养素并点评（`diet_daily_reports`，汇总卡只讲热量与三大营养素，四类营养素自适应挑项且每项带通俗作用介绍，无进度条与红色告警），饮食页最底部入口跳转独立页面 `/diet/report`，接口 `GET /api/diet/report`、`POST /api/diet/report/regenerate`、`POST /api/diet/report/viewed`，迁移 `scripts/migrations/20261249_diet_daily_reports.sql`，
`app/modules/file/` 负责统一文件模块（`/file` 接口：`POST /file/upload`、`GET /file/{id}`、`GET /file/{id}/thumb`、`DELETE /file/{id}`；表 `files` 只存元数据，图片字节存宿主机 `uploads` 目录；上传统一校验 JPG/PNG/WebP ≤5MB、按 EXIF 旋正并剥离元数据、转 WebP 原图 + 缩略图；读删按上传者隔离；`storage.py` 抽象预留对象存储实现；用户头像复用本模块 `purpose=avatar`），
`app/ai/runtime/` 管调用和结构化校验，`app/ai/tools/` 预留外部工具适配入口，`app/ai/embedding.py` 管向量化调用
（`EMBEDDING_DIM=1024`，OpenAI 兼容 `/embeddings`，换维度须同步改 `notes.embedding` 与 `note_chunks.embedding` 列），
Agent 的只读业务工具在 `app/modules/agent/tools/`。
受登录保护的 `GET /api/electronic-trainer/models` 返回当前可选对话模型；
`POST /api/electronic-trainer/probe` 接收 `{"model": "...", "text": "..."}`
并验证输出。这两个旧命名接口仅用于连接验证，不读取运动数据，也不写库。
V2.0 四模型的工具调用（function calling）已于 2026-11-13 实测通过；当前能力以
`ai_models` 的能力声明为准，视觉与工具能力在管理页按模型显式勾选。

**AI 模型配置三表（2026-11-27 建表，2026-11-28 接入运行时与管理页，2026-11-30 收敛为单入口）**：`ai_providers`（来源：`base_url` + 凭据，可配多条）、
`ai_models`（模型清单：业务别名 → 来源 + 上游模型名 + 能力声明）、`ai_feature_routes`（功能键 → 模型别名，
单模型不降级）。三表是实例级配置、不挂 `user_id`；密钥优先用库内加密值（`SECRET_KEY` 派生密钥），
`api_key_env` 只用于可选的进程环境变量引用，明文不落库。运行时 `app/ai/models/registry.py`
按功能键解析别名、来源地址、密钥、超时与 `extra_body`；未配路由或别名未登记直接报错，不再回落 `.env`。
`/system/ai` 管理页与 `/api/system/ai-config` 提供来源/模型/路由增删改、能力校验、测试连接与保存即生效。
迁移 `python scripts/migrate_ai_config.py`；`python scripts/seed_ai_config.py` 只用于首次空库初始化，
内置一套初始来源/模型/路由，不读取 `.env` 模型配置。

**健身训练模式（2026-12-23，2026-12-24 改版，仅手机端）**：入口收敛到周历下方居中一行「自由训练 / 按计划训练」（全部记录归档页不显示）：点入口先展示「准备」呼吸倒计时 1 秒（圆圈顶部数字 2，可跳过）再显示「开始」1 秒（数字 1）后进入工作台（2026-12-25 起，共 2 秒），自由训练空白开始、进入后即计时、边练边填；按计划训练弹出计划选择抽屉（今日计划直列 + 其他日期计划懒加载），预填已有计划且动作/重量/组数/每组个数/备注随时可改，改动项标绿。训练工作台为全屏覆盖层，热身动作与训练备注常驻可填；支持暂停（不计入时长）、重置时间（二次确认后计时归零并保持当前状态）、暂离（二次确认后回页面，顶部固定「训练中」条继续计时）、放弃（二次确认清草稿）、完成训练（小结确认后：自由训练新建训练记录；按计划训练随内容更新原计划为记录态，不再另存新记录）。计时与草稿只存在本机 `localStorage`（`sh_training_session_v1`）；自由训练保存走 `POST /api/training`（`status=recorded`），按计划训练走 `PUT /api/training/{planId}`（`status=recorded`，原计划被删除时回退新建），不新增接口、表或字段。手机端计划卡按钮恢复「完成训练」（与桌面一致，一键完成）；健身训练页选中日的已记录训练卡支持编辑、写/编辑心得；删除当日「训练概览」，手机端当日摘要只保留「今日 n 个计划 / n 个动作 / n 组」；重量单位桌面端支持本机切换 kg（默认）/ 磅（`localStorage` `sh_weight_unit`，数据始终以 kg 存储，桌面页面/弹窗/详情/总览按当前单位换算展示与录入）；手机端 2026-12-24 起取消切换，固定 kg 录入与展示。桌面端保持原「完成训练」流程。

**运动总览（2026-12-24 调整）**：周/月每日格里的健身标签改为「健身记/计 · 备注 · 时长」（备注为空回退「训练记录/训练计划」，不再显示首个动作名，也不在标签内重复渲染 remark）；总览当日详情弹窗不再展示健身热身内容，历史/全部记录中的热身保持不变。

**AI 导入（2026-11-10）**：健身、游泳、舞蹈三页顶部均有「✦ AI 导入」入口。
用户填一段文字、可选多张图片（最多 3 张、单张 ≤ 2MB），后端按模型配置的
`structured_method` 在解码期强制输出结构；纯文字默认路由 `import.text → qwen3.8-flash`、带图默认
`import.vision → qwen3-vl-plus`，可在 `/system/ai` 调整。识别结果经规范化后复用各模块
`json_import` 的校验与落库函数，导入数据统一为 `recorded`；全程不反向调用
`/import-json`。接口为 `POST /api/training/ai-import`、`/api/swim-records/ai-import`、
`/api/dance-records/ai-import`（multipart：`prompt` + `images`）。前端一次完成，
结果就地展示，可「撤销本次导入」（批量删除本次新建记录），校验失败时可一键回填到
JSON 面板手动修正。

**V2.2 基础问答（2026-11-12）**：侧栏末项「AI助手」进入 `/agent`。会话元数据存
`agent_conversations` 表（用户归属、标题、uuid `thread_id`、模型、`last_message_at`、置顶状态）；
消息不建消息表，由 checkpointer 在独立 `langgraph` schema 的框架表（checkpoints /
checkpoint_blobs / checkpoint_writes / checkpoint_migrations）承载，应用启动 lifespan
建池并 `setup()`，按 `thread_id` 自动重放。回复走 SSE 流式（`start/delta/done/error`），
前端 `fetch` + `ReadableStream` 解析；`trim_messages` 用 `token_counter=len` 按消息条数
（上限 20）裁剪上下文；会话硬删除、历史永久保留、首条消息前 12 字自动标题、会话级模型
下拉；会话支持置顶/取消置顶，置顶项排在列表最前。checkpointer 用 psycopg3 异步，ORM 仍用 psycopg2；Windows 下启动前切换
`WindowsSelectorEventLoopPolicy`。2026-11-13 前端改版：整页白底无卡片、会话侧栏细线分隔且可
收起，空会话居中欢迎页与输入框，进入页面默认新会话（首条消息发送时才惰性建会话）。

**V2.3 数据问答（2026-11-13；2026-11-14 覆盖全部模块）**：图从线性单节点升级为工具循环——
`START → agent ⇄ tools → END`，`agent` 用 `bind_tools` 后的模型，条件边按 `tool_calls` 决定进
`ToolNode` 还是结束，`recursion_limit=10` 防无限循环。工具集中在 `app/modules/agent/tools/`，
按业务域注册 10 个只读工具：`get_workout_summary`（跨三运动汇总，复用 overview 口径）、
`get_fitness_records`（健身明细含动作与容量）、`get_swim_records`（游泳明细含配速/划频）、
`get_dance_records`（舞蹈明细）、`get_body_measurements`（身材 4 组，`metric=all` 取整表或单指标趋势，
未测量日期不补值）、`get_state_records`（食欲五档单选 `level` + 肌肉疼痛/炎症/恢复星级 + 情绪四象限多选 `state`）、`get_cycle_records`（参考值 + 月经记录 + 每日疼痛与 note + 今日阶段；仅女性账号，其他账号 403）、`get_profile_info`（昵称/性别/年龄 + 专项档案的最近一套与兼容保留历史（最多 3 套），女性 10 个、男性与未填性别 9 个不含生理期，+ `filled/set_count/skill_count`，不含密码）、`get_notes`（随记：便签与笔记，关键词按标题 > 摘要 > 正文优先级匹配并标 `matched_in`，单条正文 1500 字、整次 12000 字预算截断，附 `outline` 块目录）、`get_note_chunks`（按块读取单条随记：`chunk_ids` 精确取、`keyword` 关键词优先 + 块向量补位、都不传按序号取前 N 块，返回 `text_hash` 供局部写定位）。
取数范围由模型按用户意图决定：`days_back`、`start_date + end_date`、`limit` 均可选，
**不传任何范围参数即取全部历史**，已移除原 366 天 / 20 条硬上限；一次拉全量或只拉最近几次
都由意图决定。`user_id` 经 `RunnableConfig` 服务端注入、模型不可填，工具内部用独立短 session；
工具全部只读、不接受模型 SQL，参数只保留日期范围、条数与枚举。SSE 新增
`tool_start/tool_result`（`stream_mode=["messages","updates"]`），气泡显示“正在查询…“，
回答为汇总 + 关键依据、明细折叠（最多渲染 50 行）。本版无数据库结构变更、不引入 Redis/pgvector。

**V2.4 技能系统（2026-11-16，提示词技能 2026-11-17 补齐）**：平台技能对普通用户只读、可版本化，支持代码实现
（`lose_weight_analyse` 减重分析、`recent_swim_review` 游泳复盘）和平台内部声明式 DSL；声明式
只作为平台能力维护，不对用户开放创建或编辑。用户技能私有，只支持提示词：保存 1~4000 字指令，
作为工具结果 `summary` 交给模型遵循，不取数、不嵌套第二次模型调用。用户可输入 `/技能名 自由文本`
触发，服务端按 key/name/alias 匹配；平台声明式缺参数自动追问，下一条普通文本会合并原命令继续；
提示词技能不抽参数、不追问。对话页输入 `/` 会浮出可用技能建议，按名称/键/别名过滤并支持键盘插入。
管理页 `/agent/skills` 挂在「AI助手」分组，整页白底铺满，提供平台/我的技能列表、用户提示词编辑、
平台声明式只读展示、校验、发布、停用、删除、试运行和运行记录。数据层新增 `agent_skills` /
`agent_skill_versions` / `agent_skill_runs`，`scope-kind` 联合约束为：平台 `code/declarative`（V2.15 起增加 `prompt`），
用户 `prompt`。迁移 `python scripts/migrate_agent_skills.py`，种子 `python scripts/seed_agent_skills.py`。
SSE 工具事件新增 `label/kind/origin/version/skill`；技能轨迹与输出表已在 `/agent` 页面接通，
提示词技能折叠区只显示指令已加载。

**V2.4 多角色（2026-11-18）**：对话页「新建会话」旁新增「新建角色会话」，点击弹出角色选择弹窗（显示名称、来源与定位），从启用且已发布的角色中
选择（平台内置营养师 `nutrition`、电子私教 `e_trainer`、健身教练 `training_coach`，以及用户自定义角色；`health_profile_test` 已从普通会话下线，只在健康档案专项测试会话中使用，见下文）。角色会话创建时把
`persona_id + persona_version_no` 一并落库，整段会话固定该角色、不提供切换；侧栏显示角色名徽标，
历史消息与 SSE `done` 均携带角色快照。角色定义只提供提示词（`agent_chat.v20` 末尾「角色设定」+
「规则优先级（最高）」）；所有已注册工具与平台技能默认全部开放，管理员可在
`/system/personas` 为任意角色自由勾选 `tool_grants` / `skill_grants` / `knowledge_grants`（`NULL` 表示全部，空数组表示不使用），
装配阶段只按显式白名单过滤（知识库范围按轮注入，不触发常驻图重建）。未绑定角色的普通会话由同页「通用对话」统一管理，配置落单行表 `agent_chat_defaults`
（不是角色、不参与角色选择），保存后即时重建常驻图。角色改版后老会话仍读创建时版本。普通用户角色管理页
`/agent/personas` 挂在「AI助手 → 角色管理」，平台角色只读，用户角色只写名称、定位与提示词，保存即
生成新版本并生效，支持启停与删除（被会话引用时先删会话）。管理员内置角色页 `/system/personas` 支持新建、编辑、
删除、排序、启停、恢复默认范围，并固定提供「通用对话」条目，接口统一为 `/api/system/system-personas`，自动受管理员门禁保护。数据层新增 `agent_personas` /
`agent_persona_versions`、`agent_personas.tool_grants / skill_grants` 两列与 `agent_chat_defaults`，会话表增加两列。迁移
`python scripts/migrate_agent_personas.py`、`python scripts/migrate_agent_persona_grants.py`、`python scripts/migrate_agent_chat_defaults.py`，种子 `python scripts/seed_agent_personas.py`。

**V2.30 用户管理（2026-12-16）**：系统设置新增「用户管理」页 `/system/users-management`（侧栏「系统设置 → 用户管理」，`app/modules/system/users/`），仅管理员可访问：支持查看全部用户、按关键词/角色/状态筛选分页与全局统计，新建账号，编辑昵称/性别/年龄/角色/状态，启停账号，重置密码与彻底删除账号（同时清理该用户在身材、训练、游泳、舞蹈、周期、状态记录、健康档案、随记、报告、每日建议、AI 会话及 checkpointer、私有角色/技能与访问日志中的全部数据）。保护规则：当前登录管理员不能降级/停用/删除自己，任何操作至少保留一个启用管理员账号。API 统一为 `/api/system/users-management`，自动受管理员前缀门禁保护；页面脚本 `app/static/js/system_users_management.js`、样式 `css/pages/system_users_management.css`，窄屏表格自动转为卡片布局。
用户详情页 `/system/users-management/{user_id}`（列表行「详情」进入）展示单个用户的账号信息、概览统计、分页访问记录（登录成功/失败登录/登出/已登录页面访问，新表 `user_access_logs` + `scripts/migrations/20261216_add_user_access_logs.sql`）、最近 30 条活动时间线，以及身材、健身/游泳/舞蹈、周期、状态记录、健康档案全套问答、随记、AI 报告、每日建议、AI 会话/私有角色/技能等全部数据痕迹；页头可直接编辑资料、重置密码、启停与删除。详情接口 `GET /api/system/users-management/users/{user_id}?log_page=&log_page_size=`，页头脚本 `app/static/js/system_user_detail.js`、样式 `css/pages/system_user_detail.css`、模板 `app/templates/system/user_detail.html`。访问日志只记录上线后的行为，历史访问无法回溯。

**健康档案专项技能（2026-11-26 重构）**：平台内置 `health_profile_test` 角色，健康档案拆成 10 个专项，每个专项一个平台代码技能，展示名统一加 `测试-` 前缀：
`profile_goal`（测试-目标档案）、`profile_diet`（测试-饮食档案）、`profile_exercise`（测试-运动档案）、
`profile_fitness`（测试-健身档案）、`profile_sleep`（测试-睡眠档案）、
`profile_lifestyle`（测试-生活方式）、`profile_cycle`（测试-生理期档案）、`profile_posture`（测试-形体矫正）、
`profile_medical`（测试-伤病档案）、`profile_extra`（测试-档案补充）。斜杠命令保持不变。运动专项允许
`exercise/sport/training/environment/preference` 五个 aspect；健身专项允许 `exercise/sport/goal/training/environment/preference` 六个 aspect，一次可生成 6~10 题。10 段专项指令正文分别在 `app/ai/skills/<skill_key>/SKILL.md`（包名与技能键一致），
由 `app/ai/skills/loader.py` 读取；题目不写死注册表，
模型每次在专项提示词约束下生成 3~10 题（健身档案 6~10 题）并逐题调用 `ask_user`，全部问完后调用
`save_health_profile_aspect(skill_key, questions, answers)` 静默写入。单批仍只生成 3~10 题；已有专项时
保存层把本批合并进当前档案：标题相同覆盖旧题，新标题追加为 qN+1，保存后的总题数可超过 10。保存成功后图进入
`finalize_profile_save` 固定结束本轮，不自动开始下一个专项。
`health_profile` 已重置为“一套专项问题多行、一行一道题”：字段为
`set_id / skill_key / aspect / local_key(q1、q2...) / label / hint / placeholder / max_length / answer / sort_order / set_generated_at`，
唯一约束 `(user_id,set_id,local_key)`；同一专项持续累积一套，不再新建或截断历史套。页面 `/profile/health-profile`
固定展示可用专项卡（女性 10 个；男性与未填性别 9 个，不含生理期）：已建立卡默认只读展示全部问答，未建立卡提供「测试并填写」（跳转答题页）与「手动填写」；卡头小按钮改为「编辑」，弹窗底部左侧另有小号低调的「重新测试」（清空整套重测），
点击打开弹窗，问题文字与回答均可修改，末尾「+ 添加一个问题」可自定义追加，题数不设上限。页面手工保存走
`POST /api/profile/health-profile/sets`（无套新建/已有套直接编辑）与 `PUT /api/profile/health-profile/sets/{set_id}`
（改题与追加），旧逐题 PUT 保留兼容；空串清空该题，DELETE 清空全部。`get_profile_info` 返回 10 个专项的最近一套与兼容保留的历史（最多 3 套）。
健康档案专项测试（2026-12-26）：测试场景原先放在普通 AI 会话里的 `health_profile_test` 角色已下线——用户可见角色列表不展示，新建该角色会话返回 400，10 个 `profile_*` 专项 skill 在普通/角色会话、`/api/agent/skills`、`/agent/skills` 与角色/通用对话可选清单中一律隐藏（`include_restricted` 也不返回），`health_profile_test` 角色行与角色提示词仅保留给管理员维护。专项测试改为健康档案页专属的答题流程：空卡点「测试并填写」或已填卡点「重新测试」→ `POST /api/profile/health-profile/test-sessions` 创建/复用一条 `agent_conversations.source=profile_test` 的测试会话（不绑定角色，不在 AI 会话列表出现，同专项同模式未发消息的空会话复用）→ 打开答题页 `/profile/health-profile/test/{conversation_id}`（桌面 `profile/health_test.html`、手机 `mobile/profile/health_test.html`，共用 `static/js/health_test.js`）：首次进入自动发送 `/专项别名` 调起对应专项 skill，页面只渲染 `ask_user` 问题卡片（最多 4 个选项、可多选、已答折叠可修改、跳过这题/发送），没有底部聊天输入框；保存工具成功后切换完成态（展示本次题数/作答题数/问答列表，返回健康档案或重新测试）。`重新测试` 会在保存时先删该专项全部旧行再写入新套（`replace=True`，`status=replaced`），`create` 模式仍按标题合并。测试会话运行时只装配 `ask_user`、`save_health_profile_aspect` 与当前专项 skill，不挂内置知识库；提示词 `app/ai/prompts/health_profile_test_v1.txt`（ID `health_profile_test.v1`，变量 `{skill_name}`、`{mode_label}`）；斜杠 `mode` 由代码强制为「补齐」/「重新测试」；迁移 `scripts/migrations/20261236_agent_profile_test_sessions.sql`（会话表增加 `source`、`profile_skill_key`、`profile_test_mode` 及 CHECK）。手机端健康档案入口从「我的」迁到首页底部整行按钮，`/profile/health-profile` 的返回 fallback 改为 `/body`；桌面端与手机端答题页同步上线。保存工具 `save_health_profile_aspect` 仍按显式工具/技能白名单装配，`NULL` 表示全量。重置迁移
`python scripts/migrate_health_profile_aspects.py`（仅允许在原表 0 行时执行）；已有数据的库补 `sport` 约束运行
`python scripts/migrate_health_profile_sport.py`（只改 CHECK，不删数据）；曾建过四个临时健身专项的库运行
`python scripts/migrate_profile_fitness_merge.py` 清理旧技能；种子
`python scripts/seed_agent_skills.py` 与 `python scripts/seed_agent_personas.py`。


**V2.12 内置技能管理（2026-11-24）**：系统设置新增「内置技能」页 `/system/skills`，管理员可统一查看平台
`scope=system` 的代码/提示词/声明式技能。代码技能定义由代码注册，定义只读，名称/描述/分类/别名与启停可维护（V2.16）；提示词与声明式技能支持新建、编辑、
校验、版本化保存、试运行、启停与删除。定义变化生成 `agent_skill_versions` 新版本并立即生效；保存/启停/删除后
重建常驻系统图并清空按用户图缓存，无需重启。被内置角色显式 `skill_grants` 引用的技能禁止删除（409），避免
角色配置静默失效。API 统一为 `/api/system/system-skills`，自动受管理员门禁保护；种子脚本不再覆盖管理员改过的
元数据与启停状态。测试 `tests/test_system_skills.py`。

**V2.15 平台提示词技能（2026-11-27）**：`/system/skills` 新增平台提示词技能（`scope=system`、`kind=prompt`），
管理员可直接写提示词并发布给所有用户；支持校验、试运行、启停、删除、运行记录与版本化，只有提示词内容变化才
新增 `agent_skill_versions` 版本，改名称/描述/分类/状态不升版本。平台提示词技能可用斜杠别名或由模型自动调用，
执行时把提示词作为技能指令返回给模型，不取数、不追问。代码技能仍由代码注册，定义只读；名称、描述、分类、别名与启停见 V2.16。声明式 DSL
继续只在平台内部维护。保存/启停/删除后仍调用 `refresh_system_graph` 重建常驻系统图并清空按用户图缓存，所有
会话下一轮即生效。数据库只放开 `ck_agent_skills_scope_kind` 约束（`python scripts/migrate_agent_skills.py`，
可重复执行），无新增表或列；页面左栏按「提示词技能 / 声明式技能 / 代码技能」分组，新建时先选类型，提示词使用
纯文本输入。测试 `tests/test_system_skills.py`。

**V2.17 问答回溯与单空会话（2026-11-27）**：连续提问的问答卡片带题号，待答卡右侧「上一题」、已答卡右侧「修改」，
点开就地变成预填原答案的输入框（Enter 保存、Esc 取消）。保存调新增的
`POST /api/agent/conversations/{id}/messages/ask-update`（`ask_index` + `answer`），服务端按本轮 `ask_user`
结果的顺序定位该题，用 `Command(update={"messages":[同 id 的 ToolMessage]})` 原地覆盖：消息顺序与条数不变、不重跑
模型，工具节点随即把当前这道题重新挂起，作答链路保持原样。回改只在本轮仍停在另一道题上时开放（答案尚未被保存类
工具落库），本轮收口后返回 409 并提示重新执行专项，前端也不再显示入口。会话侧「新建会话」改为只回到空白新建态、
首条消息才落库；服务端再兜一道：同类会话标题为默认且 `last_message_at` 为空即视为空会话，重复新建直接复用。
`stream_reply` 一进入本轮就写下 `last_message_at`，发送失败或中途停止的会话不会退回空会话被复用；历史数据里
「有 checkpointer 线程却没有活动时间」的会话按 `updated_at` 一次性订正。测试 `tests/test_agent_ask.py`、
`tests/test_agent_personas.py`。

**V2.18 教练角色与定制计划（2026-11-27）**：电子私教提示词改为目标导向，先读用户目标档案、健身档案、形体矫正、伤病与训练/状态/周期数据，围绕最优先目标给阶段判断、动作、强度、恢复与进退阶。新增平台内置「健身教练」角色，聚焦健身档案与形体矫正，把体态结论转成动作选择、活动范围、负荷与替代动作约束。新增平台提示词技能 `custom_fitness_plan`（「定制健身计划」，斜杠 `/定制健身计划`）：读取专项档案与最近训练/身体数据，输出“今日重点/热身/主训练/形体矫正/放松/注意”文字方案，最后用 `ask_user` 询问是否保存，只有用户确认后才调用 `save_today_workout_plan` 写入今日计划。该技能默认只对 `training_coach` 可见；健身教练显式开放档案/运动只读工具、`ask_user` 与保存工具，技能只授权 `custom_fitness_plan`。种子 `python scripts/seed_agent_personas.py`、`python scripts/seed_agent_skills.py`；测试 `tests/test_agent_personas.py`、`tests/test_agent_skills.py`。

**V2.19 会话置顶（2026-11-28）**：AI 会话列表的「三个点」菜单新增「置顶 / 取消置顶」；置顶会话用浅蓝绿底、左侧强调线和标题右侧书签标识突出，并在列表顶部单独成「置顶」组，未置顶项归入「全部会话」，取消后回到最近消息时间排序。`agent_conversations` 增加 `pinned boolean NOT NULL DEFAULT false` 与 `(user_id, pinned DESC, last_message_at DESC)` 索引，迁移脚本 `python scripts/migrate_agent_conversation_pin.py`；新增 `PUT /api/agent/conversations/{id}/pin`，体 `{pinned}`。测试 `tests/test_agent_personas.py`。

**V2.20 AI 模型配置中心（2026-11-28）**：三表从「只建表」接入运行时与管理页。`app/ai/models/registry.py` 统一按功能键解析模型别名、来源 `base_url`、密钥、超时、`extra_body` 与结构化方式；对话、技能解析、文字/图片导入、周报、月报、每日建议 7 个入口全部改为读库，显式会话模型优先。2026-11-30（V2.24）移除了 `.env` 与代码清单回落，未配路由或别名未登记直接报错。`/system/ai` 提供来源、模型、功能路由三组 CRUD，支持能力校验、加密写密钥、测试连接与保存即生效；`/api/system/ai-config` 见接口文档第 16 节。密钥新增 `cryptography` 依赖（`SECRET_KEY` 派生 Fernet）。测试 `tests/test_ai_config.py`。

**V2.21 会话运动记录导入（2026-11-28）**：新增受控写工具 `import_sport_records`，用户可在对话里直接说“昨天游了 1500 米自由泳，40 分钟”“今天卧推 4 组 40 公斤”并写入健身/游泳/舞蹈记录。一次调用只处理一种运动、可批量 1~20 条；`user_id` 从 `RunnableConfig` 注入，入参不含 `user_id/status`，统一落 `recorded`。三运动复用各自 `ai_profile.py` 的 `normalize/validate/persist`，不新增表或落库通道；日期缺省今天、支持今天/昨天/前天，舞蹈分钟自动换算秒、游泳秒自动换算分钟；任一条校验失败整批不写。工具进入 `ACTION_TOOLS`、SSE 标签「导入运动记录」，健身教练种子授权追加该工具；提示词升级 `agent_chat.v9`，新增“运动记录导入：只写已完成记录”。测试 `tests/test_agent_sport_import.py`。

**V2.25 健身计划不限日期（2026-11-30）**：受控写工具 `save_today_workout_plan` 改为 `save_workout_plan`（SSE 标签「保存健身计划」），新增可空 `date`（`YYYY-MM-DD`）：不传按今天，用户说“明天 / 下周三 / 补一下昨天”就落到对应日期的 planned 计划，不再只能写今天；状态仍由代码固定 `planned`，`user_id` 仍从 `RunnableConfig` 注入，入参不含 `status`。防重复改为按日期判断，同一日期已有完全相同的计划才返回 `already_exists`。提示词升级 `agent_chat.v10` 与 `skill_custom_fitness_plan.v2`（旧 v9/v1 文件与映射已删除），“定制健身计划”技能按用户指定日期出方案、确认话术带具体日期。健身教练种子授权与库里 `agent_personas.tool_grants` 已同步改名（`python scripts/seed_agent_personas.py`）；测试 `tests/test_agent_action_tool.py`。

**V2.26 随记（2026-12-01）**：新增「运动训练/计划 → 随记」`/notes`，单表 `notes` 承载两类内容。便签（sticky）直接铺 3 列便签墙，7 种马卡龙浅底色可自选（纸白 / 奶油黄 / 薄荷绿 / 雾霾蓝 / 樱粉 / 香芋紫 / 蜜桃橙），Markdown 渲染、就地编辑（标题 + 色板 + 加粗 / 删除线 / 列表化），超过约 6 行默认收起、点击展开；笔记（note）存长文，页面下半部分页列表只露标题 / 摘要 / 更新时间，查看与编辑走 880 / 980 宽弹窗，正文所见即所得（库里存 Markdown，编辑器产出 HTML 由 `markdown.js` 双向转换），工具条含标题、引用、行内代码、有序 / 无序列表、分割线、链接与插入表格（3×3 起，常驻表格工具条支持上下插行、左右插列、删行、删列、删表格，Tab 跳格且末格自动补行）。「＋ 新建便签」「＋ 新建笔记」紧跟两块标题右侧、靠左排列。便签与笔记都支持置顶：置顶便签单独成「置顶」栏放在便签墙最上方、不参与拖拽，置顶笔记排列表首行并整行加浅强调底色、左侧强调线与「置顶」标签。同页搜索按标题 > 摘要 > 正文的优先级匹配（CASE 排序，不是简单 OR）；便签拖手柄排序写 `sort` 1..N，笔记 `sort` 优先、未填按更新时间倒序；删除一律软删（`deleted_at`），分页、AI 取数与排序重排三处都过滤软删。弹窗点击遮罩不关闭、未保存关闭二次确认。AI 对话每条回答下方新增第三颗「保存为笔记」按钮（书签图标），一键把回答原文落成笔记（标题取首个标题行或首行、摘要取正文前 80 字）；新增只读工具 `get_notes`（标题 / 摘要 / 正文优先级匹配 + 单条 1500 字、整次 12000 字上下文预算），提示词升级 `agent_chat.v11`（旧 v10 文件与映射已删除）。迁移 `python scripts/migrate_user_notes.py`、`python scripts/migrate_user_notes_color.py`、`python scripts/migrate_user_notes_pin.py`；测试 `tests/test_notes.py`。

**V2.29 随记语义检索（2026-12-03）**：`notes` 新增 `embedding vector(1024)` / `embedding_model` / `embedding_at` 与 HNSW 余弦索引（`pgvector`），标题 / 摘要 / 正文拼成检索文本，保存后在线程池异步算向量（同一 id 去重、失败只记日志），只有 `title/summary/content` 变化才重算，改颜色 / 置顶 / 排序不触发。模型侧新增 `embedding` 能力（`ai_models.supports_embedding`）与功能键 `embed.notes`，`/system/ai` 模型表单多一个「向量化」勾选，向量模型不进对话下拉；本地登记 `qwen3.7-text-embedding`（来源 `maas-default`，`POST {base_url}/embeddings`，1024 维）。AI 只读工具 `get_notes` 检索为「关键词 + 向量」混合：关键词按标题 / 摘要 / 正文召回，向量按余弦相似度召回，返回 `matched_by` 与 `retrieval` 元信息；模型没配、超时或维度不符时自动退回纯关键词，页面 `/notes` 搜索保持关键词不变（V2.30 已把顺序改为关键词优先，见下）。历史数据用 `python scripts/backfill_notes_embedding.py`（`--limit` / `--dry-run` / `--sleep`）回填，换模型后重跑即可；开关 `notes_embedding_enabled`。迁移 `python scripts/migrate_notes_embedding.py`、`python scripts/migrate_ai_models_embedding.py`；测试 `tests/test_notes.py`。

**V2.30 关键词优先检索与随记修改（2026-12-03）**：`get_notes` 改为关键词优先、向量补位——关键词命中数已够 `limit`（或调用方没给 `limit`）时不再请求 embedding 接口，命中为空或不够 `limit` 时才计算查询向量，把差额补在关键词结果之后并去重，`retrieval.order=keyword_first`、`matched_by ∈ {keyword, vector}`。新增受控写工具 `update_note`：先用 `get_notes` 定位，用户确认后可改标题 / 摘要 / 正文 / 便签底色 / 置顶；`note_id` 必填、其余按需传，`extra=forbid`，越权或已软删 404，笔记改色 400，值没变化返回 `status=no_change`，复用 notes service 落库且只有文本变化才重算向量。提示词升级 `agent_chat.v12`（旧 v11 文件与映射已删除），新增「随记修改：先定位，再确认，再调用」并同步检索口径；SSE 标签「修改随记」。测试 `tests/test_notes.py`。

**V2.31 健身计划与记录写工具整合（2026-12-03）**：原 `save_workout_plan` 拆成四个受控写工具，统一放在 `app/modules/agent/tools/training_actions.py`：`create_training_plans` 批量新建 planned 计划（`plans[]` 1~10 个，每个 1~30 个动作，日期缺省今天，按日期 + 动作防重复）；`update_training_plans` 只改 planned 的日期 / 备注 / 动作；`delete_training_plans` 批量删除 planned（1~50 个 id，任一条不是计划则整批不删）；`update_training_records` 只改 recorded 的日期 / 备注 / 动作 / 起止时间 / 时长 / 心率 / 热量，不能改状态，改起止未给时长时按起止推导。四个工具都按 `training_id` 校验归属，动作明细整体替换、不传则保留，无变化返回 `no_change`；`user_id` 仍从 `RunnableConfig` 注入，入参不含 `status` / `user_id`。新建已完成记录仍走 `import_sport_records`。工具进入 `ACTION_TOOLS`、工具目录与 SSE 标签（「新建/修改/删除健身计划」「修改健身记录」），健身教练种子授权同步改为四个新工具 + `import_sport_records`；已有库执行 `python scripts/migrate_agent_training_tools.py` 替换旧的 `save_workout_plan` 授权（保留其他工具），再执行 `python scripts/seed_agent_skills.py` 发布技能提示词 v3。提示词升级 `agent_chat.v13`、`skill_custom_fitness_plan.v3`（旧文件与映射已删除），新增计划修改/删除与记录修改的“先定位、再确认”流程。测试 `tests/test_agent_action_tool.py`。

**V2.32 AI 导入格式韧性（2026-12-04）**：解决健身 AI 导入报“模型返回格式无效”。根因是模型把 JSON 包进 Markdown 代码块，strict `json_schema` 解析器按纯 JSON 失败；部分模型还会把可选数值写成空字符串。`app/ai/runtime/invoke.py` 增加回退链：配置的 `structured_method` 失败后依次尝试 `function_calling`（需 `tools`）、`json_mode`，最后直接调用模型、剥离代码块并截取 JSON 文本再按 schema 校验；`invoke_structured` / `invoke_ai_import` / `ainvoke_structured` 共用。训练导入提示词升 `sport_import_training.v2`（旧 v1 已删除）：明确纯 JSON、可选字段用 `null`，补充紧凑写法 `窄距高位下拉17.5kg3_12`（3 组 × 12 次）和磅/斤/克换算示例；`to_weight_kg` 在代码层把 `22.5磅`、`10 lb`、`500g` 等统一换算为 kg，训练 schema 前置清洗空字符串与数字字符串。测试 `tests/test_ai_import_resilience.py`；全量 486 项通过。

**V2.32 随记正文局部写（2026-12-04）**：修复“`get_notes` 单条正文只回 1500 字、模型却用整篇 `content` 覆盖，导致尾部段落丢失”的问题。`update_note` 收窄为元数据工具，只接受 `title / summary / color / pinned`，schema 删除 `content`（传入直接校验失败）；正文改由新工具 `patch_note` 局部写入，支持四种语义操作：`append`（末尾追加，已以该段结尾时跳过）、`insert_after_section`（在指定标题整节之后插入）、`replace_section`（整节替换，标题行保留、范围到下一个同级或更高级标题）、`replace_text`（全文唯一子串替换，0 处或多处命中都 409）；标题边界与字符偏移由服务端按当前正文重算，不接受模型传偏移。写入流程：事务内 `SELECT ... FOR UPDATE` 锁 `notes` 行 → 比对 `expected_updated_at`（来自 `get_notes` 的 `updated_at`）→ `apply_ops` 纯函数 → 字段校验 → 写 `notes_revisions` 快照 → 提交 → 异步重算向量；版本不一致 409 要求重读，无实际变化返回 `no_change` 且不写快照。新增表 `notes_revisions`（改前正文、`changed_fields`、`source`），只留快照、不做回滚入口；迁移 `python scripts/migrate_note_revisions.py`。工具进入 `ACTION_TOOLS` 与工具目录「写入工具」，SSE 标签「局部修改随记」；已有库执行 `python scripts/migrate_agent_note_patch_tool.py` 给已授权 `update_note` 的角色/通用对话补上 `patch_note`。提示词 `agent_chat.v13` 的随记一节改为「元数据与正文分开，正文只做局部写」，并明确 `truncated=true` 时禁止整篇回写。测试 `tests/test_notes.py` 覆盖追加保留尾部、整节替换、节后插入、唯一替换 0/多命中、陈旧版本、越权、重复追加与 `update_note` 拒绝正文。

**V2.33 随记块级 RAG（2026-12-04）**：解决“正文只回 1500 字，模型既看不到长文尾部、也无法稳定锁住某一段”的问题。新增表 `note_chunks`：正文按 Markdown 标题切成带偏移的块（`heading_path / start_offset / end_offset / text / text_hash=sha256(text)`，单块目标 ≤800 字、块间不重叠、代码块与表格尽量整块、超长表格按行且首块保留表头、超长代码按完整行、短块只在同一标题内合并），块上另存 `embedding vector(1024)` + `embedding_model` + `embedding_at` 与 HNSW 索引；`create_note` / `update_note` 改正文 / `patch_note` / 软删除都会维护块表，`reindex_note` 按 `text_hash` 做增量重建，未变块保留原 `id / ordinal / 向量`，只重建变化窗口。新增只读工具 `get_note_chunks`：按 `chunk_ids` 精确取块，或按 `keyword` 先块级关键词、不够再块向量召回，都不传按 `ordinal` 列前 `limit`（默认 10、上限 30）；`get_notes` 每条新增 `outline[]`（块 id / 标题路径 / 偏移 / 字数 / hash）与 `outline_truncated`，让模型先看目录再取块。`patch_note` 新增块操作 `replace_chunk`（整块替换，标题行需写回 `body`）与 `append_to_chunk`（块尾追加），都要 `chunk_id + expected_text_hash`，校验块归属、hash 前缀、偏移与当前正文一致；块 hash 不符或区间重叠 409，块操作与四种文本操作禁止混用。块向量功能键 `embed.note_chunks`（未配置回落 `embed.notes`），与整篇共用 `notes_embedding_enabled` 开关。三个工具统一返回 `trace[]`（`stage / label / detail / status`，只含计数、块数、字数、hash 前缀），前端 `agent.js` 在工具卡下渲染折叠过程时间线，不新增 SSE 事件类型。页面随记详情新增「块视图」（`GET /api/notes/{note_id}/chunks`），展示每块标题路径、字数、偏移与 `text_hash` 前 8 位，点击块高亮定位，只读。提示词升 `agent_chat.v14`（v13 已删除），新增「先看 outline 再取块」「写后块 id 失效」。迁移 `python scripts/migrate_note_chunks.py`，历史回填 `python scripts/backfill_note_chunks.py`（`--limit / --dry-run / --sleep`），已有库再跑 `python scripts/migrate_agent_note_chunk_tools.py` 给显式工具白名单补块读工具；测试 `tests/test_note_chunks.py`。

**V2.34 训练动作级备注（2026-12-04）**：`training_records_items` 新增 `remark varchar(255)`，每个训练动作可写一句备注。ORM / Pydantic `PlanItemIn` / `service._item_dict`·`replace_items`·`copy_plan_to_date` 全链路透传；新建、编辑、详情、列表、复制到今日均返回并保留。Excel 模板新增「动作备注」列（原「备注」仍是整条训练备注），JSON 导入与 AI 导入动作对象支持 `remark`，AI 导入提示词升 `sport_import_training.v3`（旧 v2 已删除）并要求把针对单个动作的说明写进该动作；Agent 四个训练写工具与 `import_sport_records` 的动作入参同步支持。训练页新建/编辑计划与记录弹窗增加「动作备注」输入（内部名 `item_remark`，避开计划级 `remark`），计划卡片、总览日卡与查看详情在动作名下展示备注；总览弹窗保存整条备注时也会原样回传动作备注，避免覆盖丢失。现有库执行 `python scripts/migrate_training_item_remark.py`；全量 504 项测试通过。

**V2.35 运动页周颗粒度（2026-12-05）**：健身 `/training`、游泳 `/swim`、舞蹈 `/dance` 在日视图外统一增加周视图，页面参数 `granularity=day|week`（默认日），周口径固定 ISO 周（周一~周日），`date` 为锚点日、前后步进 ±7 天。新增 `GET /api/training/week`、`/api/swim-records/week`、`/api/dance-records/week?date=`，统一返回 `{start, end, days[7], stats}`，每日带该运动完整计划/记录列表（可直接打开原编辑弹窗）与 `plans/records/minutes/kcal` 汇总；计划只计数，时长与热量只累计 `recorded`。三页共用 `app/core/sport_week.py`、`static/js/sport_week.js`、`static/css/pages/sport_week.css`：七日条带、每条独立 chip、每天「＋」按该日新建计划、保存后仍停留当前周。运动模块契约同步写入 `docs/SPORT_MODULE_GUIDELINES.md`，新增运动模块必须一并提供 `/week` 与日/周切换。测试 `tests/test_sport_week.py`。（已于 V2.37 合并为周视图常驻 + 选中日详情，`granularity` 与日/周切换已移除。）

**V2.36 游泳时长精确到秒（2026-12-05）**：游泳页表单与详情不再展示开始/结束时间，只保留「时长（分）+ 时长（秒）」；秒限 0~59 整数，前端只提交 `duration_min` / `duration_sec`，由 `SwimRecordIn` 统一换算 `duration_s` 整数秒落库，配速、划频、周汇总与总览继续沿用秒级口径。游泳 Excel 模板改为「时长(分) / 时长(秒)」两列，JSON 导入支持 `duration_sec`；旧模板的起止时间列、旧 JSON 的 `start_time` / `end_time` 与数据库列保留兼容，仅在未填时长时用于推导。详情弹窗移除「时段」行，周 chip / 列表 / 详情统一显示到秒。契约同步更新 `AGENTS.md`、`docs/SPORT_MODULE_GUIDELINES.md`、`docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`、`docs/API_REFERENCE.md` 与 `docs/数据库建表设计.md`；`tests/test_swim_time.py` 覆盖分秒换算与旧格式兼容，全量 521 项测试通过。

**V2.37 运动页日/周合并（2026-12-05）**：健身 `/training`、游泳 `/swim`、舞蹈 `/dance` 取消日/周切换，统一为「周视图常驻在上 + 选中日详情在下」。周视图始终展示 `date` 所在 ISO 周七日条带，点击任一天即切换 `?date=` 并在下方日卡片展示当天完整计划/记录，选中列用 `--color-accent-strong` 高亮；页头周步进 ±7 天并保留当前星期。`granularity=day|week` 页面参数与三页日/周分段开关移除；`sport_week.js` 增加选中日、日期标签与键盘（Enter/Space）选日，`sport_week.css` 增加选中态与「今天」徽标。`/api/{sport}/week` 与 `app/core/sport_week.py` 周窗口、汇总口径保持不变。契约同步更新 `AGENTS.md`、`docs/SPORT_MODULE_GUIDELINES.md`、`docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md` 与 `docs/API_REFERENCE.md`；全量 522 项测试通过。

**V2.38 游泳最高心率（2026-12-05）**：游泳 `max_heart_rate` 走通数据层到页面全链路。数据库 `swim_records.max_heart_rate`、ORM、`SwimRecordIn`、`to_dict` 与新建/编辑接口原有能力保留；Excel 模板新增「最高心率(bpm)」列（旧模板无此列仍可导入），JSON 导入新增同名字段，AI 导入 schema 与提示词、Agent `import_sport_records` 均接收该字段。游泳表单新增「最高心率 (bpm)」，全部记录、当日记录表、周 chip、查看详情、总览日卡与游泳档案「历史最高值」同步展示；`/api/swim-records/stats` 增加 `max_heart_rate`。游泳分/秒提交链路由 `tests/test_swim_time.py` 覆盖回归，确认 `duration_min + duration_sec` 可正常落库为 `duration_s`；旧进程需重启后生效。

**V2.39 对话新建笔记与便签（2026-12-05）**：新增受控写工具 `create_note`，用户可在对话里直接说“记一下 / 保存为笔记 / 新建便签”把内容落库。单工具用 `note_type` 区分 `note`（长文笔记）与 `sticky`（短句便签）：笔记标题可省略、缺省取正文首个标题行或首行，正文与标题不能同时为空；便签标题可空、正文必填、没有摘要，支持 7 种马卡龙底色；笔记底色固定 `paper`；schema `extra=forbid`，不接受 `user_id / sort / deleted_at / status`。新建复用 `service.create_note` 的统一落库，创建后自动切块并异步排队整篇 / 块向量，返回 `note_id` 供后续 `update_note` / `patch_note` 使用，不另写写入通道。工具进入 `ACTION_TOOLS`，角色勾选页由 `TOOL_KINDS` 自动归为「写入工具」，SSE 标签「新建随记」。提示词升 `agent_chat.v15`（v14 文件与映射已删），新增「随记新建：先判断类型，再保存」，明确只在用户要求保存时调用。已有库执行 `python scripts/migrate_agent_note_create_tool.py`：有随记写权限的角色补 `create_note`，通用对话显式白名单有 `get_notes` 的补 `create_note`；种子 `TRAINING_COACH_TOOLS` 同步。测试 `tests/test_notes.py` 覆盖笔记 / 便签落库、标题派生、schema 拒绝、身份注入与写入工具归类。

**V2.40 便签一键复制（2026-12-08）**：便签卡片 hover 工具条新增「复制」按钮，置顶栏与普通便签墙都可用；复制内容为「标题 + 正文」的 Markdown 纯文本（正文为空时退回标题，二者都空则提示无内容）。`navigator.clipboard` 不可用（局域网 HTTP 非安全上下文）时自动用隐藏 textarea + `document.execCommand("copy")` 兜底，成功 toast「便签已复制」，失败提示手动选择文字。同时把置顶网格纳入便签事件委托，置顶卡片的复制 / 置顶 / 编辑 / 删除 / 展开也统一可用。页级脚本 `notes.js` 静态版本更新为 `20261208a`；测试 `node --check app/static/js/notes.js` 通过。

**V2.41 便签编辑斜体与下划线（2026-12-09）**：便签就地编辑工具条在加粗 / 删除线 / 列表化之外增加「斜体（I）」与「下划线（U）」，顺序为 B / I / U / S / 列表。斜体走 `execCommand("italic")`，序列化为 `*text*`；下划线走 `execCommand("underline")`，由 `markdown.js` 的 `<u>` 白名单双向转换（Markdown 无原生下划线语法，仍以 `<u>text</u>` 落库）；阅读态补 `.md u` 下划线偏移样式。工具条按钮仍在 `mousedown` 阶段 `preventDefault`，保住正文选区。同时修复 `markdown.js` 的一个序列化缺陷：`blocksOf` 对根节点下直接出现的行内标签调用 `inlineOf(n)` 时只序列化其子节点，导致 `<i><u>x</u></i>` 这类外层格式丢失；拆出 `inlineNode(n)` 负责节点自身标签、`inlineOf(n)` 只遍历子节点，顶层行内格式现在可完整保留。静态资源版本更新为 `20261209c`；`node --check` 对 `notes.js` 与 `markdown.js` 均通过，浏览器实测先斜体后下划线保存后渲染为 `<em><u>…</u></em>`，复制按钮 toast 正常。

**V2.40 对话提问覆盖式编辑（2026-12-05）**：AI 助手支持编辑最近一条提问并重新生成。用户气泡悬浮显示「编辑」，点击把原文带回输入框并出现提示条（Esc / 取消退出），发送走新接口 `POST /api/agent/conversations/{id}/messages/edit`。服务端把最后一条 HumanMessage 按同 `id` 原位换成新文案，用 `RemoveMessage` 删除其后的全部工具轨迹与回答，再以空输入续跑；不新增用户消息、不保留旧回答分支，同时清掉该会话的 `/技能` 补参待办。只开放最后一条提问：编辑更早一轮会作废其后已执行的写工具结果，而业务表没有会话来源、无法按分支撤销；等待回答或生成中返回 409，无用户消息返回 400。前端复用现有 SSE 渲染链路，失败时重拉历史对齐；同一文案直接提示改用「重新生成」。测试 `tests/test_agent_edit.py`（V2.41 已把可编辑范围放开到任意历史轮次）。

**V2.41 历史提问编辑（2026-12-05）**：把覆盖式编辑从“仅最近一条”放开到任意历史轮次。历史接口的每个 turn 新增 `id`（HumanMessage 消息 id），编辑接口 `EditIn` 增加可选 `message_id`：传了按该条精确定位，不传仍取最近一条（兼容刚发出、尚未重拉历史的气泡）。服务端逻辑不变——目标 HumanMessage 同 `id` 原位换文案、`RemoveMessage` 删除其后全部消息后再以空输入续跑；`message_id` 不存在或不是用户消息返回 404，等待回答或生成中返回 409。前端所有带 id 的用户气泡都可编辑，改旧轮次先弹确认“其后问答会被删除、已保存数据不会撤销”，发送时把该行之后的所有节点一并摘掉再渲染新回答；退出编辑会恢复进入前的输入草稿。测试 `tests/test_agent_edit.py` 增加历史定位与 404 用例。

**V2.42 提问就地编辑与复制（2026-12-05）**：用户气泡下方常显「编辑」「复制」两个小按钮（不再悬浮才出现），生成中整组隐藏。点编辑直接把该气泡变成可编辑输入框（自动增高、Esc 取消、Ctrl/Cmd+Enter 提交），不再借用底部输入框、不再有提示条与二次确认；点「确认重新生成」的那一刻才删除该提问之后的全部问答并发起 `/messages/edit`。新增的用户气泡复制走 `navigator.clipboard` + `execCommand` 兜底，与回答复制共用同一实现。`editState`、`editBanner`、`startEdit/cancelEdit/sendEdit` 与 `.edit-banner` 样式一并清理，模板静态资源升到 `?v=20261205c`。

**V2.46 游泳练习计划与计划修改工具（2026-12-08）**：`swim_records` 新增 `practice_plan text NULL`，用于填写热身、分组、技术与配速安排（计划态/记录态均可填，可空、可换行，≤2000 字），与整条备注 `remark` 独立、不参与配速/时长统计。ORM、`SwimRecordIn`、`to_dict`、`POST/PUT /api/swim-records` 全链路透传；Excel 模板在「备注」后新增「练习计划」列并保留单元格换行，JSON 导入字段映射与 AI 导入 schema 同步，游泳 AI 提示词升 `sport_import_swim.v2`。游泳页弹窗新增可换行 `textarea`，当日计划/记录表、全部记录、详情弹窗、总览日卡与单日详情同步展示并保留换行。新增受控写工具 `update_swim_plans`：先用 `get_swim_records` 定位，只改本人 `planned` 计划的日期 / 目标距离 / 目标时长 / 主泳姿 / 练习计划 / 备注，`user_id` 从 `RunnableConfig` 注入，不能改状态或修改记录，无变化返回 `no_change`；`import_sport_records` 同步支持游泳 `practice_plan`。聊天提示词升 `agent_chat.v17`（旧 v16 已删除），新增「游泳计划修改：先定位，再确认」。现有库执行 `python scripts/migrate_swim_practice_plan.py`，再用 `python scripts/migrate_agent_swim_plan_tool.py` 补工具授权、`python scripts/seed_agent_personas.py` 同步种子。测试 `tests/test_agent_swim_action.py`、`tests/test_swim_time.py`。

**V2.47 便签置顶视觉强化（2026-12-13）**：置顶便签栏头由单字「置顶」改为「置顶便签」，左侧强调圆点、右侧显示条数；栏底增加低对比虚线与 34×2px 强调短线，和普通便签墙拉开 24px 间距。置顶卡片左上角由裸图钉改为「图钉 + 置顶」小胶囊徽标（`--color-accent-soft` 底、10.5px 强调色文字），并保留顶部 2px 强调线与卡片描边；置顶卡仍不参与拖拽、工具条常显。仅改 `app/templates/notes/index.html`、`app/static/js/notes.js`、`app/static/css/pages/notes.css`，便签样式与脚本静态版本升到 `?v=20261213a`。

**V2.48 手机端输入框/便签/健身卡片修复（2026-12-18）**：`common.js` 新增 `viewportSync()` 监听 `visualViewport`，写入 `--app-vvh` / `--app-vvtop` 并标记 `html.kb-open`；AI 助手工作台软键盘弹起时贴合视觉视口、输入框随键盘上浮，移动端弹窗也按视觉视口限高。便签在触屏/≤768px 常显工具条并加大按钮，点标题或正文直接进入就地编辑，工具条 `pointerdown` 保留选区，编辑器显式允许选中并字号 16px。健身计划卡片的只读动作明细在 ≤768px 由六列表格改为两列字段卡片（`td[data-label]`），不再依赖横滑；周条带 chip 与总览月历/周条带网格加 `min-width: 0` / `minmax(0, 1fr)`，防止同一天多条计划把页面撑宽。静态资源版本升到 `20261218a`，文档同步 `FRONTEND_GUIDELINES.md` / `ARCHITECTURE.md`。

**V2.49 手机端布局系统整治（2026-12-19）**：按 390×844 / 360×780 触屏实测修复整站窄屏问题——① 撑宽整页：运动周条带改 `minmax(0, 1fr)` + `.sw-day min-width:0`，游泳/舞蹈当日计划表与记录表包进 `.table-wrap`，健身计划动作卡片 `.pc-items td` 显式 `white-space: normal` 覆盖 `table.tbl td` 的 nowrap，便签网格改 `minmax(0, 1fr)` + 卡片 `min-width:0`，全部页面 390/360 均无页面级横向溢出；② 总览月视图窄屏把 `.ov-chip` 收成 7px 彩色圆点（`.cd-marks[data-open-day]` 点圆点区看当日全部），隐藏日历卡头提示，并给总览页补上自带的月历图例样式；③ `/agent/skills`、`/agent/personas`、`/system/skills`、`/system/personas`、`/system/ai` 上下堆叠后点击条目/新建会 `App.revealStacked` 把编辑区滚入视口（`.skills-work scroll-margin-top:56px`），空态文案去掉「左侧」；④ 宽表操作列：身材/健身/游泳/舞蹈/状态记录/报告/随记/周期表格容器加 `table-actions`，≤768px 末列 sticky 固定在右侧（`td.row-actions` 恢复 table-cell）；⑤ 表单控件 ≤768px 统一 16px（`!important`）、勾选框 18px，`.seg` 窄屏横滑不换行（状态记录筛选条独占一行），`.input` 等不再被页面样式压小；⑥ `body.css` 去掉顶层 `.stat-grid` 覆盖、`.form-grid` 三列仅限桌面；⑦ 一批小控件补到 ≥32px 触控目标（顶栏退出、日期翻页、`+` 号、月历/周期翻页、侧栏建议刷新/展开、便签工具条与置顶、弹窗关闭、表格勾选、训练步进/对比 chip、AI 会话按钮、模型下拉等）；⑧ 便签新建/编辑弹窗 Markdown 工具条 ≤760px 换行排布，消除横向滚动条。静态资源版本统一 `20261219a`，`sw.js` 缓存版本升 `sh-static-v2`，文档同步 `FRONTEND_GUIDELINES.md`。

**V2.65 内置知识库管理（2026-12-21）**：系统设置新增「内置知识库」页 `/system/knowledge`（`active=system_knowledge`，仅管理员可见；独立模块 `app/modules/knowledge/`，API 前缀 `/api/knowledge` 由 router 级 `get_admin_user` 限制管理员）。当前只接受 Markdown（`.md` / `.markdown`），支持知识库与文档的新建/编辑/删除、上传 `.md`、新建/编辑 Markdown 文本域、切块预览、重建索引与检索测试。新增三张表 `knowledge_bases` / `knowledge_documents` / `knowledge_chunks`（迁移 `scripts/migrations/20261221_knowledge_bases.sql`，含 `embedding vector(1024)` 与 HNSW 索引）：保存时同步切块，直接复用技能知识库的 `split_source`（标题路径、偏移 `content[start:end]==text`、表格按行带表头、围栏代码整块、纯标题块并入后一块），按 `text_hash` 复用未变块 id 与已有向量；提交后后台补向量，复用 `embed.note_chunks` → `embed.notes` 路由，输入文本为「文档标题 + 标题路径 + 正文」。检索复用抽出的公共 `app/core/chunk_search.py`（查询分词、常见词过滤、标题权重 3 / 正文权重 1、裁剪），口径为关键词优先 + 向量补位，配置项 `knowledge_rag_*`（默认 4 条、上限 10 条、字数预算 2500、缓存 300 秒），管理页「检索测试」返回命中方式、得分、来源定位与预算裁剪标记。导入脚本 `python scripts/import_knowledge.py --kb <kb_key> --path <md或目录> [--update]` 按「知识库 + 来源文件名」幂等（未变跳过、变化需 `--update` 才覆盖）。模板 `app/templates/system/knowledge.html` 与 `app/templates/mobile/system/knowledge.html`，脚本 `app/static/js/system_knowledge.js`，样式 `css/pages/system_knowledge.css` 与 `app/static/mobile/css/pages/system_knowledge.css`；测试 `tests/test_knowledge_base.py`。**角色授权与检索工具（2026-12-22）**：`agent_personas` 与 `agent_chat_defaults` 新增 `knowledge_grants jsonb NULL`（迁移 `scripts/migrations/20261222_knowledge_grants.sql`；`NULL`=全部启用库、空数组=不使用、非空数组=`kb_key` 白名单），`/system/personas` 桌面与手机模板新增「可用知识库」勾选框（含停用项并标明状态），`/api/system/system-personas/options` 返回 `knowledge[]`，知识库被角色或通用对话显式引用时删除返回 409。Agent 新增只读工具 `search_knowledge`（检索内置知识库，`query` / `limit` / `kb_key`）与 `get_knowledge_chunks`（按 `chunk_ids`、`document_id + ordinal/heading` 或整篇续读）；范围由 `stream_reply` 每轮从 scope 写入 `configurable.knowledge_kb_keys` 并在 `knowledge_hint` 注入当前可用知识库清单，工具缺省该配置时按无权限失败关闭、模型传未授权 `kb_key` 返回 `forbidden`、越界读块返回 `not_found`；`knowledge_rag_enabled=false` 时工具返回 `disabled`。提示词升级 `agent_chat.v18`（删除 v17），新增「内置知识库：先检索，再作答」规则。已有显式工具白名单由 `python scripts/migrate_agent_knowledge_tools.py` 幂等补充（含 `training_coach`），`scripts/seed_agent_personas.py` 同步；测试 `tests/test_knowledge_tools.py` 与既有知识库测试共 13 项；`system_personas.js` 版本升至 `?v=20261222a`，SW 缓存升至 `sh-static-v13`。

**V2.66 内置知识库源库与首批健身知识库（2026-12-22）**：约定所有内置知识库源文件统一放在 `app/ai/knowledge/<kb_key>/`（目录名即 `kb_key`，内含 `kb.json` 元数据与 Markdown 文档，文档按相对路径作为 `source` 幂等导入）；新增 `app/modules/knowledge/importer.py`（从导入脚本抽出的公共导入逻辑）与 `app/modules/knowledge/source.py`（源库发现、元数据校验、同步），`scripts/sync_knowledge.py [--only kb_key] [--update]` 自动创建缺失知识库并同步名称/描述/分类/排序（不改已有启停状态），`--update` 才覆盖内容变化文档，删除源文件不自动删库内文档。部署流水线（GitHub Actions 与 `deploy_update.ps1`）在容器重建后自动执行 `docker compose exec -T app .venv/bin/python scripts/sync_knowledge.py --update`。首批清洗落盘 4 个知识库共 23 篇文档（192 个切块，经临时 SQLite 全量导入与关键词检索验证）：`fitness_principles` 健身原理（5 篇：渐进超负荷、肌肥大与力量适应、有氧与心肺、恢复睡眠、安全边界与误区）、`exercise_library` 动作库（7 篇：使用说明、胸/背/肩臂/下肢臀/核心全身/拉伸，共 50 余个动作卡）、`sex_differences` 男女力量训练差异（6 篇：总览、生理与力量表现、增肌与计划适配、月经周期证据、孕产期更年期与骨健康、争议与误区，保留证据局限）、`nutrition_basics` 营养基础（5 篇：能量与宏量、蛋白质、碳水脂肪与水、增肌减脂策略、补剂与误区）；资料清洗自 GitHub 开源仓库 How-to-Train-Better、healthy-fitness-coach、knowledge-fitness、KnowledgeBase_NutritionAndFitness、exercises-dataset（中文名参考 exercises-dataset-zh）及项目内 tanchengyi-fitness 技能，非商用。测试 `tests/test_knowledge_source.py` 覆盖源库同步幂等、更新开关、元数据校验与内置源库完整性（其中 `exercise_library` 已于 2026-12-22 迁出为 `training_library` 动作表，源目录与线上库同步清理，见下条）。

**V2.66 健身动作库管理（2026-12-22）**：新增用户隔离的结构化动作库，取代原 `exercise_library` 动作知识库（训练原理、男女差异、营养恢复等通用知识仍保留在内置知识库）。① 数据层：新模块 `app/modules/training_library/` 与表 `training_library`（迁移 `scripts/migrations/20261222_training_library.sql` 幂等建表/索引/COMMENT）：`user_id` 外键级联、`(user_id, name)` 唯一、`enabled` 默认 `true`、`source ∈ {initial,user,ai}`，字段含名称、别名、分类（力量/拉伸与灵活性）、部位、动作模式、目标肌群、器械、步骤、关键要点、常见错误、替代方案、备注。初始种子 `seed_data.INITIAL_EXERCISES` 共 45 条（力量 37、拉伸与灵活性 8），普通用户注册、管理员建号与迁移自动复制（失败只记日志不阻断建号），账号清理级联删除，用户删空后不自动补回；迁移同时删除原 `exercise_library` 知识库及 `knowledge_grants` 引用，并为既有显式工具白名单（`training_coach`、`agent_chat_defaults`）追加动作库工具。② 接口与页面：`GET /training-library`（桌面模板 `app/templates/training_library/index.html`，手机模板 `app/templates/mobile/training_library/index.html`，共用 `app/static/js/training_library.js`；桌面样式 `css/pages/training_library.css`，手机样式 `app/static/mobile/css/pages/training_library.css`）；`/api/training-library` 提供列表、新建、详情、局部更新（含启停）、物理删除 5 个接口，全部按登录用户隔离（越权 404、同用户重名 409）。桌面入口挂在侧栏「个人信息与档案 → 健身动作库管理」，手机入口挂在「我的」主页「健身工具 → 健身动作库管理」；支持搜索、部位/分类/状态筛选、统计、详情/新建/编辑弹窗、启停开关与删除二次确认，手机端扁平列表无横向溢出。③ AI 工具：`tools/training_library.py` 只读 `get_training_library`（默认只返回启用动作，`user_id` 只从 `RunnableConfig` 注入）；`tools/training_library_actions.py` 受控写 `create_training_library_item` / `update_training_library_item`（含启停）/ `delete_training_library_item`（Pydantic `extra=forbid`、复用 service、新建 `source=ai`），注册进 `ALL_TOOLS` / `ACTION_TOOLS` / catalog 与 SSE 标签。④ 提示词：`agent_chat.v19`（删除 v18）新增「健身动作库：排计划前先查，管理动作先确认」；`custom_fitness_plan/SKILL.md` 同步要求排动作前查动作库（线上平台技能需重跑 `python scripts/seed_agent_skills.py` 同步文本）。⑤ 测试：`tests/test_training_library.py` 12 项及知识库/角色/手机模板相关测试通过，已完成 400px 视口手机端交互与样式检查；SW 缓存升至 `sh-static-v14`。

**V2.68 健身动作库全量扩充（2026-12-22）**：`training_library` 初始种子由 45 条精编动作扩充为 1324 条（45 条精编原样保留 + 1279 条由 `wangmuerxiao/exercises-dataset-zh`（MIT）清洗映射：中文名去空格/全角括号/错译修正、重复名称以「（变式）」区分、中文步骤删除重复次数套话并编号多行、肌群/器械/分类/部位/动作模式中文化推断；分类新增「有氧」、部位新增「颈部」）。模型 CHECK、schemas、AI 工具与文档枚举同步为 3 类 / 9 部位；新增幂等迁移 `scripts/migrations/20261222_training_library_full_seed.sql`：重建分类与部位 CHECK 约束，仅为既有用户补齐新增的 1279 条（前 45 条精编动作与用户已有修改/启停不变，`ON CONFLICT (user_id, name) DO NOTHING`），新注册用户直接复制完整 1324 条。页面列表改为真实分页（桌面每页 100、手机每页 50），底部新增「加载更多」并显示已加载/剩余数量；启停、编辑、删除后保留已加载页数。同步说明：本地库中同一动作出现多份是每个用户各有一份独立种子（`(user_id, name)` 唯一），并非重复插入。测试 `tests/test_training_library.py` 更新为 11 项（种子 1324/唯一性/字段长度、有氧 31/颈部 2/拉伸 76、分页与迁移内容等），SW 缓存升 `sh-static-v15`。

**V2.69 健身动作库器械类型多选筛选（2026-12-22）**：列表新增按器械类型多选筛选，复用 `GET /api/training-library` 的 `equipment` 查询参数（可重复传参，如 `?equipment=哑铃&equipment=杠铃`；单值写法继续兼容），不新增路由与数据库字段。后端 `training_library/service.py` 定义 31 类标准器械白名单 `EQUIPMENT_TYPES`（自重、哑铃、杠铃、绳索、固定器械、弹力带、史密斯机、壶铃、负重、健身球、曲杠、倒蹬机、药球、泡沫轴、辅助器械、瑜伽垫、波速球、健腹轮、墙面、单杠、双杠、六角杠、战绳、固定单车、椭圆机、踏步机、滑雪测功仪、上肢测功仪、大锤、轮胎、门框）与别名映射 `EQUIPMENT_TYPE_ALIASES`：单个值命中标准类型时按别名展开模糊匹配（如「固定器械」同时命中推胸机/下拉机/腿举机等，「绳索」命中龙门架/拉力器，「弹力带」命中阻力带），非标准值按关键词模糊匹配；多个值之间取并集（命中任意一个即返回），重复值去重，单项 ≤80 字、最多 50 项；`options` 增加 `equipment_types[]`。AI 只读工具 `get_training_library` 的 `equipment` 参数同步支持单个字符串或字符串数组（多选取并集），提示词版本不变。双端页面工具栏的「器械类型」改为多选下拉（`#tlEquipment` 按钮 + 复选面板 `#tlEquipmentMenu`，含清空/完成），选择后按 `equipment` 重复参数提交，手机筛选网格为 2 列、多选面板 2 列选项且不横向溢出；SW 缓存升至 `sh-static-v17`。测试 `tests/test_training_library.py` 覆盖器械类型覆盖度、典型类型/别名/关键词与多选并集/去重/上限、AI 工具、双端模板与静态版本断言。

**V3.00 健身动作库仅保留力量动作（2026-12-28）**：官方种子 `app/modules/training_library/seed_data.py` 由 1324 条精简为 932 条力量训练动作，删除全部有氧、拉伸与灵活性分类（107 条）、冷门动作（健身球/波速球变式、腕部细分、街头健身高难、力量举/老派/大力士、人名冷门体系、凳式臂屈伸/倒蹬机变式等）与冗余变体（v.2/v.3、男女重复标、绳索重复前缀、POV、乱码）。新增幂等迁移 `scripts/migrations/20261241_training_library_strength_only.sql`：先清理待删动作的用户状态，再删除非力量动作与官方冷门/冗余动作，收紧 `ck_training_library_category` 为 `category = '力量'`、收紧 `ck_training_library_movement_pattern` 为 9 个力量模式并更新列 COMMENT。分类彻底收口：请求 schema、用户/管理员页面表单与筛选、`GET /api/training-library` / `GET /api/system/training-library` 的 `category` 参数、`options.categories` 全部移除，AI 只读/受控写工具参数同步去掉 `category`；服务端固定写入 `力量`，响应仍返回 `category` 兼容。标准器械类型由 31 类瘦身为 19 类（移除健身球、泡沫轴、波速球、墙面、固定单车、椭圆机、踏步机、滑雪测功仪、上肢测功仪、大锤、轮胎、门框）。双端模板与 `training_library.js` / `system_training_library.js` 去掉分类筛选、分类列与分类表单字段，脚本版本 `?v=20261241a`，SW 缓存升至 `sh-static-v43`；`tests/test_training_library.py` 更新为 14 项并全部通过；同步 README、ARCHITECTURE、API_REFERENCE、数据库建表设计、AI_ARCHITECTURE、FRONTEND_GUIDELINES。

**V3.01 健身动作库第二批清理与热身/康复分类（2026-12-28）**：官方种子在 932 条基础上再删除 73 条冷门/生僻动作（仅保留 `器械跪姿转体`、`绳索坐姿肩内旋`、`绳索站姿肩外旋`，并删除全部 4 条驴式提踵相关动作），精简为 859 条。新增幂等迁移 `scripts/migrations/20261242_training_library_warmup_rehab_category.sql`：先清理待删动作的用户状态，再删除官方待删动作，将 21 条明显偏热身/康复的动作回填为 `热身/康复`，其余 838 条保持 `力量`，并重建分类 CHECK 为 `category IN ('力量','热身/康复')`、默认 `力量` 与列 COMMENT。恢复分类完整链路：`CATEGORIES=('力量','热身/康复')`，请求 schema、用户/管理员页面筛选与表单、`GET /api/training-library` / `GET /api/system/training-library` 的 `category` 参数、`options.categories` 与 AI 只读/受控写工具的 `category` 参数全部恢复，双端模板与 `training_library.js` / `system_training_library.js` 恢复分类下拉、分类列与分类字段；脚本版本 `?v=20261242a`，手机管理员筛选行 CSS 恢复三列，SW 缓存升至 `sh-static-v44`。`tests/test_training_library.py` 更新为 859 条（838 力量 + 21 热身/康复）并通过 15 项；同步 README、ARCHITECTURE、API_REFERENCE、数据库建表设计、AI_ARCHITECTURE、AIplan、FRONTEND_GUIDELINES。

**V2.71 健身动作库重构：官方全局动作、收藏、自定义与管理员配图（2026-12-29）**：① 数据层：`training_library.user_id` 重命名为可空 `owner_user_id`（`NULL` = 官方动作，全局一份，全员可见；非空 = 用户自定义动作）；新增 `training_library_user_state(user_id, item_id, enabled, favorited)` 保存每个用户对任一动作的启停与收藏（无记录按启用、未收藏）；`training_library` 删除 `enabled` 列、新增 `images jsonb NOT NULL DEFAULT '[]'`（有序 key 数组，最多 6 张，第一张封面）；名称唯一改为两个部分唯一索引（官方内 `name`、用户自定义内 `(owner_user_id, name)`）。幂等迁移 `scripts/migrations/20261229_training_library_official.sql`：每个名称最早 `source='initial'` 行升级为官方动作，其余用户的 `initial` 副本把停用状态挂到官方行后删除，用户自定义停用状态迁入状态表。新账号注册不再复制种子；删号显式清理自定义动作与状态行；官方种子由 `scripts/seed_training_library.py --ensure` 在两条部署通道中幂等补齐（只补缺失名称，不覆盖管理员编辑）。② 用户侧接口与页面：`GET /api/training-library` 新增 `scope=all|favorites|mine`，`counts` 改为 `{all,favorites,mine,enabled,disabled}`；`PUT` 新增 `favorited` 并对官方动作仅接受 `enabled`/`favorited`（改内容/删除 403）；页面新增三类视图标签（带数量）、收藏星标列/按钮、官方/自定义标签、详情图片网格与收藏/启停按钮，官方动作不显示编辑/删除；自定义动作不能与官方或自己已有动作重名（409）。③ 管理员入口：`GET /system/training-library`（侧栏「系统设置 → 官方动作库」，手机“我的 → 系统设置”抽屉）与 `/api/system/training-library`（列表、新建、`POST /images` 上传、详情、更新、删除，均挂 `get_admin_user` 且受前缀门禁）；桌面与手机模板 `system/training_library.html` / `mobile/system/training_library.html` + `js/system_training_library.js`；上传复用 `/file` 的 `normalize_image` 转 WebP 主图（≤1600）+ 缩略图（≤480）并去 EXIF，写 `media/exercises/<32位hex>.webp` 与 `-thumb.webp`，公共只读路由 `GET /media/exercises/{filename}` 长缓存；替换/删除时清理不再被任何动作引用的图片文件；官方动作删除级联清理用户状态。`docker-compose.yml` 挂载 `./media:/app/media`，`scripts/backup_db.sh` 同步备份/清理 `sh-media-*.tar`。④ AI：`get_training_library` 新增 `scope` 参数；`update_training_library_item` 新增 `favorited`；提示词升 `agent_chat.v20`（删除 v19，同步 `loader.py`、`graph.py`、`tests/test_agent_personas.py`），官方动作只读仅可改 `enabled/favorited`，新建写入「我的自定义动作」。⑤ 测试与文档：`tests/test_training_library.py` 重写为 12 项（官方种子幂等、共享一份、自定义 CRUD/官方只读/三类 scope、管理员 CRUD/多图上传/孤儿清理、媒体路由与管理员路由、AI 工具、提示词 v20、迁移 SQL、模板与静态资源），全量 `653 passed`；SW 缓存升 `sh-static-v18`；同步更新 README、ARCHITECTURE、API_REFERENCE、数据库建表设计、AI_ARCHITECTURE、AIplan、FRONTEND_GUIDELINES。

**V2.72 健身训练体验优化与训练模式改版（2026-12-24，手机端为主）**：① 健身训练页：选中日有已记录（`recorded`）训练时，记录卡提供「编辑 / 编辑心得（无心得时显示写心得）/ 删除」；删除当日训练卡片底部的「训练概览」；手机端当日摘要只保留「今日 n 个计划 / n 个动作 / n 组（· n 个已保存）」。② 训练模式：入口从页头收敛到周历下方居中一行，直接露出「自由训练 / 按计划训练」；按计划训练抽屉只负责选计划；手机端计划卡按钮由「开始训练」恢复为「完成训练」；工作台内热身动作/训练备注改为常驻文本框，「结束训练」文案统一为「完成训练」，确认抽屉为「完成本次训练？/ 完成并保存」；暂离加二次确认；暂离后的「训练中」停靠条从底部移到页面最顶部固定（`body.tm-active .content` 顶部留白 46px + 安全区），刷新后仍在。③ 重量单位：`mobile/js/app.js` 与 `js/common.js` 新增 `App.weightUnit/weightUnitLabel/setWeightUnit/kgToUnit/weightText/fmtWeight/fmtVolume/weightInputToKg/weightInputText`，以 `localStorage` 的 `sh_weight_unit`（默认 `kg`，可切 `lb`/磅）为唯一偏好，数据库仍只存 kg；训练页「健身档案」标题右侧与训练工作台顶部各有 kg/磅切换，计划卡/动作行/容量、编辑弹窗（输入与表头）、工作台动作卡/完成抽屉总容量、详情弹窗、总览日卡与单日详情全部按当前单位换算；磅↔kg 输入按 2.2046226218 换算、落库保留两位小数，磅展示保留 1 位。④ 运动总览：`overview/service.py::_item_main` 健身改为「备注 · 时长」（无备注回退训练记录/训练计划），前端健身 chip 不再重复渲染 `oc-remark`；`overview.js::detailItemHtml` 去掉健身热身行。不新增接口、表或字段，后端仅调整总览标签文案口径；同步测试 `tests/test_overview.py`、文档 README / ARCHITECTURE / SPORT_MODULE_GUIDELINES / FRONTEND_GUIDELINES。**2026-12-24 手机端精修**：健身页页头返回独占一行、「健身训练」标题与「计划 / 记录 / AI 导入」同一行；周历下方「自由训练 / 按计划训练」改为等宽胶囊+图标圆徽与渐变/描边层次（390/360/320 实测同行不溢出、0 脚本错误）。

**V2.73 健身动作多行负荷（2026-12-24）**：同一个训练动作支持多行不同重量/组数/每组个数。① 数据层：新增子表 `training_records_item_groups`（`item_id` FK→`training_records_items(id)` CASCADE、`sort`、`weight_kg numeric(10,2)`、`sets int` 1~99、`reps varchar(32)`，均可空）；`training_records_items` 删除 `weight_kg`/`sets`/`reps` 三列，仅留 `exercise_name` 与动作级 `remark`。幂等迁移 `scripts/migrations/20261230_training_item_groups.sql`：建表+注释、有负荷的旧行动作回填一条 `sort=0` 子表行（三项全空不回填）、同一训练内相邻同名的动作合并为一个动作（保留首行及首个非空备注，负荷按原顺序挂入并重排 `sort`）、删除旧列。② 接口：训练对象 `items[].groups[]{id, sort, weight_kg, sets, reps}`（出参不再返回平铺字段）；新建/编辑、JSON/AI 导入、Agent 写工具入参接受 `groups[]`（最多 20 行，三项全空行丢弃）并兼容旧平铺写法（未传 `groups` 时顶层三字段折叠为一行）；`total_sets = Σ sets`，`total_volume = Σ weight_kg×sets×reps 首段数字`；Excel 导入同组内相邻同名动作行自动合并为多行 `groups`，动作备注取首个非空；`copy-to-today` 保留多行负荷；注销清理先删子表。③ AI：`AiTrainingItemOut` 改为 `exercise_name`/`groups`/`remark`，新增 `AiTrainingGroupOut`；提示词升 `sport_import_training.v5`（删除 v4 文件与映射），明确同动作多行负荷写入同一条 `groups`；Agent 工具签名按 `groups` 比较。④ 前端：桌面/手机 `training.js` 计划与记录弹窗每个动作下可「＋ 加一行 / ✕ 删行」多行负荷，仍按重量单位偏好换算；手机训练模式 `training_mode.js`（草稿结构兼容旧平铺，差异标绿、校验提示精确到第 i 个动作第 j 行）、总览编辑弹窗 `overview.js` 同步；训练详情表与总览日卡按多行对齐展示；静态资源版本更新、SW 缓存升 `sh-static-v19`。⑤ 测试与文档：`test_training_flow` / `test_training_json` / `test_training_excel` / `test_ai_import` / `test_ai_import_resilience` / `test_agent_action_tool` / `test_agent_tools` / `test_ai_foundation` 更新并新增多行负荷与相邻同名合并用例；同步 README、ARCHITECTURE、API_REFERENCE、数据库建表设计、AI_ARCHITECTURE、AIplan、SPORT_MODULE_GUIDELINES。

**V3.20 系统：业务可维护字典（2026-12-30）**：① 新增通用字典模块 `app/modules/system/dictionaries/`：代码注册表 `registry.py` 声明 7 类业务字典（`diet.food_category` 9 大类两级树、`diet.supplement_category`、`diet.supplement_unit`、`training.category`、`training.body_part`、`training.movement_pattern`、`knowledge.category`），`dict_types` / `dict_items` 两表存类型与字典项（稳定 `code`、可改 `label`、排序、启停、`locked`、`parent_id` 树形），首次访问 `ensure_seeded` 幂等补齐种子，迁移 `scripts/migrations/20261247_system_dictionaries.sql`；状态机/角色/餐次/周期阶段等技术枚举仍留在代码中。② 业务接入：食物分类、补剂分组与单位、健身动作库分类/部位/动作模式、知识库分类全部改为字典动态校验；业务表继续存稳定 code、接口展示实时取 label（食物/补剂/动作库响应附 `*_code` 字段），改名不刷存量业务数据；迁移移除补剂单位与动作库三项固定 CHECK 约束。③ 管理入口：新增 `/system/dictionaries` 桌面/手机模板与共用 `system_dictionaries.js`、双端 CSS，侧栏「系统设置 → 业务字典」与手机系统设置面板入口；接口 `/api/system/dictionaries/types`、`/{type_key}/items` 列表/新增/修改/删除，内置项不可删除，删除前检查业务引用，同父级 code/名称唯一，code 创建后不可修改。④ 测试：新增 `tests/test_dictionaries.py`（种子、改名不刷业务表、增改删与锁定/引用保护、补剂单位动态校验），同步更新饮食与动作库测试；文档同步 README、ARCHITECTURE、API_REFERENCE、数据库建表设计。2026-12-30 补充：`diet.food_category` 字典全部 50 个项目编码改为英文 snake_case（如 `staple_grains` / `rice_products`、`beverages` / `alcoholic_drinks`），展示名称仍为中文 label；`taxonomy.py::CATEGORY_CODES` 作为中文分类名→英文 code 的导入映射，迁移 `scripts/migrations/20261248_diet_food_category_english_codes.sql` 幂等同步字典项与 `diet_foods_library.category_l1/category_l2` 存量；字典页支持新增大类、编辑大类时隐藏所属大类，`system_dictionaries.js` 版本升 `?v=20261230b`。

**V3.19 饮食：目标设定整改与按日期训练日/休息日标准（2026-12-30）**：① 「每日目标」页面名称更改为「目标设定」。② 训练日/休息日不再只共用一个当前状态：新增 `diet_day_types`（`user_id + target_date` 复合主键、`day_type` CHECK `training/rest`、`updated_at`，迁移 `scripts/migrations/20261246_diet_day_types.sql` 幂等建表并更新 `diet_goals.day_type` 注释），`diet_goals.day_type` 改为未指定日期的默认生效标准；`GET /api/diet/goal?date=` 与 `daily_summary` 按日期取生效标准（优先 `diet_day_types`，否则默认），`PUT /api/diet/goal/day-type` 入参改为 `{date, day_type}` 只 upsert 当日记录；`save_goal`/`apply_goal_ai` 保存时清空历史按日覆盖，`apply` 用 `default_day_type or "rest"` 作默认标准（单套强制 `rest`）。③ 训练日/休息日切换按钮从目标弹窗移到热量统计卡（桌面右上角、手机左上角），按当前选中日期切换并刷新当日汇总；目标弹窗已有目标时底部只保留「重新设置」。④ 推荐方式拆为 手动设置 / 智能推荐（`llm_enhance=false` 纯规则兜底、不调 LLM）/ AI 推荐（`llm_enhance=true`，LLM 仅微调 PAL），结果顶层与 `meta` 增加 `recommend_mode`（`smart`/`ai`）；近 30 天运动统计的 `minutes`、`training_days` 改为保留 1 位小数，模拟每周训练天数支持 1 位小数（1~7）。⑤ 推荐流程改版：重新设置 → 方式选择（三按钮纵向）→ 目标类型（四档纵向）→ 精简 BMR 卡（加简单释义）+ 日均步数（placeholder「如 8000（选填）」，可跳过）→ 运动习惯（四档纵向，去说明）→ 只读确认卡「根据近一个月运动记录，检测到您：」+「准确，生成推荐 / 不准确，手动编辑」→ 可编辑运动统计卡（次数/平均分钟/每周训练天数均支持 1 位小数）→ 结果页（拆分时可选默认生效模式）→ 确认采纳。⑥ 双端模板/JS/CSS 升 `?v=20261230a`，SW 缓存升 `sh-static-v47`；`tests/test_diet.py`、`tests/test_training_library.py` 同步并通过；文档同步 README、ARCHITECTURE、API_REFERENCE、FRONTEND_GUIDELINES、数据库建表设计、AI_ARCHITECTURE、AIplan。后续微调（2026-12-30）：网页端「目标设定」按钮与「记录饮食」一起靠右并改为薄荷描边胶囊+图标样式；手机端训练日/休息日切换按钮缩小并与卡片边缘留白；推荐结果页底部新增「不保存本次结果」（关闭弹窗、不保存），静态资源升 `?v=20261230b`、SW 升 `sh-static-v48`。
**V3.18 饮食：每日目标 AI 推荐与训练日/休息日切换（2026-12-29）**：按最终确认的设计文档实现整套「每日目标 AI 推荐」并保留手动设置。① 算法：新增 `app/modules/diet/goal_config.py`（四档目标 `mild_lose/standard_lose/maintain/gain`、训练/休息日热量偏移 −250/−400、−350/−500、+50/−50、+350/+250、男女蛋白/脂肪系数、热量下限女 1200/男 1500 kcal、减脂缺口 ≤25% TDEE、增重盈余 ≤20% TDEE、BMI<18.5 禁止减脂、蛋白 ≥1.2 g/kg、脂肪 ≥max(0.5 g/kg,20%E/9)、碳水 ≥50g、PAL 1.15~1.90 步长 0.05、步数基准档与运动加成、LLM 偏差 ≤0.10）与 `app/modules/diet/goal_ai.py`（BMR：有效体脂 3%~60% 用 Katch-McArdle，否则/异常用 Mifflin-St Jeor；PAL = 步数基准 + 力量/有氧加成取次数档与周时长档较高，D 模式不加运动分且不拉记录、不拆分；TDEE = BMR×PAL；目标热量 = TDEE+offset 并做安全约束抬降；营养素不足先降脂肪再降蛋白，仍不足 400；训练日/休息日 P/F 相同仅碳水不同；近 30 天只统计 `recorded`，力量取 `training_records`、有氧合并 `dance_records + swim_records`；可选 LLM 仅在 `llm_enhance=true` 且非 D 时调用 `diet.goal_pal` / `diet_goal_pal.v1`，输出 `{pal, reason}` 必须合法且与规则值偏差 ≤0.10，失败重试 1 次后回退规则值并标 `pal_fallback`；`accepted_pal` 合法可直接复用不再调 LLM）。② 数据层复用 `diet_goals`，新增 `rest_target_kcal/rest_protein_g/rest_fat_g/rest_carb_g/day_type/goal_subtype/pal/meta` 8 列与 CHECK 约束，迁移 `scripts/migrations/20261244_diet_goal_ai_recommend.sql`、`20261245_diet_goal_pal_ai_route.sql`；训练日/休息日不按日期保存，仅用单字段 `day_type`（默认 `rest`）表示当前生效标准；手动保存清空 AI 扩展字段并回落 `day_type=rest`。③ 接口：新增 `GET /api/diet/goal/ai/context`、`POST /api/diet/goal/ai/preview`、`POST /api/diet/goal/ai/apply`、`PUT /api/diet/goal/day-type`；`GET /api/diet/goal` 返回 `{saved, effective, is_split, day_type, current_target}`。④ 前端：恢复目标弹窗「AI 智能推荐 / 手动设置」入口及完整多步流程（目标档位→缺失基础资料补填→BMR 与步数→运动习惯 A/B/C/D→近 30 天统计或手填→确认页→预览结果页含 PAL 来源标签/调整说明/兜底重试）；目标卡对拆分用户显示训练日/休息日切换并即时刷新当日热量环与剩余量；双端 `diet.css`/`diet.js` 升 `?v=20261229b`，SW 缓存升 `sh-static-v46`。⑤ 测试：`tests/test_diet.py` 新增算法示例/安全边界/LLM 边界兜底/context 与 apply/day-type/迁移与提示词注册测试，`tests/test_training_library.py` 同步 SW 版本断言；同步 README、ARCHITECTURE、API_REFERENCE、FRONTEND_GUIDELINES、数据库建表设计、AI_ARCHITECTURE、AIplan。

**V3.17 饮食：移除每日目标智能推荐，仅保留手动设置（2026-12-29）**：删除每日目标推荐的整套逻辑——`app/modules/diet/activity.py` 近 30 天运动统计、`service.py` 的 BMR/TDEE/活动系数/目标换算与基础数据补全、`constants.py` 相关公式与活动常量；移除接口 `GET /api/diet/goal/auto` 与 `POST /api/diet/goal/auto/basics`，`GET /api/diet/goal` 改为无查询参数并精简返回 `{saved, effective}`，`PUT /api/diet/goal` 仅接收手填四项并固定写 `mode=manual`；同步删除 schema、前端目标弹窗的推荐/选择方式/确认弹窗/思考动画及样式、测试与文档中的相关描述；`diet_goals` 表结构、字段与历史数据保持不变。静态资源 `diet.js`/双端 `diet.css` 升 `?v=20261229a`、`mobile/css/ui-v3.css` 升 `?v=20261229a`，SW 缓存升 `sh-static-v45`。

**V3.18 饮食：补充豪士品牌 14 款烘焙产品（2026-12-30）**：检索豪士品牌面包/吐司/三明治/口袋面包/蛋糕等产品，将带有完整营养成分标签的 14 款录入官方食物库：乳酸菌面包、小小面包、蛋皮吐司面包、蛋皮吐司面包（肉松味）、黄油厚切吐司、黄油面包（豆乳味）、早餐吐司面包、藜麦吐司面包、纯蛋糕、咸蛋黄肉松面包、芝士肉松三明治面包、肉松沙拉三明治面包、芋泥芝士三明治面包、口袋面包（菠萝味），统一归入「零食甜点 / 烘焙糕点」，按「品牌-产品名」命名并补齐别名与 100 克默认份量。

**V3.17 饮食：补充 FORYES、HOTRULE、北欧海盗、训练怪兽 11 款运动营养产品（2026-12-29）**：官方食物库新增 FORYES 分离乳清蛋白粉（原味/蜜桃味）、益生菌乳清蛋白粉（荔枝酒酿味）；HOTRULE 乳清蛋白粉、乳清复合蛋白粉；北欧海盗帝国乳清蛋白粉（草莓味）、分离乳清蛋白粉、纯肌酸粉；训练怪兽酪蛋白粉（香草味）、一水肌酸（原味/白桃味）共 11 款。蛋白粉归入「肉蛋奶豆 / 乳类及制品」，肌酸归入「其他 / 其他」，肌酸/牛磺酸/维生素矿物质等写入 `extra_nutrients`；均按「品牌-产品名」命名，带别名与 100 克默认份量。

**V3.16 饮食：补充国内知名蛋白粉、肌酸品牌产品 17 款（2026-12-29）**：官方食物库新增蛋白粉/增肌粉 13 款（康比特蛋白质粉、健肌粉二代；汤臣倍健乳清蛋白固体饮料、蛋白粉；诺特兰德 PRIME WHEY、乳清蛋白粉、轻体乳清蛋白粉；健乐多乳清蛋白固体饮料、分离乳清蛋白粉；肌肉博士致金乳清蛋白粉；修正蛋白质粉、蛋白质粉益生菌高钙无蔗糖；艾兰得三重蛋白粉），归入「肉蛋奶豆 / 乳类及制品」；新增肌酸 4 款（康比特纯一水肌酸、锌镁肌酸粉；诺特兰德一水肌酸粉；健乐多肌酸粉），归入「其他 / 其他」，并在 `extra_nutrients` 记录肌酸/镁/锌/牛磺酸/左旋肉碱等标签成分。所有产品均按「品牌-产品名」命名，带拼音/首字母/俗称别名与 100 克默认份量；汤臣倍健蛋白粉保健食品标签仅标示蛋白质 80g/100g，其余营养值留空。

**V3.15 饮食：补充吾岛/乐纯/简爱/真零 16 款健康酸奶并固化品牌命名契约（2026-12-28）**：官方食物库新增吾岛（BASIC无蔗糖希腊式发酵乳、零脂无蔗糖希腊酸奶、低糖酸奶）、乐纯（三三三倍零脂肪零蔗糖酸奶、零脂肪/限糖原味/0蔗糖全脂希腊式发酵乳大师装）、简爱（0%蔗糖酸奶、0添加糖酸奶、原味裸酸奶、Light轻食0%蔗糖酸奶、PROTN高蛋白0蔗糖希腊酸奶）、真零（经典酸奶、有机酸奶、B420脱脂酸奶、希腊酸奶）共 16 款，全部归入「肉蛋奶豆 / 乳类及制品」，带拼音/首字母/俗称别名与 100 克默认份量；营养值按产品营养标签以每 100g 录入（简爱 PROTN 标签未标注钠，`sodium_mg` 留空）。同步将「官方食物库新增带品牌食物一律使用『品牌-产品名』格式，旧名保留别名并补拼音/首字母别名与 100 克默认份量」写入 `AGENTS.md` 第八节与 `docs/ARCHITECTURE.md`。

**V3.14 饮食：全食品库品牌统一为「品牌-产品」命名，并补充五大乳业品牌常见纯奶/酸奶（2026-12-28）**：① 官方食物库中 158 条带品牌的存量食物（乳制品/奶粉、婴幼儿食品、快餐、八宝粥、果汁饮料、酒类、调味品、肉制品、豆奶粉、烤鸭等）统一提取品牌名改为「品牌-产品」格式（如蒙牛全脂纯牛奶→蒙牛-全脂纯牛奶、光明莫斯利安类、雀巢婴儿配方奶粉→雀巢-力多精1婴儿配方奶粉、肯德基快餐、青岛/张裕/长城酒类、双汇/全聚德/王致和等），旧名称保留为搜索别名，雪花梨等非品牌品种不改名；② 新增蒙牛、伊利、君乐宝、光明、花花牛 44 款常见乳制品（纯牛奶、脱脂/低脂牛奶、无蔗糖酸奶、低脂酸奶、希腊风味酸奶、常温/低温酸奶等），全部归入「肉蛋奶豆 / 乳类及制品」，带拼音/首字母/俗称别名与 100 克默认份量，营养值按产品营养标签按每 100g 录入。

**V3.13 饮食：品牌饮品统一「品牌-产品」命名，补充 10 大饮品品牌、知名品牌啤酒及果啤菠萝啤（2026-12-28）**：① 将 28 条已有品牌饮品统一更名（如可口可乐→可口-经典可乐、无糖可乐→可口-无糖可乐、百事可乐→百事-可乐、雪碧→雪碧-柠檬味汽水、康师傅冰红茶→康师傅-冰红茶、阿萨姆奶茶→统一-阿萨姆奶茶、红牛维生素功能饮料→红牛-维生素功能饮料等），旧名称保留为别名；② 补齐 10 个知名饮品品牌主打产品（可口、百事、农夫山泉、康师傅、统一、三得利、元气森林、娃哈哈、维他奶、雀巢，每品牌 2~8 款，新增 42 款，如香草味可乐、百事青柠味可乐、茶π蜜桃乌龙茶、尖叫、水溶C100、康师傅绿茶/茉莉蜜茶/冰糖雪梨、统一鲜橙多/海之言/小茗同学、三得利茉莉乌龙/沁柠水、元气森林荔枝气泡水/外星人电解质水、娃哈哈营养快线/非常可乐、维他奶巧克力豆奶/柠檬茶、雀巢 1+2/丝滑拿铁等）；③ 新增 19 款知名品牌啤酒（青岛、雪花、百威、燕京、哈尔滨、科罗娜、喜力、嘉士伯、乌苏、珠江、1664、福佳等）与 10 款果啤/菠萝啤（广氏、汉斯小木屋、蓝带、珠江、燕京菠萝啤，林德曼樱桃/桃子、1664桃红、福佳红柚白啤、雪花黑狮果啤），均归入「饮品 / 酒类」，带拼音/首字母/俗称别名与 100 克默认份量。

**V3.12 饮食：饮料酒水更名「饮品」并拆分小类 + 补充 33 种常见饮品（2026-12-28）**：大类「饮料酒水」更名「饮品」，原「软饮料」拆分并新建「碳酸饮料 / 果汁饮料 / 茶饮 / 咖啡 / 乳饮及植物饮品 / 其他饮品」小类（原「酒类」保留），迁移 `scripts/migrations/20261240_diet_taxonomy_beverage.sql` 幂等回填存量 99 条饮品并更新列注释；`taxonomy.py`、`reference_source.py`（奶茶改为饮品-茶饮）同步兼容旧分类名。生产库官方食物库补录 33 种饮品类食物（无糖可乐、百事可乐、无糖百事、雪碧/无糖雪碧、芬达、元气森林白桃气泡水、原味苏打水；美汁源果粒橙、鲜榨橙汁、NFC 橙汁；无糖茉莉花茶、无糖乌龙茶、康师傅冰红茶、柠檬水、阿萨姆奶茶；美式咖啡、拿铁、卡布奇诺、速溶三合一、生椰拿铁；旺仔牛奶、原味豆奶、燕麦奶、巧克力牛奶、椰树牌椰汁；红牛、东鹏特饮、王老吉、加多宝、脉动、宝矿力水特、饮用天然矿泉水），均带拼音/首字母/俗称别名与 100 克默认份量。`tests/test_diet.py` 增加饮品分类与迁移断言并同步文档。

**V3.11 饮食：官方食物库补充 22 种常见水果并新增「其他水果」小类（2026-12-28）**：生产库官方食物库（`owner_user_id IS NULL`、`category_l1='水果'`、`source='official'`）新增油桃、蟠桃、南果梨、青枣、百香果、莲雾、释迦、蛋黄果、蛇皮果、酸角、树莓、黑莓、蔓越莓、沃柑、砂糖橘、耙耙柑、丑橘、青柠、羊角蜜、网纹瓜、圣女果、雪莲果共 22 条，均带默认 100 克份量与名称拼音/首字母/俗称别名；`taxonomy.py` 水果小类新增「其他水果」承接圣女果、雪莲果（其余归入既有仁果核果 / 柑橘浆果热带 / 瓜果）；同时为已有官方水果补充常见俗称别名（牛油果→鳄梨、车厘子→樱桃、芭乐→番石榴、奇异果→猕猴桃、龙眼→桂圆、金桔→金橘、水蜜桃→蜜桃）。`tests/test_diet.py` 补充水果小类断言。

**V3.10 饮食：营养素 / 补剂卡片完全复用四餐卡片样式（2026-12-28，桌面/手机同构）**：补剂卡片改用与四餐相同的 `.card.diet-meal.diet-supplement-card` 结构，标题行复用 `.diet-meal-head / .diet-meal-title / .diet-meal-kcal / .diet-meal-head-actions`（含左侧圆点、字号字重、配色与「查看详情 / ＋ 添加」按钮摆放），内层每条补剂改为 `.diet-item` 结构（白底内嵌小卡、名称+剂量+右对齐编辑/删除胶囊按钮）；手机端在 `ui-v3.css` 中补齐补剂卡片间距规则（`margin: 10px 0 0 !important`），与四餐卡片边框、圆角、阴影、内边距和空态样式保持一致。静态资源 `diet.css` 升 `?v=20261228i`、`diet.js` 升 `?v=20261228h`、手机 `ui-v3.css` 升 `?v=20261228a`；`tests/test_diet.py`、`tests/test_mobile_templates.py` 同步断言（40 项通过）。

**V3.9 饮食：营养素 / 补剂卡片对齐四餐并新增「查看详情」（2026-12-28，桌面/手机同构）**：补剂卡片头部改为与四餐卡片一致的 `diet-meal-head-actions` 操作区，左侧「查看详情」`#dietSupplementDetailBtn`（复用 `.diet-meal-detail-btn` 样式）、右侧「＋ 添加」`#dietSupplementAddBtn`；点击查看详情打开共用的 `#dietMealDetailModal`，标题「营养素 / 补剂 · 详情」，顶部统计卡显示当日补剂记录条数，下方按列表展示每条名称与剂量单位，空态提示「今天还没有记录补剂」。静态资源 `diet.js` 升至 `?v=20261228g`、双端 `diet.css` 升至 `?v=20261228h`；`tests/test_diet.py` 补充标记断言并同步文档。

**V3.8 饮食：营养素 / 补剂弹窗拆为「先选补剂 → 再填剂量」两步（2026-12-28，桌面/手机同构）**：① 一级弹窗 `#dietSupplementStepPick` 只保留搜索框、可点分类筛选与补剂列表：分类 chips `#dietSupplementCategoryChips` 依次为「全部 / 维生素 / 矿物质 / 运动补剂 / 其他 / ★ 我的收藏」（收藏项动态取出）、点击即时筛选；列表 `#dietSupplementPicker` 更高更满，保留分类吸顶标题、收藏星标与滚动位置；底部新增「＋ 自定义添加」`#dietSupplementCustomBtn`。② 点击列表条目或加号进入二级弹窗 `#dietSupplementStepForm`（仿四餐「选择份量」步骤）：顶部返回链接 `#dietSupplementBack` + 补剂名头部（`#dietSupplementFormTitle` / `#dietSupplementFormSub`）+ 名称/剂量/单位表单 + 「取消 / 保存记录」；手改名称视为自定义添加（不传 `supplement_id`），编辑记录直接进二级弹窗且隐藏返回。③ 防误触：补剂弹窗与餐次详情弹窗不再监听空白遮罩点击关闭，只能点关闭/取消按钮。④ 静态资源 `diet.js` 升至 `?v=20261228f`、双端 `diet.css` 升至 `?v=20261228g`；`tests/test_diet.py` 更新模板/JS/CSS 标记与防误触断言，`tests/test_diet.py + tests/test_mobile_templates.py` 40 项通过；同步 `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V3.7 饮食：补剂添加弹窗统一仿照四餐弹窗样式（2026-12-28，桌面/手机同构）**：① 补剂弹窗改用标准 `.diet-modal` 宽度（桌面 `min(580px, 94vw)`、手机底部抽屉），与「记录饮食」弹窗一致。② 常用补剂区改为四餐搜索区同款结构：上方 `#dietSupplementSearch` 搜索框（按名称/分类即时过滤），下方复用 `.diet-search-results` 列表容器 + `.diet-result` 结果行（左名称 + 分类副标题、右默认剂量单位、加号 `.diet-result-add`、最右收藏星标 `.diet-result-fav`），保留分类吸顶标题、收藏项置前、滚动位置保持和点击行回填。③ 下方表单改为复用 `.diet-custom-form` 两列网格（名称整行、剂量/单位并排、提示行、底部 `取消 / 保存记录` 按钮与分隔线），手机端沿用四餐表单的响应式规则。④ `diet.js` 升至 `?v=20261228e`、双端 `diet.css` 升至 `?v=20261228f`；`tests/test_diet.py` 更新弹窗标记断言，`tests/test_diet.py + tests/test_mobile_templates.py` 40 项通过；同步 `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V3.6 饮食：常用补剂选择改为分类列表并支持收藏（2026-12-28，桌面/手机同构）**：① 新增收藏子表 `diet_supplement_favorites`（`user_id`/`supplement_id` 均 FK CASCADE，`(user_id, supplement_id)` 唯一；迁移 `scripts/migrations/20261238_diet_supplement_favorites.sql`，幂等建表/索引/COMMENT）。② `GET /api/diet/daily` 的 `supplement_catalog[]` 增加按当前用户计算的 `is_favorited`；新增 `POST/DELETE /api/diet/supplements/catalog/{supplement_id}/favorite`（幂等，目录不存在 404）。③ 添加弹窗的补剂选择由横向 chips 改为分类列表：按「维生素 / 矿物质 / 运动补剂 / 其他」分组标题展示，每行左收藏星标（★ 金色 / ☆ 灰色）、中间名称、右侧默认剂量单位，收藏项排在同分类最前；点击行自动填入表单并保留滚动位置，点击星标阻止选中并调用收藏接口切换，toast 提示，防重复点击。④ 静态资源 `diet.js` 升至 `?v=20261228d`、双端 `diet.css` 升至 `?v=20261228e`；`tests/test_diet.py` 补充收藏按用户隔离/幂等/404、分类字段与前端标记断言，`tests/test_diet.py + tests/test_mobile_templates.py` 40 项全部通过；同步 `docs/ARCHITECTURE.md`、`docs/数据库建表设计.md`、`docs/API_REFERENCE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V3.5 饮食：四餐之外新增「营养素 / 补剂」纯剂量板块（2026-12-28，桌面/手机同构）**：① 新增两张表：预置目录 `diet_supplements_library`（名称唯一、分组 维生素/矿物质/运动补剂/其他、默认剂量、单位白名单 `mg/g/μg/IU/mL/粒/片/袋/勺`）与每日记录 `diet_supplement_records`（`user_id` FK CASCADE、`supplement_id` FK SET NULL、`record_date`、名称快照、`amount numeric(10,2)`、单位；迁移 `scripts/migrations/20261237_diet_supplements.sql`，幂等建表/索引/COMMENT）；预置 38 条常见补剂/维生素（镁 240mg、肌酸 3g、维生素 D3 1000IU、鱼油、益生菌等）由 `scripts/seed_diet_supplements.py --ensure` 幂等补齐，已接入 GitHub Actions 与 `deploy_update.ps1` 部署流程。② 接口：`GET /api/diet/daily` 新增 `supplements`、`supplement_count`、`supplement_catalog`；新增 `POST /api/diet/supplements`（`record_date` 可空默认当天、`supplement_id` 可空、`name` 1~60、`amount` 0<≤100000 且最多 2 位小数、`unit` 白名单）与 `PUT/DELETE /api/diet/supplements/{record_id}`（编辑只改名称/剂量/单位不改日期，改名解除目录关联；越权 404）。③ 页面：四餐网格下方新增独立卡片「营养素 / 补剂」`#dietSupplementCard`（标题 + 当日条数 +「＋ 添加」，空态提示，行内名称/剂量单位/编辑/删除）；添加弹窗 `/dietSupplementModal` 顶部展示预置常用补剂 chips（点击自动填入名称、默认剂量与单位，可继续改），下方手填名称/剂量/单位；日期自动用页面选中日期并在弹窗提示；编辑时隐藏目录选择、显示原日期。补剂记录不参与热量环、三大营养素进度条与餐次详情，不进入四餐；删除走 `App.confirmDialog`。静态资源 `diet.js` 升至 `?v=20261228c`、双端 `diet.css` 升至 `?v=20261228d`；`tests/test_diet.py` 补充目录种子、补剂 CRUD/归属/汇总隔离、迁移与前端标记断言，`tests/test_diet.py + tests/test_mobile_templates.py` 全部通过；同步 `docs/ARCHITECTURE.md`、`docs/数据库建表设计.md`、`docs/API_REFERENCE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V3.4 饮食：热量三层环、宏量超量提示、g/份切换、餐次详情弹窗与问问 AI 文案（2026-12-28，桌面/手机同构）**：① 汇总卡 `#dietKcalRing` SVG 改三层同心圆：主环绿色（100% 内保持绿色）、第二圈黄色（100%~200%）、第三圈红色（超过 200%），`renderDaily` 新增 `setRingProgress` 分别计算三层 `stroke-dashoffset`，容器切 `has-over` / `has-danger` / `is-empty`；去掉旧 `.is-over .diet-ring-fill` 把主环变红的规则。② 三大营养素超出目标时在进度条下显示黄色小字「超出 X g」（`.diet-macro-over`）。③ 份量步计量单位随所选常用份量自动切换（无手动 g/份 开关）：选中「100 克」基准份量自动为 `g` 模式（后缀与标签显示 g / 克数，填克数），选中其他常用份量（如「一勺」）自动为 `份` 模式（后缀与标签变份 / 份数，输入框重置为 1，用户直接填 n 份），`gramsFromInput()` 按 n × 所选份量克数换算 `amount_g`、`unit_count` 记 n，预览显示「1 份 = 一勺（N g）」；`g` 模式手动输入会取消份量选中，编辑历史记录时按 `unit_name` + `unit_count` 还原份模式。④ 四餐卡片在「＋ 添加」左侧新增「查看详情」按钮，打开 `#dietMealDetailModal`（右上角 × 关闭、可点遮罩关闭），展示该餐总热量/三大营养素与每道食物的热量、用量、蛋白质/脂肪/碳水/膳食纤维/钠与备注，直接复用当日数据不新增接口。⑤ 自定义食物步「问问 AI」按钮旁新增提示「不知道想添加食物的热量是多少？问问AI吧~」；AI 结果确认按钮「保存该食物」改为「填入数据」（管理员官方食物库同步）。静态资源 `diet.js` 升至 `?v=20261228b`、`diet.css` 升至 `?v=20261228c`（关闭按钮右上角 + 单位随份量自动切换）, `system_diet.js` 保持 `?v=20261228a`；`tests/test_diet.py` 同步模板/脚本/样式断言并全部通过；同步 `docs/FRONTEND_GUIDELINES.md`。

**V3.3 饮食：食物列表收藏按钮与「我的收藏」分类（2026-12-26）**：① 添加食物弹窗分类 chips 在「我的自定义」右侧新增「我的收藏」`data-scope="favorite"`（带数量 `favorite_count`），切换后调用 `GET /api/diet/foods?scope=favorite` 只展示当前用户收藏的可见食物，空态提示「点击食物右侧的 ☆ 即可收藏」。② 搜索结果与分类浏览的每一行食物在「＋」右侧新增星标按钮 `.diet-result-fav`（`data-fav`，已收藏实心金色 ★、未收藏灰色空心 ☆，`aria-pressed`），点击阻止选中食物并直接调用 `POST/DELETE /api/diet/foods/{food_id}/favorite`（请求期间禁用防连点），成功后同步星标状态、`favoriteCount` 与分类 chips 计数；在「我的收藏」中取消收藏立即移除该行并刷新列表与空态。桌面与手机端共用脚本，手机端星标与加号同为 34px 圆形热区，并在手机端 `diet.css` 补齐 `border: 0`、`background: transparent`、`appearance: none`、`outline: none`、`box-shadow: none` 与透明点按高亮以去掉浏览器默认方形黑框（手机端 `diet.css` 版本升至 `?v=20261226g`）；静态资源 `diet.js` 升至 `?v=20261226f`；`tests/test_diet.py` 补充收藏前端标记与样式断言；同步 `docs/FRONTEND_GUIDELINES.md`。

**V3.2 饮食：速食快餐更名「中西餐/快餐」并拆分中餐 / 西餐（2026-12-26）**：① `taxonomy.py` 将大类「速食快餐」更名为「中西餐/快餐」，小类由 4 个调整为 5 个（速冻米面、方便速食、中餐、西餐、熟食小吃），删除旧小类「中西快餐」；CDC「快餐食品」与旧分类名按食物名称分流：拉面/汤面/炒饭/米线等中式关键词归「中餐」，其余归「西餐」，`classify_category` 兼容旧名「速食快餐 / 中西快餐」。② 迁移 `scripts/migrations/20261235_diet_taxonomy_chinese_western_fastfood.sql` 幂等回填存量：一级分类更名、原「中西快餐」按名称回填「中餐」或「西餐」并更新列 COMMENT；`reference_source.py` 参考食物分类同步（拉面 → 中餐、焗肉酱意粉 → 西餐、方便面 → 中西餐/快餐-方便速食）。`tests/test_diet.py` 补充分类映射、旧名兼容与迁移 SQL 断言；同步 `docs/ARCHITECTURE.md`、`docs/数据库建表设计.md`。

**V3.1 饮食：手机端热量环放大 + 问问 AI 多行自动增高输入框（2026-12-26）**：① 手机端饮食页环形热量进度由 124px 放大到 `clamp(156px, 48vw, 184px)`，描边加粗至 8.5，新增内圈柔和径向底与浅阴影、数字放大至 `clamp(30px, 9.4vw, 38px)`，余量改为浅色胶囊（空文案 `:empty` 隐藏、无目标灰底、超出目标珊瑚色底），汇总区上下留白与间距同步放宽（桌面端环形圈不变）。② 饮食自定义食物与管理员官方食物库弹窗的「问问 AI」输入框由单行 `<input>` 改为 `<textarea rows="1">`（`#dietAiInput` / `#sdAiInput` 新增类 `diet-ai-input` / `sd-ai-input`）：文字随输入自动换行并随内容增高（桌面最高 132px、手机 `min(132px, 28vh)`，超出内部滚动），Enter 改为换行，`Ctrl/Cmd+Enter` 或点「询问」触发单次 AI 调用，`input`/`compositionend` 触发局部 `fitAiInput()`（中文输入法组字结束再算），清空/重置时恢复单行高度；按钮底对齐，双端布局一致。静态资源 `diet.css`/`diet.js` 升至 `?v=20261226e`，`system_diet.css`/`system_diet.js` 升至 `?v=20261226c`（修复官方食物库列表渲染引用未定义变量 `aliasText` 导致列表为空的问题）；`tests/test_diet.py` 补充多行输入框、局部增高脚本与手机端环形圈样式断言；同步 `docs/FRONTEND_GUIDELINES.md`。

**V3.0 饮食：官方食物库管理员入口与食物收藏子表（2026-12-26）**：① 管理员官方食物库：新增页面 `GET /system/diet`（桌面模板 `system/diet.html`、手机模板 `mobile/system/diet.html`，侧栏「系统设置 → 官方食物库」、手机「我的 → 系统设置」抽屉入口，`active=system_diet`）与接口 `/api/system/diet/foods`（管理员门禁 + `get_admin_user`）：列表（关键词/别名搜索、两级分类筛选、分页、来源统计）、新建、详情、整单编辑、删除，仅作用于 `owner_user_id IS NULL` 的官方食物；新建支持与用户自定义食物同套「✦ 问问 AI」单次估算（`POST /api/system/diet/foods/ai`，复用 `diet.food_ai` / `diet_food_ai.v1`）；管理员新建官方食物 `source=official`（迁移 `scripts/migrations/20261234_diet_official_foods_favorites.sql` 放宽 CHECK 并更新列注释），重名 409，删除时历史饮食记录保留快照并解除关联；② 食物收藏子表 `diet_food_favorites`（`(user_id, food_id)` 唯一、双侧 FK CASCADE、`created_at` 索引，含表/列 COMMENT）：新增 `POST/DELETE /api/diet/foods/{food_id}/favorite`（幂等）与 `GET /api/diet/foods?scope=favorite`，搜索/浏览/详情返回 `is_favorited`，详情新增 `is_official`；删除食物（含官方）清理关联收藏；③ 现有饮食页 `/diet` 双端模板、样式与脚本本轮不改，仅后端提供收藏与官方库能力；新增测试覆盖官方 CRUD/收藏/删除清理/迁移/模板/路由与门禁，同步文档。

**V2.99 饮食：修复份量克数精度与桌面蛋白质进度条，新增已摄入热量环形进度圈（2026-12-26）**：① 自定义食物「常用份量克数」输入由 `min=0.1 step=1` 改为 `min=0 step=0.1`，修复输入整数（如 120）时浏览器报「最近有效值为 119.1 和 120.1」的问题；热量、蛋白质、脂肪、碳水、膳食纤维、钠、常用份量克数 7 个数值字段统一 `type=number inputmode=decimal min=0 step=0.1` 支持 1 位小数，`diet.js` 新增 `dec1` 提交前按 1 位四舍五入并校验份量克数 >0，双端模板同步，接口与落库精度不变（份量克数 1 位）。② 桌面端 `diet.css` 顶部补 `:root` 饮食页专用变量（`--mint / --mint-deep / --mint-soft / --muted / --ink / --text / --line-soft`），修复 `--mint` 未定义导致蛋白质进度条 `.diet-bar i` 填充色透明、进度看不见的问题（脂肪/碳水因写死色值一直可见）。③ 饮食汇总卡「已摄入」改为圆环油表样式：模板在 `.diet-kcal` 内新增 SVG `#dietRingFill`（`#dietKcalRing` 容器）与居中数字/目标，`renderDaily` 按 已摄入/目标 计算 `stroke-dashoffset` 顺时针填充，超出目标 `.is-over` 变珊瑚色，未设目标 `.is-empty` 隐藏填充；桌面环径 148px、手机 124px，移动端同步。双端 `diet.css`/`diet.js` 版本升至 `?v=20261226d`；`tests/test_diet.py` 增加 1 位小数 CRUD 测试及模板 step、环形节点、桌面 CSS 变量与 `.diet-ring-*` 样式断言；同步 `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V3.27 健身_行动计划角色提示词调优（2026-12-31）**：① `training_coach_action` 角色更名为「健身_行动」，描述同步为「陪用户聊健身与答疑，也能直接动手查数据、做计划、维护动作库与训练记录」。② 提示词重写为「聊天 + 行动」定位：首段明确既能聊天答疑也能调用平台工具办事；「你能做的事」按页面当前授权列出全部能力（聊健身、看数据、做计划、管动作库、改记录与导入、动作细节与练法、`ask_user`），覆盖 17 个读写/交互工具与 `custom_fitness_plan`、`tanchengyi_fitness` 两个技能，删除旧提示词里未授权的游泳计划修改/随记/健康档案保存；「使用方式」说明这些工具与技能按需选用，不是每轮都要用、也不是只能用来做计划，聊生活常识直接答、不硬套工具，完整计划方案优先走「定制健身计划」技能、简单计划操作与其他写工具确认后可直接调用，保留写操作先确认、数据默认最近 2 个月、语气与安全提醒。③ 模板升级 `persona_training_coach_action.v3`（删除 v2 与旧映射），种子 `COACH_ACTION_TOOLS` 补 `search_skill_knowledge` 并同步角色名/描述/提示词 ID（问答版种子名同步为「健身_问答」），`tests/test_agent_personas.py` 同步断言；生产库角色保存为 v6。

**V2.100 健身问答角色与内置知识库定位调整（2026-12-30）**：① `agent_chat.v21`（删除 v20）调整「内置知识库」定位：检索仍是通用知识问题的优先动作，但知识库只是参考依据之一，检索后评估命中片段是否切题、正确且足够全面；够用结合片段与通用知识作答，无关/片面/过泛/未完整或空结果时说明知识库覆盖有限并直接用自身通用知识补充完整，区分来源、不把补充说成知识库内容，也不硬引知识库；「回答要求」中“以工具返回为唯一依据”收窄为仅针对用户个人记录/档案数据，通用健身知识允许用自身知识补充。② 健身教练·问答版角色提示词同步更新（模板 `persona_training_coach_qa_v1.txt`，生产库新版本）：保留先检索知识库、较高检索触发率与最近 2 个月取数窗口，新增充分性判断、不因知识库没写而缩小回答范围、空结果/覆盖有限时用自身通用健身知识正常回答（可注明非来自平台知识库），个人数据仍只以工具事实为准。同步 `loader.py`、`graph.py`、测试与文档。

**V2.98 知识库检索思考提示显示库名（2026-12-26）**：复用现有 LangGraph `custom` 流与思考框，不改 SSE 协议和前端结构。`search_knowledge` 执行前按 `knowledge_kb_keys` 授权范围和可选 `kb_key` 解析库名并发送「正在检索知识库：健身原理、营养基础（共 2 个）」，执行后按命中 `chunks[].kb_name` 发送「已检索知识库：健身原理 3 块、营养基础 1 块，正在整理结论」（空结果标「未命中内容」，参数非法/未授权标「知识库检索未执行：原因」）；`graph._emit_thinking` 收到 `search_knowledge` 工具结果后不再覆盖为通用「已拿到工具结果」，摘要保留到正文开始。新增 `knowledge.search.scope_bases` 公共封装与 `tests/test_knowledge_tools.py` 图内 `custom` 流断言；同步 `docs/AI_ARCHITECTURE.md`、`docs/AIplan.md`。

**V2.88 custom_fitness_plan 提示词优化（2026-12-26）**：计划技能提示词改为纯 txt 分节文本，移除 Markdown 表格/反引号/加粗等富文本语法并恢复正常换行（修复 V2.87 同步时被压平成单行的问题）；档位、目标参数、时长与动作数、工具路由改为逐条纯文本说明，压缩冗余、统一术语，规则保持不变；新增“技能正文不含 Markdown 语法”测试；生产库计划技能升至 v9 并刷新缓存。

**V3.21 营养师饮食只读工具与提示词优化（2026-12-30）**：① 新增 `app/modules/agent/tools/diet.py` 两个只读工具并注册进 `ALL_TOOLS` / `catalog` / SSE 标签：`get_diet_goal`（读取饮食目标设定与 `target_date` 当天生效的训练日/休息日标准，复用 `diet/service.py::goal_info`，未设置目标时 `saved=null`）与 `get_diet_records`（按 `start_date/end_date` 或 `days_back`、`meal_type`、`limit` 读取当前用户饮食记录，返回 `records[]` 与按日 `days[]{intake,meals}` 汇总，仅含饮食记录不含补剂，`user_id` 仅从 `RunnableConfig` 注入）。② 营养师 `nutrition` 种子/角色显式授权这 2 个工具及既有只读/交互工具（共 10 个），不开放写工具，知识库仍为 `nutrition_basics`/`sports_nutrition`；提示词 `persona_nutrition_v1.txt` 重写为长期饮食顾问定位：个人问题按需调用 `get_diet_goal` / `get_diet_records` 并结合体重、运动、状态看趋势，未记录不补造数字；通用营养问题优先 `search_knowledge`，检索结果不切题/不全面/为空时如实说明并用自身营养学知识补充完整（不硬引、不伪造来源）；不设固定输出模板，任何问题都可正常回答，保持可执行、务实、不制造焦虑，疾病/用药/孕期/进食障碍等建议就医或咨询注册营养师。③ 新增 `tests/test_agent_diet_tools.py` 与营养师提示词/授权断言，同步 `AI_ARCHITECTURE`、`AIplan`。

**V3.26 官方动作库补充哈克深蹲与常用动作命名（2026-12-30）**：官方动作库补充「哈克深蹲」（下肢/膝主导/固定器械/3_star）与「反哈克深蹲」（臀部/膝主导/固定器械/2_star）；既有官方动作「器械坐姿飞鸟」统一命名为「蝴蝶飞鸟机」，「超伸」统一命名为「山羊挺身」，旧名保留在别名中且不改变原行动作 id 与用户状态；官方种子 397→399 条（力量 385 + 热身/康复 14），主流程度 3/2/1 星 = 147/120/132。新增幂等迁移 `scripts/migrations/20261253_training_library_add_hack_squat_variants.sql`；同步更新测试与文档。

**V3.25 官方动作库清洗与重新分级（2026-12-30）**：对 `seed_data.INITIAL_EXERCISES` 官方动作进行新一轮清洗：① 删除全部原 `1_star` 小众动作 229 条；② 清理重复/高度重复/疑似重复动作 233 条（同动作不同译名、步骤完全相同、仅附件/握距/单臂/角度重复变体等，保留标准 3 星主项及热身/康复专项动作）；官方种子由 859 条精简为 397 条（力量 383 + 热身/康复 14）。③ 对保留的 397 条全部重新贴主流程度标签：3_star 最主流 146 条 / 2_star 常见 119 条 / 1_star 小众 132 条。新增幂等迁移 `scripts/migrations/20261252_training_library_cleanup_retag.sql`：先清理待删官方动作对应用户状态，按名称精确删除 `owner_user_id IS NULL` 的 462 条官方动作（保护同名用户自定义动作），按 VALUES 回填 397 条分级，其余既有官方动作仅在空值/非法值时兜底 `2_star`；同步更新测试与文档。

**V3.24 动作库主流程度独立列与筛选（2026-12-30）**：管理员端与用户端桌面动作表新增独立「主流程度」列，表头「主流程度」，内容只显示星级 `★★★/★★/★`（`.stl-stars` / `.tl-stars`），不再混在部位与分类标签中；手机端卡片只显示星级标签。两个列表接口 `GET /api/training-library`、`GET /api/system/training-library` 新增 `popularity` 查询参数（支持字典 code 或 label，非法值 400，仅官方动作命中），桌面与手机筛选栏新增「全部主流程度」下拉并接入重置；资源版本 `?v=20261252a`，SW `sh-static-v55`；同步测试与文档。

**V3.23 官方动作常用程度三颗星（2026-12-30）**：① 统一业务字典新增类型 `training.popularity`（`actions` 维护入口 `/system/dictionaries`，admin 改名即时生效）：`3_star` ★★★ 最主流 / `2_star` ★★ 常见 / `1_star` ★ 小众，`extra.stars` 为 3/2/1；`registry.py` 幂等补齐。② `training_library` 新增可空列 `popularity varchar(16)`（仅官方动作维护；用户自定义动作创建/更新 schema `extra=forbid` 拒绝该字段且响应为空串），迁移 `scripts/migrations/20261251_training_library_popularity.sql` 加列并按 859 条种子名称回填：3_star 157 / 2_star 473 / 1_star 229，其余既有官方动作兜底 `2_star`；`seed_data.INITIAL_EXERCISES` 同步写入 `popularity`。③ 接口响应新增 `popularity`（label）与 `popularity_code`，`options` 新增 `popularity_options`；管理员新建官方动作 `popularity` 必填、更新可改，非法值 400；字典项被官方动作引用时删除 409。④ 用户端（桌面/手机）动作标签与详情展示星级标签，管理员端列表/详情展示并在新建/编辑表单增加「常用程度」下拉；AI 只读工具 `get_training_library` 返回两字段，写工具继续拒绝。资源版本 `20261251a`，SW `sh-static-v54`；同步测试与文档。

**V3.22 AI 会话图片理解（2026-12-30）**：① 文件模块 `purpose` 新增 `chat_image`（对话图片），迁移 `scripts/migrations/20261250_agent_chat_images.sql` 同步 `files.purpose` 注释；`config.py` 新增 `agent_max_images=3`。② 后端：`agent/schemas.py` 的 `MessageIn` / `EditIn` 支持 `images`（`file_id` 列表，去重保序，文字可为空但图文至少其一）；`service.py` 校验数量、归属（非本人 404）、用途（非 `chat_image` 400），斜杠命令与 `ask_user` 等待回答期间禁带图；带图轮次校验当前模型声明 `vision` 能力，不支持返回 400；消息只在 `HumanMessage.additional_kwargs["images"]` 存 `file_id`，`graph.py` 调模型时用 `required="vision"`，并把**最近一条用户消息**的图片读成 `data:image/webp;base64,...` 拼成 `text + image_url` 多模态块（历史轮次仅文字）；`GET .../messages` 每轮返回 `images`；`/agent` 页面上下文新增 `vision_models`。③ 提示词升级 `agent_chat.v22`（新增「图片消息：先看图，再回答」，删除 v21 文件与映射）。④ 前端（桌面 + 手机模板与两份 `agent.css` 同步）：输入区新增图片按钮/粘贴/拖拽上传，待发缩略图可删除，用户气泡展示缩略图点击看大图，就地编辑可增删图片，当前模型不支持图片时前端拦截提示；静态资源版本 `?v=20261230a`，SW 升 `sh-static-v51`。⑤ 新增 `tests/test_agent_chat_images.py`，同步 `test_agent_personas.py` / `test_training_library.py` 与文档（API_REFERENCE、AI_ARCHITECTURE、AIplan、数据库建表设计）。

**V2.87 职责拆分与提示词维护入口收口（2026-12-26）**：① 角色提示词只承担职责与路由：行动版（生产库 v3，模板 `persona_training_coach_action_v2.txt`，删除旧 v1）移除「计划连续性」整节及动作来源展开，改为“计划动作来源、分化判断、同部位回看、动作轮换等细则统一由「定制健身计划」技能承担”，保留“只拉最近 2 个月”等角色层规则；② 计划技能 `custom_fitness_plan`（生产库 v8，`SKILL.md` 同步）承担全部计划细则，取数窗口统一为最近 2–4 周（最长 2 个月），分化补充“数据不足看档案频率与偏好、仍判断不了再问一句或补最久没练的部位”，`search_knowledge` 标注“无该工具时跳过”；③ 提示词维护收口为页面唯一入口：数据库（`/system/personas`、`/system/skills`）为唯一真源，`seed_agent_personas.py` / `seed_agent_skills.py` 改为仅初始化缺失项、已存在一律跳过不覆盖，提示词文件与 `SKILL.md` 仅作首次创建模板；种子里的两个健身教练模板配置同步为页面当前版本；④ 新增种子不覆盖已有记录的测试并同步文档。

**V2.86 健身教练·行动版与问答版（2026-12-24）**：在同一套内置角色体系下新增两个独立内置角色（原「健身教练」保留不变）。① 健身教练·行动版 `training_coach_action`（排序 6）：定位帮用户定健身计划并推动落地；`tool_grants` / `skill_grants` 沿用健身教练当前全部读写工具与技能（`custom_fitness_plan`、`profile_fitness`、`tanchengyi_fitness`），`knowledge_grants=[]` 不勾选任何内置知识库；提示词 `persona_training_coach_action.v1` 规定计划请求仍只走「定制健身计划」技能（角色层不排版、不查动作库、不直接调计划写工具），保留分化连续性与动作库唯一来源要求，明确不调用 `search_knowledge` / `get_knowledge_chunks`，动作细节用「谭成义健身」技能与动作库要点。② 健身教练·问答版 `training_coach_qa`（排序 7）：定位只做健身答疑；`tool_grants` 为全部 15 个只读工具 + 交互工具 `ask_user`（不含任何写入工具），`skill_grants=[]`，`knowledge_grants` 显式勾选全部 4 个内置知识库（`fitness_principles`、`nutrition_basics`、`sex_differences`、`sports_nutrition`）；提示词 `persona_training_coach_qa.v1` 明确无写工具与技能、要排/改计划时引导切到「健身教练」或「健身教练·行动版」，原理走 `search_knowledge` / `get_knowledge_chunks`，动作细节走 `search_skill_knowledge` / `get_skill_chunks`（`tanchengyi_fitness`）与 `get_training_library`。③ `loader.py` 注册两个新提示词，`scripts/seed_agent_personas.py` 新增两个角色条目（幂等，部署后执行种子写入生产库），`tests/test_agent_personas.py` 新增提示词路由、工具/技能/知识库授权断言。

**V2.74 用户头像上传与展示（2026-12-30）**：`users` 新增 `avatar_file_id`（可空 FK `files.id`，约束 `fk_users_avatar_file`，`ON DELETE SET NULL`；迁移 `scripts/migrations/20261230_add_user_avatar.sql`），复用统一文件模块 `purpose=avatar` 校验 JPG/PNG/WebP ≤5MB、去 EXIF、转 WebP 原图与缩略图。新增 `POST /api/profile/avatar`（Multipart `file`，上传并设置头像，替换旧头像时清理旧文件）与 `DELETE /api/profile/avatar`（移除头像并清理文件）；`POST /api/profile` 响应补充 `avatar_file_id`、`avatar_url`。桌面与手机账号资料页左栏支持更换/移除头像（头像加载失败或无头像回退昵称首字），桌面/手机顶栏与手机「我的」页同步显示头像，缩略图走本人隔离的 `GET /file/{id}/thumb`；注销/管理员删除账号时先置空头像引用再清理用户数据。新增 `tests/test_profile_avatar.py` 5 项；同步更新 README、ARCHITECTURE、API_REFERENCE、数据库建表设计、FRONTEND_GUIDELINES。

**V2.70 知识库拆分、计划动作库唯一来源与健身教练提示词（2026-12-23）**：① 内置知识库「营养基础」`nutrition_basics` 拆分：保留一般营养 3 篇（`01-能量平衡与宏量营养素基础.md`、`02-中国居民膳食指南与营养素参考.md`、`03-地中海饮食、DASH与健康素食.md`），原健身/运动/补剂相关 7 篇迁入新库 `sports_nutrition`「运动营养与补剂」（蛋白质与肌肉合成、碳水脂肪与水、增肌减脂饮食策略、补剂常识与常见误区、运动人群蛋白质与碳水需求、运动补水电解质与能量可用性、运动补剂证据分级与使用原则）；知识库分类新增 `sports_nutrition`（`service.CATEGORY_LABELS` 标为「运动营养」），迁移 `scripts/migrations/20261227_knowledge_split_sports_nutrition.sql` 清理 `nutrition_basics` 旧文档并更新列注释，部署时 `sync_knowledge.py --update` 重新导入两库。② 平台技能 `custom_fitness_plan` 重写动作来源规则：当前用户已启用的健身动作库 `training_library` 是计划动作唯一来源（按目标部位/可用器械/动作模式查 `get_training_library`，主训练、矫正与替代动作全部取自返回 `items` 并沿用规范名称与 `steps/cues/common_mistakes/alternatives`），库内无合适动作时先放宽筛选再说明缺口并建议添加/启用，不编造库外动作；移除 `search_skill_knowledge` 动作细节路径，知识库只补充训练原理/营养依据（最多一次）。③ 健身教练提示词升 `persona_training_coach.v8`（删除 v7 文件与 loader 映射，测试与种子同步）：计划仍路由 `custom_fitness_plan`，通用原理/常识/营养/男女差异/补剂走 `search_knowledge` 精准触发（只问个人数据不检索、一次回答最多 1–2 次、空结果至多换词一次），发力感/泵感/意念-肌肉/三分化练法仍走「谭成义健身」技能且动作库 cues 够用时不重复调用。④ 同步补充知识库触发边界文档：模型按需调用而非每轮固定 RAG，关键词强命中跳过 embedding、短时缓存 300 秒、默认 4 块/2500 字预算，避免过度检索耗 token。

**V2.68 饮食食物库补充常见菜与两级分类（2026-12-23）**：① 新增中国疾控中心营养与健康所「食物营养成分查询平台」补充类目（categoryOne 21~29：婴幼儿食品、小吃甜点、速食食品、饮料、含酒精饮料、糖/果脯/蜜饯/蜂蜜、油脂、调味品、其它），由 `app/modules/diet/cdc_source.py` 抓取列表与详情，部署时执行 `scripts/import_diet_foods.py --cdc --ensure-cdc` 幂等导入；与第 6 版同名食物按 `name_norm` 去重（保留先导入版本），新增约 459 条（水饺/包子/蛋糕/面包/汉堡/披萨/三明治/方便面/薯片/巧克力/冰淇淋/饮料/调味品等），来源 `cn_food_composition_cdc`、`food_code=cdc_<平台ID>`，能量 `kJ / 4.184` 换算 kcal。② `app/modules/diet/taxonomy.py` 把两类来源统一为 10 大类 + 小类两级分类（主食谷薯、蔬菜菌藻、水果、肉蛋奶豆、坚果种子、油脂调味、零食甜点、速食快餐、饮料酒水、其他；原 15+9 个一级类目与 61+个二级类目收拢为 10 大类 34 小类），迁移 `scripts/migrations/20261225_diet_foods_expand_taxonomy.sql` 更新 `source` CHECK 约束、列注释并幂等回填存量分类。③ `GET /api/diet/foods` 的 `categories` 增加 `children:[{name,count}]` 并按固定分类顺序返回；`/diet` 添加食物弹窗改为两级 chips（先大类、再小类，支持 `category_l1` + `category_l2` 筛选），桌面与手机模板新增 `#dietSubCategoryChips`，窄屏横向滚动不溢出。④ 新增 `app/modules/diet/reference_source.py` 精选官方参考食物 12 条：日本文部科学省 MEXT 的意大利面（干制/水煮/炒制）、新鲜意面（生）、拉面（中华面，水煮）、方便面（油炸，含调料，煮后）、乌冬面（水煮）；USDA FDC 的拉面（牛肉汤面/鸡肉汤面）；香港食物安全中心的港式奶茶、珍珠奶茶、焗肉酱意粉。`source` 约束新增 `jp_mext_2020 / usda_fdc / hk_cfs`（迁移 `scripts/migrations/20261226_diet_foods_reference_sources.sql`），由 `scripts/import_diet_foods.py --reference --ensure-reference` 幂等导入并预置常用份量；原始出处与密度/许可提示保存在 `raw_values.detailUrl` / `raw_values.note`。测试 `tests/test_diet.py` 13 项通过。


**V2.97 饮食：分类合并 + 自定义食物「问问 AI」（2026-12-26）**：① 食物分类把「坚果种子」与「油脂调味」合并为「脂肪来源」大类（小类保留树坚果、种子、植物油、动物油脂、调味品），两级分类由 10 大类收拢为 9 大类；`taxonomy.py` 映射同步更新，迁移 `scripts/migrations/20261232_diet_taxonomy_fat_sources.sql` 幂等回填系统食物并更新列 COMMENT。② 自定义食物表单新增「✦ 问问 AI」：折叠面板内输入食物名称或描述，点「询问」或回车触发一次 `POST /api/diet/foods/ai`（新 AI 功能键 `diet.food_ai`，提示词 `diet_food_ai.v1`，单次结构化调用，输出只含自定义食物表单字段：名称/别名/每 100g 热量与三大营养素/纤维/钠/常用份量名与克数；不落库、不进会话；无法识别 400、模型失败 502、路由未配置 503；迁移 `20261233_diet_food_ai_route.sql` 默认沿用 `import.text` 路由，可在 `/system/ai` 单独调整）；结果先展示预览卡，用户点「取消」清空或点「保存该食物」自动回填下方表单输入框（不直接保存到食物库）；请求中禁用按钮防重复调用，`seq` 防竞态，离开自定义步即作废。双端模板与 `diet.js`/`diet.css` 版本升至 `?v=20261226c`；`tests/test_diet.py` 补充分类合并、迁移 SQL、AI 估算归一化与单次调用参数测试；同步 `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`、`docs/AI_ARCHITECTURE.md`、`docs/AIplan.md`、`docs/API_REFERENCE.md`、`docs/数据库建表设计.md`。

**V2.95 系统配置保存成功改为居中弹窗反馈（2026-12-26）**：`App` 新增统一结果提示弹窗 `App.alertDialog({ title, message, confirmText, ok })`（桌面 `common.js` 与手机 `app.js` 同步实现：对勾圆形图标、标题、说明、单按钮「知道了」，支持遮罩/按钮/Esc 关闭），桌面与手机均强制居中轻卡片，不跟随底部抽屉；内置角色（含通用对话保存/新建）、内置技能（代码技能元信息保存与提示词/声明式技能保存、新建）、知识库（新建/保存、文档保存/上传、重建）、AI 配置（来源/模型/路由保存、配置应用）的成功反馈全部由底部 toast/编辑区底部结果改为 `App.alertDialog` 弹窗，错误校验与删除提示保持原样。静态资源 `base.css?v=20261226b`、`common.js?v=20261226d`、`mobile/css/base.css?v=20261226b`、`mobile/js/app.js?v=20261226a`、`mobile/css/ui-v3.css?v=20261226f`，四个系统脚本 `?v=20261226a`，SW 缓存 `sh-static-v42`；1400/390 浏览器实测弹窗垂直居中（偏移 0）、无底部 toast、无横向溢出、0 脚本错误。

**V2.94 桌面网页端移除底部导航（2026-12-26）**：桌面模板 `app/templates/base.html` 不再引入底部导航/底部抽屉模板，删除 `app/templates/layout/bottom_tabs.html`；桌面样式 `app/static/css/layout.css` 彻底取消 ≤768px 隐藏侧栏与显示底部 6 项 Tab 的规则，窄窗也保持桌面固定侧栏（可收起为 52px 图标条），`common.js` 的 `sidebar()` 移除窄屏禁用分支，跨断点仍按 `sidebar-collapsed` 正常收起/展开；手机端独立模板与 `mobile/layout/bottom_tabs.html` 保持不变。静态资源 `layout.css?v=20261226a`、`common.js?v=20261226c`，SW 缓存 `sh-static-v41`；更新 `tests/test_mobile_templates.py`、`tests/test_diet.py`、`tests/test_training_library.py` 断言桌面无底部导航/侧栏常驻，并同步 `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V2.91 未读提示统一改为主题色小圆点（2026-12-26，仅手机端，桌面端零改动）**：每日建议未读标识与三个状态快捷入口（心情记录 / 食欲状况 / 肌肉疼痛状况）的今日未填提示，由红色感叹号改为 10px 圆形小圆点，背景 `var(--m-accent-deep)`（与「每日建议」文字同色系），白色 1.5px 描边 + 轻阴影、右上角定位且不拦截点击；模板 span 与 `quick-state.js` 动态节点均不再写入 `!`。静态资源 `ui-v3.css?v=20261226d`、`quick-state.js?v=20261226b`，SW 缓存 `sh-static-v38`；测试同步断言圆点无感叹号文本与主题色背景。

**V2.90 手机端状态快捷入口未填未点开提示（2026-12-26，仅手机端，桌面端零改动）**：新增 `state_quick_view` 表（迁移 `scripts/migrations/20261231_state_quick_views.sql`，`(user_id, type, date)` 唯一）与幂等接口 `POST /api/state-record/quick-viewed`（body `{type, date}`），只记录点开动作、不存业务内容；`state_record.service.quick_prompts` 在手机端首页/饮食页/训练页渲染时判定「当天已有对应记录或已点开过」为不提示，否则给首页「心情记录」、饮食页「食欲状况」、训练页「肌肉疼痛状况」入口加珊瑚色小感叹号（与每日建议未读小标同款）。点开弹窗立即清除并上报，不依赖是否保存；训练页切换日期同步按钮日期且仅选中今天时显示。静态资源 `ui-v3.css?v=20261226c`、`quick-state.js?v=20261226a`、`training.js?v=20261226a`，SW 缓存 `sh-static-v37`。

**V2.89 手机端每日建议未读标识（2026-12-26，仅手机端，桌面端零改动）**：`daily_advice` 新增 `viewed_at`（迁移 `scripts/migrations/20261231_daily_advice_viewed_at.sql`），每次真正新生成建议重置为空；`GET /api/daily-advice` / `POST /api/daily-advice/viewed` 返回 `unread`，打开每日建议浮层看到 `ready` 正文或手动重新生成成功后标记已查看。运动总览页右上角「每日建议」胶囊按钮在 `unread=true` 时右上角显示珊瑚色小感叹号（16px 圆点 + 白色描边），清除后隐藏；模板、脚本与样式同步更新，静态版本 `ui-v3.css?v=20261226b`、`advice.js?v=20261226a`，SW 缓存 `sh-static-v36`。新增 `tests/test_daily_advice.py` 未读/已读/重新生成断言与 `tests/test_mobile_templates.py` 模板断言。

**V2.88 手机端游泳 / 舞蹈页头按钮与标题同行（2026-12-26，仅手机端，桌面端零改动）**：手机模板 `mobile/swim/index.html`、`mobile/dance/index.html` 页头改为 `page-head sport-head`，`ui-v3.css` 新增手机端规则令返回键独占第一行，标题在第二行左侧、`＋ 计划 / ＋ 记录 / ✦ AI 导入` 按钮组固定右侧同一行（不换行、不遮挡标题，按钮既有细描边外观不变）；归档页 `?records=1` 保持隐藏操作区。390×844 与 320×844 实测标题与按钮同行、0 横向溢出、0 脚本错误。静态版本 `ui-v3.css?v=20261226a`，SW 缓存 `sh-static-v35`；新增 `tests/test_mobile_templates.py` 页头同行断言。

**V2.87 训练开始前「准备 / 开始」动态过渡（2026-12-25，仅手机端，桌面端零改动）**：点击「自由训练」或按计划训练选择「开始」后，不再直接跳进工作台，先全屏展示 `#tmPrep` 过渡层：准备阶段 1 秒（薄荷呼吸光环 + 收缩进度环，圆圈顶部白底圆形倒计时数字「2」，底部「即将开始 · 可点击右上角跳过」，右上角「跳过 ›」可直接进入开始阶段），随后切到「开始」阶段停留 1 秒（薄荷实心圆、顶部数字变实心薄荷「1」+「开始今天的训练」+ 动作/组数统计或自由训练说明），共 2 秒后创建 session 并进入原训练工作台。顶部胶囊显示「按计划 · 计划名 / 自由训练」；过渡期间不创建会话、不计入训练时长，真实计时从进入工作台开始；若从其他训练中途确认放弃再开始，先清掉旧会话与停靠条再播过渡；已在进行中的会话点入口/返回仍直接打开工作台，不重播过渡。静态版本 `training_mode.js?v=20261225c`、`training_mode.css?v=20261225c`，SW 缓存 `sh-static-v34`；新增 `tests/test_mobile_templates.py` V2.71 断言覆盖过渡层结构、倒计时数字与 1 秒定时，`tests/test_training_library.py` 同步缓存版本。

**V2.86 训练模式按计划保存转为记录态与时间重置（2026-12-25，仅手机端行为 + PUT 可选 status）**：① 按计划训练结束保存由 `POST /api/training` 新建记录改为 `PUT /api/training/{planId}`：请求体沿用当前动作/热身/备注/起止/时长，并新增可选 `status: recorded`；`PlanSaveIn` 增加可选 `status`（`planned`/`recorded`），`service.update_plan` 随编辑更新状态，已记录不可改回计划（400），记录态未给结束时间时补当前时刻；原计划在训练期间被删除（PUT 404）时前端自动回退 POST 另存避免丢内容。小结弹窗「保存至」显示「原计划更新为训练记录」，成功提示「计划已更新为训练记录」。② 训练工作台计时区新增「重置时间」按钮（暂停右侧），二次确认后将累计计时与暂停累计归零、开始时刻重置为当前并保持运行/暂停状态，已填动作与备注保留。③ 同步新增 `tests/test_training_flow.py::test_update_plan_can_transition_planned_to_recorded`、`tests/test_mobile_templates.py` V2.71 断言；静态版本在 V2.87 中升至 `training_mode.js?v=20261225c`、`training_mode.css?v=20261225c`，SW 缓存升至 `sh-static-v34`。附带「准备 / 开始」起练过渡界面方案图两张，随后在 V2.87 落地代码。

**V2.85 手机端首页 / 状态 / 健身 / 账号资料精修（2026-12-24，仅手机端，桌面端零改动）**：① 首页 `/body`：围度记录/目标围度按钮左对齐（与基础记录/期望指标同左缘），身高卡不展示，页头说明改为体重/BMI/体脂/围度最近记录。② 状态记录：手机端列表、筛选 chips、记录类型下拉与分组彻底排除已迁出的食欲/情绪/肌肉疼痛（`GET /api/state-record` 新增可选 `exclude` 逗号分隔类型参数，非法 400；手机模板传入 `state_types` 仅保留炎症/恢复，列表固定 `exclude=appetite,mood,myalgia`），桌面端仍五类。③ 健身训练：肌肉疼痛入口文案改「肌肉疼痛状况」；手机端去掉 kg/磅单位切换，重量助手固定 kg（桌面端保留切换）；`training.css` V2.70 重做计划/记录弹窗（标题/浅灰 42px 输入框/发丝分割动作行/四列负荷/自适应高度文字域/全宽虚线添加动作/sticky 底部按钮），热身与备注文字域不设固定高度，320/390 完整展示；新建计划不展示心率热量与训练时间，新建记录时间紧邻所属日期下方。④ 手机账号资料页重设计：浅薄荷头像区 + 元信息 + 白底发丝分割基本资料/修改密码表单（浅灰 42px 输入框、右对齐 40px 薄荷主按钮）+ 底部退出登录/注销账号居中操作行，保留原字段与注销弹窗。验证 390/320 零横向溢出、零脚本错误，新增模板与状态排除单测；静态版本 `ui-v3.css?v=20261224m`、`mobile/js/app.js?v=20261224f`、`training.css?v=20261224f`、`profile.css?v=20261224c`、`state_record.js?v=20261224d`，SW 缓存 `sh-static-v30`。

**V2.84 手机端用户问题气泡底色指定（2026-12-24，仅手机端）**：用户问题气泡底色由 `#f5fbfa` 调整为 `#e4f5f2`，圆角形状（`18px 18px 4px 18px`）、内边距 10px 15px、文字色 `#25413c` 不变。静态资源 `ui-v3.css?v=20261224l`、SW 缓存 `sh-static-v29`。

**V2.83 手机端首页 / 数据分析 / 饮食 / 状态入口整改（2026-12-24，仅手机端，桌面端零改动）**：① 首页 `/body`：移除身高卡，基础记录/期望指标按钮移到当前体重上方；趋势折线图、身材维度、达成成就拆为独立手机页 `/body/analysis`（数据分析，返回 `/body`；桌面请求 303 → `/body`），首页底部统一 `.home-entry-row` 入口「数据分析 / 生理周期」；页头右侧放心情记录快捷按钮与导出 Excel。② 饮食页：修复餐次卡片无内边距/文字贴边，餐卡改白底细边圆角与餐次色点、空态浅灰圆角块、食物项改浅底子卡、添加按钮改主题色细描边胶囊；记录饮食弹窗返回按钮改 34px 浅灰绿胶囊；页头新增食欲状况按钮。③ 状态入口迁移：新增共享 `mobile/js/quick-state.js` 底部抽屉快捷弹窗，食欲在饮食页、心情在首页、肌肉疼痛在健身训练页当日标题右侧按选中日期回显与保存（`GET /api/state-record/daily`、`POST /api/state-record`、`PUT /api/state-record/{id}`）；手机状态填写页仅保留炎症与恢复，月历/全部记录/筛选/归档及桌面端不变。验证：模板测试 9 passed，390/320 截图 0 横向溢出，快捷弹窗回显与保存 payload 实测通过；静态版本 `ui-v3.css?v=20261224k`、`mobile/js/quick-state.js?v=20261224a`。

**V2.82 手机端用户问题气泡底色再兑白（2026-12-24，仅手机端）**：用户问题气泡底色继续减淡，由 `#eaf7f5` 调为 `#f5fbfa`（当前青绿与白色 50% 混合），圆角形状（`18px 18px 4px 18px`）、内边距 10px 15px、文字色 `#25413c` 不变。聚焦测试 21 passed；静态资源 `ui-v3.css?v=20261224i`、SW 缓存 `sh-static-v28`。

**V2.81 手机端用户问题气泡底色再减淡（2026-12-24，仅手机端）**：用户问题气泡底色由 `#dff3ef` 减淡为 `#eaf7f5`，圆角形状（`18px 18px 4px 18px`）、内边距 10px 15px、文字色 `#25413c` 不变。聚焦测试 21 passed；静态资源 `ui-v3.css?v=20261224h`、SW 缓存 `sh-static-v27`。

**V2.80 手机端 AI 输入框收窄与回答标题/加粗增强（2026-12-24，仅手机端）**：① 输入区 `.chat-composer-wrap` 左右内边距 12px→24px（≤360px 为 18px），与问答正文左右边缘对齐，390px 下输入框宽 342px、320px 下 284px。② 回答 Markdown 标题 `.md-h` 字号 16px→18px、字重 600→700（`!important`，覆盖移动端全局标题 500 字重）、行高 1.45→1.4、上边距 28px→30px、色 `#1f2826 !important`；③ 回答强调文字覆盖移动端全局去加粗规则：`.msg-text strong / b` 字重 700（`!important`）、颜色 `#1c2926`。字体、正文留白、用户气泡与发送按钮不变。390×844 / 320×700 实测输入框宽 342px / 284px，与消息正文内容宽一致，0 横向溢出；标题 computed 18px / 700，强调文字 700；聚焦测试 21 passed、全量 `pytest 665 passed`；静态资源 `ui-v3.css?v=20261224g`、SW 缓存 `sh-static-v26`。

**V2.79 手机端用户问题气泡形状与配色（2026-12-24，仅手机端）**：用户问题气泡按参考图改为右侧圆润气泡——圆角 `18px 18px 4px 18px`（仅右下角 4px 小圆角，其余 18px），内边距 10px 15px，浅蓝绿底 `#dff3ef`，文字 `#25413c`，行高 1.65；助手正文、字体、留白与发送按钮不变。同步在 `AGENTS.md` 恢复表结构变更后刷新 `scripts/schema.sql` 并提交的维护约定。390×844 / 320×700 实测 0 横向溢出，聚焦测试 21 passed、全量 `pytest 665 passed`；静态资源 `ui-v3.css?v=20261224f`、SW 缓存 `sh-static-v25`。

**V2.78 开发交付约定调整（2026-12-24）**：`AGENTS.md` 第七节第 8 条改为「每次开发并测试通过后，直接提交并推送至 GitHub」；其余约定保持不变。仅维护约定调整，不改代码。

**V2.77 手机端 AI 问答留白再放宽（2026-12-24，仅手机端）**：按反馈继续增大问答阅读呼吸感——`.message-list` 左右内边距 20px→24px（≤360px 16px→18px）；助手正文行高 1.90→2.0，Markdown 段落间距 16px→22px（仍无分割线），标题上/下间距 22/10px→28/12px，列表上下 8/22px、列表项 8px，`.msg-blocks` 间距 14px→18px。字体与白底蓝绿描边发送按钮不变。390×844 实测正文宽 342px、段间距 22px、行高 30px、0 横向溢出；320×700 正文左右 18px、0 横向溢出；聚焦测试 21 passed、全量 `pytest 665 passed`；静态资源 `ui-v3.css?v=20261224e`、SW 缓存 `sh-static-v24`。

**V2.76 手机端 AI 会话排版与发送按钮美化（2026-12-24，仅手机端，桌面端零改动）**：① 问答字体：`.msg-bubble` 与输入框不再跟随壳层默认字体栈，改用 `--m-chat-font` 现代无衬线栈（`MiSans` → `HarmonyOS Sans SC / HarmonyOS Sans` → `PingFang SC` → `Noto Sans SC / Noto Sans CJK SC` → `Source Han Sans SC` → `Microsoft YaHei UI / Microsoft YaHei` → `sans-serif`，按设备可用性回退，不引入字体文件），问答正文字重 400、15px / 行高 1.90 / 字距 0.012em、文字色 `#2c3533`，用户气泡行高 1.65。② 留白：`.message-list` 左右内边距由 12px 增至 20px（≤360px 收至 16px）；Markdown 段落间距由 11px 增至 16px 且保持无顶部分割线；标题 16px / 1.45、上 22px 下 10px，列表上 6px 下 16px、列表项 6px，`.msg-blocks` 间距 14px。③ 发送按钮：白底 `#fff`、1.5px `#15a69b` 蓝绿描边与同色箭头（`currentColor`），`hover` 加深 `#0c9085` 并浅蓝绿底，按压缩放 0.96，禁用态浅蓝绿描边，停止态改白底灰描边 `#cfd8d5` 灰箭头（与发送态区分）。390×844 / 320×700 无头 Chromium 实测 0 横向溢出、消息正文宽 350px / 间距 16px / 段间无分割线 / 发送按钮白底蓝绿描边；聚焦测试 21 passed、全量 `pytest 665 passed`；静态资源 `ui-v3.css?v=20261224d`、SW 缓存 `sh-static-v23`。

**V2.74 手机端 2026-12-24 集中优化（仅手机端，桌面端零改动）**：① 健身动作库：手机页头左上角加「‹ 我的主页」返回 `/profile?home=1`，`#tlAddBtn` 只在「我的自定义动作」视图显示（`#tlMineAdd[data-mine-only]`），四个筛选控件统一浅灰圆角样式。② 底部导航：删除「记录」Tab 与 `#sheetRecord`，普通/管理员均 6 项（首页 / 饮食 / 运动 / 随记 / AI / 我的），「便签」改名「随记」；女性生理周期入口挪到首页 `.home-entry-btn`（`/cycle`），状态记录入口挪到运动总览 `.ov-record-entry`（`/state-record?panel=daily`），目标页返回 fallback 更新为 `/cycle → /body`、`/state-record → /overview`、`/training-library → /profile?home=1`。③ 首页标题改「健康数据」，导出 Excel 与标题同行；饮食页标题与「每日目标 / ＋记录」同行、已摄入居中、餐次卡片化、编辑/删除改胶囊按钮，新增记录与目标弹窗去掉重复抓手、头部 flex 对齐、关闭按钮 34px 圆底、食物结果行 flex 布局、搜索与表单统一圆角焦点环；随记页新增便签/笔记两段切换（纯前端显隐两个面板，便签视图展示全部并隐藏「查看全部」），笔记卡片去掉字段标签行改标题/摘要/时间/三操作按钮。④ AI 会话页隐藏助手头像、正文满宽、段落间去分割线改空白行，增大顶部标题行留白；输入框降高为白底灰边 + 20px 圆角 + 悬浮阴影，「联网」改浅灰胶囊，发送按钮改 36px 薄荷渐变圆形。⑤ 手机模板与 `ui-v3.css` 的 V2.66 块更新；390×844 / 320×700 无头 Chromium 实测全部关键页 0 横向溢出、0 越界，AI 助手消息实测头像 `display:none`、正文 366px 满宽、段间 `border-top:0`；聚焦测试 79 passed。静态版本 `ui-v3.css?v=20261224b`、`mobile/js/app.js?v=20261224c`、`notes.js?v=20261224a`、`training_library.js?v=20261231a`，SW 缓存 `sh-static-v21`。

**V2.75 手机端页面返回契约全量补齐（2026-12-24，仅手机端）**：明确底栏 6 个直达页面（`/body`、`/diet`、`/overview`、`/notes`、`/agent`、`/profile?home=1`）为根页面不注入返回键，其余从主页面进入的非根页面左上角一律提供返回：`mobile/js/app.js::mobileBackNavigation` 用 `rootPaths` 显式排除根页面，并补齐 `/system/training-library → /profile?home=1`、`/system/*` 兜底 → `/profile?home=1`、`/state-record → /overview`（旧记录主页不再跳过）；`system/user_detail.html` 静态返回及 `system_user_detail.js` 重绘的两处返回均加 `data-mobile-back="1"`；`system/training-library` 页头 `.mobile-back` 独占一行避免挤压标题/新增按钮；`system/scheduler` 手机页头补 `page-head` 类并改为纵向排布，使动态返回键正常落在左上角。全量审计所有移动端页面：动态注入页均有 `.content > .page-head`，六类 `?records=1` 归档页均有静态 `.archive-back`，动作库静态「‹ 我的主页」，用户详情静态「← 返回用户管理」。新增契约测试 `test_mobile_back_navigation_contract_covers_all_non_root_pages`，并写入 `docs/FRONTEND_GUIDELINES.md`「手机端页面返回契约」与 `docs/ARCHITECTURE.md`。全量 `pytest 665 passed`；390×844 实测 6 根页面无返回键、26 个非根页面均有左上返回且 8 条主页面点击返回链路全部回到上一页、320px 抽查无横向溢出；静态资源 `mobile/js/app.js?v=20261224d`、`ui-v3.css?v=20261224c`、`system_user_detail.js?v=20261224a`，SW 缓存 `sh-static-v22`。

**V2.67 饮食管理模块 P0+P1（2026-12-23）**：新增 `app/modules/diet/` 与 5 张表（迁移 `scripts/migrations/20261223_diet_module.sql`，需 `pg_trgm`）：`diet_foods_library`（系统食物 + 用户自定义，`owner_user_id` 为空即系统只读）、`diet_food_aliases`（英文名 / 全拼 / 首字母 / 俗称）、`diet_food_portions`（常用份量）、`diet_records`（餐次 + 克数/份量 + 营养与名称快照，删除自定义食物 `food_id` 置空保留历史）、`diet_goals`（每日目标四项，2026-12-29 起仅手动设置）。系统食物库取自 `Sanotsu/china-food-composition-data`（1677 条、15 个一级分类 + GI），导入脚本 `scripts/import_diet_foods.py [--from-remote] [--path/--csv/--gi] [--no-gi] [--ensure]` 按 `food_code` 幂等 upsert 并重建别名/份量种子，部署流水线重建后自动执行 `--from-remote --ensure`（失败不阻塞部署）。检索口径：精确/前缀/子串 + 别名 + `pypinyin` 整串注音（支持全拼与首字母，自定义食物别名同样生成拼音），PG 走 `name_norm` / `alias_norm` 的 `pg_trgm` GIN 索引（不建哈希索引），排序在应用层按命中层级 + 「代表值」优先 + 名称长度。接口 `/api/diet`：食物搜索（`GET /foods/search`）、分类浏览（`GET /foods`）、自定义食物 CRUD（`POST/GET/PUT/DELETE /foods[/{id}]`）、记录分页与 CRUD（`GET/POST /records`、`PUT/DELETE /records/{id}`）、当日汇总（`GET /daily`）、每日目标读取/保存（`GET/PUT /goal`）。前端：`GET /diet` 桌面与手机各一套模板（`app/templates/diet/index.html`、`app/templates/mobile/diet/index.html`），共用 `app/static/js/diet.js`，样式 `css/pages/diet.css` 与 `mobile/css/pages/diet.css`；桌面侧栏「运动」下方新增一级「饮食」，手机底栏新增独立「饮食」Tab（共 7 项）；支持搜索选食物、步进弹窗（常用份量按钮 + 克数输入/默认 100 克）、自定义食物新建与编辑删除、记录编辑删除、每日目标手动设置；不做饮水。新增依赖 `pypinyin`；测试 `tests/test_diet.py` 6 项、全量 `633 passed`。

**V2.64 回退桌面端美化（2026-12-21）**：按使用反馈将 V2.60 的桌面公共样式调整全部回退至美化前基线：`tokens.css` 恢复 `--shadow-card: none`，`base.css` 与 `layout.css` 恢复原按钮、输入框、卡片、表格、弹窗、侧栏高亮与页头字号（21px/400）。V2.61 的侧栏菜单顺序、命名与随记一级入口保持不变；路由、业务逻辑、手机端模板与 `/static/mobile/` 资源不变。桌面公共样式版本升至 `?v=20261221d`，SW 缓存升至 `sh-static-v12`，避免浏览器继续命中旧样式缓存。

**V2.66 手机端健身计划隐藏时间、记录时间移到所属日期下方（2026-12-21）**：仅手机端模板生效——健身计划的编辑弹窗（新建/编辑/追加动作）不再展示训练时间与时长，保存计划时三项清空；健身记录编辑/新建记录在「所属日期」正下方只填开始/结束时间与时长。共享 `training.js` 通过 `data-mobile-timing` 标记守卫，桌面端时间区与日期输入不变。390/320px 实测通过，完整测试 `598 passed`；手机模板 `training.js?v=20261221f`。

**V2.65 手机端健身编辑弹窗时间简化（2026-12-21）**：仅改手机端模板与 `ui-v3.css`——训练时间与时长区去掉开始/结束日期选择器，只保留并排的「开始时间」「结束时间」与时长输入；起止日期隐藏并自动沿用顶部「所属日期」，不跨天，保存仍提交完整 ISO 时间。桌面端与共享 `training.js` 不改。390/320px 真实浏览器实测修改所属日期后隐藏日期同步、19:00–20:15 自动算 75 分钟、0 横向溢出、0 脚本错误；完整测试 `598 passed`；静态版本 `ui-v3.css?v=20261221e`。

**V2.64 手机端健身页精修（2026-12-21）**：仅改手机端 `ui-v3.css`，桌面端不变——健身页动作卡内「重量」与「组数 × 每组个数」改为左右两列并排同一行，动作名跨整行、备注仍跟在动作名下方；编辑计划弹窗内动作备注框收回到与动作名、重量、组数、次数相同的表单列，不再贴边或超出卡片。390/320px 真实浏览器实测同一行、备注框与动作名左右对齐、0 横向溢出、0 脚本错误，完整测试 `598 passed`；静态版本 `ui-v3.css?v=20261221d`，SW 缓存 `sh-static-v12`。

**V2.63 手机端四项精修（2026-12-21）**：仅改手机模板与 `app/static/mobile/`，桌面端不变——① 身材首页页头只保留原位的「导出 Excel」，基础记录/期望指标右对齐放到当前体重下方，围度记录/目标围度放到围度网格上方；基础记录、围度记录用主题色文字与同色 1px 方圆描边，期望指标、目标围度沿用中性色文字加同色描边；手机端所有新建计划/记录按钮统一 1px 细描边（导出、周期参数、AI 导入保持无描边）。② 记录主页去掉本月概览，复用状态记录同款月历（同结构、同 `state_record.css`、阶段圆点与记录圆点、周期图例），状态记录与生理周期入口改为运动总览三运动入口同款分栏图标样式。③ 手机周期页「当日笔记」移到疼痛程度正下方、周期概览上方，仍随选中日期切换并自动保存。④ 手机状态填写页移除生理周期跳转入口。390/320px 真实浏览器验证 0 横向溢出、0 脚本错误，完整测试 `598 passed`；静态版本 `ui-v3.css` / `record-home.js` / `cycle.js?v=20261221c`，SW 缓存 `sh-static-v11`。

**V2.62 手机端细节精修与健身动作字段清理（2026-12-21）**：① 手机端页头新建/计划/导入按钮统一为低强调紧凑文字按钮并靠右成组，健身/游泳/舞蹈收短为「计划 / 记录 / AI 导入」，隐藏 Excel/JSON 导入入口；桌面导入按钮保留。② 手机「记录」改为独立主页 `/state-record`：本月概览、七列月历、本月状态/周期入口；点日期进入 `?panel=daily&date=YYYY-MM-DD` 原填写页，五类状态在手机端分组为「饮食与情绪」（食欲、心情）与「身体感受」（炎症、肌肉疼痛、恢复）；桌面模板不变。③ 总览月视图恢复运动圆点，健身/游泳/舞蹈按 `--ov-fit / --ov-swim / --ov-dance` 令牌显示 5px 圆点。④ 健身动作删除 `body_part`、`target_weight_kg` 双端全链路：ORM、Pydantic（动作输入 `extra="forbid"`）、读写服务、Excel（14 列）/JSON/AI 导入/Agent 写工具与提示词；迁移 `scripts/migrations/20261221_drop_training_item_part_target.sql` 幂等删列，尚未应用生产。双端健身计划编辑隐藏三项心率热量，记录编辑保留；训练/动作备注改自适应高度 `textarea`。⑤ 手机 AI 模型改为页头小按钮 + 页内下拉列表（支持键盘与外部点击关闭），桌面仍用原 `select`。⑥ “我的”主页 `/profile?home=1` 不再注入返回键；记录主页同样不注入，状态填写子页可返回记录主页。⑦ 手机周期页「当日笔记」随选中日期切换并 800ms 防抖自动保存（失焦/切换前补存），移除手动保存按钮；桌面仍为今日 note + 手动保存。手机完整测试 `598 passed`，390/320px 全量页面无页面级横向溢出或脚本错误。

**V2.61 桌面侧栏导航重组（2026-12-21）**：仅调整桌面侧栏 `NAV_GROUPS` 与模板上下文（`app/core/templating.py`），路由、权限、手机端导航和页面标题不变。① 菜单顺序调整为「身材数据 / 运动 / 状态记录 / 生理周期 / 随记 / AI助手 / 个人信息与档案 / 系统设置」（女性保留生理周期，普通用户隐藏系统设置）；② 原「运动训练/计划」分组改名为「运动」，保留「周/月运动报告、💪健身、🏊‍♀️游泳、💃舞蹈」二级菜单；③ 「随记」从运动分组移出为独立一级菜单，`active=notes` 时直接高亮并保持原 `/notes` 路由；④ 「个人信息」分组改名为「个人信息与档案」，二级菜单仍为账号资料、健康/运动档案；⑤ 运动页 `/overview` 的面包屑标题仍为「运动训练/计划」（由 `page_title` 字段覆盖），避免侧栏改名影响页面标题。同步更新 `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`。

**V2.60 桌面端公共组件轻量美化（2026-12-21，已于 V2.64 回退）**：保留原中性浅灰底、蓝绿强调色、侧栏宽度、内容栅格、圆角和全部业务交互，仅调整桌面 `tokens.css` / `base.css` / `layout.css`。① 侧栏当前项改为浅强调色底与深色强调文字，子项同步强调左边线；② 普通卡片、指标卡与侧栏今日卡增加极轻外阴影，页头升为 22px/500，卡片标题与主指标使用 500 字重；③ 主按钮增加浅强调色填充，输入框补 hover、禁用态与强调色焦点环，分段选中项和页码层级更明确；④ 表格加强表头分隔、统一行高并去掉末行多余边线，弹窗补细边与 17px/500 标题。手机端独立模板和 `/static/mobile/` 资源不变；1440px 抽检身材、总览、健身、状态与随记无横向溢出，侧栏折叠和弹窗开关正常，390/320px 手机关键页无溢出或脚本错误，完整测试 `597 passed`。桌面公共资源版本 `?v=20261221a`，SW 缓存 `sh-static-v9`。

**V2.59 手机端键盘、子页返回与滑动刻度尺（2026-12-19）**：只改手机模板与 `app/static/mobile/`。① 软键盘避让在视觉视口同步基础上增加焦点定位，输入框聚焦或键盘改变视口后，会把当前输入滚入所属弹窗或内部滚动容器的可见区域，AI 固定工作台同步贴合可视高度。② 手机壳层按路由统一注入左上角返回键：三运动回总览、生理周期回状态记录、资料/档案/报告/管理页回“我的”、AI 技能/角色回 AI；优先同源历史返回，直接打开时走父页面，六个底栏根页面和已有归档返回不重复添加。③ 身高、体重、体脂率、六类围度及目标值改用 Canvas 横向刻度尺，每小格 0.1、每大格 1 单位，支持拖动、点选、方向键和原数字框精确输入；新建优先沿用最近值，无历史时女性默认 160cm/60kg、男性 175cm/75kg，未填性别兜底 170cm/70kg，体脂率与围度不人为填默认值，原字段名、表单与 API 不变。④ 手机 AI 模型选择移至页头右侧，复用同一个 `#chatModel` 与共享 `agent.js`。390px 全量 27 视图与 320px 关键 15 视图无页面级横向溢出、越界或脚本错误，完整测试 `597 passed`；桌面端不加载手机脚本和刻度尺，AI 模型选择仍在原输入区。静态版本 `?v=20261219s`，SW 缓存 `sh-static-v8`。

**V2.58 手机端直达导航与“我的”聚合页（2026-12-19）**：仅调整手机模板、手机视觉层和 `/profile` 的手机模板选择，桌面端保持原样——① 底栏固定为「首页 / 记录 / 运动 / 便签 / AI / 我的」六个直达入口，不再先弹记录、运动、我的或设置抽屉；记录直达 `/state-record`，运动直达 `/overview`，便签独立为 `/notes`。② 总览新增健身/舞蹈/游泳三个白底分割跳转入口，状态记录页内提供生理周期入口；运动报告从总览和底栏移除，统一收进“我的”。③ `/profile?home=1` 在手机端渲染全新“我的”聚合页，顶部身份区点击进入原 `/profile` 账号资料，下面提供健康档案、运动报告、三类运动记录、状态记录、生理期记录与身材记录；管理员从这里打开原系统设置抽屉。④ 六类业务页的“全部记录”默认不再铺在主页面，从“我的”以 `?records=1` 进入对应独立归档视图，原分页、筛选、详情、编辑、删除、批量删除和业务 JS 全部复用；桌面端同 URL 仍显示原列表。⑤ 首屏标题保持 26px/300 细体，进一步增加标题行高和上下留白。390px 全量 27 个页面/归档视图与 320px 关键页面均 0 横向溢出 / 0 越界 / 0 脚本错误，完整测试 `596 passed`，桌面端实测侧栏、原账号页、原记录列表不变且不加载 `ui-v3.css`；静态版本 `?v=20261219r`，SW 缓存 `sh-static-v7`。

**V2.57 手机端 Quiet Precision 精修（2026-12-19）**：在 V2.56 白底无框基础上只改手机模板与 `app/static/mobile/`，不引入新色系——① 首页将当前体重提为唯一主数据，其余基础指标改三列紧凑网格，基础/围度记录为主按钮，目标与导入导出降为文字工具；② 运动总览把周报/月报与周期导航放在同一行，日期列表收紧，三运动的新建与导入操作明确分级；③ 七日轨道、状态/周期月历改为浅薄荷选中态，日历与选项字号、字重和密度统一；④ 账号资料改为下划线表单，随记、技能列表、健康档案减少重字重与重复分割；⑤ AI 输入区保持一块整体浅灰面，会话抽屉修复透明误覆盖并改为不透明白底分割列表；⑥ 390px 全量 20 页与 320px 关键 15 页 0 横向溢出 / 0 越界 / 0 脚本错误，关键弹窗和底部抽屉实测通过，全量 `595 passed`；⑦ 后续按使用反馈隐藏整条手机品牌栏（“体序”、日期与头像），页面标题成为首屏视觉起点，内容区保留顶部安全区，AI 工作台高度不再扣除顶栏；无顶栏版复跑 390px 全量 20 页与 320px 关键 6 页均 0 横向溢出 / 0 越界 / 0 脚本错误，手机模板测试 3 passed；⑧ 首屏标题统一调整为 26px / 400，标题上方总留白约 30px，页头下边距与标题到操作区间距同步增大，320px 窄屏复跑无溢出；⑨ 标题改用系统细体字栈（字重 300、字距 0.02em，优先苹方/鸿蒙/小米/思源/雅黑细体，不引入字体文件），无细体字面的设备自动回退常规体；桌面端保持侧栏、隐藏底部导航且不加载 `ui-v3.css`，静态版本 `?v=20261219q`。

**V2.56 手机端白底无框视觉校正（2026-12-19）**：按真机审美反馈继续只改 `app/templates/mobile/` 与 `app/static/mobile/`，桌面端零改动——① 页面改为大面积纯白底，内容卡片默认透明、无外框、无阴影、无圆角浮层，模块依靠留白和 `#ededed` 发丝线分层；② 文字统一为低饱和深灰 `#41474a`，页头 22px/600、卡片与区块标题 500、指标数值 500，去掉粗黑 700/800 压迫感；③ 辅助填充只使用纯正浅灰 `#f5f5f5`，选中态使用低饱和薄荷 `#35b789` / `#edf8f3`，不再使用发蓝发绿的灰底和厚重渐变；④ 身材页高频操作改为三列紧凑按钮，指标区改为无外框的行分割数据网格；⑤ 技能、AI 配置、用户管理、随记、资料、运动日程、底部抽屉和移动端表格统一为白底分割列表，表单与 AI 输入区使用浅灰填充面；⑥ 390px 全量 20 页与 320px 关键 15 页审计均为 0 横向溢出 / 0 越界 / 0 脚本错误，`tests/test_mobile_templates.py` 3 passed，静态版本 `ui-v3.css?v=20261219m`。

**V2.55 手机端布局二次校正（薄荷式简洁列表，2026-12-19）**：V2.54 第一版只借鉴了薄荷健康的绿色，仍保留较多彩色块与后台卡片感；本版在 V2.53 独立手机端模板/资源上继续只改 `app/templates/mobile/`、`app/static/mobile/` 与测试/文档，桌面端零改动——① 视觉结构：浅冷灰底 `#f5f7f7` + 16px 白卡 + 发丝分割线，阴影压到最轻，主色统一为薄荷绿 `#10c98b`，去掉指标区彩虹底色、体重卡装饰圆、深色渐变和底部激活胶囊；② 数据展示：身材/报告/运动汇总/用户统计等指标合并为整块白卡，用内嵌 1px 分割线形成 2/3 列数据网格，标签弱化、数值加重；③ 列表节奏：运动总览周视图改为同一白卡内的日期列表（日期、事件、右侧加号以行分割线区隔），技能/角色/AI 配置与底部抽屉改为原生 App 式发丝分割列表；④ 控件：分段控件、周期导航、食欲/情绪 chip、月历选中态、输入框、便签卡和底部导航统一为低装饰样式；⑤ 兼容：URL、按钮 ID、DOM 钩子、后端接口与 `/static/js/*.js` 业务脚本不变；⑥ 验证：390px 关键 15 页 + 管理端补审 5 页、320px 关键 15 页均为 0 横向溢出 / 0 越界 / 0 脚本错误，`tests/test_mobile_templates.py` 通过，静态版本 `ui-v3.css?v=20261219i`。
**V2.53 手机端 / 桌面端前端拆分（2026-12-19）**：将手机端前端完整抽取为独立一套，便于后续手机端布局大改而不影响桌面端——① 模板：桌面端保持 `app/templates/` 不动，新增 `app/templates/mobile/`（`mobile/base.html`、`mobile/layout/topbar.html`、`mobile/layout/bottom_tabs.html`、全部业务页与登录/注册/错误页独立副本）。② 样式：新增 `app/static/mobile/css/`（tokens/base/layout/pages 全量副本），手机端页面只引用 `/static/mobile/css/...`，不再引用桌面 CSS。③ 壳层脚本：新增 `app/static/mobile/js/app.js`（去除侧栏代码的公共工具 + 底部抽屉 + 键盘视口同步）与 `app/static/mobile/js/advice.js`；业务页面交互脚本暂共用 `/static/js/*.js`。④ 路由：同一 URL 不变，`render_page` / `resolve_template` 按 `?view=mobile|desktop` > cookie `sh_view` > 手机 UA > 默认桌面 选择模板，`?view=` 预览后写 cookie 30 天；错误页与管理员门禁错误页同样走该规则。⑤ 验证：iPhone UA 下 19 个业务页全部命中 mobile 模板且 50 个静态资源 200，桌面 UA/1440 computed style 与拆分前一致；390px 20 页巡检 0 横向溢出/0 越界/0 脚本错误；新增 `tests/test_mobile_templates.py`，全量 `pytest` 595 passed。本版只做抽取，手机端视觉仍是原基线，后续手机端可单独改 `mobile/`。

**V2.52 手机端底部导航改版与每日建议浮层（2026-12-19）**：仅调整 ≤768px 移动端，桌面端侧栏与配色保持原样——① 手机端不再显示侧边栏、遮罩与顶栏汉堡按钮，主区始终满宽；`common.js` 的 `sidebar()` 只在桌面执行折叠/展开。② 底部导航改为 6 项自适应等宽（普通用户 5 项）：首页 `/body`（身材数据页，active `body`）；记录弹出 `#sheetRecord`（状态记录 `/state-record`、女性账号显示生理周期 `/cycle`、便签 `/notes`）；运动弹出 `#sheetSport`（总览 `/overview`、健身 `/training`、舞蹈 `/dance`、游泳 `/swim`、运动报告 `/reports?type=weekly`）；AI `/agent`（AI 对话页保留底栏，`agent.css` 工作台高度扣除 52px 顶栏、底栏与安全区，输入框停在底栏上方）；我的弹出 `#sheetProfile`（我的账号 `/profile`、我的档案 `/profile/health-profile`）；设置仅管理员渲染，弹出 `#sheetSystem`（用户管理 / 定时任务 / 内置角色 / 内置技能 / AI 配置）。③ 侧栏「今天」卡抽为 `layout/today_card.html`，桌面仍在侧栏 `.sidebar-bottom`；移动端只在运动总览页 `/overview` 页头右上角渲染「每日建议」小标按钮（`.advice-badge`，36px 高 + 44px 热区），点击打开右上角 `.advice-pop` 浮层展示同一张卡，点击空白遮罩、在遮罩上滑动超过 10px、点关闭按钮或按 Esc 自动收起，打开时锁背景滚动；`sidebar_advice.js` 按 `[data-advice-card]` 多实例初始化并同步刷新。④ 静态资源版本统一 `20261219e`，`sw.js` 缓存升 `sh-static-v6`；390/375/360/320 四档视口 20 页巡检 0 横向溢出、0 越界、0 脚本错误，桌面 computed style 回归一致，`pytest tests -q` 592 项通过。

**V2.51 恢复桌面端与原配色（2026-12-19）**：V2.50 的整站改造误改了桌面端配色与全局组件（页面背景/分区灰、文本强调色加深、边框与圆角变大、标题与卡片字重加粗、侧栏导航 emoji 被去掉等），现全部回滚——`tokens.css` 恢复原中性浅灰 `#fbfbfb/#f8f8f8`、原文字/边框/分隔色与原 6/4/10 圆角，仅保留不参与桌面样式的移动端触控令牌；`base.css`、`layout.css` 与各 `pages/*.css` 的非媒体规则恢复原样，新增样式全部收敛到 `@media (max-width: 768px)` / `@media (max-width: 640px)`，桌面 ≥769px 外观与改造前一致（页面背景 `#fbfbfb`、标题 21px/400、卡片标题 400、按钮 4px 圆角、卡片 0.667px 发丝边、侧栏 emoji 保留、底部 Tab `display:none`）。状态记录桌面仍保持原「勾选 / 日期」六列表格，移动端卡片通过绝对定位勾选框合并为标题行；便签空态与工具栏恢复原图标；静态资源版本统一 `20261219c`，`sw.js` 缓存升 `sh-static-v4`。390/375/360/320 四档视口 20 页巡检仍为 0 横向溢出、0 脚本错误、0 越界元素，`pytest tests -q` 592 项通过。

**V2.50 手机端设计系统、底部导航与卡片化升级（2026-12-19，2026-12-19 按 V2.51 收敛为纯移动端）**：按「布局 + 触控人体工学 + 视觉美化」升级移动端，保留原配色与扁平风格——① 触控：≤768px 主按钮/输入/下拉/翻页/弹窗关闭 ≥44px（`.btn-sm` 36px + `::after` 热区）、`touch-action: manipulation`、去 tap 高亮、`:focus-visible` 焦点环、`.btn:active scale(.97)`、`prefers-reduced-motion` 降级；表单控件 16px、`.seg` ≤640px 等分铺满。② 移动端布局：`.modal` ≤768px 改底部抽屉（顶部圆角 + 抓手、最大高度按 `--app-vvh`、底部操作 sticky + 安全区），`common.js` 统一锁背景滚动；通用 `mobile-cards`（≤640px 表格转卡片，`td[data-label]` 字段名、操作行取消 sticky 改等宽按钮），接入状态记录/便签笔记/报告历史/周期记录；健身/游泳/舞蹈全部记录用 `compact-training/swim/dance` 精简卡片；状态记录与周期月历日号 + 阶段色点；总览汇总 2 列、图表 210px；定时任务卡纵向排布；便签 40–44px 触控与 `.nm-foot` 贴底、健康档案/账号资料弹窗关闭 44px、身材趋势步进与对比 chip 44px、舞蹈筛选 chip 40px、移动端 `date-nav .dn-today` 去原生按钮边框。③ 底部 Tab：新建 `layout/bottom_tabs.html`，固定 5 项「今日 / 运动（`#sheetSport` 切换健身、游泳、舞蹈、周月报告）/ 记录 / 便签 / 我的」，线性 SVG 图标 + 激活顶部强调条；`base.html` 输出 `<body data-active>` 高亮当前 Tab，AI 页隐藏底栏，`html.kb-open` 时底栏收起；内容区底部按 `--tabbar-h` + 安全区 + 28px 留白。④ 静态资源版本 `20261219b`/`sh-static-v3`（V2.51 已升至 `c`/`v4`），四档视口 20 页 CDP 巡检无横向溢出与脚本错误，后端 592 项测试通过。

**V2.43 训练热身动作（2026-12-07）**：`training_records` 新增 `warm_up varchar(255) NULL`，用于记录用户填写的热身动作（计划态/记录态均可填、可空），与整条备注 `remark`、动作级 `remark` 相互独立。ORM、`PlanSaveIn`/`PlanCreateIn`/`JsonImportPlanIn`、service 序列化/新建/编辑/复制到今日、`POST/PUT /api/training` 与 Excel 分组落库全链路透传；Excel 模板在「备注」后新增「热身动作」列并按训练组取首个非空值，JSON 导入字段映射「热身动作」，AI 导入 schema 与提示词升 `sport_import_training.v4`，要求把热身写进 `warm_up` 而不是 `remark` 或动作列表。Agent 四个训练写工具（新建/修改计划、修改记录）与 `import_sport_records` 均支持 `warm_up`，修改时沿用“不传保留、传空串清空”；聊天提示词升 `agent_chat.v16`，定制健身计划技能升 `skill_custom_fitness_plan.v4`（旧 v15 / v3 文件与映射已删除）。训练页弹窗新增「热身动作」输入，计划卡片、历史列表、详情弹窗、总览日卡与单日详情同步展示；总览保存备注时原样回传 `warm_up`，避免覆盖丢失。现有库执行 `python scripts/migrate_training_warm_up.py`；全量 545 项测试通过。

**V2.16 内置技能元数据可编辑（2026-11-27）**：`/system/skills` 的代码技能不再只能启停，管理员可修改名称、
斜杠别名、描述、分类与状态，技能键和代码定义仍只读；保存走同一 `PUT /api/system/system-skills/{id}`，不新增
版本，保存后重建系统图立即生效。`scripts/seed_agent_skills.py` 对已存在的代码技能只同步 `kind` 与代码版本，
不再覆盖管理员改过的元数据；首次插入仍用代码注册值。页面代码技能的定义区只读、删除按钮隐藏，底部按钮显示
「保存信息」。测试 `tests/test_system_skills.py` 覆盖元数据编辑与定义篡改拒绝。

**V2.13 联网搜索（2026-11-24）**：会话页输入框底行新增「联网」开关，默认关闭，开启后只对下一轮生效（发送、重新生成、
续写与中途作答都携带该开关）。后端 `app/modules/agent/tools/web_search.py` 封装 Tavily `/search`，只有服务端配置
`TAVILY_API_KEY` 且 `WEB_SEARCH_ENABLED=true` 时才装配工具；未开启那轮既不 `bind_tools`，也不写进 `capabilities`，
模型无法假装检索。`query` 2~300 字、`topic ∈ {general, news}`、`days` 仅 news 且 1~365；结果条数、超时与摘要长度
全部由服务端配置固定，模型不能传密钥、地址或任意参数。检索结果含标题、链接、摘要与可选发布时间，回答需保留来源；
超时、HTTP 异常与空结果收敛为结构化错误，不打断本轮。工具不受角色 `tool_grants` 裁剪，开关随请求生效，无需重建图。
提示词当时升级为 `agent_chat.v8`（现为 `v9`，联网规则保留；新增「联网搜索：只在开启时可用」一节，删除 v7 文件与映射）。配置见
`WEB_SEARCH_ENABLED`、`TAVILY_API_KEY`、`TAVILY_SEARCH_URL`、`WEB_SEARCH_TIMEOUT_SECONDS`、`WEB_SEARCH_MAX_RESULTS`、
`WEB_SEARCH_SNIPPET_CHARS`；测试 `tests/test_agent_web_search.py`。

**V2.9 对话中途提问（2026-11-18）**：AI 可在回答中途调用 `ask_user` 停下来提问（问题 + 最多 4 个选项，
可多选，也可跳过），用户作答后从同一轮继续，不必重新解释请求。停点由 LangGraph `interrupt()` 与 Postgres
checkpointer 承载；作答仍走 `POST .../messages`，服务端识别到挂起后以 `Command(resume=答案)` 恢复，
问答与后续正文留在原轮次，刷新页面后卡片仍可继续作答。等待回答期间不可重新生成。提示词升到
`agent_chat.v7`（现为 `v9`），新增 SSE `ask` 事件。

**V2.10 中断生成与续写（2026-11-19）**：流式生成期间发送按钮就地变为停止按钮（方形图标 + 深色底），再次点击即中断
本轮；前端用 `AbortController` 立即断开 SSE，并调用 `POST /api/agent/conversations/{id}/messages/stop` 交给服务端收口。
服务端把已流出正文作为一条带 `interrupted` 标记的 AI 回答保留，回滚“工具调用没配齐结果”的尾部消息（已完成的工具
轨迹保留），8 秒内未收尾则释放占位，避免会话被永久锁住。中断后可点「继续」，或直接发“继续/接着/continue”：
`POST .../messages/continue` 不新增用户消息，以 `run_mode=续写` 在原轮次接着写（不重复、不重开场），也可改用「重新生成」
整段重写；刷新后由历史消息的 `interrupted` 标记恢复「继续」。中断只结束会话消息，不撤销已落库的业务写入。提示词
`agent_chat.v7` 新增 `{run_mode}` 变量（现为 `v9`）。

**V2.5 AI 运动报告（2026-11-17）**：新增 `/reports` 单页（周报/月报 tab 切换），侧栏挂在
「运动训练/计划」第四项，总览页顶部提供周报/月报入口。三层结构：事实层由代码确定性计算
（三运动次数/时长/热量、身材实测变化、状态记录、生理周期阶段，月报另有周节奏与环比），
叙事层由一次结构化模型调用写 headline/summary/亮点/留意/建议/周期视角，依据层直接展示
事实快照，叙事的 `evidence` 只能引用真实指标 key。统一 `reports` 表（`period_type` 区分周/月），
`(user_id, period_type, period_start)` 唯一，`data_hash` 做过期检测，删除为软删除。周报=周一~周日，
月报=自然月；未结束周期标「进行中（截至 X）」。空数据不调模型、走规则文案。迁移
`python scripts/migrate_reports.py`。

**V2.7 应用内定时任务（2026-11-17）**：新增 `app/modules/scheduler/`（2026-11-19 并入 `app/modules/system/scheduler/`）与 `/system/scheduler` 管理页
（侧栏「系统设置 → 定时任务」），用
APScheduler 后台线程替代原「Windows 任务计划程序每 30 分钟跑 CLI」方案。任务定义存 `scheduled_jobs`
（唯一事实源，启动按表 reconcile 重建内存作业），支持 cron / date / interval 三种触发（cron 为标准
五段式，星期只写 mon~sun）；执行记录写 `job_runs`（定时 / 手动 / 命令行三种来源）。默认任务
`report.weekly`（周一 08:00 生成上周周报）与 `report.monthly`（每月 1 日 08:00 生成上月月报），
`report.scan` 不排期、供手动兜底。错过执行窗口不补跑（宽限 300 秒记 skipped），在页面「立即执行」
手动补齐。迁移 `python scripts/migrate_scheduler.py`。

**V2.8 侧栏每日训练建议（2026-11-17，2026-11-27 表达升级与健康档案接入，2026-12-02 按习惯与计划判断训练日）**：左侧菜单栏「今天」卡内、周期四档标签上方常驻五句由默认模型
生成的自然表达（今天练不练与强度 / 按计划或习惯的训练安排 / 最近一次运动播报 / 结合健康档案与今日状态的贴心提示 / 简短鼓励，约 20~30、24~36、16~32、26~40、8~16 字，服务端按 30/36/32/40/16 字上限收口，每行以 `- ` 开头、句末不带句号）——今天
练不练、按什么运动练、强度多大、哪疼就不练哪、最近一次运动是什么、该提醒什么。`verdict` / `focus` / `intensity` 改为带前缀的自由文本（结论 `适合` / `适合但收敛` / `克制` / `休息`，强度 `很低` / `低` / `中` / `高` / `很高`），允许后接条件与 RPE/时长，不再固定为有氧/无氧四类。事实层全部由代码算（基础信息、身材、
健康档案 10 个专项最近一套的已答 QA、昨日三运动、近 3/7 天负荷与近 30 天类型次数、近 30 天习惯 `habit`（每周天数/条数、常做类型、单次时长、一天一种/两种、力量与有氧是否同日、本周已练，以及按频率给出的训练日提示 `day_hint`）、最近一次健身 `last_fitness` 与最近一次任意类型运动 `last_session`、最近 3 天已生成建议 `recent_advice`（用于换提示角度）、状态记录含恢复、当天计划、女性当天周期），模型只负责解释；先判断今天是不是训练日，有计划以计划为主线，没有计划且 `day_hint=rest` 时不再安排正式训练，不默认每天健身；经期疼痛、周期
休息/状态一般、炎症、恢复、昨日负荷、今日已练力量、情绪等硬约束由代码判定并在模型输出后强制降档（`sanitize`），保留前缀后的条件说明；单纯肌肉酸痛不触发降档，只做部位避让，最近 2 天练过的部位也会从建议部位移除。
每天 00:01 由应用内调度器 `advice.daily`（cron `1 0 * * *`）生成当天一份，启动后按
`ADVICE_STARTUP_CATCHUP_SECONDS` 补跑缺失行；「今天」标题行右侧刷新按钮可手动重算（60 秒防连点）。一天一条，
`(user_id, advice_date)` 唯一，无软删除；空账号走 `mode=rule` 固定要点不调模型。接口
`GET /api/daily-advice`、`POST /api/daily-advice/regenerate`；迁移 `python scripts/migrate_daily_advice.py`（旧库会扩宽自由文本列并移除旧枚举 CHECK，保留原数据）。

安装依赖：`uv sync --extra dev`。

SSR 单体应用：**FastAPI + Jinja2 + SQLAlchemy + PostgreSQL**，端口 **8010**（避开 8000）。

V1 范围：注册/登录认证 + 模块（身材数据 BD / 状态记录 SR / 健身训练 TR / 游泳 SW / 舞蹈 DA / 生理周期 MC / 个人信息 PR）。

健康档案（2026-11-26 专项化重构，2026-11-27 视图优化，2026-12-26 独立测试答题页）：侧栏「个人信息」分组下的 `/profile/health-profile` 固定展示可用专项卡（女性 10 个；男性与未填性别 9 个，不含生理期）：已建立卡只读展示题目与答案全文（未答显示「—」），卡头「编辑」打开弹窗（可改问题文字和回答、逐题删除、末尾「+ 添加一个问题」自定义追加，全部删空并确认保存则删除该专项档案），弹窗底部左侧带小号低调的「重新测试」（确认后清空整套重新测试）；未建立卡显示「测试并填写」与「手动填写」两个按钮。页头展示已建立专项/累计问题/已填写回答/最近更新四项概况；健康档案测试已从普通 AI 会话角色下线，改为独立答题页 `/profile/health-profile/test/{conversation_id}`（桌面/手机两套模板共用 `health_test.js`，手机端隐藏常规顶栏与底栏）：每次测试是一条 `agent_conversations.source=profile_test` 会话（由 `POST /api/profile/health-profile/test-sessions` 创建/复用空会话），首次进入自动发送 `/专项别名` 调起对应专项 skill，页面只渲染 `ask_user` 题卡（无底部聊天输入框，已答题可折叠回改，保存成功后展示完成态）；`retest` 模式保存时整体替换旧档案（`status=replaced`）；手机端入口移到首页底部整行按钮（从「我的」移除），`/profile/health-profile` 返回 fallback 改为 `/body`；相关迁移 `scripts/migrations/20261236_agent_profile_test_sessions.sql`。题目由专项 skill 每次按专项提示词生成 3~10 题（健身档案 6~10 题），`health_profile` 按 `set_id` 分套、一行一道题，字段 `set_id / skill_key / aspect / local_key(q1、q2...) / label / hint / placeholder / max_length / answer / sort_order / set_generated_at`，唯一约束 `(user_id,set_id,local_key)`；AI 单批仍只生成 3~10 题，已有专项时同标题覆盖、新标题追加，保存后的总题数可超过 10，同一专项持续累积一套，旧套兼容保留但不自动删除。文本不做结构化解析，只作 AI 每日建议与 Agent 只读工具的参考，不参与代码硬约束。现有库运行 `python scripts/migrate_health_profile_aspects.py`（仅原表 0 行时执行）；已有数据的库补 `sport` aspect 运行 `python scripts/migrate_health_profile_sport.py`（只改 CHECK，不删数据）；曾建过四个临时健身专项的库运行 `python scripts/migrate_profile_fitness_merge.py` 清理旧技能（保留既有档案答案）；支持超过 10 题前运行 `python scripts/migrate_health_profile_local_key.py` 放宽题号字段。

账号注销：个人信息页可退出登录，或在输入当前密码后选择“注销但保留数据”（users.status=停用，禁止登录）和“注销并清除所有数据”（删除用户及所有关联记录）。停用账号可在注册页勾选恢复并凭同名账号、原密码恢复原 user_id 和数据。管理员角色已用于 `/system` 管理区（定时任务、内置角色、内置技能、内置知识库）；停用账号的恢复与清除仍通过受控数据库操作。现有库运行 `python scripts/migrate_user_status.py` 增加状态列。
严格按《个人健康管理平台开发需求文档》V1 + UI 设计图 + 技术栈实现。

> 2026-11 改版：**运动训练/计划统一「计划/记录」两态 + 跨运动总览（日/周/月）+ 单日详情跳转**。
> - 侧边栏改为分组结构：身材数据 / 运动训练·计划（健身、游泳、舞蹈）/ 生理周期 / 个人信息；
>   总览页 `/overview` 取代原「本周/本月一览」占位菜单。
> - 数据层：三运动统一 `{sport}_records` 主表与 `{sport}_notes` 心得表，必备列和外键见
>   [`数据库建表设计.md`](docs/数据库建表设计.md)。健身另有 `training_records_items` 动作明细。现有库运行
>   `scripts/migrate_sport_contract.py`，迁移保留原有数据与模块专属字段。
> - 接口：新增 `GET /api/overview?granularity=day|week|month&date=`（跨运动聚合）与
>   `GET /api/overview/day?date=`（单日详情）；swim/dance 新增 `GET /api/swim-records|dance-records/daily?date=`；
>   健身接口统一挂在 `/api/training`；三运动均提供列表、单日、增改删、批量删除、心得及导入接口。
> - 总览布局（2026-11-03）：日视图顶部仅保留「训练计划」卡，运动次数/时长并入底部「当日运动情况」；
>   周/月视图「每日运动」卡片置顶并加高、每条标签含时长，顶部聚合收敛为「运动次数+运动时长」并与
>   「每日运动时长」图合并为「运动情况」卡（月视图图表按每日粒度，labels=日号）；消耗估算卡已移除。
> - 总览三视图整改（2026-11-04）：周/月每日卡每条计划/记录独立标签（不再合并计数）、remark 显示在
>   标签内部、圆点按类型着色（计划=蓝绿 `#17b3a6`、记录=深灰 `#6b7280`）；日视图三运动卡各占一行
>   全宽、用 4px 小色条标识（禁大面积背景色）、完整展示计划内容（逐动作明细/距离/时长/热量等）；
>   当日详情弹窗内置每条 remark 编辑框，可直接保存并联动刷新。
> - 三运动页「全部记录」查看详情（2026-11-04）：健身/游泳/舞蹈「全部记录」卡片操作列统一新增
>   「查看详情」按钮，点击弹窗展示该条完整信息——健身含动作明细表（动作/部位/重量/组数/次数/目标
>   重量）+ 容量/心得，游泳展示距离/时长/配速/泳姿/心率/划频/热量（不再展示时段），舞蹈展示全部字段（含上课时段与时长，字段无值显示 —，计划态同）；
>   心得区块仅记录态且确有内容才展示；共用公共
>   弹窗（base.html `#modalDetail`）与 `App.openDetail(kind, row)`（common.js），数据直接取行内
>   全量 JSON，无需额外请求。
> - 练后庆祝 + 心得（2026-11-04）：三运动完成训练记录后统一弹「恭喜完成训练，又是自律的一天！」
>   彩带庆祝弹窗，按钮为「记录心得」/「👏」；导入全部成功同样庆祝，仅恰好导入 1 条才显示心得按钮，
>   多条只庆祝、部分失败走原明细流程。新增 `training_notes` 四字段（自我评估星/最佳动作/复盘反思/
>   下一步想法）与全新 `swim_notes`、`dance_notes`；列表只显示星级，编辑「记录态」时弹窗内联心得区块
>   一并保存，历史记录可随时点「心得」补写。
> - 总览周期切换（2026-11-08）：页面右上 `‹ ›` 按视图切换前后周期（日 ±1 天、周 ±7 天、月 ±1 月，
>   跨月把日号夹到目标月最后一天），`‹` 与 `›` 之间的标签显示当前区间（日=`11月7日 周六`、
>   周=`11月2日 – 11月8日`、月=`2026年11月`），区间不含今天时多出「回到今天」；周视图
>   「每日运动」卡每天在周几旁加灰色「月/日」（如 `周一 11/2`）。卡片标题去掉「本周/本月」前缀，
>   周期统一由顶部标签表达。另修正 `render_page` 的 `today` 按请求取当天（原先取启动日，
>   服务长跑跨天会把「今天」停留在旧日期）。
> - 健身列表列与心率/热量（2026-11-10）：健身「全部记录」第三列由「训练内容」替换为「备注」
>   （接口响应字段不变，训练内容仍在查看详情展示）；主表 `avg_heart_rate`/`max_heart_rate`/`calories`
>   三列打通四入口——Excel 模板新增「平均心率 bpm / 最大心率 bpm / 热量 kcal」、JSON 导入新增同名字段、
>   新建/编辑弹窗新增三项输入（计划/记录均可填、可空）、详情弹窗展示三项（无值显示 —）。
>   校验口径：心率 1~300 整数、热量 ≥0；`create_plan`/`update_plan` 不再按状态限制写入。

## 快速开始

### 0. 环境要求
- Python 3.13+，`uv`（推荐）或 pip
- PostgreSQL 本机运行（端口 5432，库名 `sports-health-platform`，含连字符，SQL 中需双引号）

### 1. 安装依赖

```powershell
uv sync --extra dev   # 或 pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env`（已生成则跳过）。关键项：

```
DATABASE_URL=postgresql+psycopg2://postgres:123456@127.0.0.1:5432/sports-health-platform
PORT=8010
SESSION_COOKIE_SECURE=False
ADMIN_USERNAMES=<可选，逗号分隔的管理员登录名；留空则由库里 id 最小的启用账号担任>
SECRET_KEY=<随机生成，勿提交仓库>
```

### 3. 建表 + 初始化账号

```powershell
.\.venv\Scripts\python.exe scripts\init_db.py
# 可选参数：--username <名> --password <密码> --display-name <昵称>，默认 admin / admin123
# 已有库补结构：python scripts\migrate_reports.py（AI 运动报告表）
#              python scripts\migrate_scheduler.py（定时任务两表 + 默认周报/月报任务）
#              python scripts\migrate_role.py（users 角色列 + 首个管理员回填）
#              python scripts\migrate_daily_advice.py（每日训练建议表）
#              python scripts\migrate_agent_persona_grants.py（内置角色工具/技能白名单两列）
#              python scripts\migrate_user_notes.py（随记 notes 单表，便签 + 笔记）
#              python scripts\migrate_user_notes_color.py（随记便签底色 color 列）
#              python scripts\migrate_user_notes_pin.py（随记置顶 pinned 列）
#              python scripts\migrate_notes_embedding.py（随记向量列 + pgvector + HNSW 索引）
#              python scripts\migrate_ai_models_embedding.py（ai_models 向量化能力列）
#              python scripts\migrate_note_revisions.py（随记正文修改快照表 notes_revisions）
#              python scripts\migrate_note_chunks.py（随记块表 note_chunks + 块向量 + HNSW）
#              python scripts\migrate_agent_note_patch_tool.py（给已授权 update_note 的角色补 patch_note）
#              python scripts\migrate_agent_note_chunk_tools.py（给已授权 get_notes 的白名单补 get_note_chunks）
# 回填历史随记向量：python scripts\backfill_notes_embedding.py（可加 --limit 20 / --dry-run）
# 回填历史随记块：python scripts\backfill_note_chunks.py（可加 --limit 20 / --dry-run）
# 饮食五表迁移：scripts/migrations/20261223_diet_module.sql（部署时由 apply_migrations.sh 执行）
# 导入饮食系统食物库（幂等，已有系统食物自动跳过）：python scripts\import_diet_foods.py --from-remote --ensure
# 导入中国疾控中心补充食物（幂等，已有该来源自动跳过）：python scripts\import_diet_foods.py --cdc --ensure-cdc
# 导入日本 MEXT / USDA FDC / 香港 CFS 官方参考食物（意面/拉面/奶茶等，幂等，各来源自动跳过）：python scripts\import_diet_foods.py --reference --ensure-reference
```

### 3.1 AI 运动报告自动生成（可选）

周报/月报由应用内调度器自动触发（服务启动即注册，无需操作系统计划任务）；`/system/scheduler` 管理页（仅管理员可见，`/system` 与 `/api/system` 前缀统一由管理员门禁拦截）可改表达式、启停与立即执行。手动补跑：

```powershell
# 试运行（只列出到期周期，不调模型）
.\.venv\Scripts\python.exe scripts\generate_reports.py --scan --dry-run
# 补跑上周周报与上月月报（与页面「立即执行」同一路径，写 job_runs 留痕）
.\.venv\Scripts\python.exe scripts\generate_reports.py --scan
```

### 4. 启动
```powershell
.\.venv\Scripts\python.exe main.py
```

> Windows 下 psycopg3 异步要求 SelectorEventLoop，直接用 `python -m uvicorn main:app`
> 会在导入前用 ProactorEventLoop 建 loop 导致启动失败；`main.py` 已内置显式 selector loop。

浏览器打开 http://127.0.0.1:8010，使用 **admin / admin123** 登录；或点击登录页下方
「注册新账号」自助注册（用户名/密码 + 昵称/性别/年龄；身高稍后在「身材数据」中记录）。

### 4.1 容器化运行（Docker）

同一套应用与数据库以容器方式运行，宿主机无需装 Python 与 PostgreSQL。适用于换机、上云与打包分发。

前置：Docker Desktop（Windows）或 Docker Engine + Compose（Linux）已启动。

首次运行：

```powershell
# 1) 生成容器配置：复制 .env，并把 DATABASE_URL 的主机指向 db
(Get-Content .env) -replace '@127\.0\.0\.1:', '@db:' | Set-Content .env.docker

# 2) 构建镜像（按 uv.lock 锁定版本安装依赖）
docker compose build

# 3) 只起数据库，把本机数据灌进去
docker compose up -d db
pwsh -File scripts\db_dump.ps1 -Port 5432   # 迁移前的旧库在本机 5432
pwsh -File scripts\db_restore.ps1          # 灌入容器库（目标库已有表需加 -Force）

# 4) 起应用
docker compose up -d
```

> `.env.docker` 不进镜像、不入 Git，由 compose 的 `env_file` 注入进程环境变量；
> `SECRET_KEY` 必须与 `.env` 一致，否则库里 AI 密钥无法解密。

日常命令：

```powershell
docker compose up -d          # 启动（后台）
docker compose ps             # 状态，两个容器应均为 healthy
docker compose logs -f app    # 看应用日志
docker compose restart app    # 改代码后重建启动：docker compose up -d --build app
docker compose down           # 停止（保留数据卷）
docker compose down -v        # 停止并删除数据库数据（危险）

# 备份容器库（默认连 127.0.0.1:15432，输出到 backups\）
pwsh -File scripts\db_dump.ps1
```

约定：

- 端口：应用 `8010`（与本地一致），数据库映射到宿主机 `15432`（避开本机 PostgreSQL 的 5432），仅供调试。
- 数据：PostgreSQL 数据在命名卷 `sports-health-platform_pgdata`，`down` 不丢，只有 `down -v` 才删。
- 日志：`./logs` 挂载到容器内，宿主机可直接查看。
- 启动顺序：应用通过 `depends_on.condition: service_healthy` 等数据库就绪，不会抢跑。
- 依赖源：`pyproject.toml` 的 uv index 指向腾讯云镜像，Dockerfile 同时以 `UV_DEFAULT_INDEX` 固定该源。
- 二选一：容器运行时不要再手工启动 `main.py`，两者都会占用 8010。
- 时区：容器固定 `TZ=Asia/Shanghai`，定时任务（周报、每日建议）按东八区触发。


### 4.2 线上部署与更新

线上是单台云主机的 Docker Compose 三服务：`app`（FastAPI）、`db`（PostgreSQL + pgvector）、`caddy`（HTTPS 与反代）。Caddy 以 `<公网IP>.sslip.io` 自动申请并续期 Let's Encrypt 证书，反向代理到 `app:8010`。`app` 与 `db` 端口只绑 `127.0.0.1`，公网仅放行 80/443。

首次部署（服务器已装 Docker）：

```bash
# 上传代码包与数据库备份到服务器后，在部署目录执行
docker compose up -d db
gunzip -c sh-db.sql.gz | docker compose exec -T db psql -U postgres -d sports-health-platform -v ON_ERROR_STOP=1 -q
docker compose up -d --build
```

日常更新（主通道，GitHub Actions）：

push 到 `master` 或到 Actions 页面手动触发 `.github/workflows/deploy.yml`。工作流经 SSH 登录服务器执行：拉取 `origin/master` → `docker compose up -d db` → `bash scripts/apply_migrations.sh` → `docker compose up -d --build` → `docker compose exec -T app .venv/bin/python scripts/sync_knowledge.py --update` 同步内置知识库源库 → `docker compose exec -T app .venv/bin/python scripts/seed_training_library.py --ensure` 幂等补齐缺失的官方动作 → `docker compose exec -T app .venv/bin/python scripts/import_diet_foods.py --from-remote --ensure` 导入饮食食物库（已有系统食物跳过）→ `docker compose exec -T app .venv/bin/python scripts/import_diet_foods.py --cdc --ensure-cdc` 导入中国疾控中心补充类目（已有该来源跳过）→ `docker compose exec -T app .venv/bin/python scripts/import_diet_foods.py --reference --ensure-reference` 导入日本 MEXT / USDA / 香港 CFS 精选参考食物（各来源已有数据跳过；三步失败均只告警不阻塞部署）→ 轮询验证 `http://127.0.0.1:8010/login` 返回 200（失败输出 `docker compose logs app` 并中止），最后向飞书推送成功/失败通知（未配置则跳过）。仓库 Secrets 需配置 `SSH_HOST`、`SSH_USER`、`SSH_KEY`，可选 `FEISHU_WEBHOOK`。

本地手动更新（备用/离线通道）：

```powershell
.\scripts\deploy_update.ps1
```

依次完成：打包 → scp 上传 → 解压 → 执行 `scripts/migrations/*.sql` → 重建 `app` 容器 → 验证 `/login` → 从线上刷新 `scripts/schema.sql`。**迁移在重建容器之前执行**，保证新代码启动时库结构已就绪。两条通道都不跳过迁移；GitHub Actions 不回写 `schema.sql`，结构变更部署后用 `.\scripts\dump_schema.ps1` 在本机刷新并提交。

结构变更：

```powershell
# 1) 写幂等 DDL，文件名以日期开头，新表新字段必须带 COMMENT
#    scripts/migrations/20261212_add_xxx.sql
# 2) 部署，迁移由 apply_migrations.sh 自动执行并记入 .applied_migrations
.\scripts\deploy_update.ps1
```

`scripts/schema.sql` 是由 `scripts/dump_schema.ps1` 从线上导出的结构快照，文件头标注 `[AUTO-GENERATED]`，**不手工编辑**；需要单独刷新时执行 `.\scripts\dump_schema.ps1`。从零建空库时执行 `psql -f scripts/schema.sql`；带数据恢复则直接用 `.sql.gz` 备份（已含完整结构）。

备份与本地副本：

```powershell
.\scripts\pull_backup.ps1    # 拉服务器最新备份到本机备份目录，保留 8 份
.\scripts\sync_local_db.ps1  # 用最新备份重建本机 PostgreSQL 只读副本（127.0.0.1:5432，计划任务每 2 天自动执行）
```

服务端每日 03:30 由 cron 执行 `scripts/backup_db.sh`，压缩导出到 `/root/backups`，保留 7 天（同时把 `uploads` 与动作库图片 `media` 目录打包为 `sh-uploads-*.tar` / `sh-media-*.tar` 一并保留 7 天）。备份成功/失败、本地同步成功/失败都会推飞书，分别用服务器本地的 `/opt/sh/.feishu_backup_webhook`（备份机器人）与 `/opt/sh/.feishu_sync_webhook`（本地同步机器人），600 权限、不入库，未配置则静默跳过。

本机副本直接恢复进原生 PostgreSQL 16（`127.0.0.1:5432`，已装 pgvector 0.8.2），不依赖 Docker，Navicat 等工具可直连。脚本先恢复到临时库 `sh_restore_tmp`，校验表数与 `vector` 扩展通过后才改名替换正式库，失败时原库保持不动。

> 本机库是只读副本：日常读写请走线上地址，两边同时写会导致数据分叉，且下次同步会被线上数据整体覆盖。


### 5. 测试

```powershell
# 单元测试（趋势聚合 / 配速划频 / 周期阶段 / 训练状态机 / 总览聚合 / 个人信息 / 健康运动档案 / Excel 导入 / 状态记录 / 随记 / AI 运动报告 / 每日训练建议 / 健身动作库 / 饮食管理）
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

> 端到端冒烟脚本 `scripts/smoke_test.py` 已随项目整理移除（2026-11-04），功能验收由浏览器抽查 + 单测覆盖。

## 目录结构

```
sports-health-platform/
├─ main.py                 # 入口：SessionMiddleware、路由装配、端口取 .env
├─ config.py               # pydantic-settings 配置
├─ database.py             # SQLAlchemy 引擎 / SessionLocal / Base
├─ models_registry.py      # 全部模型集中注册（建表入口）
├─ Dockerfile              # 镜像构建（python:3.12-slim + uv 按 uv.lock 安装）
├─ docker-compose.yml      # 三服务：app / db(pgvector) / caddy
├─ deploy/Caddyfile        # HTTPS 证书与反向代理配置
├─ app/
│  ├─ core/                # 公共认证、错误、分页、运动契约与操作、运动周视图窗口（sport_week）
│  ├─ modules/
│  │  ├─ auth/             # 登录/注册/登出/会话（users 表含性别年龄）
│  │  ├─ body/             # 身材数据：4 表拆分 upsert + 未填继承 + 五档趋势 + 相对变化率多指标对比 + BMI + 剪影 + Excel 导入/导出
│  │  ├─ training/         # 训练计划（「完成训练」一键转记录）/历史 + 周视图/选中日详情 + Excel/JSON 导入
│  │  ├─ training_library/ # 健身动作库：官方动作全局一份（管理员 /system/training-library 维护、多图）+ 用户自定义动作 + 用户启停/收藏状态表 + 分页页面与 API（/training-library、/api/training-library、/media/exercises）
│  │  ├─ diet/            # 饮食管理：10 张 diet_* 表（含 diet_day_types），食物导入/搜索/记录/汇总/目标设定与推荐/补剂（/diet、/api/diet）
│  │  ├─ knowledge/        # 内置知识库：Markdown 入库/切块/索引/向量检索 + 管理 API（页面 /system/knowledge）
│  │  ├─ swim/             # 游泳记录/计划 + 配速/划频计算 + 周视图/选中日详情 + Excel/JSON 导入
│  │  ├─ dance/            # 舞蹈记录/计划 + 舞种汇总 + 周视图/选中日详情 + Excel/JSON 导入
│  │  ├─ overview/         # 运动训练/计划总览：日/周/月聚合 + 单日详情（2026-11 新增）
│  │  ├─ cycle/            # 生理周期：八阶段推算 + 月历 + 疼痛 / note + 全部记录
│  │  ├─ state_record/      # 状态记录：食欲/肌肉疼痛/炎症/情绪/恢复五表按天记录 + 月历阶段归并 + 跨表批量删除
│  │  ├─ notes/            # 随记：便签 + 笔记单表，软删 / 排序 / 分页搜索；整篇与块级向量（chunking / chunks / chunk_embedding）；AI 局部写与块写
│  │  ├─ report/           # AI 运动报告：周/月事实快照 + 叙事 + 软删除 + 自动生成（页面 /reports）
│  │  ├─ daily_advice/     # 每日训练建议：今天卡内要点判断 + 硬约束降档 + 00:01 定时生成（/api/daily-advice）
│  │  ├─ system/           # 系统管理区：聚合 /system 页面与 /api/system API；scheduler/ 定时任务、personas/ 内置角色 CRUD + 工具/技能白名单
│  │  ├─ profile/          # 个人信息：基本资料 + 修改密码（复用 users）+ 健康档案（health_profile 专项套）
│  │  └─ agent/            # AI 助手：LangGraph 图 + checkpointer 生命周期 + 会话 service/SSE（页面 /agent）；tools/ 含内置知识库检索与健身动作库读写工具
│  ├─ templates/           # Jinja2（base/侧栏/各模块页面 + auth/register + profile）
│  ├─ static/              # css / js / vendor(echarts) / img
├─ scripts/
│  ├─ init_db.py           # 建表 + 账号幂等
│  ├─ migrate_training_multi_plan.py  # 2026-11：训练一日多计划（删唯一约束、加联合索引，幂等）
│  ├─ migrate_sport_contract.py # 三运动统一表、字段、外键（幂等）
│  ├─ migrate_plan_status.py  # 2026-11：swim/dance 加 status、记录列转可空（幂等）
│  ├─ migrate_remark.py       # 2026-11：三表加 remark、swim/dance 移除 plan_text（幂等）
│  ├─ migrate_notes.py        # 2026-11：training_notes 扩四字段心得 + 新建 swim_notes/dance_notes
│  ├─ migrate_swim_avg_stroke_rate.py # 2026-11：swim_records 加 avg_stroke_rate（幂等）
│  ├─ migrate_state_record.py   # 2026-11：状态记录五表（state_ 前缀，食欲/肌肉疼痛/炎症/情绪/恢复）建表 + 注释；2026-12：情绪 star → state 四象限多选（幂等）
│  ├─ migrate_state_table_prefix.py # 2026-11-17：状态记录四表旧名加 state_ 前缀，同步约束/索引/序列改名（幂等）
│  ├─ migrate_reports.py        # 2026-11：AI 运动报告 reports 表 + 注释（幂等）
│  ├─ migrate_scheduler.py      # 2026-11：定时任务 scheduled_jobs/job_runs 两表 + 注释 + 默认任务（幂等）
│  ├─ migrate_daily_advice.py   # 2026-11：每日训练建议 daily_advice 表 + 注释（幂等）
│  ├─ migrate_user_notes.py     # 2026-12：随记 notes 单表（便签 + 笔记、软删）+ 注释（幂等；与心得 migrate_notes.py 区分）
│  ├─ migrate_user_notes_color.py  # 2026-12：随记便签底色 color 列 + ck_notes_color（幂等）
│  ├─ migrate_user_notes_pin.py    # 2026-12：随记置顶 pinned 列 + 索引（幂等）
│  ├─ migrate_notes_embedding.py   # 2026-12：pgvector + 随记 embedding 三列 + HNSW 索引（幂等）
│  ├─ migrate_ai_models_embedding.py # 2026-12：ai_models.supports_embedding 能力列（幂等）
│  ├─ migrate_note_revisions.py    # 2026-12：随记正文修改快照表 notes_revisions + 索引/注释（幂等）
│  ├─ migrate_note_chunks.py       # 2026-12：随记块表 note_chunks + 块向量三列 + 唯一键/HNSW（幂等）
│  ├─ migrate_agent_note_patch_tool.py # 2026-12：给已授权 update_note 的角色/通用对话补 patch_note（幂等）
│  ├─ migrate_agent_note_chunk_tools.py # 2026-12：给已授权 get_notes 的白名单补 get_note_chunks（幂等）
│  ├─ backfill_notes_embedding.py  # 2026-12：历史随记向量回填 / 换模型后重算（--limit / --dry-run / --sleep）
│  ├─ backfill_note_chunks.py      # 2026-12：历史随记切块 + 块向量回填（--limit / --dry-run / --sleep）
│  ├─ generate_reports.py       # 报告生成 CLI：--scan 手动补跑上周周报/上月月报（与页面「立即执行」同路径）
│  ├─ migrations/               # 结构变更增量 SQL（幂等 DDL，文件名日期序，部署时自动执行）
│  ├─ apply_migrations.sh       # 服务器端按序执行未应用迁移，成功记入 .applied_migrations
│  ├─ dump_schema.ps1           # 从线上 pg_dump 导出 public schema，覆盖 schema.sql
│  ├─ import_knowledge.py       # 导入 Markdown 到指定知识库（--kb / --path / --update，幂等）
│  ├─ sync_knowledge.py         # 同步 app/ai/knowledge 源库到内置知识库（幂等，部署自动执行）
│  ├─ import_diet_foods.py      # 导入饮食系统食物库 CSV + GI（幂等，--ensure 已有数据跳过；--cdc --ensure-cdc 导入疾控补充类目；--reference --ensure-reference 导入日本/美国/香港精选参考食物）
│  ├─ deploy_update.ps1         # 一键更新：打包 → 上传 → 迁移 → 重建 → 同步知识库 → 验证 → 刷新快照
│  ├─ backup_db.sh              # 服务器端每日 03:30 备份（gzip + 完整性校验，保留 7 天）
│  ├─ pull_backup.ps1           # 拉取线上最新备份到本机，保留 8 份
│  ├─ sync_local_db.ps1         # 用最新备份重建本机只读副本（临时库校验后改名替换）
│  ├─ db_dump.ps1               # 本机容器库导出到 backups/
│  ├─ db_restore.ps1            # 把备份恢复进本机容器库
│  └─ schema.sql                # 结构快照（dump_schema.ps1 自动导出，勿手工编辑）
└─ tests/                  # pytest 单测（含运动契约、总览聚合与 AI 运动报告）
```

## 需求口径（锁定实现）

- 配速 pace = duration_s ÷ distance_m × 100 ÷ 60，保留 1 位；划频 = total_strokes ÷ (duration_s ÷ 60)
- BMI = 体重kg ÷ 身高m²，健康区间 18.5~23.9
- 身材数据为 4 张拆分表（基础/期望/围度/目标围度），每表 (user_id, record_date) 唯一；
  页面顶部为 4 张基础指标卡 + 一排 6 张围度卡（胸围/臂围/腰围/臀围/大腿围/小腿围），围度卡展示最新值、目标（有则显示，无则显示最近记录日期）与较上次差值；
  页面默认显示记录日期最新一条；4 个分类添加按钮分别写入对应表；
  新增记录未填字段自动沿用该字段最近一次非空值；同日同组重复保存只覆盖当日已提交字段；「全部记录」分「基础数据 / 围度」两段，各读各表、各自分页（某日只记一组时另一段不会出现该日期）；基础段列为日期、身高、体重、体脂率、操作，围度段列为日期、臂围、胸围、腰围、臀围、大腿围、小腿围、操作；行内编辑/删除只作用于当前段所属表
- 趋势五档：d30=最近 30 天（含今天）逐日当日值；month=本月 1 号至今天逐日当日值；d45=最近 45 天（含今天）逐日当日值；half_year=近 6 个月每月 1/10/20 号、窗口 [锚点-10 天,锚点] 11 天均值；year=近 12 个月每月 1/15 号、窗口 [锚点-15 天,锚点] 16 天均值；无记录断线不插值；基础+围度 11 维可趋势，目标值不参与
- 相对变化率趋势：与趋势折线同卡、竖线分隔的第二张图，区间档位由卡头控件统一切换；把 8 个趋势指标各自按「相对区间首个非空记录的变化率 %」归一化后同轴叠加，可勾选任意多条（默认体重 + 腰围，可全不选），X 轴与左图同批日期点；Y 轴对称包含 0 基线、最小范围 ±2%，只比较涨跌步调，不比较绝对幅度
- 趋势区间翻页：五档都支持按段回看历史，`anchor` 为窗口末日（缺省今天），接口返回窗口文案与前后锚点；日档整段平移 30/45 天，月档按整月回退，半年/一年档按 6/12 个月回退，`next_anchor` 为空即已是最新窗口
- 训练负荷宽松化：动作名称必填，部位/重量/组数/每组个数可空；每组个数为字符串（如 "10+8+6"），容量 = Σ 重量×组数×个数首段数字；期望突破重量计划/记录均可填；重量与目标重量（含身材体重/目标体重）取任意数值、保留两位小数，不做范围限值（仅组数 1~99）
- 新运动模块的统一必填项：计划态和记录态均需日期；其他必填业务字段及默认展示以 [`SPORT_MODULE_GUIDELINES.md`](docs/SPORT_MODULE_GUIDELINES.md) 的需求确认清单为准，现有三模块规则不直接套用于新模块。
- 运动页视图（2026-12-05 日/周合并）：三个运动页固定「周视图常驻在上 + 选中日详情在下」，`date` 为选中日；周视图固定 ISO 周（周一~周日），点击任一天切换选中日并刷新下方详情，页头周步进 ±7 天且保留当前星期；`GET /api/{sport}/week?date=` 逐日返回完整计划/记录，`stats` 中计划只计数、时长与热量只累计记录态。新增运动模块必须实现周视图与选中日详情，并复用共用周聚合（`app/core/sport_week.py`）与周视图脚本。
- 三运动页共用可收缩双栏；表格宽于卡片时只在表格区域横向滚动，健身动作表和编辑弹窗的动作字段同样如此。
- 弹窗填写框（2026-11-10 统一）：所有弹窗内的多行文本框随内容行数自动增高，初始高度由 `rows` 决定，长到 `min(300px, 42vh)` 后在框内滚动；删空内容会缩回初始高度。实现见 `app/static/js/common.js` 的 `autoGrowTextareas` 与 `app/static/css/base.css` 的 `.modal textarea`。
- 八阶段（2026-11-12 分段推算，2026-11-30 拆出排卵窗口）：月经记录只存起止日期——经期长度 = 结束日 − 开始日 + 1（未填结束日为 null），周期长度 = 下一条记录开始日 − 本条开始日（无下一条为 null），两个值均实时派生、不落库；阶段以「段」为唯一计算单元，段内排卵日 = 段长 − 14（黄体固定 14 天）；经期后到排卵前第 4 天为卵泡期（随段长伸缩），排卵前 3 天为排卵前期，排卵日 1 天，排卵后 1~2 天为排卵后期，其后 3~6 天黄体前期、7~10 天黄体中期、11~14 天黄体后期
- 运动四档：卵泡期/排卵前期/排卵日/排卵后期为精力旺盛；黄体前期及黄体中期前 2 天为状态良好；黄体中期余下日期及黄体后期前 2 天为状态一般；黄体后期余下日期及经期前 3 天为适合休息；经期第 4 天状态一般、第 5 天起状态良好。疼痛 ≥2 优先覆盖为适合休息
- 段长规则：相邻首日间隔 < max(22, 参考周期 + 15) 拒绝保存并提示疑似同一次月经；22~45 天为真实段；46~90 天判为漏记，按参考周期等分成 k 段补推（k 取使每段最接近参考周期且落在技术下限~45，余数摊到前面几段）；>90 天不补推，两段之间留白并提示漏记超过 3 个月
- 预测边界：只推最新记录后的当前段与一个预测段，再往后留白；最新段逾期 7 天内仍标「预测经期」，超过 7 天转「未推算 + 建议补录」；0 条记录完全不推，1 条记录按参考值铺当前段 + 预测段
- 周期参考值：`period_setting` 单行，只用于当前段、预测段、补推段和未填结束日的记录；参考周期 22~45（默认 28）、参考经期 2~8（默认 5），且需满足 经期 + 15 ≤ 参考周期；页面「周期参数」按钮单独修改，记录变动不再改写它
- 经期三态：recorded 经期（真实记录窗口）、inferred 推算经期（漏记补推段）、predicted 预测经期（未来段），月历以边框样式区分，详情注明「本段无记录，阶段按参考周期推算」
- 周期页面：月历标识真实记录首日，可新增、编辑、删除月经记录（表单只收起止日期）；「全部记录」用分段控件在月经记录 / 周期日志间切换，日志分页展示日期、疼痛、所属经期与 note；疼痛独立记录，填写入口只在 recorded 经期出现（推算经期、预测经期不填），保存后同步刷新运动等级；侧栏「今日」小卡保留，今天无段显示「未推算」；三运动页周期联动已移除
- 周期日志（2026-11-17）：`period_logs` 一天一行；`pain_level` 可空且仅 recorded 经期可写，写入时归属 `period_id`（对应 `period_records.id`）；`note` 每天可写，非经期日写 note 时 `pain_level` / `period_id` 置 null；页面右侧详情下方新增「今日 note」小卡，读写该表 `note` 字段
- 阶段激素文案（2026-11-17）：八阶段各两份，按阶段天数 n 取前 floor(n/2) 天用前段、其余用后段（n=1 只用前段）；单份 ≤70 字、两句话各占一行（上行客观激素状态，下行对心情 / 食欲 / 运动表现的影响）；详情只展示「激素水平」，「运动建议」已移除
- 字体与渲染（2026-11-11）：全局字体逐字照搬 GitHub 原栈（`-apple-system → Segoe UI → Noto Sans → Helvetica/Arial → sans-serif → emoji`），中文走系统默认兜底（本机实测即微软雅黑，与显式雅黑差约 1.5%）；全局 `letter-spacing: .03em` 放宽字距（中文在雅黑下偏挤显扁）；同时不使用 `-webkit-font-smoothing: antialiased`，避免 Windows 关闭 ClearType 导致小字发虚
- 周期配色：日历格底色只按四档状态显示浅蓝绿、浅绿、浅黄、浅粉；阶段保留文字标签，图例与详情使用同一状态配色；窄屏月历保留两字状态名（旺盛/良好/一般/休息）；四档底色（2026-11-11）统一向白混合 50% 再浅一档，圆点与文字深阶保持不变
- 心得（三表均 1:1 挂记录、仅记录态可填）：共有 `rating/notes`，健身另有 `best_movement/next_steps`，游泳另有 `stroke_insight`，舞蹈另有 `video_effect`；页面字段称呼维持现状
- 状态记录（2026-11-11 建立，2026-11-26 新增恢复，2026-12-09 情绪改四象限多选，2026-12-16 食欲改五档单选，非运动模块）：食欲 / 肌肉疼痛 / 炎症 / 情绪 / 恢复五项各一张表，同类同一天一行（重复新建 409）；字段为日期、评级、描述（≤255 可空），无计划态/起止时间/时长/心率/热量，不套运动契约。评级按记录项区分：食欲为 `level` 五档单选（`none` 无食欲 / `low` 食欲冷淡 / `normal` 食欲正常 / `slightly_high` 食欲略高 / `high` 食欲亢奋，可空，不再使用星级）；肌肉疼痛 / 炎症 / 恢复为星级（0~5 可空；0=明确最低分，null=未评显示 —）；情绪为 `state` 四象限多选（积极高唤醒 兴奋·愉悦 / 积极低唤醒 放松·冷静 / 消极高唤醒 焦虑·易怒·敏感 / 消极低唤醒 无聊·疲惫·低落），可多选、可空，键落在 `jsonb` 数组，情绪表不再有星级。类型键、中文标签与模型映射集中注册在 `models.py`，食欲五档为 `APPETITE_LEVELS`，情绪字典与「消极项」判定同源为 `MOOD_STATES` / `NEGATIVE_MOOD_STATES`；页面筛选项与编辑弹窗从服务端类型表生成；跨五表列表在 service 内存合并分页（日期倒序、id 倒序），支持类型筛选；月历复用周期八阶段推算并归并经期/卵泡期·排卵期/黄体三档圆点，非女性账号或无周期记录时阶段置空，页头周期措辞与阶段图例仅女性显示；跨表批量删除每条自带类型定位表。新增记录项的完整开发契约见 [`STATE_RECORD_GUIDELINES.md`](docs/STATE_RECORD_GUIDELINES.md)。性别开放（男女均可记录），无 Excel/JSON/AI 导入入口。页面自上而下三张卡片（月历 / 当日状态 / 全部记录）纵向堆叠、内容随卡片宽度自适应铺满；当日五项就地填写（桌面双列每行 2 项、窄屏单列；食欲为五档单选 chip，可再次点击取消，情绪为 2×2 四象限 chip 多选，肌肉疼痛/炎症/恢复内联星级，输入停顿 800ms 自动保存、点评级/「0」/chip 即时保存，无保存按钮，块内仅极小状态提示，有记录可块内删除），全部记录列表「状态 / 程度」列对食欲显示五档标签、情绪显示状态标签、其余显示星级，行内编辑才弹出表单弹窗且评级区随类型切换。页面 `/state-record`，API `/api/state-record`；旧食欲星级数据迁移见 `scripts/migrations/20261216_state_appetite_level.sql`（0/1→无食欲、2→食欲冷淡、3→食欲正常、4→食欲略高、5→食欲亢奋）。
- 随记（2026-12-01 建立，非运动模块）：单表 `notes`，`note_type` 区分便签 sticky / 笔记 note，与心得表无关（心得迁移脚本是 `migrate_notes.py`，随记是 `migrate_user_notes.py`）。便签标题可空、正文必填，直接铺 `/notes` 的 3 列便签墙，`color` 决定底色（7 种马卡龙浅色，笔记恒为 `paper`），`pinned` 决定置顶（便签单独成顶栏、笔记排列表首行并加标识），Markdown 渲染 + 就地编辑（标题 + 色板 + 加粗 / 删除线 / 列表），约 6 行以上默认收起；笔记标题必填、摘要可空（≤255 字、用户手填），分页列表只出标题 / 摘要 / 更新时间，正文只在查看详情与编辑弹窗出现。正文统一存 Markdown，编辑器为所见即所得（`/static/js/markdown.js` 负责 HTML ↔ Markdown 双向转换，保存前序列化；粘贴只保留纯文本结构）。表格：编辑器插入 3×3，表格工具条常驻，支持上下插行、左右插列、删行、删列、删表格，Tab / Shift+Tab 跳格、末格 Tab 自动补行。排序：`pinned DESC` → 便签按 `sort` 升序（空值最后）→ 更新时间倒序，新建便签取当前最大 `sort + 1`，拖拽手柄重排按 1..N 落库；笔记 `pinned` 优先，再 `sort`、未填按更新时间倒序。搜索按「标题 > 摘要 > 正文」优先级匹配（CASE 排序，不是简单 OR）。删除只写 `deleted_at`（软删），分页、AI 取数与排序重排都必须过滤 `deleted_at IS NULL`；页面暂不提供回收站入口。弹窗点击遮罩不关闭，未保存关闭时二次确认。AI 侧：每条回答下方第三颗「保存为笔记」按钮一键落库（标题取首个标题行或首行、摘要取正文前 80 字，均可再改）；只读工具 `get_notes` 先按关键词在标题 / 摘要 / 正文检索，再按需放宽或拉全量，单条正文 1500 字、整次 12000 字预算；2026-12-03 起再叠一路语义召回：`embedding vector(1024)` 由保存时异步写入（只认 `title/summary/content` 变化），检索顺序为关键词优先、向量只补差额并排在后面（关键词够用不调向量接口），向量不可用时自动退回纯关键词，页面搜索不受影响；同轮新增受控写工具 `update_note`，可在对话里改已有随记的标题 / 摘要 / 便签底色 / 置顶（笔记改色不支持，删除仍走页面）；V2.32 起 `update_note` 不再接受正文，改正文一律走 `patch_note` 局部写（append / insert_after_section / replace_section / replace_text，带 `updated_at` 版本校验，改前快照落 `notes_revisions`），避免模型只看到截断正文却整篇覆盖。V2.33 再加块级 RAG：正文按 Markdown 标题切成 `note_chunks`（偏移 + `text_hash` + 块向量），`get_note_chunks` 按块读取、`get_notes` 返回 `outline`，`patch_note` 支持 `replace_chunk` / `append_to_chunk`（`chunk_id + expected_text_hash` 校验，块 hash 不符 409），块操作与文本操作不能混用；详情弹窗提供块视图，写入时未变块保留 `chunk_id` 与向量。页面 `/notes`，API `/api/notes`

## 2026-11 改版口径（运动训练/计划）

- **统一两态**：所有运动均为「计划 planned / 记录 recorded」。健身用 `training_records`、
  `training_records_items`、`training_notes` 三表；计划练完点「完成训练」二次确认后转 recorded；
  游泳/舞蹈的计划态为结构化字段：游泳需目标距离，舞蹈需舞种和星级；其余字段可按需填写。
- **数据层**：旧迁移脚本保留供历史升级；最终统一契约由 `scripts/migrate_sport_contract.py`
  幂等迁移。主表统一日期、起止时间、心率、热量等列，心得文本统一 `notes`，
  三运动主表 `user_id` 升级为数据库外键。现有 API 的业务必填：健身两态均需至少一条具备名称的动作；
  游泳计划需距离、记录需距离和时长；舞蹈两态均需舞种和星级。填写泳姿时须为合法值。
  统计口径：stats 只统计 recorded 行；总览聚合中 planned 计 plans、recorded 计 records/时长/热量。
- **总览**：`GET /api/overview?granularity=day|week|month&date=` 返回逐日 per-sport 计数、汇总卡与图表序列
  （week=周一~周日逐日分钟堆叠；month=当月逐日分钟堆叠，labels=1..月末日号；day=chart 为空）；
  `GET /api/overview/day?date=` 返回当日三运动全部条目。页面 `/overview` 默认周视图，
  点击「某天 × 某运动」标签弹单日详情，可一键跳转 `/{sport}?date=某日`。
- **总览三视图整改（2026-11-04）**：聚合响应 `sports.*` 增逐条 `items[]`（每条含 id/status/tag(计|记)/main/minutes/remark），
  周/月每日卡每条计划/记录渲染**独立标签**（不再合并计数），remark 显示在标签内部第二行；
  标签文字前圆点按类型着色——计划=蓝绿 `#17b3a6`、记录=深灰 `#6b7280`；日视图三运动卡改为
  各占一行全宽堆叠、卡头用 4px 小色条标识（禁大面积背景色），并**完整展示**每条计划/记录内容
  （健身逐动作明细、游泳/舞蹈完整标题与指标）；当日详情弹窗每条目内置 remark 编辑框，
  直接保存（回传完整 body，含只读字段），保存后 toast + 重开弹窗 + 刷新视图。
- **总览周期切换（2026-11-08）**：同一套 `/api/overview` 只换锚点——右上 `‹ ›` 按当前视图步进
  `state.anchor`（日 ±1 天、周 ±7 天、月 ±1 月，跨月夹到目标月最后一天），`?mode=&date=` 同步；
  标签按 `res.start/res.end` 渲染区间，区间不含今天才显示「回到今天」；周视图每日卡在周几右侧
  加灰色「月/日」。切日/周/月视图不改锚点，因此从周视图切到日视图仍落在原来的那一天。
- **运动页周视图 + 选中日详情**：健身/游泳/舞蹈页以 `?date=` 为选中日，周视图常驻在上、当日详情在下，默认今天；
  2026-12-05 起日/周合并，不再使用 `granularity` 参数（旧链接仍可访问），点击周内任一天即切换选中日；
  总览跳转某日即某日；健身计划「完成训练」不限当日（后端校验状态与归属）。手机端游泳/舞蹈当日详情
  2026-12-25 起改为纵向卡片（`.daily-mcards`），不再横向滚动，桌面端保留原表格。
- **清理**：删除旧的健身周计划接口，跨运动总览统一从 `/api/overview` 读取；
  对应测试 `test_week_plans_multi` 改造为 `test_overview_week_includes_training`，
  新增 `tests/test_overview.py`（聚合口径/单日详情/计划态）。

## V1 边界（需求 10.2 / 10.3）

- 不实现：原型演示数据、CSV 导出、顶栏搜索、计划模板、风格面板
- 趋势窗口按需求定稿 11/16 天（含锚点）；body_fat 作为第 8 个体脂指标 Key 纳入

## 交付环境

- 端口：容器内 `8010`；线上由 Caddy 在 80/443 终结 HTTPS 并反代 `app:8010`，`app` 与 `db` 端口只绑 `127.0.0.1`
- 账号：由 `scripts/init_db.py` 创建，生产环境不使用示例口令
- 数据库：生产为云主机 Docker 卷内的 PostgreSQL 16 + pgvector；本机经 `scripts/sync_local_db.ps1` 恢复进原生 PostgreSQL 16 + pgvector 的只读副本（`127.0.0.1:5432`）
- 图表：echarts 5.5.1（本地 vendor，无外网依赖）；彩带特效为自研轻量 confetti.js（无外部 CDN）





