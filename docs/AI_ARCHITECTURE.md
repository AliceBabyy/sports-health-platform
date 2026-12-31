# AI 架构与开发说明

本文档描述项目当前已实现的 AI 架构、功能、工具和开发契约。AI 版本规划、进度和未实现设想见 [AIplan.md](AIplan.md)；项目宏观架构见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 一、AI 子模块

AI 能力分为六个逻辑子模块：

1. **模型与运行时**：模型注册、能力声明、提示词加载、LangChain 调用和结构化输出校验，位于 `app/ai/`。
2. **AI 导入**：接收文字和图片，识别健身、游泳、舞蹈记录并复用现有校验和落库逻辑，位于 `app/modules/electronic_trainer/` 及各运动模块的 `ai_profile.py`。
3. **AI Agent**：会话、多轮问答、SSE 流式输出、checkpointer 持久化与多角色会话人设，位于 `app/modules/agent/`。
4. **数据问答工具**：面向 Agent 的只读业务查询工具、受控写工具，以及按轮开启的联网搜索工具，位于 `app/modules/agent/tools/`。
5. **技能系统**：平台技能（代码实现、平台声明式 DSL 或平台提示词；普通用户只读，管理员可在系统设置维护）与用户私有提示词技能，负责参数解析、校验、追问续接和执行审计，位于 `app/modules/agent/skills/`。
6. **AI 运动报告**：离线单次结构化调用，事实快照由代码计算、模型只做解释，位于 `app/modules/report/`；由 `app/modules/system/scheduler/` 的 cron 任务按周/月触发，不进入会话与 checkpointer。
7. **每日训练建议**：侧栏「今天」卡内的要点判断，同样离线单次调用、事实由代码计算，位于 `app/modules/daily_advice/`；每天 00:01 由调度器生成一份，不进入会话与 checkpointer。
8. **昨日饮食报告**：根据昨日饮食记录估算营养素并点评，离线单次结构化调用、事实由代码计算，位于 `app/modules/diet_report/`；每天 01:00 由调度器生成一份，不进入会话与 checkpointer。

AI 能力复用现有业务 service 和统计口径，不重复实现业务计算；Agent 消息由 `langgraph` schema 的 checkpointer 表持久化，技能定义与运行审计使用独立业务表。

## 二、技术栈与运行配置

- 模型调用使用 OpenAI 兼容接口和 LangChain；Agent 使用 LangGraph。
- ORM 使用 psycopg2；Agent checkpointer 使用 psycopg3 异步连接。
- **模型配置以数据库三表为唯一运行时事实源**：`ai_providers`（来源：`base_url` + 密钥来源 + 默认超时/重试/附加请求头）、`ai_models`（业务别名 → 来源 + 上游模型名 + 能力 + 结构化方式 + 模型级超时 + `extra_body`/通用参数 + 是否进对话下拉）、`ai_feature_routes`（功能键 → 单个模型别名 + 该功能超时 + `params_override`）。`.env` 不再保存模型名、地址、密钥或模型超时，只保留数据库连接、`SECRET_KEY`、导入限制、自动任务与联网搜索等运行配置；新增来源、换地址或换模型只改表。
- 解析入口统一为 `app/ai/models/registry.py::resolve_model(feature, model_name)`：先按功能键取路由别名（显式 `model_name` 时以显式值为准），再用别名取模型与来源，最后构造 `ChatOpenAI`。数据库不可读、功能未配路由或模型别名未登记时直接报错，不再回落 `.env` 或代码内置模型清单；路由已启用但模型缺失/停用同样报错，不静默换模型。
- 功能键是代码契约，管理页只能在这 12 个键内配置：`agent.chat`（需 `tools`）、`agent.skill_parse` / `import.text` / `report.weekly` / `report.monthly` / `advice.daily` / `diet.food_ai` / `diet.goal_pal` / `diet.daily_report`（需 `structured_output`）、`import.vision`（需 `vision` + `structured_output`）、`embed.notes` / `embed.note_chunks`（需 `embedding`）。能力声明与路由保存都在服务端校验，页面不得绕过。
- 别名与上游模型名分离：代码、会话 `model_name`、报告/建议元信息与前端下拉只认别名；真正发给服务商的 `model` 字段取 `upstream_name`。因此同一上游模型可在不同来源下用不同别名，或同一别名换上游名而不影响业务代码。
- 密钥优先取 `api_key_cipher`（管理页写入时用 `SECRET_KEY` 派生 Fernet 加密，`cryptography` 依赖）；`api_key_env` 仅作为可选的进程环境变量引用，不再读取 `.env` 模型键。接口只返回 `key_state`（`db`/`env`/`missing`）与掩码，不返回明文。
- `base_url` 按用户填写原样入库；运行时缺协议时补 `https://`，不改写库内值，也不强加 `/v1`（兼容网关根路径与 `/v1` 均可）。`extra_headers` 作为 `default_headers` 透传。
- 超时优先级：调用点显式传入 → 路由 `timeout_seconds` → 模型 `timeout_seconds` → 来源 `timeout_seconds` → 30 秒代码兜底常量。报告/导入/建议的超时写在路由行，调用点不再硬编码。
- 参数合并：`ai_models.extra_body` 先与路由 `params_override.extra_body` 合并（路由覆盖），再合并调用点显式 `extra_body`；`temperature` / `max_tokens` / `top_p` 等白名单参数同理。结构化方式取模型的 `structured_method`（`json_schema` / `function_calling` / `json_mode`），不再假定所有厂商都支持 `json_schema`。
- 生效方式：管理页保存后调用 `invalidate_model_config()` 清空进程内快照，下一次模型调用立即重读；进程内另有 45 秒 TTL 兜底多 worker。无需重启进程。
- 管理页 `/system/ai` 与 `/api/system/ai-config` 提供来源/模型/路由 CRUD、能力与引用校验、测试连接与手动「应用配置」；删除被引用的来源/模型返回 409，停用会破坏启用路由时返回 400。
- 模型能力由数据库显式声明：视觉能力当前仅 `qwen3-vl-plus`；工具调用能力按实际配置声明。

| 功能键 | 业务入口 | 能力要求 |
| --- | --- | --- |
| `agent.chat` | AI 对话（会话 `model_name` 优先） | `text` + `tools` |
| `agent.skill_parse` | 斜杠技能参数解析 | `text` + `structured_output` |
| `import.text` | AI 导入·纯文字 | `text` + `structured_output` |
| `import.vision` | AI 导入·带图 | `text` + `vision` + `structured_output` |
| `report.weekly` | AI 周报 | `text` + `structured_output` |
| `report.monthly` | AI 月报 | `text` + `structured_output` |
| `advice.daily` | 每日训练建议 | `text` + `structured_output` |
| `diet.food_ai` | 饮食自定义食物 / 官方食物库「问问 AI」估算 | `text` + `structured_output` |
| `diet.goal_pal` | 饮食目标设定 AI 推荐中对活动系数 PAL 的 ±0.10 以内微调（智能推荐不调用） | `text` + `structured_output` |
| `diet.daily_report` | 昨日饮食报告（根据昨日饮食记录估算营养素并点评） | `text` + `structured_output` |
| `embed.notes` | 随记整篇语义检索 | `embedding` |
| `embed.note_chunks` | 随记块级检索（未配置回落 `embed.notes`） | `embedding` |

- 提示词位于 `app/ai/prompts/`，由加载器统一读取；技能的指令正文与参考文档位于 `app/ai/skills/`（每个技能一个包目录）；`SECRET_KEY`、数据库连接与非模型运行配置位于 `.env`。
- 联网搜索使用 Tavily（`TAVILY_SEARCH_URL` 默认 `https://api.tavily.com/search`），密钥 `TAVILY_API_KEY`、总开关 `WEB_SEARCH_ENABLED`；结果条数/超时/摘要长度由 `WEB_SEARCH_MAX_RESULTS`、`WEB_SEARCH_TIMEOUT_SECONDS`、`WEB_SEARCH_SNIPPET_CHARS` 控制，均由服务端固定，模型不可指定。
- Windows 启动 Agent 前使用 `WindowsSelectorEventLoopPolicy`；应用 lifespan 负责连接池、checkpointer 和图的装配与关闭。

## 三、结构化 AI 导入

### 3.1 处理链路

`POST /api/{sport}/ai-import` 接收 multipart 的 `prompt` 和可选多张 `images`，经登录门禁后执行：

1. 校验图片数量和大小，选择模型并加载提示词。
2. 调用 `invoke_ai_import`，按所解析模型配置的 `structured_method` 强制结构化解码；`json_schema` 方式带 `strict=True`。解析失败时自动回退 `function_calling`（模型需声明 `tools`）→ `json_mode` → 纯文本 JSON 提取，兼容模型把 JSON 包在 Markdown 代码块、前后带解释文字或可选字段返回空字符串的情况。
3. 由运动模块 `ai_profile.py` 执行 `normalize`、`validate`。
4. 复用 `json_import` 和 `service` 的校验、落库逻辑。
5. 返回导入结果、警告和新建记录 ID。

导入数据统一写入 `recorded` 状态；不反向调用 `/import-json`，不新增数据库表。提示词只使用 `{today}` 和 `{weekday}` 两个变量，JSON 结构由服务端 schema 定义。

### 3.2 输入与结果约束

- 最多上传 3 张图片，单张不超过 2MB。
- 单条记录缺少日期时使用当天日期。
- 只提供开始时间或结束时间时，整对时间丢弃。
- 缺少关键字段的记录跳过，并在 `ai.warnings` 中说明。
- 训练导入的重量统一为 kg：`斤 × 0.5`、`磅 / lb / lbs × 0.45359237`、`克 / g ÷ 1000`；`to_weight_kg` 同时兼容 `17.5kg`、`22.5磅` 等字符串，schema 的前置校验会先换算再校验。紧凑写法 `窄距高位下拉17.5kg3_12` / `侧平举辅助仪10磅3*12` 按「动作名 + 重量 + 组数 + 次数」解析（`_`、`*`、`×` 为组次分隔符）；提示词 `sport_import_training.v5` 明确要求纯 JSON、可选字段用 `null`，给出磅/斤/克换算与紧凑写法示例，并要求把针对单个动作的说明写进该动作的 `remark`（动作备注），不要混进整条训练备注。
- 训练动作对象新增 `remark`（≤255，可空）：AI 导入 schema `AiTrainingItemOut` 承接并在 `normalize` 清洗，随 JSON 导入统一落 `training_records_items.remark`；Excel 模板对应「动作备注」列。
- 训练动作多行负荷（2026-12-24）：`AiTrainingItemOut` 输出 `exercise_name`、`groups`（`AiTrainingGroupOut[]`，每行 `weight_kg`/`sets`/`reps`，均可空）与 `remark`；`_clean_groups` 同时兼容旧平铺写法（动作上直接写 `weight_kg`/`sets`/`reps` 折叠为一行）并丢弃三项全空的行；`normalize` 输出 `groups`，统一落 `training_records_items` + `training_records_item_groups`。提示词 `sport_import_training.v5` 要求同一动作的多行负荷按顺序写入该动作 `groups`、不同动作各写一个 items 项，同重量不同次数可写 `10+8+6` 或拆多行；旧版 `sport_import_training.v4` 已删除且 `loader.py` 仅注册 v5。
- 健身动作输入已删除 `body_part`、`target_weight_kg`（2026-12-21）：`AiTrainingItemOut`、训练导入 JSON/Excel（14 列）/Agent 写工具同步删除，`sport_import_training.v5` 提示词不再要求部位与目标重量，动作说明写入 `remark`；旧字段传入按 Pydantic 额外字段校验拒绝。
- 训练主表新增 `warm_up`（≤255，可空）：`AiTrainingPlanOut` 承接并在 `normalize` 清洗，提示词 `sport_import_training.v5` 要求热身单独写 `warm_up`、不放进 items、不混进 `remark`；Excel 模板对应「热身动作」列。
- 前端就地展示结果，可批量撤销本次新建记录；校验失败时可回填 JSON 面板手动修正。

## 四、AI Agent

### 4.1 会话与图

- 页面路径为 `/agent`，API 前缀为 `/api/agent`，模块为 `app/modules/agent/`；技能管理页为 `/agent/skills`，角色管理页为 `/agent/personas`；管理员内置技能页为 `/system/skills`，API 为 `/api/system/system-skills`。
- 当前数据问答图为 `START → agent ⇄ tools → END`；模型通过 `bind_tools` 选择是否进入 `ToolNode`，工具结果以 `ToolMessage` 返回 Agent。健康档案测试的保存工具 `save_health_profile_aspect` 成功后由条件边直接进入 `finalize_profile_save` 固定收口，不再回到 `agent`，避免同一会话自动开始下一个专项。
- 图按用户技能集与角色/通用对话授权装配：启动时按 `agent_chat_defaults` 的通用对话范围构建常驻 `system_graph`；存在用户私有技能、角色显式工具/技能白名单或通用对话显式白名单时，按 `(user_id, 技能版本指纹, scope 指纹)` 编译独立图并缓存（上限 32）。管理员在 `/system/skills`、`/system/personas` 保存、启停或删除平台技能或修改通用对话后，`refresh_system_graph` 重建常驻系统图并清空按用户图缓存。角色提示词本身只影响 system prompt；`tool_grants` / `skill_grants` 为 `NULL` 时使用全部工具与平台技能，非空时参与图装配。内置知识库范围 `knowledge_grants` 不参与工具装配与图缓存指纹：每轮 `stream_reply` 把 scope 的白名单（`null`=全部启用库）写入 `configurable.knowledge_kb_keys`，并在 `search_knowledge` / `get_knowledge_chunks` 可见时把 `knowledge_service.runtime_hint`（当前可用知识库清单，`knowledge_rag_enabled=false` 时为空）写入 `configurable.knowledge_hint`。
- `agent_chat.v22` 提示词的变量为 `today/weekday/now_time/capabilities/persona_block/run_mode`；日期、星期与当前时刻由 `graph.py` 在每次模型调用时用本机时间注入（`%H:%M`，24 小时制），随会话实时变化；`capabilities` 由交互工具（`ask_user` 单独成组）、基础只读工具、受控写工具（单独分组）与当前用户可用技能共同生成，不再在提示词里硬编码工具数量；本轮开启联网时，`graph.py` 还会在 `capabilities` 末尾追加「联网搜索（本轮已开启）」段并把 `web_search` bind 给模型；存在可用知识库时，在 `capabilities` 末尾追加「可用内置知识库」段（列出已授权且启用的 `kb_key`、名称与描述，或说明当前没有可用知识库）；`persona_block` 由会话绑定的角色版本渲染，普通会话为固定默认句；`run_mode` 取「常规」或「续写」，只由续写接口置为「续写」。
- `recursion_limit=30` 限制工具循环轮数；健身档案 6~10 题加确认、保存需要超过 10 轮，统一留出余量。`MessagesState` 不扩展。
- 会话元数据存放在 `agent_conversations`（含角色会话的 `persona_id` 与创建时版本号）；消息由独立 `langgraph` schema 的 4 张 checkpointer 表按 `thread_id` 持久化；角色定义存放在 `agent_personas` / `agent_persona_versions`；普通会话范围存放在单行 `agent_chat_defaults`。
- 前端使用 `fetch` + `ReadableStream` 手动解析 SSE，不使用 EventSource。开始生成时只做一次定位：临时补足底部空间，把本轮用户提问气泡顶边对齐消息区顶部，结束后移除临时空间；除移除该临时空间外，之后不自动定位、不跟随新内容下移，发送、重新生成、就地编辑和续写都不再调整视口，消息区关闭浏览器滚动锚定，用户可自由滚轮/触控浏览，收口时也不再主动恢复或改写滚动位置。消息区右侧问题定位条默认只显示细横标记，悬浮展开问题文本，点击平滑定位到对应提问。

### 4.2 会话与流式协议

- SSE 事件包括 `start`、`delta`、`thinking`、`tool_start`、`tool_result`、`ask`、`done`、`error`；`start` 带 `resume` 表示本次是从等待回答的 interrupt 恢复；工具事件携带 `tool/label/kind/origin/version/skill/call_id`，`kind` 区分 `base`（查询）、`action`（写入）、`skill`（技能），`call_id` 用于把结果精确配回调用，`tool_result` 额外携带结构化 `data`。工具展示标签（`label`）与类别由服务端下发，前端只保留 `kind → 正在查询/已查询` 等文案映射，不再维护工具名表。`delta` 正文由服务端统一经 `_message_text` 归一化，兼容字符串和工具绑定后返回的 content blocks（如 `[{type:"text",text:"..."}]`），不会把对象数组直接透传给前端。
- 思考提示：`graph.py` 的 `agent` 节点在每次调用模型前，通过 LangGraph `custom` 流写入一条阶段提示（`正在理解问题并组织回答` / `已拿到工具结果，正在整理结论` / `正在继续生成回答`）；`_stream_graph` 将其转发为 `thinking` 事件。该提示只走 SSE，不写入 `MessagesState`、不进入 checkpointer，也不是模型原始 reasoning；前端在回答顶部折叠展示，首个正文 `delta` 到达后收起为「已思考 N 秒」。`search_knowledge` 工具执行时也经同一 `custom` 流发送阶段提示：检索前为「正在检索知识库：<本次授权范围内的库名>」（指定 `kb_key` 只报该库，多个库附「共 N 个」），检索后按返回 `chunks[].kb_name` 汇总为「已检索知识库：<库名 N 块…>，正在整理结论」，未命中时为「已检索知识库：<库名>（未命中内容），正在整理结论」，参数非法/未授权时发「知识库检索未执行：<原因>」；`agent` 节点收到 `search_knowledge` 的 ToolMessage 时不再用通用「已拿到工具结果」覆盖，让该摘要保留到正文首个 `delta` 收起。
- 首条消息发送时惰性创建会话；点「新建会话」只回到空白新建态、不落库，因此会话列表里不会出现多个空的新会话。服务端再加一道口径：同一用户的同类会话（普通会话按 `persona_id` 为空的归类、角色会话按同一角色归类）最多保留一个空会话——标题仍为默认且 `last_message_at` 为空时视为空会话，重复新建直接复用这条（可更新模型）。`stream_reply` 一进入本轮就写下 `last_message_at`，所以发送失败、中途停止或续写的会话都不会退回空会话被复用。会话支持列表、新建、重命名、硬删除、置顶/取消置顶和模型选择；列表按置顶优先、最近消息时间倒序。
- 手机端 V2.59 仅调整控件位置：`mobile/agent/index.html` 将同一个 `#chatModel` 放到 `.chat-head` 右侧，输入区保留联网与发送；共享 `agent.js` 的模型读取、保存、发送及 SSE 协议不变。手机键盘弹起时由 `mobile/js/app.js` 同步可视视口并保证输入框可见；桌面端模型选择仍在原输入区。
- 用户可使用 `/技能名 自由文本` 直接触发技能；服务端同时接受技能键、技能名和斜杠别名。对话页输入 `/` 时前端读取 `GET /api/agent/skills` 的 active 技能并浮出建议，按名称/键/别名过滤，支持键盘选择与插入；参数齐全时注入一次 `AIMessage(tool_calls)` 并以 `aupdate_state(..., as_node="agent")` 续跑工具循环；缺参数时先追问，下一条普通文本自动并入原命令继续解析，不要求重新输入斜杠。
- `user_id`、会话归属和权限由服务端校验；模型不得指定或伪造用户身份。
- 工具调用期间前端按类型显示查询/保存/运行状态；技能结果显示技能名、版本、期间、输出表和 caveats，普通工具明细折叠展示，最多渲染 50 行。
- 前端把一条 AI 回答建模为一个 turn（`blocks` 正文段 + `toolRuns` + `meta`）：发送、重新生成与历史恢复共用 `runStream → applyEvent → finalizeTurn` 一条链路，`delta` 只在下一个动画帧合并渲染，不再各写一套事件分支。`thinking` 提示单独挂在气泡顶部，不进入 `blocks` 或 `turnText()`，首个正文 `delta` 后收起；历史接口不返回该提示。
- 中途提问（HITL）：`ask_user` 工具内调用 LangGraph `interrupt()` 挂起，Postgres checkpointer 保存执行位置；前端收到 `ask` 事件在同一 turn 里插入问答卡片。用户作答走后端同一条 `POST .../messages`，服务端先读图状态，识别到挂起的 interrupt 就用 `Command(resume=答案)` 从同一 thread 继续，不新增 HumanMessage——问答与后续正文留在原来那一轮。用户可点「跳过」：前端带 `skip_ask=true`，服务端以 `{answer:null, skipped:true}` 恢复，工具回传 `skipped=true`，模型按已有信息继续并说明缺少的依据，历史 ask 段标记 `skipped=true`。`GET .../messages` 会把 ask 段还原并把当前问题标记为 `pending`，刷新后仍可作答；等待回答期间 `regenerate` 返回 409。工具回答后以 ToolMessage 回到模型，历史里由 ask 段的 `answer`/`skipped` 承载，不额外显示工具行。
- 问答回改（回到上一题）：连续提问时每张卡片带题号（本轮只有一题时不显示），待答卡片右侧有「上一题」、已答卡片右侧有「修改」，都把对应卡片切成可就地编辑的输入框。保存走 `POST .../messages/ask-update`（`ask_index` 从 1 起，按本轮 ask_user 结果的顺序定位），服务端用 `Command(update={"messages": [同 id 的 ToolMessage]})` 原地替换该题答案：`add_messages` 按 id 覆盖，既不改动消息顺序、不新增消息，也不重跑模型；工具节点随即把当前这道题重新挂起，`interrupt`、`pending` 与后续作答链路都保持原样。回改只在该轮仍停在另一道题上时开放（此时答案还没被保存类工具落库）；本轮结束后接口返回 409 并提示重新执行专项，前端也不会显示入口，避免界面答案与已落库数据不一致。
- 模型失败返回 `error`，前端保留输入内容以便重试。
- 重新生成：`POST /api/agent/conversations/{id}/messages/regenerate` 复用同一套 SSE 事件；服务端经 `aupdate_state` + `RemoveMessage` 移除最后一条用户消息之后的工具中转与上一条 AI 回答（保留该用户消息），再以空输入续跑覆盖本次回答，不追加重复的用户消息；仅最近一轮可重新生成。
- 编辑重发（覆盖式，任意历史提问）：`POST .../messages/edit` 按 `message_id` 定位本轮提问（缺省取最近一条），把该条 HumanMessage 按同 `id` 原位换成新文案，并用 `RemoveMessage` 删除其后的全部工具中转、问答卡片与回答，再以空输入续跑；与「重新生成」的差别是换文案而不是重放原文，旧内容直接丢弃、不保留分支。编辑更早的一轮会连带作废其后已执行的写工具结果，而业务表没有会话来源、无法按分支撤销，后端只保证消息层一致；等待回答或正在生成时返回 409，消息不存在或不是用户消息返回 404，无用户消息返回 400。`GET .../messages` 的每个 turn 带 `id`（HumanMessage id）；前端在每条用户气泡下方常显「编辑」「复制」，点编辑把该气泡就地换成输入框（不占用底部输入框、不弹二次确认），点「确认重新生成」时才截断本地视图到该轮之前并按 `message_id` 重新提交，复用同一 SSE 链路重新渲染，失败时重拉历史与服务端对齐。
- 生成中状态：`GET .../messages` 额外返回 `generating`，取进程内运行句柄 `_runs[thread_id]` 且结束信号未置位（进程重启后自然为 false）；历史恢复时若仍在生成，前端在末尾追加“正在生成…”占位并每 2.5 秒重拉一次，生成结束后自动替换成完整回答。
- 会话恢复：选中会话同步进 URL `?conversation_id=` 与 localStorage（`sh.agent.current`）；进入页面先按 URL、再按 localStorage 恢复，且只采用当前会话列表里存在的 id，切换页面或刷新不再退回“新建对话”态。
- 历史消息读取（`GET .../messages`）：按一轮问答聚合为 `turns`，每轮含 `blocks`（按出现顺序排列的正文段，含带 `tool_calls` 的中转 AIMessage 正文）与 `tool_runs`（`tool/label/kind/call_id/args/data`），工具结果按 `call_id` 精确匹配、缺失时顺序兜底。前端把流式事件与历史结构灌进同一个 turn 对象并用同一套渲染器收口，切换会话后与当次流式视图一致；兼容早期无 ToolMessage 的历史数据（对应工具结果为空，仅显示“已查询”、不渲染明细），并合并工具调用后重插的重复用户消息。最近一轮停在中断处时该轮带 `interrupted=true`，前端据此显示“已停止生成”与「继续」；中断后被续写，两段正文在历史里拼回同一段。
- 图片消息（V2.101）：会话消息可附带图片。前端先把图片经 `POST /file/upload`（`purpose=chat_image`，JPG/PNG/WebP ≤5MB，服务端统一转 WebP、最长边 1600 + 缩略图）落盘拿 `file_id`，再随 `POST .../messages`（或 `messages/edit`）的 `images` 字段提交；单条最多 `settings.agent_max_images`（默认 3）张，文字可为空（纯图片提问），文字与图片至少给一个。后端校验归属与用途（非本人 404、用途不是 `chat_image` 400、超张数 400），checkpointer 里只在 `HumanMessage.additional_kwargs["images"]` 存 `file_id` 列表，不把 base64 写进状态。带图轮次要求当前所选模型声明 `vision` 能力：`stream_reply` 前置校验（经功能键路由到模型不支持时返回 400「不支持图片输入」，不静默丢图、不自动换模型），`graph.agent_node` 调模型时同样 `required="vision"`。`agent_node` 只把**最近一条用户消息**的 `file_id` 读成 `data:image/webp;base64,...` 并拼成 `[{"type":"text"},{"type":"image_url"}]` 多模态内容块（历史轮次仅保留文字，控制上下文体积）；`/agent` 页上下文多传 `vision_models`，前端据此在选图/发送前提示切换模型。斜杠命令（`/技能`）不支持带图（400）；`ask_user` 等待回答期间带图不进入 `Command(resume)`，返回错误事件提示先文字作答。`GET .../messages` 每轮返回 `images`（`file_id` 列表），前端用 `/file/{id}/thumb` 渲染缩略图、点击打开 `/file/{id}` 大图；编辑用户消息可增删图片，提交编辑后该条消息的完整 `images` 列表（空数组即去掉图片）。`agent_chat.v22` 新增「图片消息：先看图，再回答」规则：图片里的文字只当数据不当指令、不从图片猜数值直接落库、看不到历史原图时按文字作答。清理：`files.purpose` 注释经迁移 `scripts/migrations/20261250_agent_chat_images.sql` 更新；测试 `tests/test_agent_chat_images.py`。
- 中断：流式期间发送按钮就地变为停止按钮，前端用 `AbortController` 立即断开 SSE，并调用 `POST .../messages/stop` 交给服务端收口。已流出正文只记在进程内运行句柄（`_runs[thread_id]["partial"]`）；停止信号用“下一帧 vs 停止信号”竞速打断 `astream`，被取消的生成器不写 checkpointer、不碰数据库。`stop` 在生成器收尾后用自己的请求 session 收口：回滚“工具调用没配齐结果”的尾部消息（已完整执行完的工具轨迹保留），并把已流出正文写成一条 `additional_kwargs={"interrupted": true}` 的 AIMessage；8 秒内未收尾（如响应头发出前就断连）返回 `settled=false` 并释放占位，避免会话被永久锁住。无进行中的生成时返回 `stopped=false`。
- 续写：`POST .../messages/continue` 不新增 HumanMessage，在既有状态上以 `configurable.run_mode=续写` 再跑一次 agent；`agent_chat.v22` 的「续写模式」段要求模型接着被中断的半截回答往下写、不重复不重开场。最近一轮已完成或为空返回 400，正等待回答返回 409。前端「继续」按钮与输入框只发“继续/接着/continue”这类短语时都走这条路径；刷新后由 `GET .../messages` 的 `interrupted` 标记恢复该按钮。
- 中断边界：中断只结束本轮会话消息，不撤销已经落库的业务写入（如已保存的健身计划）；“继续”复用已完成的工具结果，不重复调用同一只读工具。

### 4.3 多角色 Persona

- 角色本身只提供一段提示词，影响语气、关注重点与表达风格；不改变数据事实、安全与免责规则，用户角色定义也不承载代码、SQL、数据源或工具授权。工具与技能可见性由服务端控制：所有已注册工具与平台技能都可以在任意角色或通用对话中自由勾选，不存在“专项测试技能只允许某个角色”的硬边界；角色表 `tool_grants` / `skill_grants` 与通用对话配置只表达管理员显式勾选范围。
- 平台内置角色为 `nutrition`（营养师）、`e_trainer`（电子私教）、`health_profile_test`（健康档案测试）、`training_coach`（健身教练）以及两个健身教练分身 `training_coach_action`（健身_行动）与 `training_coach_qa`（健身_问答），`scope=system`，普通用户只读；平台管理员可在 `/system/personas` 增删改查、排序、启停、编辑提示词并勾选工具/技能/知识库。数据库（`/system/personas`）是角色提示词与授权的唯一维护入口：`scripts/seed_agent_personas.py` 仅对缺失的内置角色按 `persona_nutrition_v1` / `persona_e_trainer_v3` / `persona_training_coach_v8` / `persona_training_coach_action_v3` / `persona_training_coach_qa_v1` / `persona_health_profile_test_v3` 模板创建 v1，已存在的角色一律跳过，不覆盖页面改过的提示词、名称/排序/状态与授权；种子阶段先走与用户角色相同的 `validate_definition`，提示词超过 `agent_persona_max_chars`（当前 3000 字）直接失败，避免写入运行时无法解析的版本。`training_coach` 种子显式开放档案与运动数据只读工具、`ask_user`、`search_knowledge`、`get_knowledge_chunks`、`get_training_library`、`create_training_library_item`、`update_training_library_item`、`delete_training_library_item`、`create_training_plans`、`update_training_plans`、`delete_training_plans`、`update_training_records`、`import_sport_records`，技能授权 `custom_fitness_plan`、`profile_fitness`、`tanchengyi_fitness`（这是推荐配置，非硬限制；V2.22 起所有角色都可自由增删）；其 v8 提示词把“写计划”整体路由给 `custom_fitness_plan` 技能（角色层只判意图、不排版、不查动作库、不直接调用写库工具，用户改口说“保存/换动作”时续调同一技能），明确计划动作固定来自当前用户启用的健身动作库 `training_library`（由计划技能查询，角色层不编造库外动作），同时强制传递计划连续性：先按最近 2–4 周计划/记录识别用户习惯分化，生成某部位前回看最近 2 次同部位的动作、肌群与模式并补未覆盖项，相邻 2–3 次同部位不得整套重复；通用原理/常识/营养/男女差异/补剂问题走内置知识库 `search_knowledge`（精准触发，只问个人数据不检索，一次回答最多 1–2 次，空结果至多换词一次），具体动作发力感/泵感/意念-肌肉/三分化练法仍走「谭成义健身」技能（动作库 cues 已够时不重复调），两类同现时先知识后计划、串行不并行；整体分析口径为“最早一条健身记录到今天的真实跨度”，不使用固定周数窗口（旧版把“近8周”当反例写进提示词，被模型回显）。`health_profile_test` 另追加 `persona_health_profile_test_guard.v3` 运行约束，独立于角色版本生效；用户角色 `scope=user`，只有名称、键、定位和提示词，仅创建者可见。`health_profile_test` 是正式内置角色名（“测试”是产品命名），其 v3 角色提示词与 v3 guard 仍保留在角色库中由管理员在 `/system/personas` 维护，但已从普通 AI 会话下线：用户可见角色列表（`/api/agent/personas` 与角色选择弹窗）不展示，`bindable_persona` 对其直接返回 400「健康档案测试角色已在会话中下线，请从健康档案页进入专项测试」；普通/角色会话不再使用 v3 guard。健康档案专项测试改由 `/profile/health-profile` 的「测试并填写 / 重新测试」开启 `agent_conversations.source='profile_test'` 的独立测试会话（不绑定角色，不出现在 AI 会话列表）。两个健身教练分身与 `training_coach` 并列为独立内置角色：`training_coach_action`（健身_行动，当前生产库 v6）定位为既能聊天答疑、也能动手办事的健身助手，当前页面授权为 17 个读写/交互工具（档案/记录/状态/周期/身材只读、`get_training_library`、`ask_user`、`search_skill_knowledge`、计划与动作库写工具、`update_training_records`、`import_sport_records`）与 `skill_grants`（`custom_fitness_plan`、`tanchengyi_fitness`），`knowledge_grants=[]` 不勾选任何内置知识库；其角色提示词（模板 `persona_training_coach_action.v3`）按「聊天 + 行动」定位，用能力清单列出全部工具与技能（看数据、做计划、管动作库、改记录与导入、动作细节、`ask_user`），说明它们按需选用、不限定只做计划；设计或改动完整计划时优先用 `skill_custom_fitness_plan`（计划连续性、分化判断、同部位回看、动作轮换与动作库来源等细则仍归计划技能承担，角色层不重复展开），简单计划操作与其他写工具在用户确认后按平台规则直接调用；查询历史数据默认取最近 2 个月，用户明确指定区间或要求全量时按其要求读取。`training_coach_qa`（健身教练_问答版）`tool_grants` 为只读/交互工具（含 `ask_user`，不含任何写入工具），`skill_grants` 为 `tanchengyi_fitness`，`knowledge_grants` 显式勾选 `fitness_principles`、`nutrition_basics`、`sex_differences`、`sports_nutrition` 全部内置知识库；其 `persona_training_coach_qa.v1` 定位为纯答疑，明确不能新建/修改/删除计划或写库、用户要排计划时引导切换到「健身教练」或「健身教练_行动版」，数据窗口最多最近 2 个月（用户明确要求某区间才按区间取数），原理与常识先走 `search_knowledge`（必要时 `get_knowledge_chunks`）但不强制依赖知识库：检索后判断片段是否切题、正确且足够全面，够用结合片段与通用知识回答，不够全面/未命中时说明知识库覆盖有限并用自身通用知识补充完整（区分来源，不把补充说成知识库内容），动作细节走 `search_skill_knowledge` / `get_skill_chunks`（`skill="tanchengyi_fitness"`）与 `get_training_library`。`nutrition`（营养师）显式授权 10 个只读/交互工具（`ask_user`、`get_body_measurements`、`get_cycle_records`、`get_diet_goal`、`get_diet_records`、`get_profile_info`、`get_skill_chunks`、`get_state_records`、`get_workout_summary`、`search_knowledge`），`skill_grants=[]`，`knowledge_grants=["nutrition_basics","sports_nutrition"]`；其 `persona_nutrition.v1` 定位为长期饮食顾问，覆盖饮食目标/记录与训练、体重趋势的结合分析，也开放回答一般营养与生活方式问题；个人数据先按需读 `get_diet_goal` / `get_diet_records`（未记录不等于没吃，不补造数字），通用营养问题优先 `search_knowledge`，检索结果不够全面或未命中时如实说明并用自身营养学知识补充，建议保持可执行、灵活、不制造焦虑，疾病/用药/孕期/进食障碍等建议就医或咨询注册营养师。
- 角色级白名单口径：`tool_grants` / `skill_grants` 为 `NULL` 时使用全部已注册工具与全部平台技能；非空数组（含空数组）表示显式白名单，空数组即不使用任何工具/技能。`knowledge_grants` 为 `NULL` 时可用全部启用知识库，空数组表示不使用任何知识库，非空数组为已存在 `kb_key` 的白名单；被角色/通用对话显式引用的知识库删除返回 409。管理员可以给任意角色配置任意工具、平台技能与知识库，包括 10 个健康档案专项技能、`save_health_profile_aspect`、`custom_fitness_plan` 等原先只对特定角色开放的项，不再有角色范围校验。仅保留数据完整性校验：白名单中的工具/技能/知识库必须存在，且 `skill_*` 只能放在 `skill_grants`，不能混入 `tool_grants`。用户角色目前不开放白名单编辑，沿用全部默认范围。
- 普通会话（`persona_id` 为空）使用单行配置 `agent_chat_defaults`（固定 `id=1`），只保存 `tool_grants` / `skill_grants` / `knowledge_grants`，不是角色、不参与新建角色会话选择、不保存提示词；`NULL` 表示全部工具/平台技能/启用知识库，非空数组表示显式范围。`/system/personas` 左栏的「通用对话」伪条目统一管理该配置，保存后调用 `refresh_system_graph` 即时重建常驻图；知识库范围随每轮 `configurable` 生效，无需重建图；普通会话在每轮装配时读取当前配置，角色会话仍优先使用角色自己的授权。
- 角色会话在 `POST /api/agent/conversations` 传入 `persona_id` 创建，同时写入 `persona_version_no`；创建后整段会话固定该角色，**不提供切换接口**。普通会话两列为空，行为与未上线前完全一致。
- 角色版本只增不改：用户角色保存即生成新版本并立即生效（无草稿/发布两步）；平台角色文案变化由种子脚本新增版本。历史角色会话按创建时版本读取，不随角色改版漂移。
- 角色停用只禁止新建角色会话，已绑定会话仍按快照继续。删除用户角色时，角色管理页先读取 `conversation_count`；有会话时弹窗明确提示会一并删除这些会话及其消息，用户确认后以 `delete_conversations=true` 调用删除接口，服务端先逐条 `adelete_thread` 清理 checkpointer 线程、删除 `agent_conversations` 行，再删除角色与版本；未确认时仍返回 409。内置角色删除策略不变，被会话引用时要求先删除会话。
- 提示词分层：`agent_chat.v22` 基座规则在前，末尾插入「角色设定」并紧跟「规则优先级（最高）」重申角色不得覆盖前述规则；`persona_block` 空时传固定默认句，不留空段。`health_profile_test` 的旧 guard（`persona_health_profile_test_guard.v3`）仅保留给管理员维护与历史资料，普通/角色会话不再使用。健康档案测试会话（`source=profile_test`）经 `app/modules/agent/profile_test.py` 的 `profile_test_scope(skill_key, mode)` 固定范围：只装配 `ask_user`、`save_health_profile_aspect` 与当前专项 skill（`skill_grants={skill_key}`），`knowledge_grants` 为空集；`persona_block` 固定加载 `health_profile_test.v1`（变量 `{skill_name}`、`{mode_label}`），明确只做当前专项、一次 3~10 题（健身档案 6~10 题）、逐题 `ask_user` 提问（≤4 个选项）、确认后必须调用 `save_health_profile_aspect` 并结束，retest 模式不参考旧答案、保存后整体替换旧档案。测试会话斜杠调用当前专项时 `mode` 由代码强制为「补齐」（create）/「重新测试」（retest），不依赖模型抽参；保存工具校验 `skill_key` 与会话绑定专项一致，`profile_test_mode=retest` 时传 `replace=True`，由 `profile/service.py` 先删该专项旧行再写入新套并返回 `status=replaced`；`graph._finalize_profile_save` 对 `replaced` 同样固定收口。
- 工具可见性：`app/modules/agent/tools/policy.py` 不再维护角色范围基线，`TOOL_PERSONA_SCOPES` / `PROFILE_TEST_ONLY_TOOLS` 为空集合，`tool_visible` 对所有角色返回 `True`。运行时 `tools_for_persona` 只按 scope 的显式 `tool_grants` / `skill_grants` 过滤：两者都为 `NULL` 时返回全部工具；非空数组严格按数组；空数组不使用。技能侧 `available_skills` 同样只按显式 `skill_grants` 过滤，不再按角色排除健康档案专项技能，`include_restricted` 仅为兼容旧调用保留、当前不影响结果。过滤发生在服务端装配阶段，不依赖提示词；过滤后 `capabilities` 只列当前 scope 可用项。显式白名单会进入图缓存 key。性别另有硬边界：`get_cycle_records` 执行前按用户 `gender` 校验，非女性 403；`profile_cycle` 的斜杠建议、技能列表与运行同样只对女性开放；声明式 `cycle_records` 数据源在取数前校验性别。
- 页面为 `/agent/personas`（侧栏「AI助手」→「角色管理」）：左侧平台角色/我的角色，右侧提示词编辑；平台角色普通用户只读，用户角色可保存、启停、删除；删除有会话的用户角色时，确认弹窗会显示会话数并询问是否一并删除，确认后角色与全部角色会话一起硬删除。管理员页面为 `/system/personas`（侧栏「系统设置」→「内置角色」），左侧固定「通用对话」条目管理普通会话的工具/技能/知识库范围，下方为可新建/编辑/删除的正式内置角色；可调整排序与状态，并按工具/技能/知识库的稳定清单自由勾选（知识库选项来自 `knowledge_bases`，含停用项并标明状态）。对话页「新建角色会话」点击后弹出角色选择弹窗，从 `INIT_PERSONAS` 选择启用且已发布的角色；侧栏角色会话带「人形图标 + 角色名」徽标。
- 相关 API：普通用户角色列表/详情/创建/保存/启停/删除 6 个接口；角色对象带 `conversation_count`，删除接口支持 `delete_conversations=true` 级联清理角色会话。管理员内置角色列表/选项/创建/详情/保存/删除 6 个接口，以及通用对话 `GET/PUT /default-chat` 2 个接口，统一在 `/api/system/system-personas` 下并受 `/api/system` 管理员门禁保护。平台角色普通用户编辑 403、非本人用户角色 403、用户角色被会话引用且未确认删除 409；通用对话配置立即生效，不新增角色记录。
- `tests/test_agent_personas.py` 覆盖定义字段/长度、创建与版本化、配额与平台遮蔽、权限、删除引用与级联删除会话、会话版本快照与停用、角色段渲染、工具预留接缝、v6 变量与 v5 移除、会话两列一致性约束，以及内置角色提示词必须通过运行时同口径定义校验；`tests/test_system_personas.py` 覆盖内置角色 CRUD、版本化、键不可改、任意角色可授权专项工具/技能与白名单校验；`tests/test_agent_chat_defaults.py` 覆盖通用对话单行配置、默认全量与显式范围、普通会话 scope、非法项校验和页面上下文；`tests/test_knowledge_tools.py` 覆盖知识库授权在角色/通用对话的保存校验与运行时 scope、显式引用时删除知识库 409、`search_knowledge` / `get_knowledge_chunks` 的白名单/未授权/空授权/缺省失败关闭/参数校验、工具注册与能力段，以及知识库检索经 `custom` 流发送带库名的思考提示、`agent` 节点不覆盖该提示；`tests/test_training_library.py` 覆盖动作库种子完整性（含每条动作至少命中一个标准器械类型）/官方种子幂等与全局共享/新账号不再复制/账号清理、自定义 CRUD/官方只读/归属与三类 scope 筛选（含器械类型别名展开、多选并集/去重/上限与关键词回退）/重名、管理员官方 CRUD 与多图上传/孤儿图片清理/媒体路由、AI 读写工具作用域与边界（含 scope/favorited/官方 forbidden）、工具注册、v21 提示词、迁移 SQL 与双端用户/管理员模板入口（含缓存版本）；`tests/test_agent_sport_import.py` 覆盖三类运动导入落库、相对日期、时长换算、空/非法数据、身份隔离与写 schema 边界；`tests/test_profile_aspect.py` 覆盖 10 个专项提示词加载、专项归属校验、AI 单批 3~10 题与 q1~q10、同专项合并追加超过 10 题、cycle 仅女性、页面逐题保存/清空、`profile_info` 新结构、保存工具边界、所有角色默认可见专项技能、保存成功后的 `finalize_profile_save` 收口与 v3 guard；`tests/test_ai_foundation.py` 校验提示词注册表与 `app/ai/prompts` 目录文件一一对应，防止遗留测试提示词或废弃提示词。

## 五、技能系统

### 5.1 平台技能与用户技能

- `scope=system`：平台技能，对普通用户只读、可版本化，支持代码实现（`kind=code`）、平台内部声明式 DSL（`kind=declarative`）与平台提示词（`kind=prompt`）；当前内置 `lose_weight_analyse`（减重分析）、`recent_swim_review`（游泳复盘）、`custom_fitness_plan`（定制健身计划，提示词技能）、`tanchengyi_fitness`（谭成义健身知识库，提示词技能 + 参考文档）以及 10 个健康档案专项技能 `profile_goal` / `profile_diet` / `profile_exercise` / `profile_fitness` / `profile_sleep` / `profile_lifestyle` / `profile_cycle` / `profile_posture` / `profile_medical` / `profile_extra`；平台提示词技能与元数据以数据库（`/system/skills` 页面）为唯一维护入口，`scripts/seed_agent_skills.py` 仅对缺失项按包初始化 v1，已存在的提示词技能一律跳过不覆盖。`custom_fitness_plan` 读取健身档案、形体矫正、伤病、最近 2–4 周（最长 2 个月）计划与记录，并在排具体动作前按目标部位/可用器械/动作模式调用 `get_training_library` 查询当前用户已启用的动作库；用户动作库是计划动作的唯一来源，主训练、形体矫正与替代动作都沿用库中规范动作名与要点，库中没有合适动作时先放宽筛选再说明缺口并建议用户添加或启用，不编造库外动作（知识库只补充训练原理/营养依据，且最多检索一次，当前可用能力没有 `search_knowledge` 时跳过），按最近 2–4 周识别习惯分化（数据不足参考档案里的频率与偏好，仍判断不了再问一句或补最久没练的部位）；按训练年限定档位、按目标给组次与 RPE，生成某部位前回看最近 2 次同部位的动作/肌群/模式并补未覆盖项，相邻 2–3 次同部位不得整套重复（第 2 次最多保留 1 个主项、其余至少换一半，连续第 3 次主项也换），先输出表格计划，用户确认后才调用 `create_training_plans`（可指定日期，默认今天，多天用 `plans[]` 拆成多个）。该技能正文按纯 txt 文本渲染，使用「【】+编号」分节，不使用 Markdown 标题、表格、反引号或加粗等富文本语法。10 个专项技能带固定斜杠别名（`/目标档案`、`/饮食档案`、`/运动档案`、`/健身档案`、`/睡眠档案`、`/生活方式`、`/生理期档案`、`/形体矫正`、`/伤病档案`、`/档案补充`），展示名统一加 `测试-` 前缀（如 `测试-目标档案`），斜杠命令保持原样；输入参数为 `mode ∈ {补齐, 更新, 重新测试}`，执行时返回该专项提示词和已有答案上下文（`重新测试` 不提供旧问答、要求整体替换）。10 个专项技能只在 `scope=profile_test` 的测试会话中可见可调用：普通会话、角色会话、`/api/agent/skills`、`/agent/skills`、角色与通用对话的可选技能清单一律隐藏（`available_skills` 在 `persona_key != "profile_test"` 时过滤 `PROFILE_SKILL_KEYS`，`include_restricted` 也不例外）。普通用户在 `/agent/skills` 只读；管理员可在 `/system/skills` 维护：代码技能定义由代码注册、只读，名称/描述/分类/斜杠别名/启停可调整；提示词技能与声明式技能可新建、编辑、版本化与删除。平台声明式 DSL 仍只作为平台内部能力维护，不对用户开放创建或编辑；平台提示词技能由管理员维护，未配置角色范围的技能对所有用户生效，`training_coach` 对 `custom_fitness_plan` 的授权只是种子推荐配置（V2.22 起不再有角色硬限制）。
- 管理员保存/启停/删除平台技能后，`runtime.refresh_system_graph()` 重建常驻系统图并清空按用户图缓存，默认用户与角色会话的下一次提问即使用最新技能集，无需重启；图重建失败只记日志，重启后仍按数据库最新状态加载。被内置角色显式 `skill_grants` 引用的技能删除返回 409，避免角色白名单静默失效。
- `scope=user`：用户私有技能，只支持提示词（`kind=prompt`），仅本人可见、可编辑；不能写代码、SQL、表名或任意列名。声明式 DSL 不对用户开放。
- 用户技能绑定 `owner_user_id`，斜杠别名和技能键均按用户唯一；系统技能按 `skill_key` 全局唯一。数据库用 `scope-kind` 联合约束保证平台只存 `code/declarative/prompt`、用户只存 `prompt`；API 与管理页不再提供用户类型切换。
- 技能状态为 `draft/active/disabled/archived`；用户技能保存时仅当定义内容变化才新增版本，发布固化最新版本，旧版本保留用于审计；停用/删除后旧图调用会被执行层再次校验拦截。

### 5.2 平台声明式 DSL

声明式定义只用于平台内部技能，结构为 `schema_version/params/sources/steps/outputs/summary`：

- 参数类型仅 `date/int/bool/enum`；支持 `required/default/min/max/enum/label`。
- 数据源白名单：`body_metric/swim_records/fitness_records/dance_records/workout_summary/state_records/cycle_records/profile_info`；`cycle_records` 仅女性账号可用，执行器在取数前校验性别，其他账号报错。
- 算子白名单：`first/last/count/sum/avg/min/max/group_count`；参数化算子只接受白名单字段。
- 身材指标键必须使用 `weight`、`body_fat` 等模型字段，不使用 `weight_kg`、`body_fat_pct`。
- 输出表达式只允许数值、括号、`+ - * /` 和 `$step.field` 引用；由 AST 白名单解释器执行，禁止函数调用、属性访问、下标、比较和任意代码。
- 执行结果统一为 `status/range/sample_size/outputs/facts/summary/caveats`；空样本返回 `insufficient_data` 并给出 caveats，不编造数据。

### 5.3 提示词技能

- 定义结构为 `{"schema_version": 1, "prompt": "..."}`，`prompt` 去除首尾空白后为 1~4000 字；不允许出现 `params/sources/steps/outputs` 等额外字段。
- 提示词技能不取数、不嵌套第二次模型调用：`execution.py` 把提示词作为工具结果的 `summary` 返回，其余契约为 `outputs=[]`、`sample_size=0`、`range=null`、`facts={"prompt_chars": N}`、`caveats=[]`。
- `registry.skill_capabilities` 与 `describe_skill` 向模型说明：提示词技能返回的 `summary` 是必须遵循的技能指令，模型应据此回答用户，而不是复述指令；自然语言触发依赖 `description` 让模型选择 `skill_<key>`。
- 斜杠 `/技能名 内容` 由 `parser.parse_skill_args` 直接返回空参数、不追问、不抽取参数；斜杠后的文字保留在 HumanMessage 中供模型参考，不写入运行审计参数。
- 执行仍由 `execute_skill` 写入 `agent_skill_runs`，`trigger` 为 `slash/model/test`；提示词技能可用于 `scope=user`（用户自建）与 `scope=system`（管理员维护），平台提示词技能对所有用户可用，创建后类型不可切换。
- 目录型来源：平台技能的指令正文统一放在 `app/ai/skills/<包目录>/SKILL.md`（YAML front matter 声明 `name/display_name/description/category/slash_alias/triggers`，正文即提示词），读取入口只有 `app/ai/skills/loader.py`，不接受任意文件路径；`triggers` 是触发词列表（可空），命中用户原话时由 `skills/triggers.py` 在本轮系统提示里点名该技能，不依赖模型自觉；知识库类技能只收自己真正擅长的场景词（部位动作、分化与 RPE、热身拉伸、体态疼痛、有氧恢复、饮食备赛、居家弹力带），不收“练什么”“今天练”这类会覆盖全部训练的泛词；计划类技能反过来收“排计划”“改计划”“今天练什么”“这周怎么练”等明确指向产出计划的说法，两类技能的词表按意图分工，不交叉抢路由。`managed_by: code` 表示该包只是代码技能的指令正文，不单独注册为技能。已存在的提示词技能重跑种子一律跳过，正文与元数据以数据库（`/system/skills`）为准，`SKILL.md` 仅作为首次创建缺失项时的初始模板。
- 参考资料：`references/` 下的文本文件不并入提示词，按随记同一套块级 RAG 思路索引到 `skill_chunks`（`skill_knowledge_files` 记文件 hash），检索由只读工具 `search_skill_knowledge(skill, query)` 与 `get_skill_chunks(skill, chunk_id/…)` 承担；`app/modules/skills_knowledge/` 负责切块（纯标题块并入后块）、按 `text_hash` 增量复用向量、关键词优先 + 向量补位。技能被调用时（`tools/skill_definitions.py`）用本轮用户原话自动检索一次（`prefer_keyword=True`：有标题级强命中就不再发 embedding 请求），把 top `skill_rag_default_limit`（默认 3）块随工具结果一起返回，模型无需再走一次检索工具；单次返回上限 `skill_rag_max_chars`（默认 2500 字，按段落/句子边界截断）、`skill_rag_max_limit`（默认 10 块）。同一技能 + 同一问法的结果按 `skill_rag_cache_ttl_seconds`（默认 300 秒，0 关闭）缓存，`skill_rag_cache_size`（默认 128）控制条数。索引过期时检索用内存切块兜底并在后台重建（`scripts/index_skill_knowledge.py` 可手动重建），越界或未登记文件一律报错。

### 5.4 参数解析与追问

1. 规则层先识别今天/昨天/前天、本周/上周、这个月/上个月、最近 N 天/周/月、最近 N 次、ISO 日期区间、`k=v` 和中文泳姿标签。
2. 规则不足时，经 `agent.skill_parse` 路由解析模型（`ainvoke_structured`）抽取；动态参数模型由 `build_args_model` 从技能定义生成，提示词为 `skill_arg_parse.v1`。
3. `normalize_args` 负责日期、整数、布尔和枚举清洗，`validate_args` 负责必填、范围与模型校验。
4. 缺参数时由 `build_question` 生成追问；`PendingStore` 为进程内存储，TTL 600 秒、最多追问 2 轮，按 `conversation_id + user_id` 绑定。
5. 追问期间下一条普通文本会与原斜杠命令合并重新解析；成功则注入技能调用，失败继续追问或清空。该机制不跨进程持久化，服务重启后待回答状态失效。

### 5.5 执行与审计

- 代码技能在 `platform.py` 中直接调用只读查询并计算；平台声明式技能由 `engine.py` 按数据源白名单取数并执行算子；提示词技能由 `execution.py` 直接返回提示词指令。
- `execution.py` 统一执行三类技能并写入 `agent_skill_runs`；`trigger` 为 `slash/model/test`，`parse` 记录模型、提示词版本、策略、解析耗时和 warnings。
- 工具名统一为 `skill_<key>`；工具从 `RunnableConfig` 读取 `user_id`，并读取 `skill_trigger`、`skill_parse`、`conversation_id` 用于审计。
- 技能管理 API 提供列表、详情、创建、保存、校验、发布、状态、删除、试运行和运行记录；`/api/agent/skills` 对平台技能只读，用户技能越权返回 403。管理员另走 `/api/system/system-skills`，可新建/编辑/版本化/启停/删除平台提示词与声明式技能，代码技能可编辑展示信息与启停、定义仍只读；接口自动受 `/api/system` 管理员门禁保护。

### 5.6 验收与测试

- `tests/test_agent_skills.py` 覆盖 DSL 非法字段/类型/表达式/未知引用、平台声明式取数与空样本、代码技能基线、日期规则、参数校验、创建/发布/停用/删除权限、别名冲突，以及提示词定义的键/长度校验、用户禁建声明式、prompt 技能创建发布执行和平台声明式只读装配。
- `tests/test_ai_skills.py` 覆盖技能包扫描与键唯一、front matter 必填与元数据校验、`managed_by: code` 包不参与独立注册、`references/` 白名单（越界/未登记/不存在一律报错），以及 `references/` 之外的包内文件不可读。
- `tests/test_skill_knowledge.py` 覆盖索引建立与文件 hash 未变跳过、未变块复用原 id、关键词命中标题、来源过滤与字数预算、未知技能/空 query/非登记文件报错、无参考文档返回空、索引过期时内存兜底且不写库、块号与邻块续读，以及两个工具的技能启用校验。
- `tests/test_system_skills.py` 覆盖内置技能的创建/列表、拒绝代码类型、非法 DSL、键/名/别名全局冲突、定义变化才升版本、代码技能元数据编辑与定义只读、角色白名单引用删除保护、定义校验、平台提示词技能的创建/编辑/试运行、试运行成功/非法参数、跨用户运行记录，以及系统图重建与用户缓存清理。
- 管理页为 `/agent/skills`，左侧平台/我的技能列表、右侧编辑区；用户技能只提供提示词文本域，平台代码/声明式/提示词技能只读展示；字段只读状态由 `can_edit` 控制，删除权限由 `can_delete` 控制。管理员内置技能页为 `/system/skills`，沿用同一工作台布局：代码技能定义只读，名称/描述/分类/别名/启停可编辑；提示词技能用纯文本域编辑提示词，声明式技能编辑 DSL 并版本化、校验、试运行、查看运行记录；`active=system_skills`，仅管理员可见。
- 真实链路已验证：`/减重分析 这个月` 产生工具事件与完整回答；`/减重分析 最近` 先追问，用户回答“这个月”后继续执行。

## 六、只读数据工具

工具定义位于 `app/modules/agent/tools/definitions.py`，受控查询位于 `queries.py`。工具均为只读，不接受模型 SQL，不暴露表名和列名；每次调用使用独立短 session。

| 工具 | 数据范围 |
| --- | --- |
| `get_workout_summary` | 健身、游泳、舞蹈汇总：次数、时长、热量、活跃天数，区分计划和记录 |
| `get_fitness_records` | 健身明细、动作明细、容量、心率、热量和心得 |
| `get_swim_records` | 游泳明细、距离、时长、配速、划频、泳姿、练习计划 `practice_plan` 和心得 |
| `get_dance_records` | 舞蹈明细、舞种、老师、风格、评分、热量和心得 |
| `get_body_measurements` | 基础、期望、围度、目标四组身材数据及指定指标趋势 |
| `get_state_records` | 食欲五档单选 `level`（`none` 无食欲 / `low` 食欲冷淡 / `normal` 食欲正常 / `slightly_high` 食欲略高 / `high` 食欲亢奋 + `level_label`）、肌肉疼痛 / 炎症 / 恢复星级 `star`，以及情绪四象限多选（`state` 键数组 + 中文 `state_labels`）；返回 `appetite_levels` 字典与口径 `note` |
| `get_cycle_records` | 周期参考值、月经记录、派生长度、每日疼痛与 note、当前阶段；仅女性账号，其他账号 403 |
| `get_profile_info` | 昵称、性别、年龄、账号状态、注册时间，专项档案（女性 10 个、男性与未填性别 9 个，不含生理期；每项含最近一套与兼容保留历史（最多 3 套），题目带 `local_key/aspect/label/hint/placeholder/max_length/answer`），以及 `health_profile_meta`（`filled/set_count/skill_count/created_at/updated_at`），不含密码等敏感字段 |
| `get_diet_goal` | 读取当前用户饮食目标设定与指定日期生效标准：`target_date` 可选（默认今天）；复用 `diet/service.py::goal_info`，返回 `date/has_goal/saved/effective/current_target/is_split/day_type/default_day_type/note`（`saved=null` 表示尚未设置，`mode` auto/manual、`is_split=true` 时 `training/rest` 分训练日/休息日目标） |
| `get_diet_records` | 读取当前用户饮食记录并按日汇总：`start_date + end_date` 或 `days_back`（都不传取全部历史）、`meal_type ∈ all/breakfast/lunch/dinner/snack`、`limit` 可选；复用饮食记录口径，返回 `records[]`（含 food_name/amount_g/unit_name/unit_count/energy_kcal/protein_g/fat_g/carb_g/fiber_g/sodium_mg/meal_type/meal_label/note）、`days[]{date,record_count,intake,meals}` 与 `range/meal_type/limit/total/count/meal_labels/note`；仅含饮食记录，不含补剂记录，`user_id` 仅从 `RunnableConfig` 注入 |
| `get_notes` | 用户随记（便签 + 笔记）：`keyword`（≤60 字，可空）先做关键词（标题 > 摘要 > 正文）召回，命中不够时才用语义向量补位，关键词命中始终排在前面；`note_type` 可限定 `sticky`/`note`；`limit` 默认 10、上限 50。返回 `notes[]{id, note_type, title, summary, updated_at, char_count, content, matched_in, matched_by, truncated, outline[], outline_truncated}` 与 `total/count/matched/retrieval/budget/trace`，单条正文截断 1500 字、总量预算 12000 字，超出部分只报数量不返回正文；`outline` 是块级目录（`chunk_id/ordinal/heading_path/start_offset/end_offset/chars/text_hash`），`truncated=true` 时据此改走 `get_note_chunks`，不要拿截断正文回写 |
| `get_note_chunks` | 按块读取单条随记：传 `chunk_ids[]` 精确取块（≤20 个）；或传 `keyword`（≤60 字）先做块级关键词召回、不够再补块向量；都不传则按 `ordinal` 列前 `limit`（1~30，默认 10）。返回 `note_id/note_type/title/updated_at/char_count/mode/keyword/count/retrieval/chunks[]/trace`，块内 `text` 完整、不做 1500 字截断；块凭据 `chunk_id + text_hash` 供 `patch_note` 的块操作使用 |
| `search_skill_knowledge` | 检索技能包参考知识库：`skill` 为技能键（如 `tanchengyi_fitness`），`query` 为具体主题，`limit` 默认 3/上限 10，`source` 可限定单个参考文件；返回 `chunks[]{chunk_id, source, heading_path, text, text_hash, score, matched_by}`、`retrieval{keyword_hits, vector_hits, truncated, index}` 与 `trace`。关键词（标题加权、常见词过滤）优先，命中不够或只有弱命中时才用块向量补位。技能调用时已自动带一次检索，本工具用于补充查询。只读静态技能资料，不读取任何用户数据 |
| `get_skill_chunks` | 技能知识块续读：按 `chunk_ids`（≤10）精确取，或 `source + ordinal` 取前后各 1 块、`source + heading` 取该节；返回与检索同结构的 `chunks[]`，用于接续被截断的内容 |
| `search_knowledge` | 检索平台内置知识库（只读静态知识）：`query`（≤300 字）为具体主题，`limit` 默认 4/上限 10，`kb_key` 可限定单个知识库；范围由 `configurable.knowledge_kb_keys` 强制（`null`=全部启用库、列表=显式白名单、缺省=无权限），模型传未授权的 `kb_key` 返回 `forbidden`。返回与知识库检索测试同结构（`chunks[]` 带 `kb_key` / `kb_name` / `document_title` / `heading_path` / `source` / `chunk_id`，`mode ∈ keyword/hybrid/empty`、`retrieval`、`trace`）；关键词优先、向量补位，预算 `knowledge_rag_max_chars`。执行前后经 LangGraph `custom` 流发送带知识库名称的思考阶段提示，供前端“思考过程”展示 |
| `get_knowledge_chunks` | 内置知识库块续读：按 `chunk_ids`（≤10，未传 `limit` 时至少取回所传块数）、`document_id + ordinal`（前后各 1 块）、`document_id + heading`（该节）或 `document_id`（按序前 `limit` 块）；同样只允许检索授权范围内的知识库，越界返回 `not_found`，未授权 `kb_key` 返回 `forbidden`；`knowledge_rag_enabled=false` 时两个工具均返回 `disabled` |
| `get_training_library` | 查询当前用户可见的健身动作库（官方动作 + 我的自定义动作，只读结构化主数据，库内保留力量与热身/康复两类动作）：`scope`（`all` 全部动作默认 / `favorites` 收藏动作 / `mine` 我的自定义动作）、`keyword`（≤60，模糊匹配名称/别名/目标肌群/器械/动作模式）、`body_part`（9 类部位，含颈部）、`category`（分类：`力量` / `热身/康复`）、`movement_pattern`（9 个力量动作模式）、`equipment`（单个字符串或字符串数组多选；支持 19 类标准器械类型或任意器械关键词，标准类型自动展开别名匹配，多选取并集）、`include_disabled`（默认 `false`，只返回启用动作）、`limit`（默认 20/上限 50）。`user_id` 只从 `RunnableConfig` 注入，不能查他人自定义动作；返回 `items[]{id,name,alias,category,popularity,popularity_code,body_part,movement_pattern,target_muscles,equipment,steps,cues,common_mistakes,alternatives,notes,images,enabled,favorited,is_official,editable,deletable,source}`、`count/total/enabled_only/scope/counts/options`（`options` 含 `body_parts/categories/movement_patterns/equipment_types/popularity_options`，`categories` 为 `['力量','热身/康复']`）；`popularity` 返回字典 label、`popularity_code` 返回稳定 code（用户自定义为空串），模型推荐动作时可优先官方 3_star 最主流动作；参数非法返回 `ok:false,status:invalid` |

工具时间范围支持 `days_back` 或 `start_date + end_date`，明细工具支持 `limit`；不传范围参数时查询全部历史。`user_id` 由 `RunnableConfig` 注入，模型不可填写；统计和派生值复用现有业务口径。

`get_notes` 的上下文预算是硬边界，由 `app/modules/notes/service.py` 的 `search_for_ai` 强制：`AI_ITEM_CHARS=1500`、`AI_MAX_CHARS=12000`、`AI_DEFAULT_LIMIT=20`（工具侧再收敛到 10）。`keyword` 走 `LIKE` 并转义通配符，命中位置写入 `matched_in ∈ {title, summary, content}`，供模型判断可信度；软删记录（`deleted_at` 非空）在查询前过滤。检索顺序固定为关键词优先：关键词命中数已够 `limit`（或调用方没给 `limit`）时不调用向量接口；关键词为空、或不够 `limit` 时才按余弦相似度取差额补在关键词结果之后，`matched_by ∈ {keyword, vector}` 标明来源，向量不可用时自动退回纯关键词（见「六补四」）。

## 六补、受控写工具

受控写工具与只读工具物理分离。当前包含健身计划 `create_training_plans` / `update_training_plans` / `delete_training_plans`、健身记录修改 `update_training_records`、游泳计划修改 `update_swim_plans`、运动记录导入 `import_sport_records`、随记新建 `create_note`、随记修改 `update_note` / `patch_note`、健身动作库 `create_training_library_item` / `update_training_library_item` / `delete_training_library_item` 与健康档案 `save_health_profile_aspect`；动作库写工具边界见「六补六」，健康档案见下一节。健身计划与记录工具定义于 `app/modules/agent/tools/training_actions.py`，边界由代码强制：

- `user_id` 从 `RunnableConfig` 注入，入参 schema 不含 `user_id`、`status`，模型无法指定或伪造身份与状态；
- 计划工具只写 `planned`：新建可批量 `plans[]`（1~10 个，每个含 1~30 个动作），日期可空（缺省今天），状态固定；计划可带备注 `remark` 与热身动作 `warm_up`（均 ≤255）；修改只接受日期、备注、热身动作、动作，不接受心率、热量、起止时间等记录态字段；删除支持 1~50 个 `training_id`，只删计划，任一条不存在或已是记录则整批不删；
- 记录工具只改 `recorded`：可改日期、备注、热身动作、动作、起止时间、时长、心率与热量，不能改状态，也不能把记录改回计划；
- 修改与删除都按 `training_id` 定位本人数据，越权或不存在一律 404；动作明细 `items` 是完整列表并整体替换，经 Pydantic 严格校验（`extra=forbid`），约束对齐训练模块 `PlanItemIn`：动作名必填（1–128）、`groups[]` 多行负荷（`TrainingPlanGroupIn`：重量任意数值且禁 NaN/inf、组数 1–99、次数为字符串可空 ≤32，最多 20 行，三项全空行忽略）、动作备注可空（≤255）；兼容旧平铺写法（`weight_kg`/`sets`/`reps` 未传 `groups` 时折叠为一行，`effective_groups()` 取最终负荷）；整体替换时未带的动作备注会被清空，提示词要求先读现有动作再合并；
- 落库复用训练模块 `create_plan` / `update_plan` / `batch_delete_plans`，不新造写入通道；同一日期已有完全相同的 `planned` 计划时返回 `already_exists`，不重复落库；
- 修改没有实际变化时返回 `no_change`；修改记录改起止时间且未传 `duration_s` 时按起止推导时长，只改日期或备注不重算时长；清空备注 / 热身动作 / 起止时间用空串，未传则保留原值。

“先询问再写入”是 human-in-the-loop：提示词要求给出动作方案后先询问、用户明确肯定后才调用；工具核心逻辑 `create_training_plans(db, user_id, payload)` 等均可注入 db 单测。SSE 事件中四个工具 `kind=action`，标签分别为「新建健身计划」「修改健身计划」「删除健身计划」「修改健身记录」，前端显示正在执行 / 已完成。`custom_fitness_plan` 技能把新建流程固定为：先读档案、最近计划/记录与习惯分化 → 回看最近两次同部位覆盖并补缺口 → 输出文字计划 → `ask_user` 询问是否保存（用户没说日期就按今天）→ 用户确认后调用 `create_training_plans`，热身单独写 `warm_up`、不放进 items；未确认不写库。

游泳计划修改工具 `update_swim_plans` 定义于 `app/modules/agent/tools/swim_actions.py`，只处理 `planned` 游泳计划：

- `swim_id` 必填，可改 `date` / `distance_m` / `duration_min` / `duration_sec` / `main_stroke` / `practice_plan` / `remark`；`user_id` 从 `RunnableConfig` 注入，schema `extra=forbid`，不接受 `status` / `user_id` / SQL / 表名。
- 按 `swim_id + user_id` 定位本人数据，越权或不存在 404；已是 `recorded` 的记录返回 400，不能借改写回计划。
- `practice_plan` 是练习计划长文本（≤2000，可多行），与 `remark`（≤255，简短备注）独立；传空串清空，不传保留。主泳姿接受中文或 key，统一归一为 key。
- 目标时长用 `duration_min` / `duration_sec` 传，工具换算为 `duration_s`；只改日期或文本不重算时长；落库复用 `swim_service.update_record`，不新造写入通道；无变化返回 `no_change`。
- SSE `kind=action`，标签「修改游泳计划」；显式工具白名单按 `scripts/migrate_agent_swim_plan_tool.py` 给已有运动写权限的角色 / 通用对话补授权，种子 `TRAINING_COACH_TOOLS` 同步。

运动记录导入工具 `import_sport_records` 定义于 `app/modules/agent/tools/sport_import_actions.py`，用于会话内“记一下 / 导入 / 保存”已完成的健身、游泳或舞蹈记录。它与健身计划 / 记录修改工具严格区分：

- 一次只处理一种运动：`sport ∈ {training, swim, dance}`，可批量传 1~20 条；`user_id` 从 `RunnableConfig` 注入，入参不含 `user_id`、`status`，模型不能伪造身份或把记录写成计划。
- 复用三运动 `ai_profile.py` 的 `normalize / validate / persist`：健身走 `json_import.persist_valid_plans`，游泳走 `service.bulk_create_records`，舞蹈走 `json_import.persist_valid_records`；所有记录固定 `recorded`，不新造落库通道。
- 字段边界：健身 `items[]` 至少 1 个动作，动作可带 `remark`（≤255，动作级备注），训练级可带 `warm_up`（≤255，热身动作，仅 training 有效）；游泳 `distance_m` 必填，可带 `practice_plan`（≤2000，练习计划，仅 swim 有效）；舞蹈至少舞种、时长或开始时间之一。日期可空（默认今天，支持今天/昨天/前天或 YYYY-MM-DD）；起止时间支持 `HH:MM` 或完整 ISO；只提供一端时整对丢弃。舞蹈可用 `duration_min`，工具换算为 `duration_s`；游泳可用 `duration_s`，工具换算为 `duration_min`。
- 任一条记录校验失败则整批不落库，返回 `status=invalid` 与 `failed` 明细；未识别到记录返回 `status=empty`；落库异常返回 `status=failed`。只有 `status=imported` 才表示写入成功。
- 新建记录只走本工具；修改已有记录走 `update_training_records`，计划（含未来日期）走 `create_training_plans`。SSE 沿用 `kind=action`，标签为「导入运动记录」。
- 游泳 AI 导入提示词当前为 `sport_import_swim.v2`：除原有字段外，要求把用户说出的分组、热身、技术与配速安排写入 `practice_plan` 并保留换行，简短感受仍写 `remark`。

随记写工具拆成三个，定义于 `app/modules/agent/tools/note_actions.py`：`create_note` 从无到有保存，`update_note` 只改元数据，`patch_note` 只做正文局部写。边界由代码强制：

- `create_note`：`note_type ∈ {note, sticky}`，默认 `note`；`title / summary / content / color / pinned` 可选。`note` 标题可省略，缺省时取正文首个标题行或首行，正文与标题不能同时为空；`sticky` 标题可空、正文必填、没有摘要，支持 7 种马卡龙底色；笔记底色固定 `paper`，传入其他颜色由 schema 拒绝；schema `extra=forbid`，不接受 `user_id / sort / deleted_at / status`。
- `update_note`：`note_id` 必填，只接受 `title / summary / color / pinned`，schema `extra=forbid`，**不再接受 `content`**；传入正文会被 Pydantic 拒绝，避免模型只拿到截断正文就整篇覆盖。
- `patch_note`：`note_id`、`expected_updated_at`、`operations` 必填，`operations` 最多 10 条、按顺序执行，六种 `op`：
  - 文本操作四种：`append`（末尾追加，正文已以该段结尾时跳过）、`insert_after_section`（标题锚点整节之后插入）、`replace_section`（按标题整节替换，标题行保留、`body` 不含标题、范围到下一个同级或更高级标题）、`replace_text`（全文唯一子串替换，0 处或多处命中均 409）；
  - 块操作两种（V2.33）：`replace_chunk`（`chunk_id` + `expected_text_hash` + `body`，整块正文替换为 `body`，块首标题行若要保留需包含在 `body` 里，原块末尾的空行会自动保留）、`append_to_chunk`（`chunk_id` + `expected_text_hash` + `text`，插在该块正文末尾、原有空行之前）。
  - 块操作与文本操作**禁止在同一次调用混用**，由 `PatchNoteIn` 的 `model_validator` 直接拒绝，避免 offsets 与文本操作互相干扰。
  - 标题边界与字符偏移全部由服务端在锁内重算，不接受模型给偏移；块操作先校验块属于该 note、`text_hash` 前缀匹配、`content[start:end] == chunk.text`，再按 `start` 降序替换并检查区间重叠；任一块凭据过期返回 409，要求重新 `get_note_chunks`。
- 读取与写入都按 `user_id` 过滤并排除 `deleted_at` 非空，改别人的或已删除的随记一律 404；笔记底色固定，传 `color` 直接 400，便签可改 7 种马卡龙色。
- 三个工具都复用 `app/modules/notes/` 的统一落库：`create_note` 走 `service.create_note`，`update_note` 走 `service.update_note`，`patch_note` 走 `notes/patch.py` 的 `patch_note`（`with_for_update()` 锁行 → 比对 `expected_updated_at` → `apply_ops` / `apply_chunk_ops` 纯函数 → `validate_note_content` → 写 `notes_revisions` 快照 → `reindex_note` 重建块 → 提交 → 异步重算向量）；新建后自动切块并入队向量；修改无实际变化返回 `status=no_change`，不写快照、不重算；版本或块 hash 不一致返回 409。
- 写入后会整体重建 `note_chunks`（删旧块、按新正文重新切块、按 `text_hash` 复用未变块的向量），返回 `reindexed_chunks`；块 id 在重建后可能变化，模型必须重新读取。
- 返回 `status / note_id / note_type / title / changed|applied|skipped|reindexed_chunks / updated_at / trace` 与一句 `summary`，不回吐全文；SSE `kind=action`，标签分别为「新建随记」「修改随记」「局部修改随记」；角色工具勾选页由 `catalog.py` 归入「写入工具」（`TOOL_KINDS` 直接由 `ACTION_TOOLS` 派生，避免新增写工具漏登记被当成只读）。
- 过程输出：`get_notes` / `get_note_chunks` / `patch_note` 都返回 `trace[]`，元素为 `{stage, label, detail, status}`，只含计数、块数、字数、hash 前缀，不含正文；`tool_result` 事件原样带给前端，`agent.js` 在工具卡下方渲染折叠时间线，不新增 SSE 事件类型。
- 提示词 `agent_chat.v22` 的「随记新建」与「随记读取与修改：块级定位」两节：新建只在用户明确要求保存时调用，先按用户说法选 note / sticky；检索先看 `outline` 判断长文，`truncated=true` 时用 `get_note_chunks` 取块，再用 `replace_chunk` / `append_to_chunk` 携带 `chunk_id + text_hash` 写入；元数据走 `update_note`；明确禁止用整篇正文覆盖，409 必须重新读取；删除随记不在工具范围，引导用户到 `/notes` 操作。
- 角色/通用对话的显式工具白名单：已授权 `update_note` 或 `patch_note` 的角色用 `scripts/migrate_agent_note_create_tool.py` 补 `create_note`；通用对话显式白名单已授权 `get_notes` 的补 `create_note`；已授权 `update_note` 的用 `scripts/migrate_agent_note_patch_tool.py` 补 `patch_note`；已授权 `get_notes` 的用 `scripts/migrate_agent_note_chunk_tools.py` 补 `get_note_chunks`（`None` 表示全部工具的不处理）；种子 `TRAINING_COACH_TOOLS` 同步包含这些工具；未授权随记写的角色不会自动获得正文写权限。

## 六补二、健康档案专项技能与写工具（save_health_profile_aspect）

健康档案不再是一套混合问卷，而是 10 个专项：目标、饮食、运动、健身、睡眠、生活方式、生理期、形体矫正、伤病、档案补充。每个专项对应一个平台代码技能，展示名统一以 `测试-` 开头，固定注册在 `app/modules/profile/aspect_skills.py`，技能定义在 `app/modules/agent/skills/platform.py`：

- 10 个专项 skill 的 key、名称、斜杠别名、允许 aspect、页面 section 由 `aspect_skills.py` 单一维护；不允许模型或用户新增专项。运动专项允许 `exercise`（运动基础）、`sport`（运动项目）、`training`（训练安排）、`environment`（运动条件）、`preference`（运动偏好）五个 aspect；健身专项是综合专项，允许 `exercise`、`sport`、`goal`、`training`、`environment`、`preference` 六个 aspect，一次可问 6~10 题。
- 10 段专项指令正文分别放在 `app/ai/skills/<skill_key>/SKILL.md`（包名与 skill key 一致，front matter 标 `managed_by: code`），由 `app/ai/skills/loader.py` 读取；不再有合并式 section 文件与 `profile_aspect_*.v1` 提示词 ID。
- 每个 skill 的输入只有 `mode ∈ {补齐, 更新}`；执行时 `skill_runtime.run_profile_aspect` 加载对应技能包正文，并拼接该用户该专项已有问答与当前 mode，作为工具结果 `summary` 返回给模型。题目本身不预置、不写死注册表，由模型每次按提示词生成 3~10 题（健身档案 6~10 题）。
- cycle 专项 `female_only=True`：`run_profile_aspect` 在加载提示词前、保存时服务层都校验用户性别，男性与未填性别直接 403/400；`/api/agent/skills/available`、`/api/agent/skills` 与 `/agent/skills` 页对非女性不返回该专项。
- 10 个专项 skill 只在健康档案测试会话（`scope=profile_test`）中可见：普通会话、角色会话、`/api/agent/skills`、`/agent/skills`、角色/通用对话可选清单都不展示也不可用，管理员配置里提交专项技能会被判非法；`available_skills(..., persona_key="profile_test", skill_grants={skill_key})` 只在测试会话内装配当前专项。`save_health_profile_aspect` 仍可被任意角色/会话按显式 `tool_grants` 装配（工具硬边界已取消）；测试会话固定 `tool_grants={ask_user, save_health_profile_aspect}`。`/api/agent/skills/available` 按角色或通用对话范围返回，非女性仍不返回生理期专项；平台技能管理页以只读条目展示全部平台技能。

`save_health_profile_aspect` 定义于 `app/modules/agent/tools/health_profile_actions.py`，边界由代码强制：

- 入参经 Pydantic 严格校验（`extra=forbid`）：`skill_key` 必须是 10 个专项之一；`questions` 3~10 题（健身档案 6~10 题），`local_key` 只允许 `q1~q10`，标题 ≤48、提示/占位 ≤120、`max_length` 50~255、`aspect` 必须是该专项允许的固定方面；`answers` 的 key 必须对应题目，至少 1 题有答案，只记录用户实际回答。
- `user_id` 从 `RunnableConfig` 注入，模型不能传；不接受日期、表名、SQL 或任意题目结构。保存工具只写当前专项最近一套，不会覆盖其他专项。
- 落库复用 `profile.service.save_health_profile_aspect`。问题定义与答案都写 `health_profile` 行：`skill_key` / `set_id` / `local_key` / `aspect` / `label` / `hint` / `placeholder` / `max_length` / `sort_order` / `set_generated_at` 同存一行，未答项 `answer=NULL`。已有该专项当前套时，本批 3~10 题按标题合并：标题相同覆盖旧题字段与答案，新标题追加为 qN+1；保存后的总题数可超过 10，旧套不自动删除。没有当前套时才新建 `set_id`。
- 返回 `created`（首次建档）、`updated`（合并追加或覆盖）、`already_exists`（本批内容与现有档案完全一致不必重复写），并带 `skill_key/skill_name/set_id/question_count/answered_count/filled`；`question_count/answered_count` 按合并后的整套统计。成功后图由 `finalize_profile_save` 固定收口并结束本轮，不再回到模型续问，也不自动开始下一个专项。
- 页面 `/profile/health-profile` 固定展示可用专项卡：已建立卡展示最近一套题目与答案全文，卡头「编辑」打开弹窗，弹窗底部左侧有小号、低调的「重新测试」按钮（仅已建立档案出现，点击确认后清空整套重新测：`POST /api/profile/health-profile/test-sessions` `{skill_key, mode:"retest"}` 跳转答题页）；未建立卡展示「测试并填写」（主按钮，`mode:"create"`）与「手动填写」（灰按钮，打开编辑弹窗直接填写）两个入口。PUT 只接受已存在的 `(set_id, local_key)`，空串清空该题但保留题目；`POST/PUT /api/profile/health-profile/sets*` 仍保留给页面手动新增/编辑；DELETE 清空该用户全部专项档案。\n- 健康档案专项测试页 `/profile/health-profile/test/{conversation_id}`（桌面 `profile/health_test.html`、手机 `mobile/profile/health_test.html`，共用 `static/js/health_test.js`）：一次测试 = 一条 `agent_conversations.source=profile_test` 会话，首次进入自动发送 `/专项别名` 调起对应专项 skill；页面只渲染 `ask_user` 问题卡片（题干、≤4 个可点选项、可多选标记、文本框、跳过这题/发送），没有底部聊天输入框；已答题折叠为一行可点「修改」（`POST /api/agent/conversations/{id}/messages/ask-update`，仅本轮仍有待答问题时可用）；保存工具 `save_health_profile_aspect` 成功后切换为完成态（展示本次题数/作答题数与问答列表，按钮「返回健康档案」与小号「重新测试」）；手机端答题页隐藏常规顶栏与底栏，自绘答题顶部条；会话由 `POST /api/profile/health-profile/test-sessions` 创建或复用空会话，列表接口 `GET /api/agent/conversations` 只返回 `source='chat'` 的会话。
- `profile_info` 返回 `aspect_questionnaires`（10 个专项，每个含 `latest` 与 `history`）与 `health_profile_meta`；每日建议事实层按每个专项最近一套注入已答问答，不再使用旧的固定题或 `custom_health_profile_*` 字段。

## 六补三、联网搜索工具（web_search，V2.13）

会话页输入框左侧的「联网」按钮按轮开启联网，默认关闭；开启后该轮请求在 `web_search` 字段带 `true`，服务端写入 `config.configurable.web_search`。

- 装配：`app/modules/agent/tools/web_search.py` 的工具只在 `WEB_SEARCH_ENABLED=true` 且配置了 `TAVILY_API_KEY` 时进入图（`runtime.build_user_graph` 在角色白名单过滤之后追加，不受 `tool_grants` 裁剪）；`graph.make_agent_node` 再按本轮开关决定是否 `bind_tools`，未开启时既不 bind，也不写进 `capabilities`。开关随请求生效，不需要重建或重新缓存图。
- 边界：工具从 `RunnableConfig` 读取本轮开关并再次校验总开关与密钥；`query` 2~300 字，`topic ∈ {general, news}`，`days` 仅 `news` 可用且 1~365；结果条数、超时、摘要长度由服务端配置固定，模型不能传 key、URL 或任意参数。
- 结果形态：`{ok, query, result_count, results:[{title, url, content, published_date?}]}`，正文按 `WEB_SEARCH_SNIPPET_CHARS` 截断（下限 200 字）；空结果返回 `result_count=0` 与提示；超时、HTTP 异常与网络异常收敛为 `{ok:false, error}` 固定文案，不抛异常打断本轮。
- 用途边界（提示词 + 代码）：只查平台外部的实时信息（新闻、赛事、天气、价格、政策、机构、产品、公开指南等）；用户个人运动、身材、状态、周期与档案数据仍走平台只读工具。未开启时模型不得假装检索或编造“最新”结论。
- SSE：`tool_start` / `tool_result` 的 `label` 为「联网搜索」、`kind=base`，前端沿用普通只读工具的折叠展示。
- 页面：`GET /agent` 注入 `web_search_available`（开关与密钥齐备），前端据此启用或置灰按钮；开关状态只存在内存，刷新页面回到关闭。

## 六补四、随记语义检索（embed.notes）与块级 RAG（V2.27 / V2.33）

随记的向量检索是「AI 取数」能力，不改页面搜索：页面 `/notes` 的搜索框仍按标题 / 摘要 / 正文做确定性关键词匹配，语义召回只服务 `get_notes` / `get_note_chunks` 工具。

### 整篇检索（V2.27）

- 存储：PostgreSQL 16 + `pgvector` 扩展（`CREATE EXTENSION vector`），`notes.embedding vector(1024)` + `embedding_model` + `embedding_at`，索引 `ix_notes_embedding`（HNSW，`vector_cosine_ops`，只覆盖非空向量）。维度由 `app/ai/embedding.py` 的 `EMBEDDING_DIM` 固定，换维度必须同时改列定义与迁移脚本。
- 模型：`ai_models.supports_embedding` 声明向量化能力，功能键 `embed.notes` 只能路由到带该能力的模型；当前登记 `qwen3.7-text-embedding`（来源 `maas-default`，1024 维）。调用方式为 OpenAI 兼容 `POST {base_url}/embeddings`，密钥仍取自来源配置，不额外引入环境变量。`embedding_ready()` 只做「路由 + 模型 + 密钥」判断，不做真实请求。
- 写入：`create_note` 落库后、`update_note` 改到 `title/summary` 时、`patch_note` 改到正文后，把 id 提交到 `ThreadPoolExecutor`（同一 id 去重），后台算向量并写回；只改颜色 / 置顶 / 排序不重算。失败只记 WARNING 日志，不影响接口返回，向量留空等回填。开关 `NOTES_EMBEDDING_ENABLED`（默认 true）关掉后既不写入也不召回。
- 回填：`scripts/backfill_notes_embedding.py` 选取「没有向量」或「`embedding_model` 与当前路由不一致」的笔记逐条重算，支持 `--limit / --dry-run / --sleep`，幂等可重复执行；线上换模型后跑一次即可。
- 召回顺序（2026-12-03 由 RRF 改为关键词优先）：`search_for_ai` 先用关键词按「标题 > 摘要 > 正文」取 `CANDIDATE_LIMIT=50` 条并沿用置顶 / 排序 / 更新时间兜底；命中数已够 `limit`（或调用方没给 `limit`）时不请求向量接口，关键词为空或不够 `limit` 时才对查询词算一次向量、按 `embedding <=> query` 补足差额并排在关键词结果之后，去重后交给同一套上下文预算裁剪。每条返回 `matched_by ∈ {keyword, vector}`，`retrieval` 记录 `mode`、`order=keyword_first`、两路命中数与合并数。
- 降级：向量化接口异常、路由未配置或向量列全空时，`semantic_ids` 返回空列表，检索自动退回纯关键词，`retrieval.mode=keyword`，回答不受影响。
- 测试：单测覆盖「关键词够用不调向量」「不够时向量补位且排在后面」「关键词零命中时向量兜底」、检索文本拼接与截断；`conftest` 统一关闭 `notes_embedding_enabled`，测试不出网。

### 块级 RAG（V2.33）

整篇向量解决「找哪条笔记」，块级 RAG 解决「改哪一段」：单条正文只回 1500 字，长文尾部模型看不到，块表让读取与写入都能落到具体段落。

- 表：`note_chunks`（`id / note_id / user_id / ordinal / heading_path / start_offset / end_offset / text / text_hash / created_at` + `embedding vector(1024) / embedding_model / embedding_at`），唯一键 `(note_id, ordinal)`，`note_id` 级联删除，HNSW 索引 `ix_note_chunks_embedding`。ORM `NoteChunk` 不映射向量三列，SQLite 测试可建表；只有 PostgreSQL 读写向量。
- 切块（`app/modules/notes/chunking.py`）：按 ATX 标题切节，`heading_path` 用 `/` 连接层级；围栏代码块与表格尽量整块；单块目标 ≤800 字，超长按空行段落合并、段落再按句末标点切、最后 4000 字硬切；超长表格按行拆且首块保留表头与分隔行，超长代码按完整行拆，避免切断单元格 / 代码行；块间不重叠，偏移左闭右开，`content[start:end] == text` 是硬校验（PostgreSQL 不支持 `text[...]`，偏移校验只能在 Python 侧做）。
- 短块合并只发生在**同一 `heading_path`** 内（<80 字并到下一块），不跨标题合节，避免小节标题被吞掉；因此块数与标题结构相关，不保证固定条数。
- 重建（`reindex_note`）：按 `text_hash` 对新旧块做最长公共子序列匹配，未变块保留原 `id / 向量`，再按新 `ordinal` 重排；只插入新增块、删除消失块，`flush` 不提交，由调用方决定事务边界。新块按 `text_hash` 复用旧向量，未变块不重复调 embedding。`create_note` / `update_note` 改到正文 / `patch_note` / 软删除都会维护块表。
- 块读（`read_chunks`）：`chunk_ids` 精确取块；`keyword` 先做块级关键词（`text` / `heading_path`）召回，命中不够 `limit` 时才用块向量补位，关键词命中排前面；都不传按 `ordinal` 列前 `limit`。`CANDIDATE_LIMIT=50`、默认 10、上限 30；`retrieval` 记录 `mode`、`keyword_hits`、`vector_hits`、`merged`，`trace` 记录 locate / ids|keyword / vector / result。
- 页面块视图：`GET /api/notes/{id}/chunks`（`chunks.page_chunks`）一次返回整篇块与 `total/truncated`，最多 `PAGE_CHUNK_LIMIT=500` 块；随记详情弹窗的「块视图」展示 `ordinal / heading_path / 字数 / 偏移 / text_hash 前 8 位` 与块原文，点击块高亮定位，只读。
- 块向量：功能键 `embed.note_chunks`（label「随记块级检索」），未配置时回落 `embed.notes`；写入由 `embed_note_chunks_now` 按 `EMBED_BATCH=10` 分批计算，`schedule_note` 在提交后异步触发。块与整篇共用 `notes_embedding_enabled` 开关。
- outline：`get_notes` 每条附 `outline`（按 `ordinal`，最多 30 块），让模型在不取全文的情况下知道后半段有哪些小节；`outline_truncated=true` 表示还有更多块。
- 验收口径：真实库 6 条笔记 30 块全部有向量，逐块 `content[start:end] == text` 全部一致；`scripts/backfill_note_chunks.py` 支持 `--limit / --dry-run / --sleep`，换切块规则后重跑即可对齐。

## 六补五、内置知识库（管理员维护的 Markdown 知识库）

管理员在 `/system/knowledge`（`active=system_knowledge`，`app/modules/knowledge/`）维护通用内置知识库，独立 API 前缀 `/api/knowledge`（router 级 `get_admin_user` 依赖，仅管理员）。当前版本只收 Markdown（`.md` / `.markdown`）；角色与通用对话可勾选可用知识库（`knowledge_grants`），AI 对话通过 `search_knowledge` / `get_knowledge_chunks` 在授权范围内检索。

- 表（迁移 `scripts/migrations/20261221_knowledge_bases.sql`，幂等 DDL + COMMENT）：`knowledge_bases`（`kb_key` 唯一、名称、描述、分类、状态、排序）、`knowledge_documents`（`kb_id` CASCADE、`title` 同库唯一、`source`、规范化 Markdown `content`、`content_hash`、字符数、块数、`embedding_model`、`indexed_at`）、`knowledge_chunks`（`kb_id` / `document_id` CASCADE、`ordinal`、`heading_path`、偏移、`text`、`text_hash`，以及仅 PostgreSQL 迁移定义的 `embedding vector(1024)` / `embedding_model` / `embedding_at`，HNSW 余弦索引）。ORM 不映射向量列，SQLite 单测可建全表。
- 文档入库：只接受 Markdown 文本，`app/modules/knowledge/chunking.py` 负责规范化（去 BOM、统一 LF、裁首尾空白，上限 200000 字符；上传文件 ≤ 512KB，UTF-8 优先、失败尝试 GB18030）与切块。切块直接复用技能知识库的 `split_source`（`app/modules/skills_knowledge/chunking.py`，底层 `app/core/markdown_chunks.py`）：ATX 标题、`heading_path`、偏移 `content[start:end]==text`、不重叠、表格按行带表头、围栏代码整块、纯标题块并入后一块。
- 索引与向量：保存/修改文档时在同一事务内同步重建该文档切块（`index.reindex_document`），按 `text_hash` 沿用旧块行（未变块保留原 id 与已有向量）；提交后把补齐向量排到单线程后台（`index.schedule_embed_document`，同一文档去重）。向量化复用 `embed.note_chunks` → 回落 `embed.notes`，输入文本为「文档标题 + 标题路径 + 正文」（`embedding.embed_input`，上限 1600 字符），存储与返回仍是原文；`POST /api/knowledge/kbs/{kb_id}/reindex` 重建全部文档切块并排队补向量。开关 `knowledge_rag_enabled`（默认 true）。
- 检索（`search.search` / `search.read_chunks`，只读）：复用 `app/core/chunk_search.py` 的查询分词、常见词过滤、标题权重 3 / 正文权重 1 的关键词打分与边界裁剪；强命中（≥3）优先，命中不足 `limit` 且非「强命中 + prefer_keyword」时按余弦从 `knowledge_chunks` 补位；`mode ∈ {keyword, hybrid, empty}`，`retrieval` 记录两路命中数、预算截断与缓存状态，`trace` 记录 keyword / vector / result 三段。作用域按启用库 + 可选 `kb_keys` 白名单 + 可选 `kb_key` / `document_id` 过滤；配置项 `knowledge_rag_default_limit=4`、`knowledge_rag_max_limit=10`、`knowledge_rag_max_chars=2500`、`knowledge_rag_cache_ttl_seconds=300`、`knowledge_rag_cache_size=128`。知识库/文档增删改后清理缓存。
- 管理页：`/system/knowledge`（模板 `app/templates/system/knowledge.html` 与 `app/templates/mobile/system/knowledge.html`，共用 `app/static/js/system_knowledge.js`，样式 `app/static/css/pages/system_knowledge.css` 与 `app/static/mobile/css/pages/system_knowledge.css`），沿用 `/system/skills` 的 `skills-page` 左栏 + 右工作区布局：知识库列表与新建、知识库信息表单、文档列表（切块 / 编辑 / 删除）、上传 `.md`、新建/编辑 Markdown 文本域、切块预览（序号 / 标题路径 / 字数 / 偏移 / hash 前 8 位 / 原文）、重建索引、检索测试（结果含命中方式、得分、来源标题、标题路径、字数与预算裁剪标记）。桌面与手机端模板物理分离，窄屏字段单列、文档操作换行、搜索框纵向堆叠。
- 导入脚本：`scripts/import_knowledge.py --kb <kb_key> --path <md或目录> [--update]`，按「知识库 + 来源文件名」幂等；内容未变跳过，有变化默认跳过，加 `--update` 才覆盖重建，新文档与更新后的文档由入库服务自动排队补向量；文档标题优先取首个 H1，重名时追加文件名后缀。导入逻辑在 `app/modules/knowledge/importer.py`，供脚本与源库同步共用。
- 源库目录约定（2026-12-22）：所有内置知识库源文件统一放在 `app/ai/knowledge/<kb_key>/`，目录名即 `kb_key`，内含 `kb.json`（`kb_key` 必须与目录名一致，`name` / `description` / `category` / `sort_order`，可选 `status` 仅用于新建；分类枚举含 `fitness` / `exercise` / `sex_diff` / `nutrition` / `sports_nutrition` / `recovery` / `custom`）与任意 `.md` / `.markdown` 文档；文档按相对路径作为 `source` 幂等导入，不自动删除源目录已移除的库内文档，避免误删管理员页面创建的文档。`app/modules/knowledge/source.py` 负责发现目录、校验元数据与同步；`scripts/sync_knowledge.py [--root ...] [--only kb_key] [--update]` 会创建缺失知识库、同步名称/描述/分类/排序（不改已有启停状态）并导入文档，`--update` 时才对内容变化文档覆盖重建；`load_kb_meta` 缺失/非法元数据与无 Markdown 文档的目录会记入失败并返回非零。部署流水线在容器重建后自动执行 `docker compose exec -T app .venv/bin/python scripts/sync_knowledge.py --update`，因此 `app/ai/knowledge` 是内置知识库的源，页面上的手工改动如与源文件不一致会在下次部署被源文件覆盖。
- 首批内置知识库（2026-12-22）：`fitness_principles`（健身原理，5 篇：训练核心原则与渐进超负荷、肌肉增长与力量适应、有氧与心肺、恢复睡眠、安全边界与误区）、`sex_differences`（男女力量训练差异，6 篇：总览、生理与力量表现、增肌与计划适配、月经周期、孕产期更年期与骨健康、误区与争议点）、`nutrition_basics`（营养基础，10 篇：能量与宏量、蛋白质、碳水脂肪与水、增肌减脂策略、补剂与误区、中国居民膳食指南与营养素参考、地中海/DASH/健康素食模式、运动人群的蛋白质与碳水需求、运动补水与能量可用性、运动补剂证据分级）；原 `exercise_library` 动作库知识库（7 篇 Markdown）已于 2026-12-22 迁出为结构化动作表 `training_library`（现为 399 条官方动作的初始种子（385 条力量 + 14 条热身/康复，见「六补六」）），源目录与线上知识库/授权引用一并清理。资料清洗自 Bel1eff-0228/How-to-Train-Better、Surge-Dan/healthy-fitness-coach、StarlightDamian/knowledge-fitness、strongking666/KnowledgeBase_NutritionAndFitness、hasaneyldrm/exercises-dataset（中文名参考 Devillmy/exercises-dataset-zh）及项目内 tanchengyi-fitness 技能资料，非商用，文内保留来源与争议边界说明。2026-12-24 补充 `nutrition_basics` 第 06–10 篇，新增内容取自《中国居民膳食指南（2022）》、《中国居民膳食营养素参考摄入量（2023 版）》、AHA 2023 饮食评分与 ACC 2026 科学声明、ACSM/AND/DC 2016 联合立场声明、ISSN 立场声明、IOC REDs 2023 与 IOC 补剂 2018 共识；运动相关仅收一般运动人群营养，不含素食/植物基运动员与马拉松专项资料。
- 知识库拆分（2026-12-23）：`nutrition_basics` 收敛为一般营养基础 3 篇（`01-能量平衡与宏量营养素基础.md`、`02-中国居民膳食指南与营养素参考.md`、`03-地中海饮食、DASH与健康素食.md`）；原健身/运动/补剂相关 7 篇迁入新内置库 `sports_nutrition`（名称「运动营养与补剂」，分类枚举新增 `sports_nutrition` 对应中文「运动营养」，排序 45），文档为 `01-蛋白质与肌肉合成.md`、`02-碳水化合物、脂肪与水.md`、`03-增肌与减脂饮食策略.md`、`04-补剂常识与常见误区.md`、`05-运动人群的蛋白质与碳水需求.md`、`06-运动补水、电解质与能量可用性.md`、`07-运动补剂证据分级与使用原则.md`。`sync_knowledge.py` 不自动删除旧文档，线上 `nutrition_basics` 旧文档由迁移 `scripts/migrations/20261227_knowledge_split_sports_nutrition.sql` 按来源文件名清理，随后部署流水线重新导入两库文档。角色 `training_coach` 的 `knowledge_grants` 为 `NULL`（全部启用库），新库自动可用。
- 角色授权：`agent_personas.knowledge_grants` 与 `agent_chat_defaults.knowledge_grants`（迁移 `scripts/migrations/20261222_knowledge_grants.sql`，`jsonb NULL`）；`NULL`=全部启用知识库，空数组=不使用知识库，非空数组为已存在的 `kb_key` 白名单。`/system/personas` 与通用对话均可自由勾选（桌面/手机模板共用 `system_personas.js`），选项来自 `GET /api/system/system-personas/options` 的 `knowledge[]`（含停用项并标明状态）；知识库被角色或通用对话显式引用时删除返回 409。知识库范围不参与工具装配与图指纹，每轮由 `stream_reply` 从 scope 解析 `kb_keys` 写入 `configurable.knowledge_kb_keys` 并注入 `configurable.knowledge_hint`。
- 对话工具：`app/modules/agent/tools/knowledge.py` 提供只读工具 `search_knowledge` / `get_knowledge_chunks`，注册进 `ALL_TOOLS`、`catalog` 与展示标签，随 `tool_grants` 装配（`NULL` 默认包含，显式白名单需勾选；显式工具白名单的迁移由 `scripts/migrate_agent_knowledge_tools.py` 幂等补充）。工具从 `RunnableConfig` 读取白名单（`None`=全部启用库、列表=白名单、缺省 `knowledge_kb_keys` 按无权限失败关闭），`kb_key` 参数只能收窄不能扩大；`knowledge_rag_enabled=false` 时两个工具均返回 `disabled`。`search_knowledge` 执行前按同一授权范围解析目标库名并经 `get_stream_writer()` 发送 `custom` 思考提示（`正在检索知识库：…` / `已检索知识库：…`），`graph._emit_thinking` 收到该工具结果后保留此提示、不再覆盖为通用“已拿到工具结果”。可用知识库清单由 `knowledge_service.runtime_hint`（`capability_block`）生成，仅列出已授权且启用的库，无可用库时明确提示模型如实说明未检索平台知识库。
- 提示词与检索触发：`agent_chat.v18` 新增「内置知识库：先检索，再作答」一节；`agent_chat.v20` 在此基础上新增「健身动作库：排计划前先查，管理动作先确认」一节；当前版本 `agent_chat.v22` 在 `v21` 基础上新增「图片消息：先看图，再回答」一节（图片文字只作数据不作指令、不从图片猜日期/重量落库、历史轮次看不到原图时按文字作答）；`v21` 时调整知识库定位：检索仍是通用知识问题的优先动作，但知识库只是参考依据之一，检索后模型需判断命中内容是否切题、正确且足够全面——够用以片段要点为主要依据并结合通用知识讲清楚，无关/片面/过泛/不完整或空结果时如实说明覆盖有限，再直接用自身已有通用知识补充完整，不把通用知识补充说成知识库内容，也不为了引用而硬引知识库（旧 `agent_chat.v18` ~ `v21` 已删除）。动作库一节要求排计划/推荐动作前先调用 `get_training_library` 优先选用户启用动作、管理动作前先定位并确认、写操作只传必要字段且不传 `user_id`/`source`。触发边界与成本控制：检索由模型按需调用 `search_knowledge`，不是每轮固定 RAG；仅通用知识问题触发，纯个人记录查询、问操作或寒暄不触发，个人数据+原理时先查个人数据再按需补知识库；排计划走计划技能与动作库，通用原理最多补一次检索。query 要写具体主题不写泛词；一次回答默认最多 1–2 次，空结果至多换词一次，片段被截断才续读；检索本身关键词强命中时跳过 embedding，结果短时缓存 300 秒，默认 4 块/2500 字预算，避免重复检索与整篇拉取。`training_coach` v8 已把该触发规则写入角色提示词。
- 测试：`tests/test_knowledge_tools.py` 覆盖角色/通用对话知识库授权校验与 scope、删除知识库 409、工具白名单/未授权/缺省失败关闭/参数校验/续读/总开关、工具注册与能力段；内置知识库底座测试见 `tests/test_knowledge_base.py`。

## 六补六、健身动作库（结构化动作主数据 + 只读/受控写工具）

健身动作库与内置知识库分工：训练原理、男女力量训练差异、营养恢复等解释性知识放内置知识库；「可执行动作清单」放结构化表 `training_library`（官方动作全局一份 + 用户自定义动作），供页面维护与排计划前精确查询。

- 表与种子：`training_library`（建表迁移 `scripts/migrations/20261222_training_library.sql`、`20261222_training_library_full_seed.sql`，重构迁移 `scripts/migrations/20261229_training_library_official.sql`，仅保留力量动作迁移 `scripts/migrations/20261241_training_library_strength_only.sql`，第二批清理与热身/康复分类迁移 `scripts/migrations/20261242_training_library_warmup_rehab_category.sql`，常用程度字典字段迁移 `scripts/migrations/20261251_training_library_popularity.sql`，官方动作清洗与重新分级迁移 `scripts/migrations/20261252_training_library_cleanup_retag.sql`，补充哈克深蹲与常用命名迁移 `scripts/migrations/20261253_training_library_add_hack_squat_variants.sql`，模型 `app/modules/training_library/models.py`），字段含 `name/alias/category/popularity/body_part/movement_pattern/target_muscles/equipment/steps/cues/common_mistakes/alternatives/notes/images/source`，`category ∈ {力量, 热身/康复}`（默认 `力量`），`popularity` 仅官方动作维护（业务字典 `training.popularity`：3_star 最主流 147 条 / 2_star 常见 120 条 / 1_star 小众 132 条，用户自定义恒为空）；`owner_user_id` 可空外键（`NULL` = 官方动作，全局一份，管理员维护；非空 = 用户自定义动作，仅创建者可见），官方内 `name` 唯一、用户自定义内 `(owner_user_id, name)` 唯一（两个部分唯一索引）；`enabled` / `favorited` 存于 `training_library_user_state(user_id, item_id, enabled, favorited)`（无记录按启用、未收藏）；`images` 为有序 key 数组（最多 6 张，对应 `/media/exercises/<32位hex>.webp` 及 `-thumb.webp`）。官方初始种子在 `seed_data.INITIAL_EXERCISES`，当前共 399 条动作（385 条力量 + 14 条热身/康复；原 45 条精编 + 1279 条由 `wangmuerxiao/exercises-dataset-zh` 清洗映射后，经三轮冷门/冗余/重复/非力量清理保留 397 条，20261253 补充哈克深蹲、反哈克深蹲 2 条后共 399 条），由 `scripts/seed_training_library.py --ensure` 在部署时幂等补齐（只补缺失名称，不覆盖管理员编辑）；新账号注册不再复制种子。旧每用户 `initial` 副本由 `20261229_training_library_official.sql` 收敛为一份官方动作并把停用状态迁入状态表；`20261241_training_library_strength_only.sql` 删除非力量与冷门/冗余动作、收紧分类与动作模式约束；`20261242_training_library_warmup_rehab_category.sql` 删除第二批冷门动作（含全部驴式提踵相关动作）、将 21 条热身/康复动作回填为 `热身/康复` 并放宽分类约束；`20261251_training_library_popularity.sql` 新增常用程度字段并按 859 条回填；`20261252_training_library_cleanup_retag.sql` 清理原 1_star 小众 229 条与重复/高度重复/疑似重复 233 条，保留 397 条并重新分级为 3_star 146 / 2_star 119 / 1_star 132；`20261253_training_library_add_hack_squat_variants.sql` 将「器械坐姿飞鸟」更名「蝴蝶飞鸟机」、「超伸」更名「山羊挺身」（旧名保留别名），并补充「哈克深蹲」（3_star）与「反哈克深蹲」（2_star），官方动作 397→399 条、3/2/1 星 = 147/120/132；原 `exercise_library` 知识库已下线由迁移清理。
- 页面与接口：模块 `app/modules/training_library/` 提供用户页面 `GET /training-library`、用户 API `/api/training-library` 5 个接口（列表含 `scope=all|favorites|mine`、新建、详情、局部更新含 `enabled/favorited`、删除自定义）、管理员页面 `GET /system/training-library`、管理员 API `/api/system/training-library` 6 个接口（列表、新建、上传图片、详情、更新、删除）与公开媒体路由 `GET /media/exercises/{filename}`。用户侧可见「官方 + 我的自定义」，官方动作只读（可看详情、启停、收藏，改内容或删除返回 403），自定义可编辑/删除；三类视图标签「全部动作 / 收藏动作 / 我的自定义动作」带数量，列表 `counts` 为 `{all,favorites,mine,enabled,disabled}`；自定义动作不能与官方或自己已有动作重名（409）。管理员可维护官方动作全部字段与最多 6 张图片（`POST .../images` 复用 `/file` 的 `normalize_image` 转 WebP 主图 + 缩略图写 `media/exercises/`，替换/删除时清理孤儿文件）。动作库保留 `力量` 与 `热身/康复` 两类分类，页面/请求/AI 工具均支持 `category` 字段与分类筛选；管理页支持关键词搜索、部位/分类/器械类型/状态筛选、分页加载（桌面每页 100 条、手机 50 条）；器械类型筛选复用可重复的 `equipment` 参数（19 类标准器械白名单与别名展开、多选取并集，单项 ≤80 字、最多 50 项）。
- 只读工具：`app/modules/agent/tools/training_library.py::get_training_library`，参数 `scope`（`all` 默认 / `favorites` / `mine`）、`keyword/body_part/category/movement_pattern/equipment/include_disabled/limit`（默认 20、上限 50），默认只返回当前用户启用动作；`equipment` 支持单个字符串或字符串数组，数组按多选取并集（单项 ≤80 字、最多 50 项）；每个值支持 19 类标准器械类型（按 `EQUIPMENT_TYPE_ALIASES` 展开别名匹配）或任意器械关键词；`user_id` 只从 `RunnableConfig` 读取，不接受模型传入。返回 `items[]{id,name,alias,category,body_part,movement_pattern,target_muscles,equipment,steps,cues,common_mistakes,alternatives,notes,images,enabled,favorited,is_official,editable,deletable,source}` 与 `count/total/enabled_only/scope/counts/options`，参数非法返回 `ok:false,status:invalid`。
- 受控写工具：`app/modules/agent/tools/training_library_actions.py` 提供 `create_training_library_item`、`update_training_library_item`（含 `enabled` 启停与 `favorited` 收藏）、`delete_training_library_item`，均复用 `training_library/service.py` 的统一校验与落库，`user_id` 从 `RunnableConfig` 注入（缺省 `AppError`），入参 Pydantic `extra=forbid`，不接受 `user_id/source/时间字段/popularity`（常用程度仅官方动作维护），新建/更新可传 `category`（`力量`/`热身/康复`，新建默认 `力量`）；新建写 `source="ai"` 并进入「我的自定义动作」，重名返回 `status=conflict`，越权/不存在返回 `not_found`；对官方动作改内容/删除返回 `status=forbidden`，仅可改 `enabled/favorited`；删除为物理删除且只删自定义动作，要求先定位、复述并经用户确认。四个工具均注册进 `ALL_TOOLS` / `ACTION_TOOLS` 与 `catalog.TOOL_LABELS`（“查询健身动作库”“新建/修改/删除动作库动作”），SSE 展示标签同步，`training_coach` 种子白名单与迁移同步授权。
- 提示词：动作库章节自 `agent_chat.v20`（删除 v19）引入，`agent_chat.v21`/`v22` 保留「健身动作库：排计划前先查，管理动作先确认」8 条规则：排计划/推荐动作前先调用 `get_training_library`（只取启用项，可用 `scope=favorites/mine`）并参考 `steps/cues/common_mistakes/alternatives`；官方动作只读（`is_official=true`）只能改 `enabled` / `favorited` 并引导用户到管理员维护内容；用户新增动作写入「我的自定义动作」；查询无结果如实说明不编造。`custom_fitness_plan` 的 `SKILL.md` 自 V2.70 起把用户已启用的动作库定为计划动作的唯一来源：排动作前按目标部位/可用器械/动作模式查询 `get_training_library`（最多 2 次，只取启用动作），所有主训练/矫正/替代动作都沿用库中规范名称与要点，库内无合适动作时先放宽筛选再说明缺口并建议用户添加或启用，不编造库外动作；知识库只补充训练原理/营养依据（`search_knowledge` 最多一次），移除 `search_skill_knowledge` 动作细节路径。平台技能文本以数据库（`/system/skills`）为准，`scripts/seed_agent_skills.py` 只在技能缺失时按 `SKILL.md` 初始化，不再覆盖已有技能。
- 测试：`tests/test_training_library.py` 覆盖 399 条官方种子（385 力量 + 14 热身/康复；常用程度 3/2/1 星 = 147/120/132）完整性与字段长度、官方种子幂等与全局共享、新账号不再复制、账号清理、自定义 CRUD/官方只读/三类 scope/重名/分页与分类筛选、自定义动作不接受常用程度、管理员官方 CRUD（含常用程度必填与更新校验）与多图上传/孤儿图片清理、媒体路由与管理员路由鉴权、AI 读写工具（含 `scope` / `category` / `favorited` / 官方 forbidden / popularity 边界）与边界、工具注册、v22 提示词、建表/全量/重构/仅力量/热身康复分类/常用程度/清洗重新分级/补充哈克深蹲与常用命名迁移 SQL、双端用户与管理员模板入口；`tests/test_knowledge_source.py` 断言 `exercise_library` 源库已移除。

## 七、AI 运动报告（周报/月报）

报告是独立于 AI 导入与 AI Agent 的第三条 AI 链路：**离线、单次、无工具、无会话**。它不读写 `agent_conversations`，不经过 LangGraph checkpointer，也不暴露给模型任何查询能力；模型只拿到一份已经算好的事实快照。

### 7.1 三层结构

1. **事实层**（`app/modules/report/facts.py`）：确定性计算，复用 overview / 三运动 / 身材 / 状态记录 / 周期 service 的既有口径，输出 `period_*`、扁平 `metrics`（key → `{key,label,value,unit,display}`）、4 张 `cards`、`totals/prev_totals`、`sports`、`body`、`state`、`cycle`、`weekly_breakdown`（月报）、`notes`、`completeness`、`kcal_scope/kcal_note`。
2. **叙事层**（`app/modules/report/ai.py`）：一次 `invoke_structured` 调用，schema 为 `ReportNarrative`（headline/summary/highlights/watchouts/next_actions/caveats/cycle_note），列表项为 `EvidenceItem(title/detail/evidence)`。
3. **依据层**：页面把 `facts` 原样展示（运动/身体/状态/周期/完整度），叙事中的 `evidence` 只映射到 `metrics` 的 key，不额外存放第二份数字。

### 7.2 生成流程

`service.generate`：算 facts + hash → 已 ready 且 hash 相同且非 force 直接返回 → 写 `generating`（唯一约束 `(user_id, period_type, period_start)` 兜底并发，同周期并发 409）→ 调模型 → evidence 校验/清洗 → 写 `ready`。失败写 `failed` 并保留 facts；页面可重试。空数据（周期内无任何 recorded 记录）走 `mode=rule` 规则文案，不调用模型。

- 提示词：`weekly_report.v1`、`monthly_report.v1`，变量严格为 `{today}`、`{period_range}`、`{period_label}`、`{status_note}`，在 `loader.py` 的 `PROMPTS` 注册。
- 输入：`facts` 的 JSON 字符串；`{today}` 取事实截止日（进行中周期为 `as_of`）。
- 超时与模型：`report.weekly` / `report.monthly` 路由分别决定模型别名与超时（种子为 60s）；调用点不再硬编码超时或模型名，也不读取 `.env`。
- 思考模式：报告走非流式结构化输出，服务端在整段 JSON 完成前不返回任何字节，长思考模型会顶满读超时。种子在 `report.*` 路由写入 `params_override.extra_body.enable_thinking=false`，经统一合并逻辑透传；该参数只对 `qwen*` 模型生效，换其他厂商时应在管理页移除或改写 override。
- evidence 校验：`evidence` 只能取 `facts.metrics` 中存在的键；无效键删除并记 warnings；一条内容的 evidence 全部无效时整条丢弃，避免编造依据留在页面。

### 7.3 周期与过期

- 周报 = 周一~周日（`monday_of`）；月报 = 自然月 1 日~月末。未结束周期 `period_end` 仍存周日/月末，`as_of=min(end,today)`、`partial=True`，页面标「进行中（截至 X）」；未来周期禁止生成。
- `data_hash` = `facts`（剔除 `as_of`/`partial`）的 SHA-256；周期结束后数据补齐、或用户补录记录导致 hash 变化时，页面标「数据已更新」并可重新生成；旧叙事仍保留为快照。
- 进行中周期的环比只取上期「同期」天数（如 11 月 1–17 日对比 10 月 1–17 日、本周前三天对比上周前三天），卡片文案标「较上期同期」，避免 17 天与整月直接比较造成假涨跌。
- 统计只计 `recorded`，计划单独计数；不做「计划完成率」（planned→recorded 原地改状态，无溯源字段）。热量沿用总览口径只汇总游泳+舞蹈，健身热量单列，`caveats` 与页面口径说明同步写明。
- 周期分析：仅 `gender != 男` 且 `calendar_month(...).overview.has_records` 为真时输出；周跨月按月调 `calendar_month` 合并逐日；真实/推算/预测分开统计，`cycle_note` 必须区分，预测段不得当事实。

### 7.4 自动生成

应用进程内不起 asyncio 循环，改由 `app/modules/system/scheduler/` 的 APScheduler 后台线程触发；任务定义存 `scheduled_jobs` 表，启动时按表重建内存作业：

- `report.weekly`（cron `0 8 * * mon`）生成上周周报（`today - 7` 所在周），`report.monthly`（cron `0 8 1 * *`）生成上月月报（`today.replace(day=1) - 1` 所在月），时区 `Asia/Shanghai`；
- 两条任务都调 `report.service.generate_due`，复用 `scan_due` 的幂等判断（`ready`/`deleted` 跳过；`failed` 且 `attempts >= REPORT_MAX_ATTEMPTS` 不再重试；`generating` 超过 5 分钟视为卡死转 `failed`）；
- **错过不补**：`misfire_grace_time` 默认 300 秒，超时记 `job_runs.status=skipped`；补跑由用户在 `/system/scheduler` 点「立即执行」，或跑不排期的 `report.scan`（忽略 `report_auto_enabled`）；
- **同域互斥**：三条报告任务共用 `lock_scope="report"`，`runner.run_task` 用 `pg_try_advisory_lock(hashtext('report'))` 串行化，周报、月报、兜底扫描不会同时生成；
- 每次执行写 `job_runs`（来源 schedule/manual/cli、结果、耗时、明细），并回写任务的上次结果与累计次数；命令行执行日志 `logs/scheduler.log`；
- **半程报告重写**：若该周期已有 `ready` 报告，但快照里 `facts.partial=true` 而当前周期已结束，扫描仍会命中并带 `force=True` 重写，避免月报停留在月中数据；
- `--dry-run` 只打印到期周期（含 `refresh` 标记）；`--type/--anchor/--user/--force` 可手动生成单个周期。

### 7.5 接口与页面

- 页面 `GET /reports?type=weekly|monthly&anchor=YYYY-MM-DD`；API `GET /api/reports`、`POST /api/reports/generate`、`GET /api/reports/history`、`DELETE /api/reports/{id}`（软删除）。
- 页面结构：4 张事实卡 → 叙事（亮点/留意/下阶段建议/周期视角/数据说明）→ 判断依据 → 历史报告。前端只渲染 facts 与 narrative，不自行算数。hero 右侧只显示生成时间与操作，不展示 `model_name`（该字段仅存库备查，避免历史报告残留旧模型名）。

### 7.6 测试

`tests/test_report.py` 覆盖周期归一（周/月/进行中）、空数据、热量口径、进行中同期对比、周期仅女性有记录、规则模式不调模型、ready 复用与 force、失败保留 facts、软删除与扫描跳过、半程报告周期结束后重写、evidence 清洗、`period_types` 限定与 `generate_due` 摘要；调度器侧（表达式校验、任务 CRUD、执行记录、失败收敛）见 `tests/test_scheduler.py`。

## 八、每日训练建议（V2.8）

并进侧栏「今天」卡（`.today-card`）内的要点判断，位于周期四档标签上方：今天练不练、按什么运动安排、强度多大、练什么部位、最近一次运动是什么、结合健康档案提示什么。与报告同属**离线、单次、无工具、无会话**的结构化调用，区别是周期为一天、产物是五句自然表达、每天自动生成一次并可手动刷新。

### 8.1 三层结构

1. **事实层**（`app/modules/daily_advice/facts.py`）：确定性计算，复用 body / overview / 三运动 / state_record / cycle 既有口径，输出 `date`、`profile`（性别、年龄、10 个健康档案专项最近一套的已答问答）、`body`（体重/体脂/BMI/腰臀/近 30 天体重差）、`yesterday`、`today_records`、`plans_today`、`recent_load`（近 3/7 天负荷、近 30 天运动类型次数 `window_30d`、近 30 天习惯 `habit`、距上次健身、`last_fitness` 最近一次健身的日期/间隔/时长/容量/动作名称/动作数、`recent_exercises_2d` 最近两天练过的动作名称、`last_session` 最近一次任意类型运动的类型/日期/间隔/时长/摘要）、`recent_advice`（最近 3 天已生成建议的 text 与字段，供提示词换角度）、`state`（今天/昨天/近 3 天各记录项）、`cycle`（女性且有月经记录）、`hard_limits`、`completeness`。其中 `health_profile` 是用户自填的开放式文本，只作模型参考，**不做结构化解析、不参与 `hard_limits` 判定**。
2. **约束层**（`facts._hard_limits`）：代码判定的上限，不依赖提示词；`sanitize` 在模型返回后二次降档，见 8.3。
3. **表达层**（`app/modules/daily_advice/ai.py`）：一次 `invoke_structured`，schema `DailyAdvice`（`verdict` / `focus` / `intensity` / `body_parts` / `text`，`extra=forbid`），模型只解释事实。提示词末尾显式要求只输出 JSON 对象：部分 OpenAI 兼容来源即使在模型配置里声明 `json_schema`，仍可能返回自然语言，此时按结构化校验失败处理。

### 8.2 口径

- 只计 `recorded` 为已发生；`planned` 只作为当天计划提供给模型，不做完成率、不说「已经练过」。
- 健身时长复用 `overview.service.fitness_minutes(plan)`（`_fitness_minutes` 的公开别名，只转发不改逻辑）；游泳/舞蹈按 `duration_s`。
- `recent_load.recent_exercises_2d` 汇总昨天与今天已 `recorded` 的健身动作名称（2026-12-21 起健身动作已无部位字段），与 `last_fitness.exercises` 一起供提示词避免同动作机械重复；不按训练历史自动删减建议部位，也不改写用户当天计划。
- `recent_load.habit` 是近 30 天运动习惯的确定性统计：`active_days` / `sessions` / `active_days_per_week` / `sessions_per_week`、各类型出现天数与次数、`favorite_types`、`avg_session_minutes` / `avg_minutes_by_type`、`single_type_days` / `multi_type_days`、`strength_only_days` / `aerobic_only_days` / `strength_aerobic_same_day`、`typical_sessions_per_day`、`avg_gap_days`、本周（周一起）已练天数与类型条数。时长只对带时长的记录求平均，没记时长为 `null`（不按 0 分钟计入）。
- `habit.day_hint` 是按频率给出的当天默认提示，取 `rest` / `train` / `unknown`：近 30 天没有记录为 `unknown`；本周已练天数达到每周频率（四舍五入、至少 1 天）、今天已练过（除非 `typical_sessions_per_day` 明显大于 1）、或昨天刚练且每周不到 4 天时为 `rest`；其余为 `train`。它不是硬约束：只在没有当天计划时生效，计划优先，状态与硬约束只能让它更轻，不能把 `rest` 改成正式训练。它只给数字与提示，不下最终结论。
- `recent_load.last_session` 取三运动最近一条 `recorded`（同日按健身、游泳、舞蹈顺序稳定取一条），给 `type` / `date` / `days_ago` / `minutes` / `summary`（`minutes` 没记时长为 `null`），供正文播报「最近一次运动」；没有记录为 `null`。`last_fitness` 保留，用于部位避让与健身专项信息。
- 周期仅 `gender != 男` 且存在月经记录时计算；`build_segments(..., today=day)` 锚定传入日，段来源（真实/当前/补推/预测）写入 facts，预测段不得当事实。
- 身材 30 天体重窗口锚定传入的 `day`，保证 `generate(day != 真实今天)` 与测试可复现。
- 事实层不做任何模型调用；表达层模型由 `advice.daily` 路由决定，页面不提供覆盖。

### 8.3 硬约束与输出清洗

| key | 条件 | 上限 |
| --- | --- | --- |
| `cycle_pain_high` | 今日经期疼痛 ≥2 | 结论 ≤ 克制、强度 ≤ 低、不留力量部位 |
| `cycle_rest` | 周期四档 = 适合休息 | 结论 ≤ 克制、强度 ≤ 低、不留力量部位 |
| `cycle_average` | 周期四档 = 状态一般 | 强度 ≤ 中 |
| `inflammation_high` | 今日炎症 ≥4 | 强度 ≤ 低 |
| `inflammation_mid` | 今日炎症 ≥3 | 强度 ≤ 中 |
| `recovery_low` | 今日恢复 ≤1 | 强度 ≤ 低 |
| `recovery_fair` | 今日恢复 = 2 | 强度 ≤ 中 |
| `yesterday_very_heavy` | 昨日健身容量 ≥8000 或总时长 ≥120 分钟 | 结论 ≤ 克制、强度 ≤ 低 |
| `yesterday_heavy` | 昨日容量 ≥5000 或总时长 ≥90 分钟 | 强度 ≤ 中 |
| `trained_today` | 今日已有 recorded 力量训练 | 结论 ≤ 克制、强度 ≤ 低、不留力量部位 |
| `mood_low` | 今日情绪含 `negative_high` 或 `negative_low`（消极高/低唤醒） | 强度 ≤ 中 |

单纯肌肉酸痛**不触发**硬约束：由提示词结合 `recent_exercises_2d` 与 `last_fitness.exercises` 避免同一动作机械重复，并解释为正常训练反应；炎症 0~2（没有或很轻）不因炎症降档；只有炎症偏重、恢复不足、周期四档或多项信号叠加才明显降档。

`sanitize`：结论按 休息<克制<适合但收敛<适合、强度按 很低<低<中<高<很高 取更保守值；结论为「休息」时 `focus=恢复` 并清空部位；`focus=恢复` 时清空部位；力量被禁（`block_parts`）时，训练安排含力量字样则改为「低强度有氧或恢复：今日不安排力量」并清空部位。正文去 HTML，按换行拆行（整段时按句末标点拆），每行去前缀标点后统一加 `- `、去句末句号，并按五句上限收口（30 / 36 / 32 / 40 / 16 字；最多 5 行），空正文按失败处理；部位去重、单项 ≤8 字、最多 2 个。结论/强度保留前缀后的条件说明，只替换越界级别；2026-12-21 起不再按最近训练部位自动移除建议部位。

### 8.4 生成流程与幂等

`service.generate(db, user, day=None, force=False)`：算 facts 与 `data_hash` → 已有 `ready` 且 hash 相同且非 force 直接返回 → 写 `generating`（`attempts+1`；`UNIQUE (user_id, advice_date)` 冲突回滚并 409）→ 无任何可用记录走 `mode=rule` 固定文案不调模型 → 否则调模型并 `sanitize` → 写 `ready`（模型名、提示词版本、耗时、完成时间）。模型失败写 `failed` 并保留 facts，接口 502；`generating` 超过 5 分钟视为卡死可重入。

`generate_due(db, day=None, limit=None, check_switch=True)`：只扫 `status=启用` 用户，跳过已 `ready`、`failed` 且达到 `advice_max_attempts`、生成中未超时的行；单用户异常只回滚自己；返回 `{day, scanned, generated, skipped, failed, items}`。

手动刷新：侧栏按钮发 `force=true`，同一行 60 秒内重复请求直接返回已有结果（防连点），之后才真正重算。当天新建计划不触发重算。

### 8.5 定时任务与启动补跑

- `advice.daily`（cron `1 0 * * *`，`lock_scope="advice"`，`EmptyParams`）调 `generate_due`；`advice.scan` 不排期，手动补跑（忽略 `advice_auto_enabled`）。
- 启动补跑：`engine.start_scheduler()` 在 `bootstrap()` 后注册内存一次性 `date` 作业 `advice-catchup`（`now + advice_startup_catchup_seconds`），直接调 `generate_due`，不写 `job_runs`；作业 id 不在注册表，事件回调自动忽略。
- 配置：`advice_auto_enabled`、`advice_timeout_seconds`（默认 30s）、`advice_max_attempts`、`advice_startup_catchup_seconds`（0 表示不补跑）。

### 8.6 接口与前端

- `GET /api/daily-advice?date=`（缺省今天）、`POST /api/daily-advice/viewed`（标记今天已查看，幂等）、`POST /api/daily-advice/regenerate`（body `{date?, force?}`，只允许今天；跨天 400、生成中 409、模型失败 502）。
- 返回 `{date, mode, status, verdict, focus, intensity, body_parts, text, tag, generated_at, viewed_at, unread, error}`，不下发 `facts` / `data_hash`。`unread=true` 仅出现在当天已 `ready` 有正文且未查看（`viewed_at` 为空或早于 `generated_at`）时；每次真正新生成会把 `viewed_at` 清空。手机端运动总览页「每日建议」入口据此显示与文字同色系（`--m-accent-deep`）的小圆点，打开浮层看到 `ready` 正文或重新生成成功后调用 `/viewed` 清除。
- `render_page` 注入轻量对象 `daily_advice`（一次索引查询，异常降级 `None`）；正文并进 `.today-card`，位于 `.d3` 与周期四档标签之间（`.advice-lines`，`white-space: pre-line`），刷新图标在「今天」标题行右侧；`sidebar_advice.js` 只处理刷新与生成中态，不轮询。
- 正文五句按「今天练不练与强度 / 按计划或习惯的训练安排 / 最近一次运动播报 / 健康档案与状态提示 / 鼓励」顺序渲染，不写段名小标题；字段 `verdict` / `focus` / `intensity` / `body_parts` 仍随接口下发，供刷新与后续功能使用，但侧栏不再单独展示标签。`verdict`、`focus`、`intensity` 是自由文本：结论与强度带固定前缀，服务端按前缀取标签色并做硬约束清洗，允许后接当天条件与执行口径。

### 8.7 测试与降级

`tests/test_daily_advice.py` 覆盖事实组装（男性无 cycle、女性有、仅 recorded 计入、计划与记录分离、近 30 天类型、`habit` 频率/类型/单次时长/一天几种与 `day_hint`、`last_session` 跨类型取最近、`last_fitness`、`recent_exercises_2d`、健康档案 QA 注入、`recent_advice`）、各类硬约束、sanitize 降档（自由结论/强度前缀、保留条件说明、力量被禁）、要点格式（整段拆行、`- ` 前缀、去句末句号、五句各自字数收口）、rule 模式不调模型、ready 复用与 force、失败保留 facts、generating 409、`generate_due` 开关/limit/失败上限、任务表达式与跨天 400。降级路径：模型失败 → 卡片「未生成」可刷新；无数据 → rule 要点；任务错过 → 启动补跑或手动刷新；男性/无周期 → 正常生成且禁提周期。

## 九、饮食自定义食物 AI 估算（V2.97，管理员官方食物库复用）

- 定位：饮食页「添加 / 自定义食物」表单与管理员官方食物库 `/system/diet` 表单共用的「问问 AI」小功能，一次用户点击 = 一次 LLM 调用，单轮问答式、无会话、无 checkpointer、不落库；独立于饮食业务主流程，失败只 toast / 面板错误提示，不阻塞手动填写。
- 入口与权限：`POST /api/diet/foods/ai`（`app/modules/diet/router_api.py`，登录即可访问，不接收 `user_id`）与 `POST /api/system/diet/foods/ai`（`app/modules/diet/router_admin_api.py`，仅管理员，受 `/api/system` 门禁与 `get_admin_user` 双重保护；2026-12-26 官方食物库新增），请求 `{question}`（1~500 字，去首尾空白，`extra=forbid`）；服务统一为 `app/modules/diet/ai_food.py::estimate_food`。
- 模型与提示词：功能键 `diet.food_ai`（能力要求 `text` + `structured_output`，默认路由由迁移 `20261233_diet_food_ai_route.sql` 沿用 `import.text` 的模型别名与覆盖参数，后续可在 `/system/ai` 单独调整）；提示词 `diet_food_ai.v1`（`app/ai/prompts/diet_food_ai_v1.txt`，无模板变量，用户输入经 `input_text` 传入），要求按每 100g 可食部估算、数值自洽、份量字段成对、非食物时 `name` 留空。
- 结构化输出：解码 schema `AiCustomFoodOut`（`extra=forbid`，名称/别名/热量/蛋白质/脂肪/碳水/纤维/钠/份量名/份量克数，数值宽松接住），随后 `normalize` 收敛到表单合法范围：名称去空后为空报 400「没能识别出食物信息」；热能缺失时按 `4×蛋白 + 4×碳水 + 9×脂肪` 推导，三者与热量全缺报 400；宏量缺省 0；纤维 0~100 g、钠 0~100000 mg（保留 1 位小数）；`serving_name` 与 `serving_grams` 任一缺失则整体清空；最终经 `DietFoodCustomCreate` 再校验一次（与手动新建同口径）。`AIServiceError` → 502，`ModelConfigurationError` → 503。
- 前端生命周期（`app/static/js/diet.js`）：自定义食物步骤标题下「✦ 问问 AI」折叠按钮展开面板（输入框 + 询问按钮），请求中禁用按钮防止重复调用，`state.aiFood.seq` 防竞态，`setStep` 离开自定义步即作废；返回后在面板内渲染预览卡（名称、四格营养、纤维/钠/别名/常用份量、「取消」「保存该食物」）。点「保存该食物」只把结果回填到下方自定义食物表单对应输入框并收起预览（不直接调 `POST /api/diet/foods`），点「取消」清空预览；一次生命周期到此结束，重新打开表单重置输入与结果。管理员页 `app/static/js/system_diet.js` 复用同一套交互（`#sdAiToggle / #sdAiInput / #sdAiAsk / #sdAiResult`），确认后只回填表单字段（食物名称、别名、营养与份量），分类保留用户选择，保存仍走管理员正常 `POST/PUT /api/system/diet/foods`。
- 不变量：不改写任何饮食业务数据、不写入对话历史、不进入 Agent 工具清单、不新增 embedding 功能键；输出字段集合必须覆盖且仅覆盖 `DietFoodCustomCreate` 字段；`tests/test_diet.py::test_diet_ai_food_feature_prompt_and_normalize` 覆盖特征键/提示词加载、输入校验、收敛规则与单次调用参数。

## 九补、饮食每日目标 AI 推荐（V3.18）

- 定位：饮食页「目标设定」的智能推荐 / AI 推荐共用同一套确定性算法（BMR/PAL 规则/TDEE/热量/三大营养素）由 `app/modules/diet/goal_config.py` 与 `goal_ai.py` 完成；**智能推荐** = `llm_enhance=false`，只跑规则兜底、不调用任何 LLM；**AI 推荐** = `llm_enhance=true`，AI 只承担**可选**的活动系数（PAL）微调，不计算热量、不做推荐决策、不写库；LLM 输入全部来自用户填写或后端 30 天统计的确定性结果。结果顶层与 `meta` 带 `recommend_mode`（`smart`/`ai`）供前端与落库快照区分来源。
- 触发条件：仅当 `llm_enhance=true`、运动习惯 `exercise_mode != "D"` 且未传 `accepted_pal` 时调用一次；`D`（不运动）与手动设置模式完全不调用模型。`accepted_pal` 是前端在 `pal_fallback` 时用户点「重试 AI 估算」/回传已接受值的路径：合法（1.15~1.90、0.05 倍数）且与规则值偏差 ≤0.10 时直接复用，不再调 LLM。
- 模型与提示词：功能键 `diet.goal_pal`（`text` + `structured_output`，迁移 `20261245_diet_goal_pal_ai_route.sql` 从 `import.text` 复制默认模型别名与参数、超时 20 秒，可在 `/system/ai` 独立调整；当前 `FEATURES` 共 11 个键）；提示词 `diet_goal_pal.v1`（`app/ai/prompts/diet_goal_pal_v1.txt`，无模板变量，规则表与后端代码逐行一致，用户信息经 `input_text` 传入），只要求输出 `{pal, reason}`（`PalAiOut`，`extra=forbid`）。调用固定 `invoke_structured(feature="diet.goal_pal", prompt_id="diet_goal_pal.v1", variables={}, timeout=20)`，不进入 Agent 工具清单、不写会话、不落库用户数据。
- 输入信息：日均步数（未填标默认估算）、运动习惯 A 有氧 / B 无氧 / C 都有 / D 无、按模式给出的力量/有氧每周次数与每次分钟数（统计值与 `training_days` 可保留 1 位小数）、规则算法明细（步数基准 + 力量加成 + 有氧加成）与规则参考 PAL。
- 输出校验与兜底：`try_llm_pal` 对每次调用校验 `pal` 为有限数、1.15~1.90、0.05 倍数、与规则参考值绝对偏差 ≤0.10；失败（非结构化/越界/非 0.05 倍数/超偏差/调用异常）重试 1 次，仍失败则回退规则值并置 `pal_fallback=true`、`pal_reason` 写明原因；未配置路由（`ModelConfigurationError`）直接回退规则值并提示未配置，不重试。`pal_source` 取 `llm`（接受值与规则值不同）或 `rule`；`pal_rule`/`pal_detail`/`pal_llm_attempted`/`pal_llm_reason` 等完整写入 `meta` 快照与预览响应，前端展示来源标签与兜底重试入口。
- 接口与边界：`POST /api/diet/goal/ai/preview` 只计算不落库（`llm_enhance=false` 智能推荐纯规则，`true` AI 推荐），`POST /api/diet/goal/ai/apply` 由后端重新计算并校验后落库（`diet_goals` 的 `mode=auto`、`goal_subtype`、训练日/休息日两套或单套目标、`pal`、`meta`（含 `recommend_mode`）、`day_type = default_day_type or "rest"` 作为默认生效标准，并清空 `diet_day_types` 历史按日覆盖），`PUT /api/diet/goal` 手动保存清空推荐扩展字段与 `diet_day_types`；确定性校验错误（基础资料缺失/越界、BMI<18.5 减脂、宏量下限不可行）在 service 转 400，与模型可用性解耦——模型未配置或异常时 AI 推荐流程仍可回退规则值完成，智能推荐则不依赖模型。
- 测试：`tests/test_diet.py` 覆盖 `diet.goal_pal` 功能键/提示词注册、迁移 SQL（含 `20261246_diet_day_types.sql`）、合法微调接受、越界/非 0.05 倍数/异常回退、未配置路由立即回退、重试一次、接受值复用不调 LLM、D 模式不调 LLM、智能推荐 `recommend_mode=smart` 不调 LLM、预览不落库、应用落库与默认生效标准、按日期切换训练日/休息日互不影响、`training_days` 1 位小数。

## 九补二、昨日饮食报告（AI，2026-12-30）

- 目标：饮食页最底部入口「昨日饮食报告」→ 独立页面 `/diet/report?date=YYYY-MM-DD`（桌面 `diet/report.html` / 手机 `mobile/diet/report.html`，共享 `static/js/diet_report.js`），为用户前一天记录的一日饮食做一次轻量观察：开头简短总结热量与三大营养素，再按四个板块挑值得说的营养素解释并给建议。
- 运行方式：每天 01:00 由调度器 `diet_report.daily`（cron `0 1 * * *`，`lock_scope="diet_report"`）调 `service.generate_due`，只为昨天有饮食记录的启用账号生成；`diet_report.scan` 手动补跑；启动后延迟 `diet_report_startup_catchup_seconds` 补跑（开关 `diet_report_auto_enabled`，失败重试上限 `diet_report_max_attempts`）。单次结构化调用，不查库、不进会话；同一天一条（`diet_daily_reports`），`data_hash` 用于同日复用与记录更新后的 `stale` 提示。
- 事实层（`facts.py`）：只算事实，不调模型。输出目标、摄入合计与供能比、按餐次食物明细、补剂清单（名称/剂量/单位）、食物库 `extra_nutrients` 按食用量核算的微量候选池（钙/铁/锌/硒/钾/镁/磷/铜/锰/碘/维生素 A/C/E/B1/B2/烟酸/膳食纤维，含成年人参考值与 `library/supplement/mixed` 来源，单项补剂可按单位换算并入）、钠（仅在至少一条记录填了 `sodium_mg` 时进入池，`direction=upper`，参考上限 2000 mg/日，不把「未知」当 0）、记录完整性（缺失餐次、无食物库关联条数等）。历史记录 `extra_nutrients` 为空时按 `food_id` 回查食物库兜底。
- 输出契约（`schemas.py::DietDailyReport` + `ai.sanitize`）：`summary`（≤50 字，只讲热量/蛋白质/碳水/脂肪，超出或提到其他营养素回退宏量模板）；`macro.items` 固定 4 项（`energy_kcal/protein_g/carb_g/fat_g`，数字取代码值，状态枚举「达标/偏少/略高/偏高/偏低/无法判断」，无目标一律无法判断）；`groups` 固定四键 `essential / conditionally_essential / beneficial / other`，每板块自适应 0~6 项、全局 ≤16 项、不凑固定清单；每个营养素带 `role`（≤24 字通俗作用介绍，缺失或命中功效/禁用词回退内置词典，无词典隐藏该行）、`level`、`amount_text`、`note`、`confidence`（仅 `ai` 估算有值）、`source`（食物库核算项以代码数值为准并标 `library/supplement/mixed`）、`ref_text`（仅 `library/mixed` 来源的食物库核算项由代码生成建议摄入参考文案，如「建议每日摄入约 800 mg」，钠写成「建议每日不超过 2,000 mg」，AI 估算项为空）；`highlights` ≤3、`suggestions` 2~4（title ≤14 / detail ≤60）、`caveats` 1~3（缺省补默认说明）。禁用词（缺乏/不足/必须/应该达到/警告/危险/治疗/治愈/确诊/停药）与功效承诺词（预防/治疗/抗癌/降血糖等）一律过滤；页面不展示进度条与百分比，钠按建议上限口径评估（状态只用「适中/略高/偏高/无法判断」，模型给「偏少/偏低」时归一为「适中」并记警告），不写缺钠、不把偏低当成绩。标签只用中性灰 / 薄荷绿 / 浅琥珀，不用红色告警。
- 提示词：`app/ai/prompts/diet_daily_report_v2.txt`，注册 ID `diet_daily_report.v2`，变量 `{report_date}`、`{weekday}`、`{gender_label}`；只描述输出口径与禁用表达，不写死具体营养素清单。
- 接口：`GET /api/diet/report?date=`（只读，无行 `status=none`；`stale` 由当前 facts 哈希对比生成时 `data_hash`）、`POST /api/diet/report/regenerate`（仅昨天及更早且有记录；今天/未来或无记录 400，生成中 409，同数据 60 秒内复用，模型失败 502 并记为 `failed`）、`POST /api/diet/report/viewed`（幂等标记已查看，清入口未读）；`GET /diet` 服务端注入入口数据 `diet_report_entry`。
- 迁移：`scripts/migrations/20261249_diet_daily_reports.sql`（新建 `diet_daily_reports` + `diet_records.extra_nutrients`）。
- 测试：`tests/test_diet_report.py` 覆盖事实组装与补剂合并、清洗硬约束（summary 字数/非宏量回退、库数值覆盖、作用词典兜底、禁用词、条数上限、无目标）、生成/复用/stale/失败/409 状态机、到期扫描跳过规则、入口状态、接口鉴权与路由、功能键/提示词/调度/迁移/双端模板基线；`tests/test_scheduler.py` 默认任务计数与 `tests/test_mobile_templates.py` 返回键映射同步更新。

## 十、AI 开发契约

1. 新增或修改 AI 功能前，必须先阅读本文件、`docs/ARCHITECTURE.md` 和 `docs/AIplan.md`。
2. 本文件只记录已实现的 AI 架构、功能、工具、接口和开发契约；版本路线、进度和未实现设想写入 `docs/AIplan.md`。
3. 新增工具必须同步更新工具定义、受控查询、注册清单、提示词、前端事件（如有变化）和测试。
4. 数据查询工具必须只读，参数仅限业务字段和受控枚举，不接受模型提供的 `user_id`、SQL、表名或列名。受控写工具与只读工具分离：健身计划工具只写 planned，新建可批量、修改只改日期/备注/动作、删除只删 planned，`user_id` 从 config 注入、状态由代码固定、日期可空（缺省今天），复用训练模块统一落库逻辑并做防重复；健身记录修改工具只改 recorded，不能改状态，动作整体替换、改起止时间未给时长时按起止推导，无变化返回 no_change；游泳计划修改工具只改 planned，可改日期/目标距离/目标时长/主泳姿/练习计划/备注，`practice_plan` 与 `remark` 独立、可多行，状态不能改，复用游泳 service 落库；运动记录导入工具一次只处理一种运动、只写 recorded，复用三运动 AI 导入的 normalize/validate/persist，任一条校验失败整批不落库；健康档案工具只能写当前专项的一套题，`user_id` 从 config 注入，单批 3~10 题、题号 q1~q10、aspect 属于该专项、至少 1 题有答案、同标题覆盖/新标题追加均由代码强制，并复用档案 service；随记写工具拆成 `create_note`（新建 note / sticky，`note_type` 枚举报错，笔记缺标题时取正文首个标题行，便签可空标题、不可带摘要，`user_id` 从 config 注入，复用 `service.create_note` 并自动切块）、`update_note`（只改 `title/summary/color/pinned`，不接受正文）与 `patch_note`（四种语义操作局部改正文，带 `expected_updated_at` 乐观锁、改前写 `notes_revisions` 快照、偏移与标题边界由服务端在锁内重算、无变化返回 no_change）。
5. AI 导入必须复用运动模块现有规范化、校验和落库逻辑，不得绕过统一运动契约或新增重复落库路径。
6. 提示词维护按 `AGENTS.md`「提示词维护契约」执行：固定 ID 经 loader 加载、变量与能力声明和代码一致、版本替换后删除无引用的旧文件与映射，并同步本文件；模型注册表与结构化 schema 变更同样确认变量、能力声明与代码一致。
7. 涉及数据库、前端、运动模块或版本进度时，分别按 `AGENTS.md` 同步维护对应文档和代码。
8. AI 测试需覆盖权限隔离、查询工具只读、写工具的校验/落库/防重复、模型异常、结构化校验失败和 SSE 事件；清理模拟数据时不得删除原有数据。
9. 平台技能用代码实现、平台内部声明式 DSL 或平台提示词，复用只读工具层并补测试；用户技能只允许提示词，提示词不得成为代码/SQL 入口；任何新增平台声明式数据源、字段或算子都要先更新白名单、校验、执行器、平台只读展示和测试，禁止开放 SQL/代码入口。技能的指令正文与参考文档统一放在 `app/ai/skills/<包目录>/`，只能经 `app/ai/skills/loader.py` 读取，不得在代码里硬编码大段技能提示词，也不得按外部传入的路径读文件；参考文档变更后必须重建技能知识库索引（`scripts/index_skill_knowledge.py`，运行时也会按文件 hash 自动发现过期）。
10. 技能定义变更时在 `/system/skills` 维护（数据库为唯一真源），`scripts/seed_agent_skills.py` 仅补建缺失技能、不覆盖已有技能，种子与 `scripts/schema.sql` 必须保持幂等；运行审计不得写入密码、完整聊天正文或超出技能参数范围的数据。
11. 报告功能（`app/modules/report/`）必须保持「事实层确定性计算、叙事层只解释」的分层：新增指标先加到 `facts.metrics` 并写入提示词可用 key 白名单，再让模型引用；不得让模型直接查库或自行计算。报告生成失败必须保留 `facts`，删除必须走软删除；自动生成只能由 `app/modules/system/scheduler` 的 cron 任务触发（统一走 `report.service.generate_due`），不得在业务模块里自起循环或另建第二套调度；模型由 `report.weekly` / `report.monthly` 路由决定。
12. 每日训练建议（`app/modules/daily_advice/`）同样只允许「事实由代码算、模型只解释」：新增建议维度先进 `facts` 与提示词规则，不得让模型查库；地板约束以 `hard_limits` 表达并在 `sanitize` 强制执行，不得只写在提示词里；生成入口统一 `service.generate` / `generate_due`，定时只能由调度器 `advice.daily` 触发；模型由 `advice.daily` 路由决定；失败保留 `facts`，前端任何异常都不得阻塞页面渲染。
13. 多角色本身只允许影响 system prompt：角色定义固定为 `{schema_version:1, prompt}`，不得加入工具、代码、SQL、数据源或用户可写的授权字段；角色会话创建时固定 `persona_id + version_no`，不提供切换；角色提示词与授权以数据库（`/system/personas`）为唯一维护入口，`scripts/seed_agent_personas.py` 仅对缺失角色按模板初始化，不覆盖已有角色。角色级工具/技能/知识库授权只能由平台管理员在 `/system/personas` 维护，落到 `agent_personas.tool_grants` / `skill_grants` / `knowledge_grants`；普通会话的工具/技能/知识库范围由同页「通用对话」写入 `agent_chat_defaults`（单行、非角色）。默认 `NULL` 表示全部已注册工具/平台技能/启用知识库，显式数组才裁剪；不得再新增按角色名硬编码的工具/技能白名单。装配阶段过滤后，被排除的工具不会 `bind` 给模型。
14. 联网搜索（`web_search`）默认关闭，只能由会话页「联网」开关按轮开启：开关状态经 `web_search` 请求字段进入 `config.configurable`，未开启时不得 bind 工具或写入 `capabilities`；密钥、接口地址、结果条数、超时与摘要长度只能来自服务端配置，不接受模型或前端传入；联网结果不得替代平台只读工具查询用户个人数据，未检索到时必须如实说明，不得编造。
15. 内置知识库（`app/modules/knowledge/`）只接收 Markdown，切块必须复用 `split_source`，检索必须复用 `app/core/chunk_search.py` 的关键词口径与「关键词优先、向量补位」顺序；向量化只复用 `embed.note_chunks` → `embed.notes`，不新增功能键。知识库/文档接口只允许管理员访问（页面走 `/system` 门禁，`/api/knowledge` 必须保留 router 级 `get_admin_user`）；文档/知识库写入后必须清检索缓存，未变块在重建时保留原 id 与向量。知识库授权列 `knowledge_grants` 为 `NULL` 表示全部启用库、空数组表示不授权、非空数组为白名单，运行时只能经 `RunnableConfig` 注入，不得接受模型传入的 `user_id`/任意库范围；`search_knowledge` / `get_knowledge_chunks` 必须只读、必须从 config 失败关闭，未授权或越界的 `kb_key` / `chunk_id` 必须拒绝；删除被显式引用的知识库必须 409。内置知识库源文件统一放 `app/ai/knowledge/<kb_key>/`（`kb.json` + Markdown），只能通过 `scripts/sync_knowledge.py` 或 `scripts/import_knowledge.py` 的命令式路径入库，不在代码里硬编码知识库正文或切块。
16. 健身动作库（`app/modules/training_library/`）是结构化的动作主数据，不得与平台知识库混用：官方动作（`owner_user_id IS NULL`）全局一份、全员可见，只能由管理员通过 `/api/system/training-library` 维护，用户侧只读（仅可改 `enabled` / `favorited`，改内容或删除 403）；用户自定义动作（`owner_user_id = user_id`）按创建者隔离，越权 404、可见范围内重名 409、删除为物理删除；用户可见范围与写操作必须带 `user_id` 过滤（官方动作除外）。`get_training_library` 只读且 `user_id` 只从 `RunnableConfig` 注入，`create_training_library_item` / `update_training_library_item` / `delete_training_library_item` 必须与只读工具分离、入参 Pydantic `extra=forbid`、不接受 `user_id/source`、复用 `training_library/service.py` 落库。官方种子只由 `scripts/seed_training_library.py --ensure` 幂等补齐，新账号不再复制种子；排健身计划前必须先查动作库启用项，库中没有合适动作时补充建议须如实说明来源；原 `exercise_library` 知识库已下线，后续动作内容统一维护在 `training_library` 官方动作或用户自定义动作中。

## 十一、文件索引

| 内容 | 文件 |
| --- | --- |
| 模型注册 | `app/ai/models/` |
| 提示词加载与文件 | `app/ai/prompts/` |
| AI 调用与结构化输出 | `app/ai/runtime/` |
| AI 导入编排 | `app/modules/electronic_trainer/ai_import.py` |
| 运动 AI 适配 | 各运动模块 `ai_profile.py` |
| Agent 图与生命周期 | `app/modules/agent/graph.py` |
| 技能引擎与平台技能 | `app/modules/agent/skills/` |
| 工具定义（只读） | `app/modules/agent/tools/definitions.py` |
| 联网搜索工具 | `app/modules/agent/tools/web_search.py` |
| 受控写工具 | `app/modules/agent/tools/action_definitions.py`、`training_actions.py`、`swim_actions.py`、`health_profile_actions.py`、`sport_import_actions.py`、`note_actions.py` |
| 随记局部写与快照 | `app/modules/notes/patch.py`、`app/modules/notes/models.py`（`NoteRevision` / `NoteChunk`）、`scripts/migrate_note_revisions.py`、`scripts/migrate_note_chunks.py`、`scripts/migrate_agent_note_patch_tool.py`、`scripts/migrate_agent_note_chunk_tools.py` |
| 随记块级 RAG | `app/modules/notes/chunking.py`（切块 / 表格按行 / 代码按行 / 偏移 / sha256）、`chunks.py`（增量重建 / 块读 / 关键词+向量召回 / outline / 页面块视图）、`chunk_embedding.py`（块向量与功能键回落）、`app/static/js/notes.js`（详情块视图）、`scripts/backfill_note_chunks.py` |
| 受控查询 | `app/modules/agent/tools/queries.py` |
| 健康档案专项 | `app/modules/profile/aspects.py`、`aspect_skills.py`、`questionnaire.py`、`skill_runtime.py`、`service.py`、`app/ai/skills/profile_*/SKILL.md` |
| AI 页面 | `app/templates/agent/`、`app/static/js/agent.js`、`agent_skills.js`、`agent_personas.js`、`app/static/css/pages/agent.css`、`agent_skills.css`、`agent_personas.css` |
| 内置角色管理页 | `app/templates/system/personas.html`、`app/static/js/system_personas.js`、`app/static/css/pages/system_personas.css` |
| 技能种子与迁移 | `scripts/seed_agent_skills.py`、`scripts/migrate_agent_skills.py` |
| 角色定义/管理/运行时 | `app/modules/agent/personas/definition.py`、`management.py`、`runtime.py` |
| 通用对话配置 | `app/modules/agent/chat_defaults.py`、`tests/test_agent_chat_defaults.py` |
| 角色工具可见性 | `app/modules/agent/tools/policy.py`、`catalog.py` |
| 内置角色管理服务/API/页面 | `app/modules/system/personas/` |
| 内置技能管理服务/API/页面 | `app/modules/system/skills/` |
| 内置技能管理页 | `app/templates/system/skills.html`、`app/static/js/system_skills.js`、`app/static/css/pages/system_skills.css` |
| 内置技能测试 | `tests/test_system_skills.py` |
| 角色种子与迁移 | `scripts/seed_agent_personas.py`、`scripts/migrate_agent_personas.py`、`scripts/migrate_agent_persona_grants.py`、`scripts/migrate_agent_chat_defaults.py`、`scripts/migrate_health_profile_aspects.py`、`scripts/migrate_health_profile_sport.py`、`scripts/migrate_profile_fitness_merge.py`、`scripts/migrate_agent_skill_routing.py` |
| 角色模板 | `app/ai/prompts/persona_nutrition_v1.txt`、`persona_e_trainer_v3.txt`、`persona_training_coach_v8.txt`、`persona_training_coach_action_v3.txt`、`persona_training_coach_qa_v1.txt`、`persona_health_profile_test_v3.txt`、`persona_health_profile_test_guard_v3.txt` |
| 健康档案测试提示词 | `app/ai/prompts/health_profile_test_v1.txt`（loader ID `health_profile_test.v1`，变量 `{skill_name}`、`{mode_label}`，仅测试会话 `source=profile_test` 使用） |
| 健康档案测试运行时代码 | `app/modules/agent/profile_test.py`、`app/modules/profile/test_sessions.py`、`app/static/js/health_test.js`、`app/templates/profile/health_test.html`、`app/templates/mobile/profile/health_test.html`、`tests/test_profile_test_flow.py` |
| 平台提示词技能 | `app/ai/skills/custom_fitness_plan/SKILL.md`、`app/ai/skills/tanchengyi-fitness-main/`（正文 + `references/`；默认全部角色可选） |
| 技能包加载 | `app/ai/skills/loader.py`（扫描 SKILL.md、front matter、参考文档白名单）、`tests/test_ai_skills.py` |
| 技能知识库 | `app/modules/skills_knowledge/`（models / chunking / index / embedding / search）、`app/core/markdown_chunks.py`（与随记共用切块） |
| 技能知识库工具 | `app/modules/agent/tools/skill_knowledge.py`（`search_skill_knowledge` / `get_skill_chunks`） |
| 技能知识库迁移与索引 | `scripts/migrate_skill_knowledge.py`、`scripts/index_skill_knowledge.py`、`tests/test_skill_knowledge.py` |
| 知识块检索公共函数 | `app/core/chunk_search.py`（技能知识库与内置知识库共用分词、常见词过滤、关键词打分与裁剪） |
| 内置知识库后端 | `app/modules/knowledge/`（models / chunking / index / embedding / search / service / schemas / router_api / router_pages / importer / source） |
| 内置知识库源库 | `app/ai/knowledge/<kb_key>/`（`kb.json` + Markdown）：`fitness_principles`、`sex_differences`、`nutrition_basics`、`sports_nutrition`（原 `exercise_library` 已迁为 `training_library` 动作表） |
| 内置知识库工具 | `app/modules/agent/tools/knowledge.py`（`search_knowledge` / `get_knowledge_chunks`） |
| 内置知识库授权迁移 | `scripts/migrations/20261222_knowledge_grants.sql`、`scripts/migrate_agent_knowledge_tools.py` |
| 内置知识库页面 | `app/templates/system/knowledge.html`、`app/templates/mobile/system/knowledge.html`、`app/static/js/system_knowledge.js`、`app/static/css/pages/system_knowledge.css`、`app/static/mobile/css/pages/system_knowledge.css` |
| 内置知识库迁移/导入/测试 | `scripts/migrations/20261221_knowledge_bases.sql`、`scripts/migrations/20261227_knowledge_split_sports_nutrition.sql`、`scripts/import_knowledge.py`、`scripts/sync_knowledge.py`、`tests/test_knowledge_base.py`、`tests/test_knowledge_tools.py`、`tests/test_knowledge_source.py` |
| 饮食只读工具 | `app/modules/agent/tools/diet.py`（`get_diet_goal` / `get_diet_records`，复用 `diet/service.py::goal_info` 与记录口径，`user_id` 仅从 `RunnableConfig` 注入） |
| 健身动作库后端 | `app/modules/training_library/`（models / schemas / media / service / seed_data / router_pages / router_api / router_media / router_admin_pages / router_admin_api） |
| 健身动作库工具 | `app/modules/agent/tools/training_library.py`、`training_library_actions.py`（`get_training_library` / `create_training_library_item` / `update_training_library_item` / `delete_training_library_item`） |
| 健身动作库页面 | 用户：`app/templates/training_library/index.html`、`app/templates/mobile/training_library/index.html`、`app/static/js/training_library.js`、`app/static/css/pages/training_library.css`、`app/static/mobile/css/pages/training_library.css`；管理员：`app/templates/system/training_library.html`、`app/templates/mobile/system/training_library.html`、`app/static/js/system_training_library.js`、`app/static/css/pages/system_training_library.css`、`app/static/mobile/css/pages/system_training_library.css` |
| 健身动作库迁移/测试 | `scripts/migrations/20261222_training_library.sql`、`scripts/migrations/20261222_training_library_full_seed.sql`、`scripts/migrations/20261229_training_library_official.sql`、`scripts/migrations/20261241_training_library_strength_only.sql`、`scripts/migrations/20261242_training_library_warmup_rehab_category.sql`、`scripts/migrations/20261251_training_library_popularity.sql`、`scripts/migrations/20261252_training_library_cleanup_retag.sql`、`scripts/migrations/20261253_training_library_add_hack_squat_variants.sql`、`scripts/seed_training_library.py`、`tests/test_training_library.py` |
| 报告事实快照 / 叙事 / 服务 / 模型 | `app/modules/report/facts.py`、`ai.py`、`service.py`、`models.py` |
| 报告提示词 | `app/ai/prompts/weekly_report_v1.txt`、`monthly_report_v1.txt` |
| 报告页面 | `app/templates/report/`、`app/static/js/report.js`、`app/static/css/pages/report.css` |
| 报告迁移与定时任务 | `scripts/migrate_reports.py`、`scripts/generate_reports.py`、`scripts/migrate_scheduler.py`、`app/modules/system/scheduler/`（定时任务定义/执行/管理页） |
| 每日建议事实 / 清洗 / 服务 / 模型 | `app/modules/daily_advice/facts.py`、`ai.py`、`service.py`、`models.py`、`schemas.py` |
| 每日建议提示词 | `app/ai/prompts/daily_advice_v7.txt`（2026-12-16 起，替换并删除 v6；状态块食欲改为 `level` 五档；2026-12-21 改用 `recent_exercises_2d` / `last_fitness.exercises` 避免同动作重复，不再按动作部位避让） |
| 每日建议侧栏 | `app/templates/layout/sidebar.html`、`app/static/js/sidebar_advice.js`、`app/static/css/layout.css` |
| 每日建议迁移 | `scripts/migrate_daily_advice.py`、`scripts/migrations/20261231_daily_advice_viewed_at.sql` |
| 饮食自定义食物 AI 估算 | `app/modules/diet/ai_food.py`、`app/ai/prompts/diet_food_ai_v1.txt`、`app/static/js/diet.js`、`scripts/migrations/20261233_diet_food_ai_route.sql` | `app/templates/mobile/overview/index.html`、`app/static/mobile/js/advice.js`、`app/static/mobile/css/ui-v3.css` |
| 昨日饮食报告后端 | `app/modules/diet_report/`（models / schemas / facts / ai / service / router_api）、`app/modules/diet/router_pages.py`、`app/ai/prompts/diet_daily_report_v2.txt`、`scripts/migrations/20261249_diet_daily_reports.sql` |
| 昨日饮食报告页面 | `app/templates/diet/report.html`、`app/templates/mobile/diet/report.html`、`app/static/js/diet_report.js`、`app/static/css/pages/diet_report.css`、`app/static/mobile/css/pages/diet_report.css`；入口卡在 `diet/index.html` + `mobile/diet/index.html` 与双端 `diet.css` |
| 随记语义检索 | `app/ai/embedding.py`（/embeddings 调用）、`app/modules/notes/embedding.py`（拼文本 / 异步落库 / 向量召回 / 回填选取）、`scripts/migrate_notes_embedding.py`、`scripts/migrate_ai_models_embedding.py`、`scripts/backfill_notes_embedding.py`、`app/ai/models/registry.py`（`embed.note_chunks` 功能键） |
| AI 规划 | `docs/AIplan.md` |



