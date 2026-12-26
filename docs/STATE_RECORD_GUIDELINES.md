# 状态记录开发规范

本文档记录状态记录模块（`/state-record`、`/api/state-record`）的统一记录项契约与新增记录项流程。系统整体结构见 [ARCHITECTURE.md](ARCHITECTURE.md)，数据库设计见 [数据库建表设计.md](数据库建表设计.md)，页面与样式规范见 [FRONTEND_GUIDELINES.md](FRONTEND_GUIDELINES.md)。

状态记录**不是运动模块**，不适用 [SPORT_MODULE_GUIDELINES.md](SPORT_MODULE_GUIDELINES.md) 的统一运动契约：没有计划态、起止时间、时长、心率、热量，也不提供 Excel / JSON / AI 导入。

## 一、记录项模型

- 一个记录项 = **按天的一条主观状态**：一个可空的评级 + 一段描述（≤255 字，可空）。评级按记录项区分：食欲为 `level`（五档单选键），情绪为 `state`（四象限多选），肌肉疼痛 / 炎症 / 恢复为 `star`（0~5 星级）。
- 每个记录项独立一张表 `state_<type>_record`，主键、日期、描述与时间字段必须同构：

  | 列 | 类型 | 空 | 说明 |
  | --- | --- | --- | --- |
  | `id` | integer | NOT NULL | 主键（各表 identity 各自从 1 开始） |
  | `user_id` | integer | NOT NULL | FK → `users(id)`，`ON DELETE CASCADE` |
  | `date` | date | NOT NULL | 记录日期（同类一天一行） |
  | `star` | smallint | 可空 | 0~5；`0` = 明确最低分，`null` = 未评。仅星级类记录项（肌肉疼痛 / 炎症 / 恢复）有；食欲与情绪表没有此列 |
  | `level` | varchar(16) | 可空 | 食欲五档单选键，见下文，加 CHECK `ck_state_appetite_level`。仅食欲表有；其余表没有此列 |
  | `state` | jsonb | 可空 | 四象限多选键数组，见下文。仅情绪表有；其余表没有此列 |
  | `remark` | varchar(255) | 可空 | 描述 |
  | `created_at` | timestamp | NOT NULL | 默认 `now()` |
  | `updated_at` | timestamp | NOT NULL | 默认 `now()`，ORM `onupdate` 刷新 |

- 约束固定为 `UNIQUE (user_id, date)`（命名 `uq_state_<type>_user_date`），索引固定为 `ix_state_<type>_record_user_id`、`ix_state_<type>_record_user_date_id (user_id, date, id)`。
- 表名、类型键、约束名、索引名与 COMMENT 均以 `<type>` 为唯一变量；类型键使用小写英文 snake_case，上线后**不得改名**（改名必须同时迁移数据、索引、约束与 `type` 映射）。

### 食欲的五档状态字典

- 食欲（`appetite`）不用星级，用 `level`：五档单选，可空，落库为字符串键；键上线后不得改名，中文标签只用于展示。从低到高依次为：

  | 键 | 中文 |
  | --- | --- |
  | `none` | 无食欲 |
  | `low` | 食欲冷淡 |
  | `normal` | 食欲正常 |
  | `slightly_high` | 食欲略高 |
  | `high` | 食欲亢奋 |

- 字典与展示顺序同源在 `models.py`：`APPETITE_LEVELS`（键 → 中文，插入顺序即展示顺序）与 `APPETITE_LEVEL_KEYS`（校验用键元组）。消费方判断等级高低按上述顺序，不得在业务代码里另写中文分支。
- 2026-12-16 迁移：旧 `star` 数据按 `0/1→none`、`2→low`、`3→normal`、`4→slightly_high`、`5→high` 回填后删除 `star` 列（幂等脚本 `scripts/migrations/20261216_state_appetite_level.sql`）。

### 情绪的状态字典（多选字典例外）

- 情绪（`mood`）不用星级，用 `state`：`MOOD_STATES` 字典的键数组，可多选、可空，落库为 JSON 数组；键上线后不得改名，中文标签只用于展示。

  | 键 | 中文 | 含义 |
  | --- | --- | --- |
  | `positive_high` | 积极高唤醒 | 兴奋、愉悦 |
  | `positive_low` | 积极低唤醒 | 放松、冷静 |
  | `negative_high` | 消极高唤醒 | 焦虑、易怒、敏感 |
  | `negative_low` | 消极低唤醒 | 无聊、疲惫、低落 |

- 字典、提示文案与「消极项」判定同源在 `models.py`：`MOOD_STATES`（键 → 短标签）、`MOOD_STATE_HINTS`（键 → 括号内说明）、`MOOD_STATE_KEYS`、`NEGATIVE_MOOD_STATES`、`mood_state_text()`。消费方判断「情绪偏低」只能引用 `NEGATIVE_MOOD_STATES`，不得在业务代码里另写 `["negative_high", "negative_low"]`。
- 只有食欲走 `level`、情绪走 `state`；肌肉疼痛 / 炎症 / 恢复仍走 `star`。新增记录项默认走 `star`，确需字典枚举时按食欲（单选 `level`）或情绪（多选 `state`）的方式显式建模并建独立枚举，不能给一张表同时留多种评级列。

- 只有「按天、单值」的状态才用本模块。同一天多条、需要明细行/时长/多个数值/文件导入的，另建独立模块，不硬塞进状态记录表。

## 二、类型注册的单一事实源

记录项类型只在 `app/modules/state_record/models.py` 注册一次：

1. `TYPE_<NAME>` 常量；
2. `STATE_TYPES` 元组（**顺序即页面当日块、筛选项和默认表单顺序**）；
3. `STATE_TYPE_LABELS` 中文标签；
4. 对应的 `XxxRecord` 模型类；
5. `STATE_MODELS` 映射；
6. 星级类继承 `_StarStateMixin`（自动带 `star`），字典类继承 `_StateRecordMixin` 并自行声明评级列（`AppetiteRecord.level` / `MoodRecord.state`）。

其余位置必须从注册表派生，不得另写一份类型数组：

| 位置 | 派生方式 |
| --- | --- |
| `app/modules/state_record/schemas.py` | `Literal[tuple(STATE_TYPES)]`，新增类型自动接受；`level` 用 `APPETITE_LEVEL_KEYS` 校验，`state` 字段用 `MOOD_STATE_KEYS` 校验 |
| `app/modules/state_record/service.py` | 列表、当日聚合、月历有记录标记、批量删除均遍历 `STATE_TYPES` / `STATE_MODELS`；评级字段由 `_payload_values()` / `to_dict()` 按类型分支 |
| `app/modules/state_record/router_api.py`、`router_pages.py` | 通用路由，不按类型分支；页面把 `state_types` / `state_type_labels` / `mood_states` / `appetite_levels` 注入模板 |
| `app/templates/state_record/index.html` | 筛选项与编辑弹窗选项用 `state_types` 循环；JS 从 `window.STATE_TYPES` / `window.STATE_TYPE_LABELS` / `window.MOOD_STATES` / `window.APPETITE_LEVELS` 读取 |
| `app/modules/agent/tools/definitions.py` | `STATE_TYPE = Literal["all", *STATE_TYPES]`；食欲五档与情绪四象限枚举写进工具说明，供模型理解 `level` / `state` |
| `app/modules/agent/skills/definition.py` | 直接导入 `STATE_TYPES` |
| `app/modules/daily_advice/facts.py`、`app/modules/report/facts.py` | 遍历 `STATE_TYPES` 自动纳入事实快照；食欲按 `level` 统计档位天数，情绪按 `state` 统计状态天数，其余走 `star` 均分 |
| `app/static/js/report.js` | 遍历 `facts.state.types`，不硬编码类型 key；食欲渲染档位天数分布，情绪渲染状态天数分布 |

只允许在以下位置为某个类型补充**展示文案**（不复制类型枚举本身）：`state_record.js` 的 `TYPE_TAG`（标签配色，未登记回退 `tag-gray`）、`BLOCK_PLACEHOLDER`（输入占位，未登记用通用文案）；情绪的四种配色在 `tokens.css` 的 `--mood-*` 与 `base.css` 的 `.mood-*` 固定登记。

## 三、新增记录项标准流程

新增一个状态记录项时，必须一次完成以下清单；缺任何一项都视为未完成：

1. **模型与注册**：在 `models.py` 增加 `TYPE_*`、`STATE_TYPES`、`STATE_TYPE_LABELS`、模型类与 `STATE_MODELS`；在 `models_registry.py` 导入新模型，保证 `Base.metadata.create_all` 建表。
2. **DDL**：在 `scripts/schema.sql` 增加 `state_<type>_record` 建表、两条索引与全部 `COMMENT ON TABLE/COLUMN`；同步更新文件头的变更记录。
3. **迁移**：在 `scripts/migrate_state_record.py` 的 `TABLES` 增加新表（脚本幂等，已有库重跑即可补建），并更新脚本头注释。
4. **数据库文档**：更新 `docs/数据库建表设计.md` 的表清单、关系图、状态记录小节、设计要点、变更记录与全库表数量（业务表 / 含框架表的总数）。
5. **页面**：确认模板筛选项与弹窗选项来自 `state_types`；在 `state_record.js` 只为新类型补 `TYPE_TAG`（可选）与 `BLOCK_PLACEHOLDER`（可选），新增块标题自动取「今日{标签}状况」；星级类走现有五星组件，字典类需补 `renderFormScore` / `scoreHtml` 分支。需要新配色时在 `tokens.css` + `base.css` 增加 `.tag-<type>`。
6. **API 文档**：`docs/API_REFERENCE.md` 第 8 节 `type` 枚举、评级字段说明（`level`/`state`/`star`）、`/daily` 的 records 键、A.7 标签列表同步；**不新增接口、不改路由前缀、不改分页包**。
7. **AI 与派生消费**：确认 `get_state_records` 枚举、声明式技能类型、每日建议 `state` 块、报告 `facts.state.types` 与报告事实面板均已自动覆盖；若新项要参与每日建议硬约束或报告专属指标，必须显式修改 `hard_limits` / `_state_facts` 并补测试，不能只靠提示词或“自动遍历”。
8. **提示词**：提示词不得写死记录项数量或枚举；当前 `daily_advice.v7` 按类型区分评级（食欲 `level` 五档、情绪 `state` 四象限多选、肌肉疼痛 / 炎症 / 恢复 `star`），并允许从疼痛备注识别部位做训练避让。若确需让模型对新项做特殊判断，按 `AGENTS.md` 二.6 升级提示词版本并删除旧版本文件与映射。
9. **测试**：更新 `tests/test_state_record.py` 的类型全集断言、空日聚合键集合、CRUD/唯一/批量删除覆盖；更新 `tests/test_agent_tools.py` 的 `per_type` 断言；必要时补新项 roundtrip 测试。至少运行 `pytest tests/test_state_record.py tests/test_agent_tools.py -q`。
10. **文档与自检**：更新 `README.md`、`docs/ARCHITECTURE.md`、`docs/FRONTEND_GUIDELINES.md`；全局搜索 `四类|四表|三类|三表` 确认无残留（历史变更记录除外）；确认七个通用接口仍全部可用（列表、`/daily`、`/calendar`、新建、编辑、单条删除、`/batch-delete`）。

## 四、输入与接口契约

- `level`：仅食欲可传，`APPETITE_LEVEL_KEYS` 之一或 `null`（`none` 无食欲 / `low` 食欲冷淡 / `normal` 食欲正常 / `slightly_high` 食欲略高 / `high` 食欲亢奋）；非法键 422；食欲传 `star` 直接 422，非食欲类型传 `level` 直接 422。返回体同时给 `level`（键）与 `level_label`（中文），未评或非食欲时两字段为 `null`。
- `star`：`0~5` 整数或 `null`；`0` 是明确最低分，不得被当成未评；`null` 前端显示 `—`；越界（`<0` 或 `>5`）由 Pydantic 拒绝。方向语义按记录项定义：恢复越高越好；肌肉疼痛 / 炎症越高表示越明显（炎症 0 = 没有炎症）。新增记录项时必须在每日建议提示词与消费文档里写明方向，不能只靠字段名推断。`star` 仅用于肌肉疼痛 / 炎症 / 恢复；食欲或情绪传 `star` 直接 422。
- `state`：仅情绪可传，`MOOD_STATE_KEYS` 的键数组，可多选、可空；重复键按首次出现去重，空数组与 `null` 同义落库为 `NULL`；非法键 422；非情绪类型传 `state` 直接 422。返回体同时给 `state`（键）与 `state_labels`（中文全文），非情绪类型两者为 `[]`。
- `remark`：≤255 字，可空；前端提交前 `trim()`，空串按 `null` 落库。
- `date`：必填 `YYYY-MM-DD`；同用户同类型同一天只允许一行，重复新建返回 `409`，编辑撞日同样 `409`。
- 编辑按路径 `record_id` + body 的 `type` 定位表；类型决定落哪张表，页面编辑时类型不可改（改类型 = 删除后重建）。
- 删除单条必须带 `?type=`；批量删除 `items[]{id, type}` 每条自带类型（跨表 id 会重复，不能只按 id 删）。
- 不设软删除、不设导入导出；新增记录项复用现有 7 个 API，不新增 `/api/state-record/<type>` 之类的前缀。

## 五、页面契约

- 页面自上而下三张卡片：月历 → 当日状态 → 全部记录；`three-row-stack` 纵向堆叠，内容随卡片宽度铺满。
- 手机端记录主页（2026-12-21，2026-12-24 更新）：`/state-record` 在手机请求且未带 `panel` / `records` 时渲染 `mobile/state_record/home.html`，展示状态记录同款月历（复用 `state_record.css` 与 `cal-card` / `calTitle` / `calGrid` 结构，含阶段圆点、记录圆点与周期图例），不显示本月概览；下方用 `.sport-shortcuts` 分栏图标入口跳转状态记录与生理周期；点日期进入 `/state-record?panel=daily&date=YYYY-MM-DD`，桌面仍为原单页并忽略 `date`。手机填写页仅展示「身体感受」组下的炎症、恢复（`state_record.js::detailTypes()` 仅手机过滤 `appetite/mood/myalgia`）；食欲改在饮食页 `#dietAppetiteBtn`、心情改在首页 `#homeMoodBtn`、肌肉疼痛改在健身训练页 `#trainingPainBtn`，均通过 `mobile/js/quick-state.js` 底部抽屉快捷弹窗按选中日期读写同一 `/api/state-record` 接口与字段；桌面端仍展示全部五类。三类快捷入口在「当天无记录且未点开过」时显示与「每日建议」文字同色系（`--m-accent-deep`）的小圆点（`state_quick_view` 按天记录点开动作，`POST /api/state-record/quick-viewed` 幂等写入，点开后无论是否保存都不再提示）。月历圆点、全部记录（`?records=1` 从「我的」进入）、筛选与归档弹窗仍覆盖五类。月历接口每天返回 `record_types`，`summary{record_days, record_count, type_counts, period_days}` 保留供兼容调用。
- 「当日状态」按 `STATE_TYPES` 顺序渲染全部记录项：桌面两列网格、每行 2 个记录项，760px 以下单列；星级块内联五星 + 「0」最低分按钮，食欲块为五档单选 chip（再次点击已选项取消，回到未评），情绪块为 2×2 四象限 chip 多选；每块下方为自适应高度描述框，**不设「保存」按钮**——输入停顿 800ms 自动落库，点星级/「0」/chip 即时落库，块标题右侧只在保存中（超过 300ms 才显示）、成功（「已保存」，1.6s 后自动消失）、失败（红色「保存失败，点此重试」）时出现极小状态提示。切日期、翻月、失焦、关闭页面或切到后台前，会把尚未落库的输入立即补存。保存成功后只回写本块（`state.daily`、删除按钮、月历圆点）并静默刷新列表，**不得重绘「当日状态」**，否则会清空其他块未保存的输入。有记录时块内可删除；不弹新增表单，只有列表行内「编辑」才走表单弹窗。
- 编辑弹窗的评级区随 `type` 切换：星级类显示五星 + 「0」；食欲显示五档单选 chip + 「单选，可空，再次点击取消」；情绪显示四象限 chip 多选 + 「可多选，可空」，不再出现星级。编辑已有记录时类型不可改。
- 列表评级列标题为「状态 / 程度」：食欲渲染五档中文标签，情绪渲染状态短标签（最多四个，允许换行，`title` 为括号内说明），其余类型渲染星级；详情弹窗对食欲展示「食欲状况」+ 中文档位，情绪展示「情绪状态」全称标签，其余展示「星级」。
- 月历「有记录」标记覆盖所有类型（任一项有记录即标记）；阶段配色与周期推算逻辑不随新增记录项改变，非女性账号或无周期记录时阶段置空；三档归并为经期 / 卵泡期·排卵期 / 黄体期，阶段中文名与周期模块 `PHASE_LABELS` 保持一致；月历接口返回 `cycle_enabled`（仅女性 true），页头周期措辞与阶段图例按它显示，非女性整块隐藏。
- 类型标签最低要求：食欲橙 / 肌肉疼痛灰 / 炎症红 / 情绪紫 / 恢复蓝；情绪四象限另有专属色（积极高橙、积极低青绿、消极高红、消极低蓝灰），未配专属色时回退灰色，但仍应有可读的中文标签。
- 详情复用 `base.html` 的 `#modalDetail`；列表列固定为日期 / 类型 / 状态·程度 / 描述 / 操作。

## 六、变更记录

- 2026-11-11：状态记录模块建立（食欲 / 肌肉疼痛 / 炎症），按天记录、跨表合并分页、月历阶段归并。
- 2026-11-13：新增情绪（`mood`）记录项，并补详情/批量删除。
- 2026-11-26：新增恢复（`recovery`）记录项；类型注册、前端类型数组与服务端 `state_types` 统一为单一事实源；`daily_advice` 提示词升级 `v3`，状态字段说明改为类型无关，后续新增记录项无需再改提示词。
- 2026-11-27：`daily_advice` 提示词升级 `v4`，允许从疼痛备注与健康档案识别部位做“哪疼就不练哪”的避让，并生成最近一次健身播报与个性化提示；当前记录项仍由 `state_types` 统一驱动。
- 2026-12-02：`daily_advice` 提示词升级 `v5`（删除 v4），判断顺序改为硬约束 → 计划优先 → 是否训练日 → 类型与单次安排 → 状态微调；状态块仍按类型无关方式描述，本次未新增记录项。
- 2026-12-05：当日状态改为自动保存（输入防抖 800ms、星级即时、切日/翻月/失焦/离页补存），移除每块「保存」按钮，改为块内极小状态提示；保存成功后只回写本块、不再重绘当日块，修复「保存一个记录项会把其他未保存的输入清空」的问题。
- 2026-12-09：情绪记录由 `star` 改为 `state`（四象限多选：积极高唤醒 / 积极低唤醒 / 消极高唤醒 / 消极低唤醒），其余四项仍为星级；当日块、编辑弹窗、列表、详情、报告事实面板、每日建议硬约束与 `get_state_records` 工具全部同步；`daily_advice` 提示词升级 `v6`（删除 v5）；旧情绪数据按星级与备注一次性回填（规则见 `scripts/migrate_state_record.py` 头部）。
- 2026-12-16：食欲记录不再采用星级，改为 `level` 五档单选（`none` 无食欲 / `low` 食欲冷淡 / `normal` 食欲正常 / `slightly_high` 食欲略高 / `high` 食欲亢奋，可空）；迁移 `scripts/migrations/20261216_state_appetite_level.sql` 回填旧星级并删除 `star` 列；当日块、编辑弹窗、列表、详情、用户详情页、报告事实面板、每日建议事实块与 `get_state_records` 工具同步；`daily_advice` 提示词升级 `v7`（删除 v6）。
- 2026-12-21：手机端新增记录主页（状态记录同款月历 + 状态/周期分栏入口），`?panel=daily&date=` 进入原填写页并重排为「饮食与情绪」「身体感受」两组；月历接口补充每日 `record_types` 与 `summary`，未新增路由或数据表。同日精修移除记录主页本月概览并复用状态记录月历与样式，状态填写页页头移除生理周期跳转入口。
- 2026-12-24：手机端状态入口迁移——新增共享快捷弹窗 `mobile/js/quick-state.js`，食欲在饮食页、心情在首页、肌肉疼痛在健身训练页按选中日期填写并回显；手机填写页仅保留炎症与恢复，桌面端五类不变；月历、全部记录、筛选、归档弹窗与接口字段均不变。同日补充：`GET /api/state-record` 新增可选 `exclude`（逗号分隔类型白名单），手机端所有列表请求自动带 `exclude=appetite,mood,myalgia`，筛选 chips、记录类型下拉与分组仅剩炎症/恢复；桌面端仍返回五类。
- 2026-12-26：手机端三个快捷入口（首页 #homeMoodBtn、饮食页 #dietAppetiteBtn、健身训练页 #trainingPainBtn）增加「当天未填且未点开过」提示（后改为与「每日建议」文字同色系 `--m-accent-deep` 的 10px 小圆点，不再使用红色感叹号）：新增 `state_quick_view` 表（`user_id/type/date` 唯一，只记录点开动作，不存业务内容）与幂等接口 `POST /api/state-record/quick-viewed`；服务端 `quick_prompts` 按「当天已有对应记录或已有查看行」判定不提示，模板注入 `quick_state_prompts`。点开弹窗立即清除提示并上报（不依赖是否保存）；已有当天记录或已点开过均不显示；健身页切换日期时按钮 `data-date` 同步更新且仅选中今天时按当天标记提示。同日补充：快捷弹窗顶部新增主题色引导小字（`记录一下今天的心情吧~ / 记录一下今天的食欲吧~ / 记录一下今天的肌肉疼痛状况吧~`），原日期文字改为点击唤起原生日期选择器的日期胶囊（无前一天/后一天按钮）；切换日期后重新读取该日记录并按其 `id` 更新或新建，切回今天时同步清除入口小圆点。
