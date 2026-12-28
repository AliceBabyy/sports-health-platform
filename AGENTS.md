# sports-health-platform 唯一约定

## 一、文档入口与使用规则

`AGENTS.md` 是项目开发规则的唯一入口：先按任务类型查阅对应文档，再实施修改；详细实现内容写入对应文档，不在本文件重复展开。

| 任务 | 开始前阅读 | 修改后维护 |
| --- | --- | --- |
| 任意功能或模块 | `docs/ARCHITECTURE.md` | `README.md`、`docs/ARCHITECTURE.md`、`scripts/schema.sql`、`docs/数据库建表设计.md` |
| AI 功能 | `docs/ARCHITECTURE.md`、`docs/AI_ARCHITECTURE.md`、`docs/AIplan.md` | `docs/AI_ARCHITECTURE.md`；版本进度维护 `docs/AIplan.md`；并同步上述通用文档 |
| 前端页面、样式或交互 | `docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md` | `docs/FRONTEND_GUIDELINES.md`（含移动端适配），并同步上述通用文档 |
| 运动模块 | `docs/ARCHITECTURE.md`、`docs/SPORT_MODULE_GUIDELINES.md`、`docs/数据库建表设计.md` | `docs/SPORT_MODULE_GUIDELINES.md`、`docs/ARCHITECTURE.md`、`docs/数据库建表设计.md`、`scripts/schema.sql`，并同步 `README.md` |
| 状态记录（新增或修改记录项） | `docs/ARCHITECTURE.md`、`docs/STATE_RECORD_GUIDELINES.md`、`docs/数据库建表设计.md` | `docs/STATE_RECORD_GUIDELINES.md`、`docs/ARCHITECTURE.md`、`docs/数据库建表设计.md`、`scripts/schema.sql`、`scripts/migrate_state_record.py`、`docs/API_REFERENCE.md`，并同步 `README.md` |
| 数据库表或字段 | `docs/数据库建表设计.md`、`docs/ARCHITECTURE.md`、`scripts/migrations/README.md` | `docs/数据库建表设计.md`、`scripts/migrations/*.sql`，并维护数据库 `COMMENT` 注释；`scripts/schema.sql` 由部署脚本自动导出，不手工编辑 |
| 任意 HTTP 接口（新增、删除、改字段或改权限） | `docs/API_REFERENCE.md`、`docs/ARCHITECTURE.md` | `docs/API_REFERENCE.md`（同步模块表与计数）；涉及模块职责时同步 `docs/ARCHITECTURE.md` |
| 部署、运维脚本或服务器配置 | `docs/ARCHITECTURE.md` 第 12 节、`README.md` 4.2、`.github/workflows/deploy.yml` | `docs/ARCHITECTURE.md`、`README.md` |

1. `docs/ARCHITECTURE.md` 只记录已实现的系统结构、功能和约束，不记录未实现内容或设计设想。
2. `docs/AIplan.md` 只在 AI 功能发生改动时维护；前端和运动模块分别按对应规范文档维护。
3. 项目根目录只保留 `README.md`、`AGENTS.md` 和代码；所有项目说明文档统一放在 `docs/`。
4. 项目内所有地方都不得放置预览文件、测试文件、设计草稿、设计文档、临时文件等无关冗余文件，尤其是生成的设计稿之类。

## 二、AI 开发契约

1. AI 功能分为模型与运行时、AI 导入、AI Agent、数据问答工具四个逻辑子模块；开发前阅读 `docs/AI_ARCHITECTURE.md`，项目级影响同时核对 `docs/ARCHITECTURE.md`。
2. `docs/AI_ARCHITECTURE.md` 只记录已实现的 AI 架构、功能、工具、接口和开发契约；`docs/AIplan.md` 只记录版本规划、进度和未实现设想。
3. 新增或修改 AI 功能后，必须同步维护 `docs/AI_ARCHITECTURE.md`；涉及版本进度时同步 `docs/AIplan.md`；涉及数据库、前端或运动模块时，分别同步对应文档和代码。
4. 新增 AI 工具必须同时更新工具定义、受控查询/写入逻辑、注册清单、提示词、前端事件（如有变化）和测试。数据查询工具必须只读，不接受模型提供的 `user_id`、SQL、表名或列名；受控写工具须与只读工具分离、边界由代码强制（身份从 `RunnableConfig` 注入、状态由代码固定、日期经代码校验且缺省由代码补齐、动作经 Pydantic 严格校验、复用运动模块统一落库逻辑并做防重复），不依赖提示词约束。
5. AI 导入必须复用运动模块现有的规范化、校验和落库逻辑，不得绕过统一运动契约或新增重复落库路径。
6. 提示词维护契约：
   - 提示词统一以 `.txt` 存放在 `app/ai/prompts/`，不在代码中硬编码大段提示词；新增提示词必须在 `loader.py` 的 `PROMPTS` 注册 ID 与文件映射，只能经 loader 按固定 ID 加载，不接受任意文件路径。
   - 提示词内的 `{变量}` 必须与调用点传入的变量集合完全一致（loader 已强制校验），增删变量时同步修改调用点；提示词列出的工具、能力和数量必须与实际注册一致，不写不存在的工具。
   - 版本号采用「名称.版本」（如 `agent_chat.v4`）；新版本启用、旧版本确认无引用后，必须同时删除其 `.txt` 文件与 `PROMPTS` 映射，删除前全项目搜索确认无调用，不保留死文件。
   - 测试提示词、无引用提示词、废弃提示词要进行清理
   - 提示词变更影响 AI 行为时同步 `docs/AI_ARCHITECTURE.md`，涉及版本进度同步 `docs/AIplan.md`；模型注册表与结构化 schema 的变更，同样确认变量、能力声明与代码一致。
7. 技能开发契约：
   - 平台技能只能 `scope=system`、`kind=code` / `kind=declarative` / `kind=prompt`，普通用户在 `/agent/skills` 只读；管理员可在 `/system/skills` 维护平台技能：代码技能定义由代码注册、只读，名称/描述/分类/斜杠别名/启停可调整；提示词技能与声明式技能可新建、编辑、版本化与删除。用户技能只能 `scope=user`、`kind=prompt`，仅创建者可见，禁止开放代码、SQL、表名或列名。声明式 DSL 只作为平台内部能力维护，不对用户开放创建或编辑。
   - 新增平台声明式数据源、字段或算子时，必须同步更新白名单、DSL 校验、执行器、平台只读展示和测试；任何绕过白名单的执行路径都不得合入。
   - 技能管理页路由为 `/agent/skills`，必须复用登录门禁与用户归属校验；平台技能对普通用户只读，用户技能越权返回 403；用户技能页只提供提示词编辑。管理员内置技能页为 `/system/skills`，统一走 `/api/system/system-skills`，自动受管理员门禁保护；平台提示词技能变更后需重建常驻系统图，保证对所有用户立即生效。
8. 内置知识库源文件契约：
   - 以后每个内置知识库的资料统一放在 `app/ai/knowledge/<kb_key>/` 下，目录名即 `kb_key`，内含 `kb.json` 元数据（`kb_key` / `name` / `description` / `category` / `sort_order`）与任意 Markdown 文档；源文件按知识库分目录维护，不再散落在其他位置。
   - 源库通过 `scripts/sync_knowledge.py --update` 幂等同步（部署流水线会自动执行）；修改资料后需同步更新源文件，并在本地用该脚本或测试验证切块与检索，再提交推送。

## 三、数据库与数据安全

1. 发生数据层改动时，自行查找数据库连接信息，执行必要 SQL，并完成数据库维护。
2. 数据库配置、LLM 密钥及其他保密配置通常位于 `.env`；确有需要时可以自行查找。
3. 新增或修改数据库表、字段时，必须同步新增或更新数据库 `COMMENT` 注释。
4. 冒烟测试或 E2E 测试后清理模拟数据时，必须保留原有数据，避免误删。
5. 逻辑上/system下的数据和功能属于管理员权限，管理员可访问，普通用户不可见。

## 四、运动模块统一规范

1. 新增或修改运动模块时，必须遵守 `docs/SPORT_MODULE_GUIDELINES.md` 的“统一运动契约”。主表、心得表及必备字段、统一接口和周视图（含选中日详情）/运动档案/全部记录/编辑详情五个页面区块是最低要求；可增加模块专属表、字段和接口。数据库细节以 `docs/数据库建表设计.md` 和 `scripts/schema.sql` 为准。
2. 三个运动页统一为「周视图常驻 + 选中日详情」：`date` 为选中日，页面固定展示该日所在 ISO 周（周一~周日）七日条带；点击周内任一天切换 `?date=`，下方日卡片展示该日完整计划/记录；页头周步进 ±7 天并保留当前星期。接口为 `GET /api/{sport}/week?date=`，逐日返回完整计划/记录与 `{plans, records, minutes, kcal}` 汇总（计划只计数，时长与热量只累计 recorded）。新增运动模块必须复用 `app/core/sport_week.py` 与周视图公共渲染，不得只做单日、无周条带，也不得各写一套周窗口。
3. 用户提出新增运动模块时，先阅读 `docs/SPORT_MODULE_GUIDELINES.md` 的“新增运动模块需求确认”。用户未说明的模块专属需求，按清单提出建议并追问；已说明内容不重复询问。计划态和记录态的统一必填项仅为日期，其他必填项须由用户确认；完成确认后才能开发。
4. 运动模块的时间和时长必须统一：
   - 健身、舞蹈表单（包括计划态）提供开始时间、结束时间和时长，三者均可为空；游泳不展示开始/结束时间，只提供「分钟 + 秒」时长，由后端换算为 `duration_s` 落库，分/秒均可为空。
   - 健身、舞蹈的 Excel 模板、JSON 和 AI 导入提供开始时间和结束时间，均可为空；未填写时长时按起止时间推导。游泳模板改为「时长(分) / 时长(秒)」，JSON 接受 `duration_min` / `duration_sec`；旧起止列与旧字段保留兼容，仅用于历史数据与旧文件导入。
   - 列表和详情不按 `status` 隐藏时间或时长；有值显示实际值，无值显示“—”。游泳列表/详情只展示时长，不展示起止时间。游泳 `max_heart_rate` 与 `avg_heart_rate` 同口径，表单、列表、详情、总览及 Excel/JSON/AI 导入必须同步，`/stats` 返回记录态历史最高值。
   - 总览日卡中的计划态时长按 0 计算；心得仅在记录态且有内容时展示。
   - 相关改动必须同步更新表单、导入导出、列表详情和总览，不得只改一处。

## 五、界面与运行要求

1. 删除多余标语、说明文字和次要标签。删除后若界面难以理解，说明布局有问题，应直接重新设计。
2. 每次开发后如需重启服务，完成操作后必须关闭服务，不得保留监听端口。
3. **每次新增、修改或更新页面功能、交互或样式后，必须同步检查并维护手机端布局**：新增按钮/字段/弹窗/列表要在 ≤768px 窄屏下可操作、不互相遮挡、不产生页面级横向溢出；宽表格必须包在 `.table-wrap` 内横向滚动，弹窗宽度按公共规则近全屏，触控控件保持可点高度。移动端复用桌面结构与接口，不另做页面。涉及页面展示的接口或样式改动同样适用，并在交付前完成窄屏验证。

## 六、接口文档契约

1. `docs/API_REFERENCE.md` 是全部 HTTP 接口（页面轨 + API 轨）的唯一清单，人工维护、不自动生成，只记录已实现接口。
2. 任何路由的新增、删除、方法或路径调整、入参或出参变化、权限或返回形态变化，必须在同一次改动内更新 `docs/API_REFERENCE.md` 的对应模块表格与模块索引计数；不得留下文档与代码不一致的条目。
3. 表格固定五列：路由地址（含 HTTP 方法）、传参格式、请求字段、响应字段、简述作用。模块顺序与 `main.py` 注册顺序一致；同一模块内页面接口在前、API 接口在后。
4. 字段名一律使用代码中的原始英文名，不改写、不翻译、不合并；嵌套结构用 `items[]{...}` 表达，可空字段标注“可空”或默认值。
5. 复用度高的响应对象（分页包、训练/游泳/舞蹈记录、身材快照、总览聚合、周期月历、会话等）在第 17 节定义一次，模块表格只引用对象名，不重复展开。
6. 只声明前缀但没有接口的路由（如 `/api/auth`）不登记为接口，在模块表下用一行说明标注“预留”。
7. 本文件只写接口契约，不写业务规则、算法口径和实现细节；业务口径以 `docs/ARCHITECTURE.md` 及各专项文档为准，不得互相复制。
8. 接口统计值（模块接口数、合计）随接口变更同步修正；文档中不得出现“待补充”“TODO”类占位。

## 七、部署与运维契约

1. 生产环境为云主机上的 Docker Compose 三服务：`app`（FastAPI）、`db`（PostgreSQL + pgvector）、`caddy`（HTTPS 与反向代理）。`app` 与 `db` 端口只绑 `127.0.0.1`，公网仅开放 80/443，外部访问统一经 Caddy。
2. 生产库是唯一写入主库。本机 PostgreSQL 16（`127.0.0.1:5432`）里的副本由 `scripts/sync_local_db.ps1` 从生产备份重建，是只读副本，不得在本机执行业务写入，否则下次同步会被生产数据整体覆盖。
3. 数据库结构变更一律写 `scripts/migrations/日期_描述.sql`：幂等 DDL（`IF NOT EXISTS` / `OR REPLACE`）、新表新字段必须带 `COMMENT`，由 `scripts/apply_migrations.sh` 在部署时执行并记入 `.applied_migrations`。不得直接在生产库手工改结构。
4. `scripts/schema.sql` 是 `scripts/dump_schema.ps1` 从生产库导出的结构快照，文件头标注 `[AUTO-GENERATED]`，禁止手工编辑。GitHub Actions 通道不负责回写快照，表结构变更部署后在本机执行 `.\scripts\dump_schema.ps1` 并提交；`deploy_update.ps1` 通道会自动刷新。
5. 部署主通道为 GitHub Actions：`.github/workflows/deploy.yml` 在 push `master` 或手动触发后经 SSH 登录服务器执行「`git reset --hard origin/master` → `docker compose up -d db` → `bash scripts/apply_migrations.sh` → `docker compose up -d --build` → `docker compose exec -T app .venv/bin/python scripts/sync_knowledge.py --update` → 轮询验证 `/login` 200」，失败则中断并输出 app 日志，最后发飞书通知（未配置 webhook 跳过）。仓库 Secrets 只用 `SSH_HOST`、`SSH_USER`、`SSH_KEY` 与可选的 `FEISHU_WEBHOOK`，不得写入仓库或文档。`scripts/deploy_update.ps1` 保留为本地手动/离线通道（打包 → 上传 → 解压 → 迁移 → 重建 → 同步内置知识库 → 验证 → 刷新 `schema.sql`），两条通道都不得跳过迁移直接重启容器。
6. 备份：生产库每日 03:30 由 `scripts/backup_db.sh` 导出到 `/root/backups` 并保留 7 天；本机用 `scripts/pull_backup.ps1` 拉取最新副本，保留 8 份。服务器备份与本地同步的结果均推飞书通知，分别读取服务器本地 `/opt/sh/.feishu_backup_webhook` 与 `/opt/sh/.feishu_sync_webhook`（600 权限、不入库，缺失时静默跳过）。执行破坏性结构变更（改类型、删列）前先手动跑一次备份。
7. 服务器地址、SSH 私钥、数据库口令与 `.env.docker` 不得写入仓库或文档。
8. 每次开发并测试通过后，直接提交并推送至 GitHub。

## 八、饮食模块食物库规范

1. 官方食物库新增任何带品牌的食物时，名称统一使用「品牌-产品名」格式（如 `蒙牛-纯牛奶`、`可口-无糖可乐`、`简爱-0%蔗糖酸奶`），不得只写产品名或把品牌放在括号里；旧名称保留为别名，并补齐拼音/首字母别名与 100 克默认份量。
