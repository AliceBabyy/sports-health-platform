# 体序 BODY ALMANAC · 接口文档

> 本文件是项目全部 HTTP 接口的唯一清单，面向人阅读、人工维护。
> 只记录已实现的接口：方法、路由、传参格式、请求字段、响应字段、作用。
> 维护规则写在根目录 `AGENTS.md` 第六节；业务口径与模块职责不在此重复，见 `docs/ARCHITECTURE.md`。
## 1. 通用约定

### 1.1 两条轨道

| 轨道 | 路由文件 | 前缀 | 返回 | 未登录 |
| --- | --- | --- | --- | --- |
| 页面轨 | `app/modules/*/router_pages.py` | `/xxx` | Jinja2 HTML | 303 → `/login` |
| API 轨 | `app/modules/*/router_api.py` | `/api/xxx` | JSON | 401 `{code:"UNAUTHORIZED", error:"未登录或会话已过期"}` |

> 文件模块（`app/modules/file/router_api.py`，前缀 `/file`）与 API 轨同口径：未登录 401、错误体 `{code, error}`、按登录用户隔离，返回图片字节流或 JSON。

### 1.2 公共约定

| 项 | 约定 |
| --- | --- |
| 认证 | 除 `/login`、`/register`、`/logout`、`/` 外，全部接口需登录；所有业务查询按登录用户过滤，请求体不接受 `user_id` |
| 权限 | `/system` 与 `/api/system` 前缀（含其下全部页面与接口）仅 `管理员` 可访问：未登录页面 303 → `/login`、API 401；已登录非管理员页面渲染 403 错误页、API 返回 403 `{code:"FORBIDDEN", error}`；其余接口登录即可 |
| 错误体 | 业务错误 `{code, error}`；参数校验失败固定 422 `{code:"VALIDATION_ERROR", error:"请求参数无效"}` |
| 分页 | 统一 `{list, total, page, page_size, pages}`；`page ≥ 1`，`page_size` 取 1~100，默认 10 |
| 日期 | `YYYY-MM-DD`；月份参数 `YYYY-MM` |
| 时间 | ISO datetime，如 `2026-11-04T19:00:00` |
| 单位 | 时长存秒 `duration_s`，距离存米 `distance_m`，重量存 kg；界面展示时换算。游泳页按「分钟 + 秒」录入，由后端换算 `duration_s` |
| 两态 | 健身/游泳/舞蹈统一 `status`：`planned`（计划）/ `recorded`（记录）；统计只计 `recorded` |
| 归属 | 三运动与状态记录按主表 id 定位，一日可多条；身材 4 表按 `(user_id, record_date)` 唯一 |
| 文件 | xlsx 导入上限 20MB；AI 导入图片最多 3 张、单张 ≤ 2MB，仅 JPG/PNG/WebP；统一文件接口 `/file/upload` 单张 ≤ 5MB，仅 JPG/PNG/WebP，服务端统一转 WebP（原图最长边 ≤1600、缩略图 ≤480）并剥离 EXIF |
| 派生值 | BMI、配速、划频、趋势、周期阶段、经期/周期长度均实时计算，不落库 |

### 1.3 模块索引

| 模块 | 路由前缀 | 页面接口 | API 接口 | 合计 |
| --- | --- | --- | --- | --- |
| 全局与入口 | `/` | 1 | 0 | 1 |
| 认证 auth | `/login`、`/register`、`/logout` | 5 | 0 | 5 |
| 身材数据 body | `/body`、`/api/body-metrics` | 2 | 10 | 12 |
| 健身训练 training | `/training`、`/api/training` | 1 | 16 | 17 |
| 游泳 swim | `/swim`、`/api/swim-records` | 1 | 14 | 15 |
| 舞蹈 dance | `/dance`、`/api/dance-records` | 1 | 14 | 15 |
| 生理周期 cycle | `/cycle`、`/api/cycle` | 1 | 10 | 11 |
| 状态记录 state_record | `/state-record`、`/api/state-record` | 1 | 8 | 9 |
| 随记 notes | `/notes`、`/api/notes` | 1 | 8 | 9 |
| 个人信息 profile | `/profile`、`/api/profile` | 3 | 11 | 14 |
| 总览 overview | `/overview`、`/api/overview` | 1 | 2 | 3 |
| 电子教练 electronic_trainer | `/api/electronic-trainer` | 0 | 2 | 2 |
| AI 助手 agent | `/agent`、`/api/agent` | 3 | 31 | 34 |
| AI 运动报告 report | `/reports`、`/api/reports` | 1 | 4 | 5 |
| 每日训练建议 daily_advice | `/api/daily-advice` | 0 | 2 | 3 |
| 系统管理 system | `/system/users-management`、`/system/scheduler`、`/system/personas`、`/system/skills`、`/system/ai`、`/system/training-library`、`/system/diet`、`/system/dictionaries`、`/api/system/users-management`、`/api/system/scheduler`、`/api/system/system-personas`、`/api/system/system-skills`、`/api/system/ai-config`、`/api/system/training-library`、`/api/system/diet`、`/api/system/dictionaries` | 9 | 59 | 68 |
| 内置知识库 knowledge | `/system/knowledge`、`/api/knowledge` | 1 | 14 | 15 |
| 健身动作库 training_library | `/training-library`、`/api/training-library`、`/media/exercises` | 1 | 6 | 7 |
| 饮食管理 diet | `/diet`、`/diet/report`、`/api/diet` | 2 | 28 | 30 |
| 文件 file | `/file` | 0 | 4 | 4 |
| **合计** | — | **34** | **243** | **277** |

> `/manifest.webmanifest` 与 `/sw.js` 是应用级资源路由（登记在第 2 节），不归属任何业务模块，不计入上表统计。

## 2. 全局与认证

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /` | 无 | 无 | 303 跳转 | 已登录跳 `/body`，未登录跳 `/login` |
| `GET /login` | 无 | 无 | HTML 页面 / 303 | 登录页；会话有效时直接 303 → `/body` |
| `POST /login` | Form | `username`、`password` | 303 → `/body`；失败返回 HTML 登录页（含 `error`、回显 `username`） | 校验账号密码并写入会话 |
| `GET /register` | 无 | 无 | HTML 页面 / 303 | 注册页；会话有效时 303 → `/body` |
| `POST /register` | Form | `username`（3~32）、`password`（≥6）、`display_name`、`gender`（`男`/`女`/空）、`age`（空或 1~120）、`restore_account`（bool） | 303 → `/body`（新建）或 `/profile`（恢复停用账号）；失败返回 HTML（含 `error`） | 注册；勾选恢复且原密码正确时复用原账号并登录 |
| `GET /logout` | 无 | 无 | 303 → `/login` | 清空会话并登出 |
| `GET /manifest.webmanifest` | 无 | 无 | `application/manifest+json` | PWA 清单：名称、图标、`start_url`、`display=standalone`、主题色 |
| `GET /sw.js` | 无 | 无 | `application/javascript`（带 `Service-Worker-Allowed: /`） | PWA Service Worker，仅缓存 `/static/` 下 GET 资源，不缓存 HTML 与接口 |

> `app/modules/auth/router_api.py` 仅声明 `/api/auth` 前缀，当前没有任何接口，属预留。

## 3. 身材数据 body

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /body` | Query | `records`（可选；手机端为 `1` 时仅显示全部记录归档） | HTML 页面 | 身材页：最新快照、达成成就、初始趋势；桌面端忽略 `records` |
| `GET /body/analysis` | 无 | 无 | HTML 页面 / 303 | 手机端「数据分析」子页：趋势折线（绝对读数 / 相对变化率）、身材维度、达成成就；桌面请求 303 → `/body` |
| `GET /api/body-metrics` | Query | `page`、`page_size`、`group`（可空；`basic`/`girth`） | `{list:[{record_date, values{指标key: 数值}}], total, page, page_size, pages}` | 记录分页列表：不传 `group` 按日期合并 4 组；传 `basic`/`girth` 只返回该组所属表的记录，日期倒序 |
| `GET /api/body-metrics/template` | 无 | 无 | xlsx 文件流（`body_import_template.xlsx`） | 下载导入模板（基础记录/维度记录两 Sheet + 填写说明） |
| `POST /api/body-metrics/import` | Multipart | `file`（.xlsx，≤20MB） | `{ok, imported, failed[]{sheet,row,column,reason}}` | 导入 Excel；同日同组覆盖，留空列沿用该字段最近非空值 |
| `GET /api/body-metrics/export` | 无 | 无 | xlsx 文件流（`身材数据_YYYY-MM-DD.xlsx`） | 导出全部基础记录与维度记录，表头与导入模板一致 |
| `POST /api/body-metrics/{group}` | 路径参数 + JSON | 路径 `group`（`basic`/`goal`/`girth`/`target`）；体 `record_date`、`values{指标key: 数值}`（至少 1 项） | `{ok, group, record_date}` | 按组添加或覆盖；新日期未填字段继承最近非空值 |
| `PUT /api/body-metrics/{group}/{record_date}` | 路径参数 + JSON | 路径 `group`（仅 `basic`/`girth`）、`record_date`；体 `values` | `{ok, group, record_date}` | 单条更新，仅覆盖提交字段；该日无记录 404 |
| `DELETE /api/body-metrics` | Query | `record_date`（必填） | `{ok, deleted}` | 删除某日 4 组全部记录，`deleted` 为删除行数 |
| `DELETE /api/body-metrics/{group}/{record_date}` | 路径参数 | 路径 `group`（仅 `basic`/`girth`）、`record_date` | `{ok, group, record_date, deleted}` | 删除某日单个分组记录（基础/围度拆分视图按行删除）；该日该组无记录 404 |
| `GET /api/body-metrics/latest` | 无 | 无 | 身材快照（A.8） | 各维度最新值、较上次差值与 BMI |
| `GET /api/body-metrics/trend` | Query | `metric`（默认 `weight`；可选 `weight`/`body_fat`/`arm`/`chest`/`waist`/`hip`/`thigh`/`calf`）、`range`（默认 `month`；可选 `d30`/`month`/`d45`/`half_year`/`year`）、`anchor`（可空，窗口末日 `YYYY-MM-DD`，缺省今天，不得晚于今天） | `{range, anchor, label, prev_anchor, next_anchor, points:[{date, value 或 null}]}` | 趋势序列；`label` 为窗口文案，`prev_anchor`/`next_anchor` 为前后区间末日（`next_anchor` 为 `null` 表示已是最新），窗口内无记录为 `null`，前端断线 |

### 3.1 分组与字段

| `group` | 含义 | 允许的 `values` 字段 |
| --- | --- | --- |
| `basic` | 身体基础 | `height`（cm）、`weight`（kg）、`body_fat`（%） |
| `goal` | 期望指标 | `target_weight`（kg）、`target_body_fat`（%） |
| `girth` | 围度 | `neck`、`shoulder_width`、`arm`、`chest`、`waist`、`hip`、`thigh`、`calf`（cm） |
| `target` | 目标围度 | `target_arm`、`target_chest`、`target_waist`、`target_hip`、`target_thigh`、`target_calf`（cm） |

> 身高、颈围、肩宽与目标值不参与趋势；`metric` 传其他值返回 400。

## 4. 健身训练 training

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /training` | Query | `date`（可选，默认今天，作为选中日）、`records`（可选；手机端为 `1` 时仅显示全部记录归档） | HTML 页面 | 健身页：周视图常驻在上，下方为选中日详情（含健身档案）；桌面端忽略 `records` |
| `GET /api/training/daily` | Query | `date`（必填） | `{date, list:[训练对象]}` | 某日全部计划与记录，按 id 升序 |
| `GET /api/training/week` | Query | `date`（必填，锚点日） | 周视图包（A.25），`days[].list` 为训练对象（A.4） | 锚点日所在 ISO 周（周一~周日）七日逐日计划与记录，含日/周汇总 |
| `POST /api/training` | JSON | `date`、`status`（`planned`/`recorded`，默认 `planned`）、`items[]{exercise_name(必填)、groups[]{weight_kg、sets(1~99)、reps(≤32)}（最多 20 行，三项全空的行忽略）、remark(≤255，动作备注)}`（至少 1 条动作；兼容旧平铺写法：未传 `groups` 时动作上的 `weight_kg`/`sets`/`reps` 折叠为一行负荷；禁止额外字段）、`remark`（≤255）、`warm_up`（≤255，热身动作）、`start_time`、`end_time`、`duration_s`（0~86400）、`avg_heart_rate`（1~300）、`max_heart_rate`（1~300）、`calories`（≥0） | 训练对象（A.4） | 新建计划或记录，一日可多条；旧动作字段 `body_part` / `target_weight_kg` 已删除，传入返回 422 |
| `POST /api/training/batch-delete` | JSON | `ids[]`（1~200） | `{deleted:[int], skipped:[int]}` | 批量删除计划/记录 |
| `GET /api/training/template` | 无 | 无 | xlsx 文件流（`training_plan_import_template.xlsx`） | 下载导入模板（每行一个动作，含「动作备注」「热身动作」列 + 填写说明） |
| `POST /api/training/import` | Multipart | `file`（.xlsx，≤20MB） | 批量导入结果（A.13，健身版） | 按（日期, 训练组编号）合并为记录，统一 `recorded`；备注与热身动作取组内首个非空值；组内相邻且同名的动作行合并为一个动作的多行 `groups`，动作备注取首个非空值；失败行不阻断 |
| `POST /api/training/import-json` | JSON | `plans[]{date、start_time、end_time、remark、warm_up、avg_heart_rate、max_heart_rate、calories、items[]{exercise_name、groups[]{weight_kg、sets、reps}、remark}}`（`items[]` 同新建，兼容旧平铺写法；1~200 个计划，每个至少 1 动作） | 批量导入结果（A.13，健身版） | JSON 导入，逐计划校验后落 `recorded`；失败计划跳过 |
| `POST /api/training/ai-import` | Multipart | `prompt`（≤2000 字）、`images[]`（可选，≤3 张） | AI 导入结果（A.12，健身版） | 文字/图片识别为结构化计划（含热身动作、动作备注与多行 `groups` 负荷）并落库，复用 JSON 导入的校验与写入 |
| `POST /api/training/{record_id}/copy-to-today` | 路径参数 | 路径 `record_id` | `{plan: 训练对象}` | 一键复用历史计划/记录，在今日新建 `planned` 计划（保留整条备注、热身动作、每个动作备注与多行负荷） |
| `PUT /api/training/{record_id}` | 路径参数 + JSON | 路径 `record_id`；体 `date`、`status`（可选，`planned`/`recorded`；训练模式按计划完成时传 `recorded` 随编辑一并转记录态，已记录不可改回 `planned`）、`items[]`（含 `groups[]` 多行负荷与 `remark` 动作备注，兼容旧平铺写法）、`remark`、`warm_up`、`start_time`、`end_time`、`duration_s`、`avg_heart_rate`、`max_heart_rate`、`calories` | 训练对象（A.4） | 编辑计划/记录：改日期、动作与多行负荷、整条备注、热身动作、起止与时长；可选 `status` 更新状态（`recorded→planned` 400） |
| `DELETE /api/training/{record_id}` | 路径参数 | 路径 `record_id` | `{ok}` | 删除计划/记录（级联删动作与心得）；不存在 404 |
| `POST /api/training/{record_id}/complete` | 路径参数 | 路径 `record_id` | `{plan: 训练对象}` | 一键完成训练：`planned` → `recorded` 并写 `end_time`；已是记录 400 |
| `GET /api/training/{record_id}/note` | 路径参数 | 路径 `record_id` | `{note: {id, rating, best_movement, notes, next_steps} 或 null}` | 读取练后心得 |
| `PUT /api/training/{record_id}/note` | 路径参数 + JSON | 路径 `record_id`；体 `rating`（1~5）、`best_movement`（≤128）、`notes`、`next_steps` | `{note}` | 写心得（1:1 upsert）；仅 `recorded` 可写 |
| `GET /api/training` | Query | `page`、`page_size` | 分页包（A.1），`list` 为训练对象（A.4） | 全部计划与记录，日期与 id 倒序 |
| `GET /api/training/stats` | 无 | 无 | `{week_count, week_duration_s, month_count, month_duration_s}` | 健身档案：本周/本月记录态次数与时长 |

> 时长口径：手填 `duration_s` 优先；未填且起止时间齐备时按结束 − 开始推导。
> 新建记录态未给结束时间时，手动新建取当前时刻；Excel/JSON/AI 导入留空。

## 5. 游泳 swim

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /swim` | Query | `date`（可选，默认今天，作为选中日）、`records`（可选；手机端为 `1` 时仅显示全部记录归档） | HTML 页面 | 游泳页：周视图常驻在上，下方为选中日详情（计划 + 记录两态）；桌面端忽略 `records` |
| `GET /api/swim-records` | Query | `page`、`page_size` | 分页包（A.1），`list` 为游泳对象（A.5） | 全部记录分页，日期与 id 倒序 |
| `GET /api/swim-records/daily` | Query | `date`（必填） | `{date, list:[游泳对象]}` | 某日全部计划与记录 |
| `GET /api/swim-records/week` | Query | `date`（必填，锚点日） | 周视图包（A.25），`days[].list` 为游泳对象（A.5） | 锚点日所在 ISO 周七日逐日计划与记录，含日/周汇总 |
| `GET /api/swim-records/template` | 无 | 无 | xlsx 文件流（`swim_import_template.xlsx`） | 下载导入模板 |
| `POST /api/swim-records/import` | Multipart | `file`（.xlsx，≤20MB；列含 `练习计划`，可换行） | 批量导入结果（A.13，游泳版） | 每条有效行新建 `recorded` 记录；失败行不阻断 |
| `POST /api/swim-records/import-json` | JSON | `records[]{date、distance_m(必填)、duration_min、duration_sec（0~59）、main_stroke（中文或 key）、avg_heart_rate、max_heart_rate、total_strokes、laps、avg_stroke_rate、calories、remark、practice_plan；start_time、end_time 兼容旧文件}`（≤500 条） | 批量导入结果（A.13，游泳版） | JSON 导入，统一 `recorded`；分/秒落库换算为 `duration_s` |
| `POST /api/swim-records/ai-import` | Multipart | `prompt`（≤2000 字）、`images[]`（可选，≤3 张） | AI 导入结果（A.12，游泳版） | 文字/图片识别并落库，复用 JSON 导入校验 |
| `POST /api/swim-records` | JSON | `date`、`status`（默认 `recorded`）、`distance_m`、`duration_min`（0~1440，整数）、`duration_sec`（0~59，整数）、`duration_s`（兼容直接传秒）、`main_stroke`、`remark`（≤255）、`practice_plan`（≤2000，可换行）、`avg_heart_rate`（1~300）、`max_heart_rate`（1~300）、`total_strokes`（≥0）、`laps`（≥0）、`calories`、`avg_stroke_rate`（0~200）；`start_time`、`end_time` 兼容保留 | 游泳对象（A.5） | 新建泳池记录/计划；`duration_min`/`duration_sec` 由后端换算 `duration_s` |
| `POST /api/swim-records/batch-delete` | JSON | `ids[]`（1~200） | `{deleted:[int], skipped:[int]}` | 批量删除 |
| `PUT /api/swim-records/{record_id}` | 路径参数 + JSON | 路径 `record_id`；体同新建字段 | 游泳对象（A.5） | 编辑；已记录不能改回计划；不存在 404 |
| `DELETE /api/swim-records/{record_id}` | 路径参数 | 路径 `record_id` | `{ok}` | 删除单条；不存在 404 |
| `GET /api/swim-records/{record_id}/note` | 路径参数 | 路径 `record_id` | `{note: {id, rating, stroke_insight, notes} 或 null}` | 读取练后心得 |
| `PUT /api/swim-records/{record_id}/note` | 路径参数 + JSON | 路径 `record_id`；体 `rating`（1~5）、`stroke_insight`、`notes` | `{note}` | 写心得（1:1 upsert），仅 `recorded` 可写 |
| `GET /api/swim-records/stats` | 无 | 无 | `{count, total_distance_m, total_duration_s, avg_pace, avg_heart_rate, max_heart_rate, stroke_count{}, fastest_pace, slowest_pace, top_stroke, top_stroke_label, latest{date,distance_m,duration_s,pace,main_stroke,main_stroke_label,avg_stroke_rate} 或 null}` | 游泳档案，仅统计 `recorded`；`max_heart_rate` 为历史记录最高值 |

> 校验：`recorded` 需距离 + 时长（`duration_min`/`duration_sec` 合计 >0，或直接传 `duration_s`）；`planned` 需目标距离；结束时间必须晚于开始时间；主泳姿限 `freestyle`/`breaststroke`/`backstroke`/`butterfly`/`mixed`；`avg_heart_rate` / `max_heart_rate` 均为 1~300 的整数，可空。`practice_plan` 为练习计划长文本（≤2000 字，可换行），与 `remark` 独立，计划/记录两态均可填，不参与配速/时长统计。

## 6. 舞蹈 dance

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /dance` | Query | `date`（可选，默认今天，作为选中日）、`records`（可选；手机端为 `1` 时仅显示全部记录归档） | HTML 页面 | 舞蹈页：周视图常驻在上，下方为选中日详情（计划 + 记录两态）；桌面端忽略 `records` |
| `GET /api/dance-records` | Query | `page`、`page_size`、`dance_type`（可选筛选） | 分页包（A.1），`list` 为舞蹈对象（A.6） | 全部记录分页，可按舞种筛选 |
| `GET /api/dance-records/daily` | Query | `date`（必填） | `{date, list:[舞蹈对象]}` | 某日全部计划与记录 |
| `GET /api/dance-records/week` | Query | `date`（必填，锚点日） | 周视图包（A.25），`days[].list` 为舞蹈对象（A.6） | 锚点日所在 ISO 周七日逐日计划与记录，含日/周汇总 |
| `GET /api/dance-records/template` | 无 | 无 | xlsx 文件流（`dance_record_import_template.xlsx`） | 下载导入模板 |
| `POST /api/dance-records/import` | Multipart | `file`（.xlsx，≤20MB） | 批量导入结果（A.13，舞蹈版） | 每行新建一条 `recorded` 记录；失败行不阻断 |
| `POST /api/dance-records/import-json` | JSON | `records[]{date、start_time、end_time、dance_type、stars(1~5)、teacher、style、duration_s、avg_heart_rate、max_heart_rate、calories、remark}`（≤500 条） | 批量导入结果（A.13，舞蹈版） | JSON 导入，统一 `recorded` |
| `POST /api/dance-records/ai-import` | Multipart | `prompt`（≤2000 字）、`images[]`（可选，≤3 张） | AI 导入结果（A.12，舞蹈版） | 文字/图片识别并落库，复用 JSON 导入校验 |
| `POST /api/dance-records` | JSON | `date`、`start_time`、`end_time`、`status`（默认 `recorded`）、`dance_type`（1~32，必填）、`stars`（1~5，必填）、`teacher`（≤64）、`remark`（≤255）、`style`（≤64）、`duration_s`、`avg_heart_rate`（1~300）、`max_heart_rate`（1~300）、`calories` | 舞蹈对象（A.6） | 新建课程计划/记录 |
| `POST /api/dance-records/batch-delete` | JSON | `ids[]`（1~200） | `{deleted:[int], skipped:[int]}` | 批量删除 |
| `PUT /api/dance-records/{record_id}` | 路径参数 + JSON | 路径 `record_id`；体同新建字段 | 舞蹈对象（A.6） | 编辑；已记录不能改回计划；不存在 404 |
| `DELETE /api/dance-records/{record_id}` | 路径参数 | 路径 `record_id` | `{ok}` | 删除单条；不存在 404 |
| `GET /api/dance-records/{record_id}/note` | 路径参数 | 路径 `record_id` | `{note: {id, rating, video_effect, notes} 或 null}` | 读取练后心得 |
| `PUT /api/dance-records/{record_id}/note` | 路径参数 + JSON | 路径 `record_id`；体 `rating`（1~5）、`video_effect`（1~5）、`notes` | `{note}` | 写心得（1:1 upsert），仅 `recorded` 可写 |
| `GET /api/dance-records/stats` | 无 | 无 | `{count, total_duration_s, avg_duration_s, avg_heart_rate, max_heart_rate, avg_stars, total_calories, dance_types[[舞种,次数]], month_count}` | 舞蹈档案，仅统计 `recorded` |

> 校验：计划态与记录态都必须有 `dance_type` 与 `stars`；未填 `duration_s` 且起止时间齐备时自动推导。

## 7. 生理周期 cycle

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /cycle` | Query | `records`（可选；手机端为 `1` 时仅显示全部记录归档） | HTML 页面 / 303 | 周期页；非女性账号（男性或未填性别）303 → `/body`；桌面端忽略 `records`；手机端当日笔记随选中日期切换并自动保存，桌面端保留今日 note 手动保存 |
| `GET /api/cycle/settings` | 无 | 无 | `{cycle_length, period_length}` | 读取参考周期与参考经期（默认 28 / 5） |
| `PUT /api/cycle/settings` | JSON | `cycle_length`（22~45）、`period_length`（2~8） | `{cycle_length, period_length}` | 修改参考值；须满足 `period_length + 15 ≤ cycle_length` |
| `GET /api/cycle/periods` | 无 | 无 | `{list:[{id, start_date, end_date, period_length, cycle_length}]}` | 月经记录列表，长度按记录实时派生，算不出为 `null` |
| `POST /api/cycle/periods` | JSON | `start_date`、`end_date`（可空） | `{id, start_date, end_date}` | 新建月经记录；同日重复 409，段长越界 422 |
| `PUT /api/cycle/periods/{record_id}` | 路径参数 + JSON | 路径 `record_id`；体 `start_date`（可空）、`end_date`（可空，显式 `null` 可清空） | `{id, start_date, end_date}` | 修改；日期冲突 409，不存在 404 |
| `DELETE /api/cycle/periods/{record_id}` | 路径参数 | 路径 `record_id` | `{ok}` | 删除月经记录；不存在 404 |
| `GET /api/cycle/logs` | Query | `page`、`page_size` | 分页包（A.1），`list` 为 `{id, date, pain_level, note, period_id}` | 周期日志分页；仅疼痛或 note 有值的行，日期与 id 倒序 |
| `PUT /api/cycle/pain/{log_date}` | 路径参数 + JSON | 路径 `log_date`；体 `pain_level`（0~3） | `{ok, log_date, pain_level, period_id}` | 按日写入/覆盖疼痛等级；仅 recorded 经期可写，返回归属的 `period_records.id` |
| `PUT /api/cycle/note/{log_date}` | 路径参数 + JSON | 路径 `log_date`；体 `note`（≤255，可空串清空） | `{ok, log_date, note, pain_level, period_id}` | 写入/覆盖当日 note；非经期日保存时 `pain_level`、`period_id` 置 null |
| `GET /api/cycle/calendar` | Query | `month`（`YYYY-MM`） | 周期月历（A.10） | 逐日阶段、双份激素文案、四档状态、三态经期、疼痛 / note 与今日概览 |

> 非女性账号（男性或性别未填）访问本模块全部 API 返回 403 `{code:"FORBIDDEN", error:"仅女性账号开放生理周期模块"}`。

## 8. 状态记录 state_record

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /state-record` | Query | `records`（可选；手机端为 `1` 时仅显示全部记录归档）；`panel`（可选；手机端 `daily` 显示当日状态填写页）；`date`（可选；仅手机端填写页使用的选中日期 `YYYY-MM-DD`） | HTML 页面 | 状态记录页：桌面为月历 + 当日五类记录；手机端默认显示记录主页（状态记录同款月历 + 状态/周期入口），`panel=daily&date=` 进入填写页 |
| `GET /api/state-record` | Query | `page`、`page_size`、`type`（可选，`appetite`/`myalgia`/`inflammation`/`mood`/`recovery`）、`exclude`（可选，逗号分隔的记录类型，如 `appetite,mood,myalgia`；手机端列表固定排除已迁移到其他页面的三类） | 分页包（A.1），`list` 为状态记录对象（A.7） | 跨五表合并分页，日期与 id 倒序；`type` 或 `exclude` 非法 400；`type` 命中排除项时返回空列表 |
| `GET /api/state-record/daily` | Query | `date`（必填） | `{date, records{appetite, myalgia, inflammation, mood, recovery：记录对象或 null}}` | 某日五类记录，未记录的类型为 `null` |
| `POST /api/state-record/quick-viewed` | JSON | `type`（`appetite`/`mood`/`myalgia`）、`date`（`YYYY-MM-DD`） | `{ok, type, date, viewed_at}` | 手机端快捷入口点开标记：点开弹窗即写入 `state_quick_view`（幂等），当天未填提示据此清除；`type` 非法 422 |
| `GET /api/state-record/calendar` | Query | `month`（`YYYY-MM`） | `{year, month, cycle_enabled, has_cycle, days:[{date, phase_key 或 null, phase_group 或 null, phase_label 或 null, has_record, record_types[]}], summary{record_days, record_count, type_counts{appetite, myalgia, inflammation, mood, recovery}, period_days}}` | 月历：复用周期阶段并归并三档（`phase_group` 取 `menses`/`foll`/`luteal`），标记当日是否有记录及五类记录类型；`cycle_enabled` 仅女性为 true，`has_cycle` 表示当月有周期记录；`summary` 为汇总统计（保留兼容调用） |
| `POST /api/state-record` | JSON | `date`、`type`、评分字段（`type=appetite` 传 `level` 五档单选键；`type=mood` 传 `state` 键数组；其余类型传 `star`）、`remark`（≤255，可空） | 状态记录对象（A.7） | 新建；同用户同类型同一天唯一，重复 409；食欲传 `star`、非食欲传 `level`、情绪传 `star` 或非情绪传 `state` 返回 422 |
| `POST /api/state-record/batch-delete` | JSON | `items[]{id, type}`（1~200 条） | `{deleted:[{id,type}], skipped:[{id,type}]}` | 跨表批量删除，每条自带类型定位表 |
| `PUT /api/state-record/{record_id}` | 路径参数 + JSON | 路径 `record_id`；体 `date`、`type`、评分字段（同新建）、`remark` | 状态记录对象（A.7） | 按 id 编辑；日期冲突 409，不存在 404 |
| `DELETE /api/state-record/{record_id}` | 路径参数 + Query | 路径 `record_id`；查询 `type`（必填） | `{ok}` | 按 id + 类型删除单条 |

> 评分字段：`level` 仅用于食欲（`appetite`），五档单选键或 `null`：`none`（无食欲）、`low`（食欲冷淡）、`normal`（食欲正常）、`slightly_high`（食欲略高）、`high`（食欲亢奋），不再使用 `star`；`star` 用于肌肉疼痛 / 炎症 / 恢复，`0` 为明确最低分、`null` 为未评星、`1~5` 为星级；`state` 仅用于情绪，取值为 `positive_high`（积极高唤醒）、`positive_low`（积极低唤醒）、`negative_high`（消极高唤醒）、`negative_low`（消极低唤醒）的键数组，可多选、可空，重复键按首次出现去重。食欲传 `star`、非食欲类型传 `level`、非情绪类型传 `state` 均返回 422。

## 9. 随记 notes

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /notes` | 无 | 无 | HTML 页面 | 随记页：便签墙 + 全部笔记分页表；首屏 SSR 注入便签与第 1 页笔记 |
| `GET /api/notes/stickies` | 无 | 无 | `{list:[随记对象 A.24], total}` | 便签全量（上限 200），按 `pinned` 倒序 → `sort` 升序（空值最后）→ 更新时间倒序；`list` 含 `content` |
| `POST /api/notes/reorder` | JSON | `ids`（1~200 个便签 id，按新顺序） | `{updated, ids}` | 便签拖拽排序：按 ids 顺序写 `sort=1..N`；不属于当前用户的 id 跳过 |
| `GET /api/notes` | Query | `page`（默认 1）、`page_size`（1~100，默认 5）、`q`（≤120，可空） | 分页包（A.1），`list` 为随记对象（A.24，**不含 `content`**），另带 `keyword` | 笔记分页；`pinned` 倒序优先，`q` 再按「标题 > 摘要 > 正文」命中优先级排序，然后 `sort`/更新时间；`sort` 未填排最后 |
| `POST /api/notes` | JSON | `note_type`（`sticky`/`note`）、`title`（≤120，便签可空 / 笔记必填）、`summary`（≤255，可空）、`content`（Markdown，≤200000）、`color`（`paper`/`butter`/`mint`/`sky`/`blossom`/`lilac`/`peach`，默认 `paper`，笔记恒为 `paper`）、`pinned`（布尔，默认 `false`）、`sort`（-99999~99999，可空） | 随记对象（A.24） | 新建；便签未传 `sort` 自动取当前最大 `sort + 1`；笔记无标题 400、便签标题与正文都空 400 |
| `GET /api/notes/{note_id}` | 路径参数 | 路径 `note_id` | 随记对象（A.24，含 `content`） | 详情；不存在或已软删 404 |
| `GET /api/notes/{note_id}/chunks` | 路径参数 | 路径 `note_id` | `{note_id, note_type, title, updated_at, char_count, count, total, truncated, chunks[]{chunk_id, ordinal, heading_path, start_offset, end_offset, chars, text_hash, text}}` | 页面块视图：按 `ordinal` 列出整篇切块与定位元信息，最多 500 块；`total` 为实际块数，超出时 `truncated=true`；不存在或已软删 404 |
| `PUT /api/notes/{note_id}` | 路径参数 + JSON | 路径 `note_id`；体字段同新建（`note_type` 不参与改类型；`title`/`summary`/`content`/`color`/`pinned`/`sort` 未传则保持原值，`sort` 显式 `null` 清空；`color` 仅便签生效） | 随记对象（A.24） | 编辑 / 置顶切换（只传 `pinned`）；标题/正文合法性同新建；不存在或已软删 404 |
| `DELETE /api/notes/{note_id}` | 路径参数 | 路径 `note_id` | `{ok}` | 软删除：只写 `deleted_at`，不物理删除；不存在或已删 404 |

> 便签标题可空；笔记标题必填、摘要由用户手填可空。正文统一 Markdown，页面渲染与所见即所得编辑在 `app/static/js/markdown.js` 完成。

## 10. 个人信息 profile

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /profile` | Query | `home`（可选；手机端为 `1` 时显示“我的”聚合页） | HTML 页面 | 默认账号资料页（基本资料、密码、注销；显示账号创建/更新时间）；手机端 `home=1` 显示运动报告、全部记录与系统设置入口（健康档案入口已迁至手机首页底部），桌面端忽略 |
| `GET /profile/health-profile` | 无 | 无 | HTML 页面 | 健康档案页：固定展示可用专项卡（女性 10 个；男性与未填性别 9 个，不含生理期）；已建立显示最近一套与「编辑」按钮，编辑弹窗底部带小号「重新测试」（清空整套重测）；未建立卡提供「测试并填写」「手动填写」两个入口 |
| `GET /profile/health-profile/test/{conversation_id}` | 路径参数 | 路径 `conversation_id` | HTML 页面 | 健康档案专项测试答题页：一次 `source=profile_test` 会话的答题视图，只渲染 `ask_user` 问题卡片，无底部聊天输入框；校验会话归属、来源与生理期专项性别，不存在或越权 404 |
| `POST /api/profile` | JSON | `display_name`（≤32，必填）、`gender`（`男`/`女`/空）、`age`（字符串，空或 1~120） | `{ok, display_name, gender, age, avatar_file_id, avatar_url}` | 更新基本资料，返回最新值供顶栏同步；`avatar_file_id` 可空，`avatar_url` 为头像缩略图地址或 null |
| `POST /api/profile/avatar` | Multipart | `file`（JPG/PNG/WebP 单张，≤5MB） | `{ok, avatar_file_id, avatar_url}` | 上传并设置头像：复用 `/file` 的校验、去 EXIF、转 WebP 与缩略图；替换时删除旧头像记录与文件；`avatar_url` 固定为 `/file/{id}/thumb` |
| `DELETE /api/profile/avatar` | 无 | 无 | `{ok, avatar_file_id, avatar_url}` | 移除头像并清理头像文件，界面回退为昵称首字；未设置头像时幂等成功，`avatar_file_id=null`、`avatar_url=null` |
| `POST /api/profile/password` | JSON | `current_password`、`new_password`、`confirm_password` | `{ok}` | 修改密码：校验当前密码、两次新密码一致、新密码 ≥6 且不得与旧密码相同 |
| `DELETE /api/profile/account` | JSON | `mode`（`retain`/`purge`）、`current_password` | `{ok}` | 注销账号：`retain` 停用保留数据，`purge` 删除用户及全部关联数据；成功后清会话 |
| `GET /api/profile/health-profile` | 无 | 无 | `{ok, filled, sets:[{set_id, skill_key, name, generated_at, items[]{local_key, aspect, label, hint, placeholder, max_length, answer}}]}` | 读取已存储的专项档案；每个专项只返回最近一套，未填写时 `filled=false`、`sets=[]`；非女性账号不返回 `profile_cycle` 套 |
| `PUT /api/profile/health-profile` | JSON | `items[]{set_id, local_key(q1、q2...，≤64), answer(≤255)}` | 同 GET | 逐题保存已存储档案：`(set_id, local_key)` 必须已存在，空串清空该题但保留题目；不新增、不删除套装；未知题或超长 400 |
| `POST /api/profile/health-profile/sets` | JSON | `skill_key`、`questions[]{local_key(q1、q2...，≤64), aspect, label(≤48), hint(≤120), placeholder(≤120), max_length(50~255), answer(≤255)}`（至少 1 题，不设上限） | 同 GET | 页面新增专项：无该专项时建一套；已有最近一套时直接编辑；题号须从 q1 连续，aspect 须属于该专项，题目总数不设上限；题目重复/超限 400 |
| `PUT /api/profile/health-profile/sets/{set_id}` | 路径参数 + JSON | 路径 `set_id`；体 `skill_key`（可空，必须与套一致）、`questions[]`（字段同上，可为空数组） | 同 GET | 页面编辑专项：提交的 q1..qN 整体覆盖该套（改问题与答案、追加），未出现在本次提交中的旧题行会被删除；`questions=[]` 时删除整套；不创建新套；`set_id` 不存在或越权 400 |
| `DELETE /api/profile/health-profile` | 无 | 无 | `{ok}` | 清空该用户全部专项档案行，页面回到空态 |
| `POST /api/profile/health-profile/test-sessions` | JSON | `skill_key`（10 个专项之一）、`mode`（`create` 空档案测试并填写 / `retest` 清空整套重新测试） | `{ok, conversation_id, skill_key, mode, title, slash_alias, url}` | 开启一次专项测试会话（`agent_conversations.source=profile_test`，不出现在会话列表）；同专项同模式未发过消息的空会话直接复用；生理期专项非女性 403，未知专项或非法模式 400；`url` 即答题页地址 `/profile/health-profile/test/{id}` |

## 11. 总览 overview

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /overview` | 无 | 无 | HTML 页面 | 运动总览页（日/周/月切换） |
| `GET /api/overview` | Query | `granularity`（`day`/`week`/`month`，默认 `week`）、`date`（可选，默认今天） | 总览聚合（A.9） | 按日/周/月聚合三运动计数、汇总卡与图表序列 |
| `GET /api/overview/day` | Query | `date`（必填） | `{date, fitness:[训练对象], swim:[游泳对象], dance:[舞蹈对象], labels{fitness, swim, dance}}` | 单日详情，供总览弹窗与详情页 |

> 时长口径：健身优先 `duration_s`，缺失时按 `recorded` 的 `end_time − start_time` 推导；游泳/舞蹈取 `duration_s`；计划态时长计 0。

## 12. 电子教练 electronic_trainer

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /api/electronic-trainer/models` | 无 | 无 | `{models:[{name, capabilities[]}]}` | 列出已注册模型及声明能力（`text`/`vision`/`tools`/`structured_output`） |
| `POST /api/electronic-trainer/probe` | JSON | `model`（可选，默认配置模型）、`text`（1~200） | `{model, prompt_version, answer}` | 连接探针：验证模型可用并返回结构化 `answer`；模型不支持 400，调用失败 502 |

> 这两个接口只做模型连通性与结构化输出验证，不读写运动数据，不承担 Agent 对话能力。

## 13. AI 助手 agent

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /agent` | 无 | 无 | HTML 页面 | AI 助手页（会话列表 + 对话区 + 模型下拉） |
| `GET /agent/skills` | 无 | 无 | HTML 页面 | 技能管理页（平台/我的技能列表 + 用户提示词编辑/平台只读展示） |
| `GET /agent/personas` | 无 | 无 | HTML 页面 | 角色管理页（平台角色只读 + 用户角色提示词编辑，保存即生效） |
| `GET /api/agent/conversations` | 无 | 无 | `{list:[会话对象（A.11）]}` | 当前用户会话列表，按置顶优先、最近消息时间倒序；含角色会话标识、角色名与置顶状态 |
| `POST /api/agent/conversations` | JSON | `model_name`（可选，≤64）、`persona_id`（可选，角色 id） | 会话对象（A.11） | 新建会话（分配 `thread_id`）；传 `persona_id` 即创建角色会话并固定该角色版本，之后不可切换；同类会话已有空会话（默认标题且无消息时间）时直接复用该条并可按需更新模型，不重复建空会话；模型不支持 400，角色不可用 400/403 |
| `PUT /api/agent/conversations/{conversation_id}` | 路径参数 + JSON | 路径 `conversation_id`；体 `title`（1~64） | 会话对象（A.11） | 重命名会话；不存在 404 |
| `PUT /api/agent/conversations/{conversation_id}/pin` | 路径参数 + JSON | 路径 `conversation_id`；体 `pinned`（布尔） | 会话对象（A.11） | 置顶或取消置顶；置顶会话在列表最前，取消后按最近消息时间排序；不存在 404 |
| `DELETE /api/agent/conversations/{conversation_id}` | 路径参数 | 路径 `conversation_id` | `{ok}` | 硬删除会话与 checkpointer 线程；生成中 409，不存在 404 |
| `GET /api/agent/conversations/{conversation_id}/messages` | 路径参数 | 路径 `conversation_id` | `{conversation_id, generating, turns:[{id, user, images:[file_id], interrupted（可空）, blocks:[{type:"text", content} \| {type:"ask", question, options[], multiple, answer（可空）, skipped（可空）, pending（可空）, call_id}], tool_runs:[{tool, label, kind, call_id（可空）, args, data（可空）}]}]}` | 按一轮问答聚合读取历史：`id` 为该轮 HumanMessage 的消息 id，编辑历史提问时原样回传给 `messages/edit`；`images` 为该条用户消息附带的图片 `file_id` 列表（无图为 `[]`，前端用 `/file/{id}/thumb` 与 `/file/{id}` 渲染）；`blocks` 为按出现顺序排列的正文段与中途提问段，`tool_runs` 携带工具标签与类别并按 `call_id` 配对结果；`generating=true` 表示该会话正在本进程生成；当前正等待回答的 ask 段带 `pending=true`，用户跳过的 ask 段带 `skipped=true` 且 `answer` 为空；最近一轮被用户中断时带 `interrupted=true` |
| `POST /api/agent/conversations/{conversation_id}/messages` | 路径参数 + JSON | 路径 `conversation_id`；体 `content`（可空，≤2000；与 `images` 至少给一个）、`images`（可选，`file_id` 数组，去重后最多 3 张，须为本人 `purpose=chat_image` 的上传文件）、`client_msg_id`（1~64）、`model_name`（可选）、`skip_ask`（可选，默认 false）、`web_search`（可选，默认 false） | `text/event-stream`，事件见 12.1 | 发送消息并以 SSE 流式返回回复；`content` 可为空但必须有 `images`（纯图片提问）；带图轮次要求当前所选模型声明图片输入能力，否则 400；斜杠命令（`/技能`）不支持带图返回 400；消息只存 `file_id` 列表，模型调用时才还原为 `image_url` 内容块；若该会话正等待 `ask_user` 回答，则 `content` 作为答案用 `Command(resume)` 恢复同一轮，不新增用户消息（等待期带图返回错误事件）；`skip_ask=true` 表示跳过该问题，服务端以 `{answer:null, skipped:true}` 恢复，模型按已有信息继续；`web_search=true` 表示本轮开启联网，服务端才把 `web_search` 工具 bind 给模型；前置校验失败以 JSON 返回 400/404/409 |
| `POST /api/agent/conversations/{conversation_id}/messages/regenerate` | 路径参数 + JSON | 路径 `conversation_id`；体 `client_msg_id`（1~64）、`model_name`（可选）、`web_search`（可选，默认 false） | `text/event-stream`，事件见 12.1 | 重新生成最近一轮：回滚上一条 AI 回答后流式覆盖；该会话正等待回答时返回 409；前置校验失败以 JSON 返回 400/404/409 |
| `POST /api/agent/conversations/{conversation_id}/messages/edit` | 路径参数 + JSON | 路径 `conversation_id`；体 `content`（可空，≤2000；与 `images` 至少给一个）、`images`（可选，`file_id` 数组，编辑后该条消息附带的完整图片列表，空数组表示去掉图片）、`client_msg_id`（1~64）、`message_id`（可选，目标 HumanMessage id）、`model_name`（可选）、`web_search`（可选，默认 false） | `text/event-stream`，事件见 12.1 | 覆盖式编辑某条提问：按 `message_id` 定位（为空则取最近一条），把同一条用户消息原位换成 `content` + `images`（带图同样要求模型具备图片输入能力，斜杠命令不支持带图），其后的工具轨迹、问答卡片与回答全部删除后从该处重新生成（旧内容不保留、不新增分支）；编辑历史轮次会作废其后的数据写入且不会撤销已落库业务数据；消息不存在或不是用户消息 404，无用户消息 400，该会话正等待回答或正在生成时 409 |
| `POST /api/agent/conversations/{conversation_id}/messages/ask-update` | 路径参数 + JSON | 路径 `conversation_id`；体 `ask_index`（1~20，本轮第几题）、`answer`（1~2000） | `{ok, ask_index, question, answer, skipped, pending（可空；对象：question、options[]、multiple）}` | 回改本轮某道已答提问：按本轮 ask_user 结果的顺序定位该题，原地替换工具结果（不新增消息、不重跑模型），并以 `Command(update)` 让当前待答问题保持挂起；该轮已结束（无挂起提问）返回 409，题号不存在返回 404，生成中 409 |
| `POST /api/agent/conversations/{conversation_id}/messages/stop` | 路径参数 | 路径 `conversation_id` | `{conversation_id, stopped, settled, closed, title, last_message_at（可空）, partial}` | 中断该会话当前生成：置停止信号、等生成器收尾后回滚断在半途的工具调用，并把已流出正文作为一条中断回答留下；无进行中的生成时 `stopped=false`；8 秒内未收尾则 `settled=false` 并释放占位 |
| `POST /api/agent/conversations/{conversation_id}/messages/continue` | 路径参数 + JSON | 路径 `conversation_id`；体 `client_msg_id`（1~64）、`model_name`（可选）、`web_search`（可选，默认 false） | `text/event-stream`，事件见 12.1 | 续写最近一轮被中断的回答：不新增用户消息，在既有状态上以「续写」模式再跑一次模型；最近一轮已完成或为空返回 400，正等待回答返回 409 |
| `GET /api/agent/personas` | 无 | 无 | `{list:[角色对象（A.20）]}` | 平台内置角色（4 个）+ 当前用户私有角色 |
| `GET /api/agent/personas/{persona_id}` | 路径参数 | 路径 `persona_id` | 角色对象（A.20） | 角色详情；不存在 404，非本人用户角色 403 |
| `POST /api/agent/personas` | JSON | `name`（1~48）、`key`（1~48）、`description`（≤200）、`definition{schema_version,prompt}` | 角色对象（A.20） | 创建用户私有角色，保存即生成 v1 并生效；定义或键/名冲突 400 |
| `PUT /api/agent/personas/{persona_id}` | 路径参数 + JSON | 路径 `persona_id`；体同 `POST` | 角色对象（A.20） | 保存用户角色：定义变化才新增版本并立即生效，已有角色会话仍用旧版本；平台角色 403 |
| `POST /api/agent/personas/{persona_id}/status` | 路径参数 + JSON | 路径 `persona_id`；体 `status`（`active`/`disabled`） | 角色对象（A.20） | 启用/停用角色；停用只禁止新建角色会话，已绑定会话仍可继续；平台角色 403 |
| `DELETE /api/agent/personas/{persona_id}` | 路径参数 + Query | 路径 `persona_id`；`delete_conversations`（可选，默认 `false`） | `{ok, deleted_conversations}` | 删除用户角色及其版本；存在角色会话且未确认时 409，`delete_conversations=true` 时先硬删除该角色全部会话与 checkpointer 线程，再删除角色；平台角色 403 |
| `GET /api/agent/skills` | 无 | 无 | `{list:[技能对象（A.14）]}` | 当前用户可见的平台技能与自己的私有技能；非女性账号不返回「测试-生理期档案」 |
| `GET /api/agent/skills/available` | Query | `persona_id`（可选，角色会话传） | `{list:[技能对象（A.14）]}` | 输入框斜杠建议按当前角色过滤；无角色时按普通会话范围，受限专项技能不返回；非女性账号不返回生理期专项；此路由必须位于 `/{skill_id}` 之前 |
| `GET /api/agent/skills/runs` | Query | `limit`（默认 20，最大 100） | `{list:[技能运行记录（A.15）]}` | 当前用户全部技能运行记录；此路由必须位于 `/{skill_id}` 之前 |
| `POST /api/agent/skills/validate` | JSON | `kind`（仅 `prompt`，默认 `prompt`）、`definition`（可空，定义对象） | `{ok, errors[], warnings[]}` | 校验用户提示词定义，不落库 |
| `GET /api/agent/skills/{skill_id}` | 路径参数 | 路径 `skill_id` | 技能对象（A.14） | 技能详情；不存在 404，非本人用户技能 403；非女性账号访问生理期专项按 404 处理 |
| `POST /api/agent/skills` | JSON | `name`（1~48）、`key`（1~48）、`slash_alias`（可空 ≤24）、`description`（≤200）、`category`、`kind`（仅 `prompt`，默认 `prompt`）、`definition` | 技能对象（A.14） | 创建用户私有提示词技能草稿；非法类型由请求模型返回 422，定义或键/别名冲突返回 400 |
| `PUT /api/agent/skills/{skill_id}` | 路径参数 + JSON | 路径 `skill_id`；体同 `POST` | 技能对象（A.14） | 保存用户提示词技能草稿（定义变化才新增版本）；平台技能 403 |
| `POST /api/agent/skills/{skill_id}/validate` | 路径参数 + JSON | 路径 `skill_id`；体 `definition`（可空，空则用当前版本） | `{ok, errors[], warnings[]}` | 按技能当前 kind 校验定义；平台代码技能返回不可修改警告 |
| `POST /api/agent/skills/{skill_id}/publish` | 路径参数 | 路径 `skill_id` | 技能对象（A.14） | 发布最新用户技能版本并设为 active；平台技能 403 |
| `POST /api/agent/skills/{skill_id}/status` | 路径参数 + JSON | 路径 `skill_id`；体 `status`（`active`/`disabled`/`archived`） | 技能对象（A.14） | 启用/停用/归档用户技能；平台技能 403 |
| `DELETE /api/agent/skills/{skill_id}` | 路径参数 | 路径 `skill_id` | `{ok}` | 删除用户技能及其版本/运行记录；平台技能 403 |
| `POST /api/agent/skills/{skill_id}/test` | 路径参数 + JSON | 路径 `skill_id`；体 `args`（参数字典） | 技能结果（A.15）；缺参返回 `{ok:false,status:"invalid_args",missing[],errors[],warnings[]}` | 试运行技能并写入 `trigger=test` 审计 |
| `GET /api/agent/skills/{skill_id}/runs` | 路径参数 + Query | 路径 `skill_id`；Query `limit`（默认 20） | `{list:[技能运行记录（A.15）]}` | 单技能运行记录；非本人用户技能 403 |

### 12.1 SSE 事件

| 事件 | `data` 字段 | 说明 |
| --- | --- | --- |
| `start` | `conversation_id`、`thread_id`、`resume`、`last_message_at` | 开始生成；`resume=true` 表示本次是在回答上一轮的 `ask`，从同一 thread 恢复；`last_message_at` 为本轮消息到达时间，用于会话列表按最新对话排序 |
| `delta` | `content` | 正文增量 token |
| `tool_start` | `tool`、`label`、`kind`、`origin`、`version`、`skill`、`args`、`call_id`（可空） | 模型或斜杠链路发起工具/技能调用；`ask_user` 不发送该事件；联网检索为 `tool=web_search`、`label=联网搜索`、`kind=base` |
| `tool_result` | `tool`、`label`、`kind`、`origin`、`version`、`skill`、`data`、`call_id`（可空） | 工具/技能返回结果（对象或 `{text}`），按 `call_id` 与调用配对；技能结果含 `outputs/caveats/meta`；联网结果为 `{ok, query, result_count, results:[{title, url, content, published_date（可空）}]}`，失败为 `{ok:false, error}`；`ask_user` 不发送该事件 |
| `thinking` | `content` | 流式阶段提示（正在理解问题 / 已拿到工具结果正在整理 / 正在继续生成）；仅用于前端折叠展示，不是模型原始思维链，不写入消息状态或 checkpointer |
| `ask` | `question`、`options[]`、`multiple` | 本轮中途向用户提问并暂停，等回答后再继续；同期回答走 `POST .../messages` |
| `done` | `conversation_id`、`title`、`last_message_at`、`persona`（可空，`{id,key,name,version_no}`） | 生成完成或本轮暂停等待回答；首条消息自动取前 12 字作标题 |
| `error` | `message` | 生成失败（固定文案） |

> 同一会话同时只允许一个生成；重复 `client_msg_id` 返回 409。`X-Accel-Buffering: no`、`Cache-Control: no-cache`。消息内容以 `/技能名 自由文本` 开头时走技能解析；缺参数先返回一条追问 delta 并写入历史，下一条普通文本自动合并原命令继续解析。中断后前端会立刻断开 SSE 并调用 `stop` 收口；`continue` 走同一套 SSE 事件，失败收口语义见 [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md) 第 4.2 节。
> 联网默认关闭：只有请求体 `web_search=true` 的那一轮才向模型 bind `web_search` 工具；服务端未配置 `TAVILY_API_KEY` 时工具根本不会装配，页面按钮置灰。

## 14. AI 运动报告 report

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /reports` | Query | `type`（`weekly`/`monthly`，默认 `weekly`）、`anchor`（可选，日期 `YYYY-MM-DD`，默认今天） | HTML 页面 | 报告页：周/月切换、周期步进、生成/删除与历史列表 |
| `GET /api/reports` | Query | `type`（`weekly`/`monthly`）、`anchor`（可选） | 报告视图（A.16） | 读取某周期事实快照与已生成叙事；无报告时 `report=null` |
| `POST /api/reports/generate` | JSON | `type`（`weekly`/`monthly`）、`anchor`（可选）、`force`（bool，默认 `false`） | 报告视图（A.16） | 生成/复用报告；已 ready 且数据未变直接返回，`force` 强制重写；同周期并发 409，模型失败 502 |
| `GET /api/reports/history` | Query | `type`（可选筛选）、`page`（默认 1）、`page_size`（默认 10，1~50） | `{items:[{id,type,type_label,period_start,period_end,period_label,status,mode,headline,generated_at}], total, page, page_size}` | 历史报告列表，按周期倒序；软删除项不返回 |
| `DELETE /api/reports/{report_id}` | Path | 无 | `{ok:true, id}` | 软删除报告；已删除的周期不再被自动扫描重新生成 |

> 报告只统计 `recorded` 记录；计划单独计数、不计入训练量。热量沿用总览口径只汇总游泳+舞蹈。未结束周期仍返回 `period_end`（周日/月末），事实截至 `as_of` 并标 `partial`；未来周期读取/生成返回 400。

## 15. 每日训练建议 daily_advice

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /api/daily-advice` | Query | `date`（可选，`YYYY-MM-DD`，默认今天） | 每日建议视图（A.19） | 读取某天的建议；无行 `status="none"`，其余字段为 `null`；不改变未读状态 |
| `POST /api/daily-advice/viewed` | 无 | 无 | 每日建议视图（A.19） | 标记今天的建议已查看（幂等）；返回的 `unread=false`，未生成或非 `ready` 时原样返回 |
| `POST /api/daily-advice/regenerate` | JSON | `date`（可选，仅允许今天）、`force`（bool，默认 `false`） | 每日建议视图（A.19） | 生成或复用当天建议；跨天 400，生成中 409，模型失败 502；真正新生成会重置 `viewed_at` 并重新计为未读 |

> 只读本人当天一行，返回体不含 `facts` 与 `data_hash`。`unread=true` 表示当天已 `ready` 且有正文、尚未被查看（`viewed_at` 为空或早于 `generated_at`）；手机端运动总览页「每日建议」入口据此显示与文字同色系的小圆点，打开浮层、看到 `ready` 正文或手动生成成功后调用 `POST /api/daily-advice/viewed` 清除。侧栏刷新按钮发送 `force=true`；同一行 60 秒内重复刷新直接返回已有结果，避免连点刷模型。`text` 为五句自然表达（今天练不练与强度 / 按计划或习惯的训练安排 / 最近一次运动播报 / 结合健康档案与今日状态的贴心提示 / 简短鼓励，约 20~30、24~36、16~32、26~40、8~16 字，服务端按 30/36/32/40/16 字上限收口，每行 `- ` 开头、`\n` 分隔、句末无句号），前端用 `pre-line` 原样换行。`verdict` / `focus` / `intensity` 为自由文本：结论前缀 `适合` / `适合但收敛` / `克制` / `休息`，强度前缀 `很低` / `低` / `中` / `高` / `很高`，后接条件与 RPE/时长说明；`focus` 不限于有氧/无氧。

## 16. 系统管理 system

> 系统管理区为页面前缀 `/system` 与 API 前缀 `/api/system` 的聚合命名空间，由 `app/modules/system` 统一挂载；当前含 `users/`（用户管理）、`scheduler/`（定时任务）、`personas/`（内置角色管理）、`skills/`（内置技能管理）、`ai_config/`（AI 来源/模型/功能路由配置）、官方动作库维护（`/system/training-library`、`/api/system/training-library`）、官方食物库维护（`/system/diet`、`/api/system/diet`）与业务字典维护（`/system/dictionaries`、`/api/system/dictionaries`）。`/system/knowledge` 页面路由由 system 聚合挂载到 `/system`，其接口与对象见第 17 节。

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /system/users-management` | 无 | 无 | HTML 页面 | 用户管理页：统计条、关键词/角色/状态筛选、用户表格（详情、编辑、重置密码、启停、删除）与新建用户弹窗 |
| `GET /system/users-management/{user_id}` | 路径参数 | 路径 `user_id` | HTML 页面 | 用户详情页：账号信息、访问记录、活动时间线及该用户全部健康/运动/AI 数据痕迹；普通用户受管理员门禁拦截 |
| `GET /system/scheduler` | 无 | 无 | HTML 页面 | 任务卡列表、新建/编辑弹窗与执行历史 |
| `GET /system/personas` | 无 | 无 | HTML 页面 | 内置角色列表、编辑区、工具/技能勾选；左栏固定「通用对话」管理普通会话范围 |
| `GET /system/skills` | 无 | 无 | HTML 页面 | 内置技能列表、声明式定义编辑、基础信息与试运行/运行记录 |
| `GET /system/ai` | 无 | 无 | HTML 页面 | AI 配置工作台：来源、模型清单与 7 个功能路由 |
| `GET /system/training-library` | 无 | 无 | HTML 页面 | 官方动作库维护页（桌面模板 `system/training_library.html`，手机模板 `mobile/system/training_library.html`）：官方动作增删改查与多图维护 |
| `GET /system/diet` | 无 | 无 | HTML 页面 | 官方食物库维护页（桌面模板 `system/diet.html`，手机模板 `mobile/system/diet.html`）：官方食物增删改查、分类筛选与「问问 AI」估算 |
| `GET /system/dictionaries` | 无 | 无 | HTML 页面 | 业务字典维护页（桌面模板 `system/dictionaries.html`，手机模板 `mobile/system/dictionaries.html`）：字典类型切换、字典项树形/扁平列表、新增、改名、排序、启停、删除（锁定项不可删除） |
| `GET /api/system/users-management` | Query | `keyword`（可选，匹配用户名或昵称）、`role`（可选，`管理员`/`普通用户`）、`status`（可选，`启用`/`停用`）、`page`（默认 1）、`page_size`（默认 20，最大 100） | 分页包 + `summary{total,active,disabled,admins,normal}`，`list[]` 元素为 `system_user`（A.26） | 用户列表：筛选、分页与全局账号统计 |
| `GET /api/system/users-management/users/{user_id}` | 路径参数 + Query | 路径 `user_id`；Query `log_page`（默认 1）、`log_page_size`（默认 50，最大 100） | `system_user_detail`（A.27） | 用户详情：基础信息、聚合统计、分页访问记录、活动时间线及各模块数据痕迹 |
| `POST /api/system/users-management/users` | JSON | `username`、`password`、`display_name`、`gender`（可空：`男`/`女`）、`age`（可空，1~120 整数）、`role`（`管理员`/`普通用户`，默认 `普通用户`）、`status`（`启用`/`停用`，默认 `启用`）；`extra=forbid` | `system_user`（A.26，201） | 新建用户账号；校验用户名唯一与长度、密码 6 位以上、昵称必填 |
| `PUT /api/system/users-management/users/{user_id}` | 路径参数 + JSON | `display_name`、`gender`（可空）、`age`（可空）、`role`、`status`；`extra=forbid` | `system_user`（A.26） | 编辑用户资料/角色/状态；用户名不可改；不能降级或停用当前登录管理员，不能移除最后一个启用管理员 |
| `POST /api/system/users-management/users/{user_id}/status` | 路径参数 + JSON | `status`（`启用`/`停用`） | `system_user`（A.26） | 启用/停用账号；保护规则同上 |
| `POST /api/system/users-management/users/{user_id}/reset-password` | 路径参数 + JSON | `password`（至少 6 位，最长 64 字符） | `{ok, user_id}` | 管理员重置指定用户密码；旧密码立即失效 |
| `DELETE /api/system/users-management/users/{user_id}` | 路径参数 | 无 | `{ok, deleted_user_id}` | 彻底删除用户及其全部业务数据（健康/运动/随记/报告/建议/会话/私有技能角色等）；不能删除自己或最后一个启用管理员 |
| `GET /api/system/scheduler/jobs` | 无 | 无 | `{list[], total}`，元素为 `scheduled_job`（A.17） | 任务列表：表达式、下次执行、上次结果与累计次数 |
| `POST /api/system/scheduler/jobs` | JSON | `job_key`（必填，须存在于代码注册表）、`trigger_type`（`cron`/`date`/`interval`）、`trigger_expr`（必填）、`timezone`（可空，默认 Asia/Shanghai）、`params`（对象，默认 `{}`）、`enabled`（默认 true）、`misfire_grace_seconds`（可空，0~86400） | `scheduled_job`（201） | 新建任务；表达式与参数在此校验，保存即注册内存作业 |
| `PATCH /api/system/scheduler/jobs/{job_id}` | JSON | 上述字段均可选且可空（`job_key` 不可改） | `scheduled_job` | 改表达式 / 启停 / 改名；停用即移除内存作业 |
| `DELETE /api/system/scheduler/jobs/{job_id}` | 路径参数 | 无 | `{ok: true}` | 删除任务定义与其执行记录 |
| `POST /api/system/scheduler/jobs/{job_id}/run` | 路径参数 | 无 | `{status, message, duration_ms, detail}` | 立即执行一次（线程池内同步跑，写入 `job_runs`） |
| `GET /api/system/scheduler/runs` | Query | `job_id`（可选）、`page`、`page_size`（默认 20） | 分页包，`list[]` 为 `job_run`（A.18） | 执行历史，按开始时间倒序 |
| `GET /api/system/system-personas` | 无 | 无 | `{list[]}`，元素为 `system_persona`（A.21） | 内置角色列表：版本、状态、工具/技能/知识库白名单与生效数量 |
| `GET /api/system/system-personas/options` | 无 | 无 | `{tools:[{name,label,kind,description,restricted}], skills:[{key,label,kind,scope,description,version,restricted}], knowledge:[{key,label,description,category,category_label,status,doc_count,chunk_count}]}` | 管理员勾选用的工具、平台技能与内置知识库稳定清单（知识库含停用项）；所有项 `restricted=false` |
| `GET /api/system/system-personas/default-chat` | 无 | 无 | `default_chat`（A.23） | 普通会话（未绑定角色）的默认工具/技能/知识库配置 |
| `PUT /api/system/system-personas/default-chat` | JSON | `tool_grants`（数组或 null）、`skill_grants`（数组或 null）、`knowledge_grants`（数组或 null，元素为已存在的 `kb_key`）；`extra=forbid` | `default_chat`（A.23） | 保存通用对话配置；校验工具/技能/知识库项是否存在与 `skill_*` 不混入 `tool_grants`，保存后重建常驻图 |
| `POST /api/system/system-personas` | JSON | `key`、`name`、`description`、`definition{schema_version,prompt}`、`status`、`sort_order`、`tool_grants`（数组或 null）、`skill_grants`（数组或 null）、`knowledge_grants`（数组或 null，元素为已存在的 `kb_key`） | `system_persona`（201） | 新建内置角色；立即发布 v1，校验键/名称唯一、提示词与工具/技能/知识库白名单 |
| `GET /api/system/system-personas/{persona_id}` | 路径参数 | 无 | `system_persona`（A.21） | 内置角色详情 |
| `PUT /api/system/system-personas/{persona_id}` | JSON | 同创建字段；`key` 可传但必须与原键一致 | `system_persona` | 保存名称/定位/状态/排序/提示词/白名单；提示词变化才新增版本；键不可改 |
| `DELETE /api/system/system-personas/{persona_id}` | 路径参数 | 无 | `{ok:true}` | 删除内置角色及其版本；被角色会话引用时 409 |
| `GET /api/system/system-skills` | 无 | 无 | `{list[]}`，元素为 `system_skill`（A.22） | 平台技能列表：类型、版本、状态、定义与累计运行次数 |
| `POST /api/system/system-skills/validate` | JSON | `kind`（`prompt`/`declarative`）、`definition` | `{ok, errors[], warnings[]}` | 校验提示词或声明式定义，不落库；DSL 白名单与表达式规则同技能引擎 |
| `POST /api/system/system-skills` | JSON | `key`、`name`、`slash_alias`（可空）、`description`、`category`、`kind`（`prompt`/`declarative`，默认 `prompt`）、`definition`、`status` | `system_skill`（201） | 新建平台提示词或声明式技能并立即发布 v1；键/名/别名全局唯一 |
| `GET /api/system/system-skills/{skill_id}` | 路径参数 | 无 | `system_skill`（A.22） | 内置技能详情 |
| `PUT /api/system/system-skills/{skill_id}` | 路径参数 + JSON | 同创建字段；`key` 必须与原键一致，`kind` 必须与原类型一致；代码技能可省略 `definition` | `system_skill` | 保存提示词/声明式技能；代码技能仅更新名称/描述/分类/别名/状态，定义仍由代码维护；内容变化才新增版本 |
| `POST /api/system/system-skills/{skill_id}/status` | 路径参数 + JSON | `status`（`active`/`disabled`） | `system_skill` | 启用/停用；代码技能也可启停 |
| `DELETE /api/system/system-skills/{skill_id}` | 路径参数 | 无 | `{ok:true}` | 删除提示词/声明式技能及版本/运行记录；代码技能 400，被角色白名单引用 409 |
| `POST /api/system/system-skills/{skill_id}/test` | 路径参数 + JSON | `args`（对象，默认 `{}`） | 技能结果契约（A.15） | 以管理员身份试运行并写运行审计；参数缺失返回 `invalid_args` |
| `GET /api/system/system-skills/{skill_id}/runs` | 路径参数 + Query | `limit`（默认 20，最大 100） | `{list:[技能运行记录（A.15）]}` | 平台技能最近运行审计（跨用户，不返回用户身份） |
| `GET /api/system/ai-config` | 无 | 无 | `{providers[], models[], routes[], features[], snapshot{source}}`，`providers` 含 `key_state`（`db`/`env`/`missing`）与掩码 `key_preview`，`models` 含能力与在用路由，`routes` 含 `issues[]` | 管理页初始数据：三表全量视图与当前快照来源 |
| `POST /api/system/ai-config/providers` | JSON | `provider_key`、`name`、`base_url`、`api_key_env`（可空，进程环境变量名）、`api_key`（可空，明文写入即加密）、`clear_api_key`、`timeout_seconds`、`max_retries`、`extra_headers`、`status`、`remark` | 来源对象（201） | 新建来源；`base_url` 可只填主机名，运行时补 `https://`，不改写库内原值 |
| `PUT /api/system/ai-config/providers/{provider_id}` | 路径参数 + JSON | 同创建字段 | 来源对象 | 保存来源；停用前检查其模型是否仍被启用路由引用 |
| `DELETE /api/system/ai-config/providers/{provider_id}` | 路径参数 | 无 | `{ok:true}` | 删除来源；仍有模型时 409 |
| `POST /api/system/ai-config/providers/{provider_id}/test` | 路径参数 + JSON | `model_alias`（可空，默认该来源首个模型） | `{provider,model,ok,latency_ms,reply}`；失败 `{ok:false,error}` | 用已存配置发起一次最小对话，不经过路由 |
| `POST /api/system/ai-config/models` | JSON | `alias`、`provider_id`、`upstream_name`、`supports_text`、`supports_vision`、`supports_tools`、`supports_structured_output`、`supports_embedding`、`structured_method`、`timeout_seconds`（可空）、`extra_body`、`params`、`selectable_for_chat`、`status`、`sort_order`、`remark` | 模型对象（201） | 新建模型；至少声明一种能力，参数只允许 `temperature`/`max_tokens`/`top_p` 等白名单键 |
| `PUT /api/system/ai-config/models/{model_id}` | 路径参数 + JSON | 同创建字段；`alias` 必须与原值一致 | 模型对象 | 保存模型；停用或减少能力时，若破坏启用路由能力要求则 400 |
| `DELETE /api/system/ai-config/models/{model_id}` | 路径参数 | 无 | `{ok:true}` | 删除模型；仍被启用路由引用时 409 |
| `POST /api/system/ai-config/models/{model_id}/test` | 路径参数 | 无 | `{model,provider,ok,latency_ms,reply}`；失败 `{ok:false,error}` | 按当前快照构造同款客户端并发起最小对话 |
| `PUT /api/system/ai-config/routes/{feature_key}` | 路径参数 + JSON | `feature_key`（须与路径一致）、`model_alias`、`timeout_seconds`（可空）、`params_override`、`enabled`、`remark` | 路由对象 | 配置单个功能点；`feature_key` 限定为代码登记的 7 个键，保存时按能力契约校验 |
| `DELETE /api/system/ai-config/routes/{feature_key}` | 路径参数 | 无 | `{ok:true}` | 删除路由；该功能变为未配置，调用时直接报错，不回落 `.env` |
| `POST /api/system/ai-config/apply` | 无 | 无 | `{ok:true, source, providers, models, routes}` | 清空运行时快照并立即重读三表（保存本身已自动刷新，此接口用于手动兜底） |
| `GET /api/system/training-library` | 查询参数 | `q`（关键词，≤80，可空）、`body_part`（部位枚举，可空）、`category`（分类枚举：`力量`/`热身/康复`，可空）、`movement_pattern`（动作模式枚举，可空）、`popularity`（主流程度 code 或 label：`3_star`/`2_star`/`1_star` 或 `★★★ 最主流`/`★★ 常见`/`★ 小众`，可空）、`equipment`（标准器械类型或关键词，可重复传参多选，可空）、`page`（≥1，默认 1）、`page_size`（1~200，默认 100） | `{list:[training_library_item（A.31）], total, page, page_size, pages, keyword, counts:{total,with_images}, options}` | 管理员分页列出官方动作（仅 `owner_user_id IS NULL`），按 id 升序；筛选值非法返回 400 |
| `POST /api/system/training-library` | JSON | 同 `POST /api/training-library` 的字段（`name`、`body_part` 必填），新增 `popularity`（必填，常用程度 code，业务字典 `training.popularity`：`3_star`/`2_star`/`1_star`），另可传 `images`（图片 key 数组，≤6，元素须形如 `exercises/<32位hex>.webp`）；`extra=forbid` | `training_library_item`（A.31，201） | 新建官方动作（`owner_user_id=NULL`、`source=official`）；与已有官方动作重名 409；常用程度非法 400 |
| `POST /api/system/training-library/images` | Multipart | `file`（必填，JPG/PNG/WebP，≤5MB） | `{key, url, thumb_url, width, height}`（201） | 上传官方动作配图：校验后转 WebP 主图（最长边 ≤1600）与缩略图（最长边 ≤480）并去 EXIF，写入公共媒体目录；非图片 400 |
| `GET /api/system/training-library/{item_id}` | 路径参数 | 无 | `training_library_item`（A.31） | 官方动作详情；不存在或非官方动作返回 404 |
| `PUT /api/system/training-library/{item_id}` | 路径参数 + JSON | 同新建的可选字段（含 `popularity`，均不可为 `null`，至少传一个），`images` 传新 key 列表时整体替换；`extra=forbid` | `training_library_item`（A.31） | 局部更新官方动作、常用程度与图片列表；常用程度非法 400，重名 409；被移除且不再被任何动作引用的图片文件自动清理 |
| `DELETE /api/system/training-library/{item_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 物理删除官方动作，同时清理该动作的全部用户启用/收藏状态与不再被引用的图片文件 |
| `GET /api/system/diet/foods` | 查询参数 | `q`（关键词，≤80，可空，匹配名称或别名）、`category_l1`（一级分类，≤64，可空）、`category_l2`（二级分类，≤64，可空）、`page`（≥1，默认 1）、`page_size`（1~100，默认 20） | `{list:[diet_food_brief + source], total, official_total, page, page_size, pages, q, category_l1, category_l2, source_counts:{来源:条数}, taxonomy:[{name, children[]}]}` | 管理员分页列出官方食物（仅 `owner_user_id IS NULL`），按 id 倒序；返回两级分类清单与各来源计数 |
| `POST /api/system/diet/foods` | JSON | 同 `POST /api/diet/foods`（名称 1~120 必填、`energy_kcal` 0~1000 必填、`protein_g`/`fat_g`/`carb_g`、`fiber_g`/`sodium_mg`、`serving_name`+`serving_grams` 成对），另必填 `category_l1` / `category_l2`（须命中 9 大类两级分类，否则 422）；`extra=forbid` | `diet_food_detail`（A.32，201） | 新建官方食物（`owner_user_id=NULL`、`source=official`）；与已有官方食物重名（规范化后）409 |
| `POST /api/system/diet/foods/ai` | JSON | `question`（1~500，必填，去首尾空白）、`extra=forbid` | `{name, alias, energy_kcal, protein_g, fat_g, carb_g, fiber_g, sodium_mg, serving_name, serving_grams}`（每 100g；可空字段口径同自定义食物） | 官方食物「问问 AI」：与用户自定义食物共用「功能键 `diet.food_ai` + 提示词 `diet_food_ai.v1`」单次结构化调用，不落库；错误码同 `POST /api/diet/foods/ai` |
| `GET /api/system/diet/foods/{food_id}` | 路径参数 | 无 | `diet_food_detail`（A.32） | 官方食物详情（编辑回填用）；不存在或非官方食物返回 404 |
| `PUT /api/system/diet/foods/{food_id}` | 路径参数 + JSON | 同 `POST /api/system/diet/foods`（整单全量字段） | `diet_food_detail`（A.32） | 整单编辑官方食物（名称/别名/分类/营养/常用份量；保留原 `source`）；重名 409，非官方食物 404 |
| `DELETE /api/system/diet/foods/{food_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 物理删除官方食物；历史饮食记录保留快照并解除 `food_id` 关联，同时清理该食物的用户收藏；非官方食物 404 |
| `GET /api/system/dictionaries/types` | 无 | 无 | `{list:[{type_key,name,description,module,hierarchical,max_depth,item_count}]}` | 业务字典类型清单（由代码注册表声明，首次访问自动幂等补齐种子） |
| `GET /api/system/dictionaries/{type_key}/items` | 路径参数 + Query | 路径 `type_key`；Query `include_disabled`（bool，默认 true） | `{type_key, list:[dict_item], tree:[dict_item + children[]]}` | 字典项列表与字典树（每个字典项 `id, code, label, name, parent_id, parent_code, sort_order, enabled, locked, extra`） |
| `POST /api/system/dictionaries/{type_key}/items` | 路径参数 + JSON | 路径 `type_key`；JSON `code`（1~64，中文/字母/数字/下划线/点/短横线）、`label`（1~128）、`parent_code`（可空，树形字典二级项必填）、`sort_order`（默认 0）、`enabled`（默认 true）；`extra=forbid` | `dict_item`（201） | 新增自定义字典项；同父级下 code 与名称唯一，重复 409；新增项 `locked=false` 可删除 |
| `PUT /api/system/dictionaries/{type_key}/items/{item_id}` | 路径参数 + JSON | 路径 `type_key`、`item_id`；JSON `label`、`sort_order`、`enabled` 均可选；`code` 仅允许原值或空，变更返回 400；`extra=forbid` | `dict_item` | 修改展示名称/排序/启停；业务表按稳定 code 存储，不改写存量 |
| `DELETE /api/system/dictionaries/{type_key}/items/{item_id}` | 路径参数 | 无 | `{ok:true, id}` | 删除自定义字典项；系统内置 `locked` 项 403，存在子项或仍被食物/补剂/动作/知识库引用时 409 |

> 用户管理口径：全部页面与接口仅管理员可访问，自动受 `/system` 与 `/api/system` 前缀门禁保护。管理员可查看所有用户并筛选分页、新建账号、编辑昵称/性别/年龄/角色/状态、启停账号、重置密码与删除账号。保护规则：不能修改/停用/删除当前登录管理员自己的角色或账号；任何降级/停用/删除操作都必须至少保留一个启用的管理员账号。删除账号为彻底删除：清理 users 行及该用户在身材、训练、游泳、舞蹈、周期、状态记录、健康档案、随记（含修订/分块）、报告、每日建议、AI 会话（含 checkpointer 线程消息）、私有角色/技能与运行记录、访问日志中的全部数据，并将会话/配置中已置空的管理员引用置空；其他用户数据不受影响。
>
> 访问痕迹口径：`user_access_logs` 记录 `login`（登录成功）、`login_failed`（登录失败且用户名存在）、`logout`（退出登录）与 `page`（已登录用户 GET 页面访问，跳过 `/api`、`/static`、`/login`、`/logout`、`/register`、`/manifest.webmanifest`、`/sw.js`、`/favicon.ico`）。写入失败只记应用日志、不影响业务请求；历史访问无法回溯，详情页只展示该表上线后的记录。活动时间线汇总最近 30 条访问与各模块动态。
>
> 表达式口径：cron 为标准五段式（分 时 日 月 星期），**星期字段只接受 mon~sun 英文缩写**，数字写法返回 400；interval 形如 `10m`/`2h`/`1d`（最小 60 秒）；date 形如 `2026-11-20 15:40` 且必须晚于当前时间。任务参数结构由代码注册表约束，多余字段返回 422。任务为实例级配置，不按用户隔离。本模块全部页面与接口仅 `管理员` 可访问（401/403 口径见 1.2）。「立即执行」为同步执行，耗时较长时请求会等待。
>
> 内置角色口径：`scope=system`，普通用户只读，管理员可增删改查。`tool_grants` / `skill_grants` / `knowledge_grants` 为 `null` 时分别使用全部已注册工具、全部平台技能、全部启用知识库；非空数组（含空数组）为显式白名单，空数组表示不使用任何工具/技能/知识库。`knowledge_grants` 元素必须是已存在的 `kb_key`；知识库范围不参与工具装配指纹，由运行时按轮注入 `search_knowledge` / `get_knowledge_chunks`，无需重建常驻图；被角色或通用对话显式引用的知识库不可删除（409）。所有工具与平台技能都可授权给任意角色，不再有“专项技能只允许某角色”的校验。`key` 创建后不可修改；删除被 `agent_conversations.persona_id` 引用的角色返回 409。通用对话配置 `agent_chat_defaults` 是单行、非角色配置，只作用于未绑定角色的普通会话，不参与角色列表与选择。
>
> 内置技能口径：平台技能固定 `scope=system`，普通用户在 `/agent/skills` 只读，管理员在 `/system/skills` 维护。代码技能定义由 `app/modules/agent/skills/platform.py` 注册，定义只读、删除 400；名称/描述/分类/斜杠别名/状态可在管理接口调整，不新增版本，保存后重建系统图。提示词技能可新建、编辑并被版本化，定义只承载 `{schema_version:1, prompt}`（1~4000 字）；声明式技能可新建、编辑并被版本化，定义仍走既有 DSL 白名单。保存/启停/删除后服务端重建常驻系统图并清空按用户图缓存，立即生效。删除被内置角色 `skill_grants` 显式引用的技能返回 409；`key` 创建后不可修改。
>
> AI 配置口径：三表为实例级配置、不挂 `user_id`，仅管理员可读写，也是运行时唯一模型配置来源；`.env` 不保存模型名、地址、密钥或模型超时。模型别名是代码、会话、报告元信息与前端下拉唯一认的标识；上游模型名只发给服务商。能力要求写死在代码里：`agent.chat` 需 `tools`，`import.vision` 需 `vision`，其余功能需 `structured_output`；页面与接口不得绕过。密钥优先用 `api_key_cipher`（`SECRET_KEY` 派生 Fernet 加密），`api_key_env` 仅引用进程环境变量；接口只回状态与掩码。每次保存自动清空运行时快照，下一次模型调用按新配置执行；多 worker 由 45 秒 TTL 兜底。`base_url` 缺协议时运行时按 `https://` 处理，库内保留用户填写的原值；删除/停用路由后该功能直接报错，不回落 `.env`。
>
> 官方动作库口径：`/system/training-library` 与 `/api/system/training-library` 仅管理员可访问，受 `/system`、`/api/system` 前缀门禁与 `get_admin_user` 双重保护。官方动作指 `training_library.owner_user_id IS NULL` 的行（全局一份，全员可见）；管理员可增删改查并维护每个动作最多 6 张图片（`images` 为有序 key 数组，第一张为封面）。图片上传后写公共媒体目录，数据库只存相对 key，`url` / `thumb_url` 为 `/media/exercises/...` 站内地址；删除或替换图片时只清理不再被任何动作引用的文件（主图 + 缩略图）。官方动作删除会级联清理 `training_library_user_state` 中对应的用户状态。用户侧接口见第 18 节。
>
> 官方食物库口径：`/system/diet` 与 `/api/system/diet/foods` 仅管理员可访问，受 `/system`、`/api/system` 前缀门禁与 `get_admin_user` 双重保护。官方食物指 `diet_foods_library.owner_user_id IS NULL` 的行（含默认导入的系统食物与管理员新建的 `source=official` 行，全员可见只读）；管理员列表/详情/编辑/删除均只作用于官方食物，用户自定义食物返回 404。重名按规范化名称在官方库内 409；新建走同一套「问问 AI」单次估算回填表单。删除官方食物仅解除历史记录的 `food_id` 关联（保留名称与营养快照）并清理 `diet_food_favorites` 收藏行。用户侧接口见第 19 节。

## 17. 内置知识库 knowledge

> 内置知识库模块独立路由前缀 `/api/knowledge`，由 `app/modules/knowledge` 提供；页面 `GET /system/knowledge` 挂在系统管理区的 `/system` 前缀下（`active=system_knowledge`，受 AdminGateMiddleware 管理员门禁保护），API 前缀不在门禁内，由 router 级 `get_admin_user` 依赖统一限制管理员访问，普通用户 401/403。只接收 Markdown 文档（`.md` / `.markdown`）：保存时同步按 Markdown 标题切块，提交后后台补向量（复用 `embed.note_chunks` → `embed.notes` 路由）；检索口径为关键词优先 + 向量补位。管理员管理页面与检索测试之外，角色/通用对话可按 `knowledge_grants` 勾选可用知识库，AI 对话通过 `search_knowledge` / `get_knowledge_chunks` 在授权范围内检索。

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /system/knowledge` | 无 | 无 | HTML 页面 | 内置知识库管理页：知识库/文档维护、.md 上传、切块预览、重建索引与检索测试 |
| `GET /api/knowledge/kbs` | 无 | 无 | `{list:[knowledge_base（A.28）], categories:[{value,label}], embedding_enabled}` | 全部知识库列表（含统计）与分类选项 |
| `POST /api/knowledge/kbs` | JSON | `kb_key`（小写字母开头，仅小写字母/数字/下划线，≤48）、`name`（1~48）、`description`（≤200）、`category`（`fitness`/`exercise`/`sex_diff`/`nutrition`/`sports_nutrition`/`recovery`/`custom`）、`status`（`active`/`disabled`）、`sort_order`（-9999~9999）；`extra=forbid` | `knowledge_base`（A.28，201） | 新建知识库；键重复返回 409 |
| `GET /api/knowledge/kbs/{kb_id}` | 路径参数 | 无 | `knowledge_base`（A.28） | 知识库详情与统计；不存在 404 |
| `PUT /api/knowledge/kbs/{kb_id}` | 路径参数 + JSON | `name`、`description`、`category`、`status`、`sort_order` 均可选；`kb_key` 不可改（多余字段 422） | `knowledge_base`（A.28） | 保存知识库信息；保存后清理检索缓存 |
| `DELETE /api/knowledge/kbs/{kb_id}` | 路径参数 | 无 | `{ok:true, deleted_documents}` | 删除知识库及其全部文档、知识块；被角色或通用对话 `knowledge_grants` 显式引用时 409 |
| `GET /api/knowledge/kbs/{kb_id}/documents` | 路径参数 | 无 | `{list:[knowledge_document（A.29，不含 content）]}` | 知识库下文档列表（按更新时间倒序） |
| `POST /api/knowledge/kbs/{kb_id}/documents` | 路径参数 + JSON | `title`（1~120，同一知识库内唯一）、`source`（≤160，可空）、`content`（Markdown 原文，非空，规范化后 ≤200000 字符）；`extra=forbid` | `knowledge_document`（A.29，含 `content`、`reindexed`，201） | 新建 Markdown 文档并同步切块，提交后排队补向量；同库同名 409 |
| `POST /api/knowledge/kbs/{kb_id}/documents/upload` | 路径参数 + Multipart | `file`（仅 `.md`/`.markdown`，≤512KB，UTF-8 优先、失败尝试 GB18030）、`title`（可选，默认文件名去后缀）、`source`（可选，默认原文件名） | `knowledge_document`（A.29，含 `content`、`reindexed`，201） | 上传 Markdown 文件入库；类型不符 400、同库同名 409 |
| `GET /api/knowledge/documents/{document_id}` | 路径参数 | 无 | `knowledge_document`（A.29，含 `content`、`content_hash`） | 文档详情与 Markdown 原文；不存在 404 |
| `PUT /api/knowledge/documents/{document_id}` | 路径参数 + JSON | `title`、`source`、`content` 均可选；`extra=forbid` | `knowledge_document`（A.29，含 `reindexed`） | 保存文档；正文 hash 变化才重建切块（未变块沿用原 id 与向量），提交后排队补向量 |
| `DELETE /api/knowledge/documents/{document_id}` | 路径参数 | 无 | `{ok:true}` | 删除文档及其全部知识块 |
| `GET /api/knowledge/documents/{document_id}/chunks` | 路径参数 | 无 | `{document_id, title, count, chunks:[{chunk_id, ordinal, heading_path, chars, start_offset, end_offset, text_hash, text}]}` | 查看文档当前切块（按序号升序） |
| `POST /api/knowledge/kbs/{kb_id}/reindex` | 路径参数 + JSON | 无 | `{ok:true, kb_id, documents, chunks, embedding_scheduled}` | 重建该库全部文档的切块（按 text_hash 复用未变块），并把向量化排队 |
| `POST /api/knowledge/kbs/{kb_id}/search-test` | 路径参数 + JSON | `query`（1~500）、`document_id`（可空，限定文档）、`limit`（可空，1~20，服务端上限 10，默认 4）；`extra=forbid` | `knowledge_search_result`（A.30） | 管理员检索测试（含停用库）；不改数据 |

> 知识库口径：`kb_key` 创建后不可修改，供角色授权与检索范围过滤；同一知识库下文档标题唯一，便于导入脚本按来源名/标题幂等。切块直接复用技能知识库的 `split_source`（`app/modules/skills_knowledge/chunking.py`）：按 ATX 标题、`heading_path`、偏移 `content[start:end]==text`、不重叠、表格按行带表头、围栏代码整块，纯标题块并入后一块；文档规范化（去 BOM、统一 LF、裁首尾空白）后的原文才是偏移基准。检索复用 `app/core/chunk_search.py` 的关键词分词/常见词过滤/标题加权 3、正文加权 1，以及 `knowledge_rag_*` 配置的条数、字数预算与短时缓存；向量参与文本为「文档标题 + 标题路径 + 正文」，存储与返回仍是原文。`GET /api/knowledge/documents/{document_id}/chunks` 的 `chunk_id` 在重建时对未变块保持不变。角色与通用对话的 `knowledge_grants` 为 `null` 时可用全部启用知识库，空数组为不使用，非空数组为 `kb_key` 白名单；范围每轮经 `RunnableConfig` 传给 `search_knowledge` / `get_knowledge_chunks`，模型只能收窄、不能扩大。

## 18. 健身动作库 training_library

> 健身动作库（`app/modules/training_library`）由「官方动作（全局一份）」与「用户自定义动作」组成：`training_library.owner_user_id IS NULL` 为官方动作（初始 859 条：838 条力量动作 + 21 条热身/康复动作，全员可见，仅管理员可在 `/system/training-library` 维护；每条官方动作带常用程度 `popularity`，3_star 157 / 2_star 473 / 1_star 229），非空为用户自定义动作（仅创建者可见，不维护常用程度，响应 `popularity/popularity_code` 为空串）。动作库保留两类分类：`力量` 与 `热身/康复`，列表支持按分类筛选。页面 `GET /training-library` 登录即可访问，桌面与手机端各一套模板（手机端入口在「我的」主页「健身工具」，桌面端入口在侧栏「个人信息与档案 → 健身动作库管理」）。每个用户对任一动作的 `enabled` / `favorited` 状态单独保存在 `training_library_user_state`（无记录按 `enabled=true`、`favorited=false`），互不影响。用户对官方动作只能查看详情、启停、收藏（`PUT` 仅接受 `enabled` / `favorited`，改内容或删除返回 403）；自定义动作可增删改查。可见范围内重名返回 409（自定义动作不能与官方动作或自己已有自定义动作重名），越权或不存在返回 404，删除为物理删除。页面列表每页 100 条（手机 50 条），底部「加载更多」按页追加，`scope` 切换「全部动作 / 收藏动作 / 我的自定义动作」。AI 对话通过只读工具 `get_training_library`（支持 `scope`）查询，通过受控写工具 `create_training_library_item` / `update_training_library_item` / `delete_training_library_item` 维护（官方动作仅可改 `enabled` / `favorited`）。

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /training-library` | 无 | 无 | HTML 页面 | 健身动作库页（桌面模板 `training_library/index.html`，手机模板 `mobile/training_library/index.html`） |
| `GET /api/training-library` | 查询参数 | `scope`（视图：`all` 全部动作（默认）/ `favorites` 收藏动作 / `mine` 我的自定义动作）、`q`（关键词，≤80，可空）、`body_part`（部位枚举，可空）、`category`（分类枚举：`力量`/`热身/康复`，可空）、`movement_pattern`（动作模式枚举，可空）、`popularity`（主流程度 code 或 label：`3_star`/`2_star`/`1_star` 或 `★★★ 最主流`/`★★ 常见`/`★ 小众`，可空；仅官方动作可命中）、`equipment`（标准器械类型或关键词，可重复传参实现多选，如 `equipment=哑铃&equipment=杠铃`；单项 ≤80、最多 50 项，可空；多选命中任意一个即返回）、`enabled`（bool，可空）、`page`（≥1，默认 1）、`page_size`（1~200，默认 100） | `{list:[training_library_item（A.31）], total, page, page_size, pages, keyword, scope, counts:{all,favorites,mine,enabled,disabled}, options:{body_parts[],categories[],movement_patterns[],equipment_types[],popularity_options:[{value,label}]}}` | 当前用户可见动作分页列表（官方 + 我的）；启用项排在前面，其余按 id 升序；`scope` 或筛选值非法返回 400 |
| `POST /api/training-library` | JSON | `name`（1~100，必填）、`body_part`（必填，枚举）、`alias`（≤160，可空）、`category`（`力量`/`热身/康复`，默认 `力量`）、`movement_pattern`（默认空串）、`target_muscles`（≤255）、`equipment`（≤160）、`steps`、`cues`、`common_mistakes`、`alternatives`、`notes`（均 ≤5000，可空）、`enabled`（默认 `true`）；`extra=forbid` | `training_library_item`（A.31，201） | 新建「我的自定义动作」（`source=user`）；与官方动作或自己已有自定义动作重名返回 409 |
| `GET /api/training-library/{item_id}` | 路径参数 | 无 | `training_library_item`（A.31） | 动作详情（官方或自己的自定义动作）；不存在或不可见返回 404 |
| `PUT /api/training-library/{item_id}` | 路径参数 + JSON | 新建的可选字段（均不可为 `null`，至少传一个）、`favorited`（bool，收藏状态）、`enabled`（bool，启用状态）；`extra=forbid` | `training_library_item`（A.31） | 局部更新：自定义动作可改内容与状态；官方动作仅接受 `enabled` / `favorited`（夹带其他字段返回 403）；重名 409，越权/不存在 404 |
| `DELETE /api/training-library/{item_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 物理删除自定义动作；官方动作返回 403；不存在或不可见返回 404 |
| `GET /media/exercises/{filename}` | 路径参数 | 无 | `image/webp` 图片流（`Cache-Control: public, max-age=31536000, immutable`） | 公开只读的动作配图：主图 `<32位hex>.webp`，缩略图 `<32位hex>-thumb.webp`；文件名不合法或文件不存在返回 404 |

> 动作库口径：`category ∈ {力量, 热身/康复}`（默认 `力量`），接口响应与请求均支持该字段，列表提供分类筛选；`body_part ∈ {胸, 背, 肩, 手臂, 下肢, 臀部, 核心, 全身, 颈部}`，`movement_pattern` 可为空或 `{水平推, 垂直推, 水平拉, 垂直拉, 膝主导, 髋主导, 单关节, 核心, 全身}`。`source` 仅后端写入（`official` 官方 / `user` 页面新建 / `ai` 助手新建），接口不接受 `user_id` / `source` / 时间字段。列表 `counts` 为当前用户全库统计（`all/favorites/mine/enabled/disabled`），不随筛选变化；`options` 为固定枚举清单（`body_parts[]` / `categories[]` / `movement_patterns[]` / `equipment_types[]`），其中 `categories` 为 `['力量','热身/康复']`，`equipment_types` 为 19 类标准器械类型（自重/哑铃/杠铃/绳索/固定器械/弹力带/史密斯机/壶铃/负重/曲杠/倒蹬机/药球/辅助器械/瑜伽垫/健腹轮/单杠/双杠/六角杠/战绳）。`equipment` 支持单值或重复传参多选：每个值传标准类型时按 `EQUIPMENT_TYPE_ALIASES` 展开多个别名做模糊匹配（如 `固定器械` 覆盖推胸机/下拉机/腿举机等，`绳索` 覆盖龙门架/拉力器，`弹力带` 覆盖阻力带），传非标准值时按单个关键词模糊匹配；多个 `equipment` 值之间取并集（OR），重复值去重，单项超过 80 字或非空项超过 50 个返回 400。动作图片只存相对 key（`exercises/<32位hex>.webp`），接口返回 `{key,url,thumb_url}`，删除不影响已有健身计划或记录。

## 19. 饮食管理 diet

> 饮食模块（`app/modules/diet`）只做「吃的记录」：系统食物库（`diet_foods_library`，系统行 `owner_user_id IS NULL`，源数据含 `cn_food_composition_v6` 中国食物成分表第 6 版、`cn_food_composition_cdc` 中国疾控中心食物营养成分查询平台补充类目，以及 `jp_mext_2020` 日本文部科学省食品标准成分表 / `usda_fdc` USDA FoodData Central / `hk_cfs` 香港食物安全中心精选的意面、拉面、奶茶等 12 条参考食物，另含管理员在 `/system/diet` 新建的 `source=official` 官方食物）+ 当前用户自定义食物（`source=custom`）；`GET /diet` 登录即可访问，桌面侧栏「饮食」（「运动」下）与手机底栏「饮食」直达。搜索与浏览只返回系统食物与本人自定义食物，他人自定义食物一律不可见（详情/修改/删除 404）；系统食物只读（修改/删除 403）；同一用户自定义食物重名（规范化后）409，不同用户可同名。接口前缀 `/api/diet` 全部按当前登录用户隔离，`extra=forbid`；`user_id` 一律从会话注入，不接受请求传入。营养快照在写入记录时按「每 100g 值 × 克数 / 100」四舍五入 1 位落库，之后改食物库不影响历史记录；删除自定义/官方食物仅把历史记录的 `food_id` 置空、保留名称与营养快照。搜索口径：名称 / 英文名 / 全拼 / 首字母 / 别名（自定义食物别名同样生成拼音与首字母）LIKE 预筛 + 应用层排序（完全一致 > 前缀 > 别名完全一致 > 名称包含 > 别名前缀 > 别名包含，同级「代表值」优先、再按名称长度与 id），PG 走 `pg_trgm` GIN 索引、SQLite 退化为 LIKE。收藏口径：`diet_food_favorites` 记录 `(user_id, food_id)` 唯一收藏，只能收藏当前可见食物；搜索/浏览/详情均回传 `is_favorited`，浏览支持 `scope=favorite` 查看我的收藏。营养素/补剂口径：`diet_supplements_library` 内置常用补剂/维生素预置目录（`scripts/seed_diet_supplements.py --ensure` 幂等补齐缺失名称，不覆盖已有条目），`diet_supplement_favorites` 按用户收藏目录条目（`(user_id, supplement_id)` 唯一），`diet_supplement_records` 保存每日纯剂量记录（名称 1~60 字、剂量 >0 且 ≤100000、最多 2 位小数、单位限 mg/g/μg/IU/mL/粒/片/袋/勺）；补剂记录不参与热量/蛋白质/脂肪/碳水统计，不进入四餐；按当前用户隔离，编辑不改日期，改名时解除目录关联，越权 404。每日目标（页面名称「目标设定」）支持手动设置四项、智能推荐（纯规则兜底，不调 LLM，`llm_enhance=false`）或 AI 推荐（`llm_enhance=true`，目标 4 档，BMR/PAL/TDEE/热量与三大营养素由后端计算，LLM 仅在非 D 模式时对 PAL 做 ±0.10 以内微调，异常回退规则值）；有运动习惯时保存训练日/休息日两套目标，`diet_goals.day_type` 为默认生效标准，具体日期可在 `diet_day_types` 按天覆盖（昨天训练日、今天休息日互不影响）；口径见 `docs/ARCHITECTURE.md` 第 8 节。导入脚本：`scripts/import_diet_foods.py --from-remote --ensure`（第 6 版，幂等，已有系统食物直接跳过）、`--cdc --ensure-cdc`（疾控补充类目，幂等，已有该来源食物直接跳过）与 `--reference --ensure-reference`（日本 MEXT / USDA FDC / 香港 CFS 精选参考食物 12 条，幂等，各来源均已有数据时跳过）。分类口径：`category_l1` 固定 9 个大类（主食谷薯、蔬菜菌藻、水果（仁果核果、柑橘浆果热带、瓜果、其他水果）、肉蛋奶蔬豆、脂肪来源（树坚果、种子、植物油、动物油脂、调味品，由原坚果种子与油脂调味合并）、零食甜点、中西餐/快餐（速冻米面、方便速食、中餐、西餐、熟食小吃）、饮品（原饮料酒水，含碳酸饮料、果汁饮料、茶饮、咖啡、乳饮及植物饮品、其他饮品、酒类）、其他），`category_l2` 为其下小类，由 `app/modules/diet/taxonomy.py` 统一映射。昨日饮食报告（`app/modules/diet_report`）：每天 01:00 由定时任务为前一天有饮食记录的启用账号生成一份（表 `diet_daily_reports`，同一用户同一饮食日一条）；`GET /diet/report` 为独立报告页（桌面模板 `diet/report.html`，手机模板 `mobile/diet/report.html`），`GET /diet` 服务端注入入口数据 `diet_report_entry`，报告页支持按日期回看与手动重新生成；营养估算为 AI 估算与食物库核算混合，仅作方向参考。

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `GET /diet` | 无 | 无 | HTML 页面 | 饮食管理页（桌面模板 `diet/index.html`，手机模板 `mobile/diet/index.html`，`active=diet`）；页面底部注入「昨日饮食报告」入口（`diet_report_entry`：`{date, status, unread, summary, intake_kcal, has_record, generated_at, subtitle}`），整卡跳转 `/diet/report` |
| `GET /diet/report` | 查询参数 | `date`（YYYY-MM-DD，可空，默认昨天；晚于昨天按昨天处理） | HTML 页面 | 昨日饮食报告页（桌面模板 `diet/report.html`，手机模板 `mobile/diet/report.html`，`active=diet`）：总结、热量与三大营养素文字对照、四类营养素观察、点评建议与数据说明；支持日期切换与重新生成 |
| `GET /api/diet/foods/search` | 查询参数 | `q`（关键词，≤60，可空；空串返回空列表）、`limit`（1~50，默认 20） | `{keyword, list:[diet_food_brief（A.32）]}`，`list[].matched_by` 为命中来源中文标签 | 搜索可见食物（名称/英文名/全拼/首字母/别名）；`%` `_` 按字面量转义 |
| `GET /api/diet/foods` | 查询参数 | `category_l1`（一级分类，≤64，可空）、`category_l2`（二级分类，≤64，可空）、`scope`（`all`/`system`/`custom`/`favorite`，默认 `all`）、`page`（≥1，默认 1）、`page_size`（1~100，默认 30） | `diet_food_browse`（A.32） | 按分类/范围分页浏览食物库（`scope=favorite` 为当前用户收藏），并返回大类及小类两级计数、系统/自定义/收藏总数 |
| `POST /api/diet/foods` | JSON | `name`（1~120，必填）、`alias`（≤160，可空）、`energy_kcal`（0~1000，必填）、`protein_g`/`fat_g`/`carb_g`（0~100，默认 0）、`fiber_g`（0~100，可空）、`sodium_mg`（0~100000，可空）、`serving_name`（≤32）+ `serving_grams`（>0~5000，需成对）；`extra=forbid` | `diet_food_detail`（A.32，201） | 新建自定义食物（每 100g 营养素 + 别名 + 常用份量；未传份量时默认「100 克」）；同用户重名 409 |
| `POST /api/diet/foods/ai` | JSON | `question`（1~500，必填，去首尾空白）、`extra=forbid` | `{name, alias, energy_kcal, protein_g, fat_g, carb_g, fiber_g, sodium_mg, serving_name, serving_grams}`（与新建自定义食物字段口径一致，每 100g；`fiber_g`/`sodium_mg`/`serving_grams` 可空） | 自定义食物「问问 AI」：单次结构化 LLM 调用（功能键 `diet.food_ai`，提示词 `diet_food_ai.v1`）估算食物营养，不落库；无法识别为食物 400，模型调用失败 502，功能路由未配置 503 |
| `GET /api/diet/foods/{food_id}` | 路径参数 | 无 | `diet_food_detail`（A.32） | 食物详情（含全部营养素、GI、其余营养素、常用份量、是否已收藏）；不存在或属于他人 404 |
| `POST /api/diet/foods/{food_id}/favorite` | 路径参数 | 无 | `{ok:true, food_id, favorited:true}` | 收藏一个可见食物（幂等，重复收藏不新增行）；不存在或属于他人 404 |
| `DELETE /api/diet/foods/{food_id}/favorite` | 路径参数 | 无 | `{ok:true, food_id, favorited:false}` | 取消收藏一个可见食物（幂等，未收藏也返回成功）；不存在或属于他人 404 |
| `PUT /api/diet/foods/{food_id}` | 路径参数 + JSON | 同新建的可选字段（至少传一个；`name`/`alias`/营养/份量均可选），`serving_name` 与 `serving_grams` 仍需成对；`extra=forbid` | `diet_food_detail`（A.32） | 修改本人自定义食物（改名或改别名时重建拼音/首字母/别名）；系统食物 403，越权 404，重名 409 |
| `DELETE /api/diet/foods/{food_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 删除本人自定义食物（物理删除，历史记录保留快照并解除关联）；系统食物 403，越权 404 |
| `GET /api/diet/daily` | 查询参数 | `date`（YYYY-MM-DD，可空，默认服务端当天） | `diet_daily_summary`（A.32） | 某日饮食汇总：目标、已摄入、剩余、按餐次（早餐/午餐/晚餐/加餐）分组的明细与条数，以及当日营养素/补剂记录与预置目录 |
| `GET /api/diet/report` | 查询参数 | `date`（YYYY-MM-DD，可空，默认服务端当天） | `{date, status, stale, unread, report, facts_summary, generated_at, error}`：`status` 为 `none`/`generating`/`ready`/`failed`；`report` 为 `{summary, macro:{items[]{key,label,level,level_tone,intake,target,unit,comment}}, groups[]{key,label,desc,verdict,summary,items[]{name,role,level,level_tone,amount_text,note,confidence,source}}, highlights[], suggestions[]{title,detail}, caveats[]}`（仅 `ready` 时返回）；`facts_summary` 为 `{goal, intake, meal_count, meal_labels, food_count, supplement_count, has_record}`；`error` 为 `{code, message}` 或 null | 读取某天的昨日饮食报告（无行返回 `status=none`）；`stale` 为当前记录重算 facts 哈希与报告生成时不一致（记录有更新）；只读，不改变未读状态 |
| `POST /api/diet/report/regenerate` | JSON | `date`（YYYY-MM-DD，可空，默认昨天）；`extra=forbid` | 同 `GET /api/diet/report` | 手动重新生成某天报告（一次 LLM 结构化调用，功能键 `diet.daily_report`，提示词 `diet_daily_report.v2`）；仅允许昨天及更早且当天有饮食记录（有记录但未生成也可触发生成）；今天/未来或无记录 400，生成中 409，60 秒内同数据复用，模型失败 502 并记为 failed |
| `POST /api/diet/report/viewed` | JSON | `date`（YYYY-MM-DD，可空，默认昨天）；`extra=forbid` | 同 `GET /api/diet/report` | 标记某天报告已查看（幂等），清除饮食页入口未读标识 |
| `GET /api/diet/records` | 查询参数 | `date`（YYYY-MM-DD，可空，不传为全部记录归档）、`page`（≥1，默认 1）、`page_size`（1~100，默认 20） | `{list:[diet_record（A.32）], total, page, page_size, pages}` | 本人饮食记录分页列表（按日期过滤时校验日期格式，按 `record_date DESC, id DESC` 排序） |
| `POST /api/diet/records` | JSON | `record_date`（可空，默认服务端当天）、`meal_type`（`breakfast`/`lunch`/`dinner`/`snack`，必填）、`food_id`（>0，必填）、`amount_g`（>0 且 ≤5000，必填，服务端下限 0.1g）、`unit_name`（≤32，可空）、`unit_count`（>0~999，可空）、`note`（≤200，可空）；`extra=forbid` | `diet_record`（A.32，201） | 新增一条饮食记录；按食物库每 100g 值 × 克数写入营养快照；食物不存在或属于他人 404 |
| `PUT /api/diet/records/{record_id}` | 路径参数 + JSON | 上述字段均可选（至少传一个，非空校验同新建）；`extra=forbid` | `diet_record`（A.32） | 修改本人记录（日期/餐次/食物/克数/份量/备注）；改食物或克数时重算营养快照（食物已被删除时按新克数等比缩放旧快照）；越权 404 |
| `DELETE /api/diet/records/{record_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 删除本人饮食记录；不存在或属于他人 404 |
| `POST /api/diet/supplements/catalog/{supplement_id}/favorite` | 路径参数 | 无 | `{ok:true, supplement_id, favorited:true}` | 收藏一个常用营养素/补剂目录条目（幂等）；目录条目不存在 404 |
| `DELETE /api/diet/supplements/catalog/{supplement_id}/favorite` | 路径参数 | 无 | `{ok:true, supplement_id, favorited:false}` | 取消收藏一个常用营养素/补剂目录条目（幂等）；目录条目不存在 404 |
| `POST /api/diet/supplements` | JSON | `record_date`（YYYY-MM-DD，可空，默认服务端当天）、`supplement_id`（>0，可空，关联预置补剂目录，不存在 404）、`name`（1~60，必填，去首尾空白）、`amount`（>0 且 ≤100000，必填，最多 2 位小数）、`unit`（`mg`/`g`/`μg`/`IU`/`mL`/`粒`/`片`/`袋`/`勺`，默认 `mg`）；`extra=forbid` | `diet_supplement_record`（A.32，201） | 新增一条营养素/补剂记录（纯剂量，不参与热量与宏量营养统计） |
| `PUT /api/diet/supplements/{record_id}` | 路径参数 + JSON | `name`（1~60）、`amount`（>0 且 ≤100000，最多 2 位小数）、`unit`（同白名单），均可选且至少传一个；`extra=forbid`（不接受日期） | `diet_supplement_record`（A.32） | 修改本人营养素/补剂记录；改名时解除目录关联；不存在或属于他人 404 |
| `DELETE /api/diet/supplements/{record_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 删除本人营养素/补剂记录；不存在或属于他人 404 |
| `GET /api/diet/goal` | 查询参数 | `date`（YYYY-MM-DD，可空，默认服务端当天） | `diet_goal_info`（A.32） | 读取目标设定：已保存结构（训练日/休息日两套、模式、档位、PAL、推荐快照）、指定日期生效标准与四项数值 |
| `GET /api/diet/goal/ai/context` | 无 | 无 | `diet_goal_ai_context`（A.32） | 推荐前置数据（只读，不落库、不调 LLM）：基础资料（含缺失项清单）与近 30 天力量/有氧运动统计（时长与每周训练天数保留 1 位小数），并在基础资料齐全时返回 BMR 预览 |
| `POST /api/diet/goal/ai/preview` | JSON | `goal_type`（`mild_lose`/`standard_lose`/`maintain`/`gain`，必填）、`exercise_mode`（`A`/`B`/`C`/`D`，默认 `D`）、`steps`（0~100000，可空）、`gender`（`男`/`女`，可空，覆盖自动读取）、`age`（10~120，可空）、`height_cm`（100~250，可空）、`weight_kg`（20~300，可空）、`body_fat_pct`（0~100，可空）、`strength_freq`（0~14，默认 0）、`strength_min`（0~600，默认 0）、`aerobic_freq`（0~14，默认 0）、`aerobic_min`（0~600，默认 0）、`training_days`（1~7，可空，支持 1 位小数，自动推导）、`llm_enhance`（bool，默认 `true`；`false` 为智能推荐纯规则，`true` 为 AI 推荐）、`accepted_pal`（1.15~1.9，可空，仅复用已校验值）、`default_day_type`（`training`/`rest`，可空，preview 忽略）；`extra=forbid` | `diet_goal_ai_preview`（A.32） | 计算推荐目标并返回完整预览（BMR/PAL/TDEE/训练日与休息日/周均/调整说明/兜底标记/`recommend_mode`），不落库；BMI < 18.5 选减脂、基础资料缺失或无法满足宏量下限返回 400 |
| `POST /api/diet/goal/ai/apply` | JSON | 同 `POST /api/diet/goal/ai/preview` | `diet_goal_info`（A.32） | 使用同一入参由后端重新计算并校验后落库（`mode=auto`，写入训练日+休息日两套目标与推荐快照，无运动习惯时仅单套目标；`default_day_type` 保存为默认生效标准，单套强制 `rest`，并清空 `diet_day_types` 历史按日覆盖）；校验失败 400 不写库 |
| `PUT /api/diet/goal/day-type` | JSON | `date`（YYYY-MM-DD，必填）、`day_type`（`training`/`rest`，必填）；`extra=forbid` | `diet_goal_info`（A.32） | 按日期切换生效标准：只 upsert `diet_day_types(user_id, target_date)` 该日记录，返回该日生效目标；当前目标未区分训练日/休息日（手动或单套）返回 400 |
| `PUT /api/diet/goal` | JSON | `target_kcal`（500~8000）、`protein_g`/`fat_g`/`carb_g`（0~1000），四项均必填；`extra=forbid` | `diet_goal_info`（A.32） | 保存目标设定（手动填写四项）：覆盖推荐目标并清空 `rest_*`、`goal_subtype`、`pal`、`meta` 与 `diet_day_types` 按日覆盖，恢复单套目标，`day_type` 回落 `rest`；缺项返回 400 且不改库 |

## 20. 文件 file

> 统一文件模块（`app/modules/file`）：图片上传、读取、删除的公共入口，前缀 `/file`。图片字节存本地磁盘（`UPLOAD_DIR`，容器内 `/app/uploads`，宿主机 `./uploads` 挂载），数据库表 `files` 只存元数据（`storage_key` / `thumb_key` / 尺寸 / `sha256`）。上传时服务端统一校验（仅 JPG/PNG/WebP，单张 ≤ 5MB，最长边压到 1600）、按 EXIF 方向旋正并剥离 EXIF、转 WebP 并生成缩略图（最长边 ≤ 480）；`purpose` 仅作分类（`body_photo` / `diet_photo` / `training_photo` / `exercise_photo` / `avatar` / `chat_image` / `other`），权限一律按上传者隔离：读/删非本人文件返回 404。返回的 `url` / `thumb_url` 是站内相对地址，前端不接触存储 key 与域名。存储走 `storage.py` 的 `StorageBackend` 抽象，后续切对象存储只需新增实现。

| 路由地址 | 传参格式 | 请求字段 | 响应字段 | 简述作用 |
| --- | --- | --- | --- | --- |
| `POST /file/upload` | Multipart | `file`（必填，JPG/PNG/WebP，≤5MB）、`purpose`（可空，默认 `other`；枚举见上） | `file_object`（A.33） | 上传一张图片：转码去 EXIF、生成缩略图、写元数据，返回文件对象 |
| `GET /file/{file_id}/thumb` | 路径参数 | 无 | `image/webp` 图片流（`Cache-Control: private, max-age=86400`） | 读取本人文件的缩略图（最长边 ≤480）；不存在或属于他人 404 |
| `GET /file/{file_id}` | 路径参数 | 无 | `image/webp` 图片流（`Cache-Control: private, max-age=86400`） | 读取本人文件原图（最长边 ≤1600）；不存在或属于他人 404 |
| `DELETE /file/{file_id}` | 路径参数 | 无 | `{ok:true, deleted_id}` | 删除本人文件（元数据 + 存储中的原图与缩略图）；不存在或属于他人 404 |

## 21. 响应对象字典

### A.1 分页包

| 字段 | 说明 |
| --- | --- |
| `list` | 当前页数据数组 |
| `total` | 总条数 |
| `page` | 当前页码 |
| `page_size` | 每页条数 |
| `pages` | 总页数；无数据为 0 |

### A.2 错误响应

| 字段 | 说明 |
| --- | --- |
| `code` | `BAD_REQUEST` / `UNAUTHORIZED` / `FORBIDDEN` / `NOT_FOUND` / `REQUEST_FAILED` / `VALIDATION_ERROR` |
| `error` | 中文错误文案 |

### A.3 导入错误项

| 字段 | 说明 |
| --- | --- |
| `sheet` | Sheet 名；JSON 导入固定为 `JSON` |
| `row` | 行号（从 1 起） |
| `column` | 中文列名 |
| `reason` | 失败原因 |

### A.4 训练对象 TrainingPlan

| 字段 | 说明 |
| --- | --- |
| `id`、`date`、`status`、`remark`、`warm_up` | 主键、日期、两态、备注、热身动作（≤255，可空） |
| `start_time`、`end_time`、`duration_s` | 起止时间、时长（秒） |
| `avg_heart_rate`、`max_heart_rate`、`calories` | 平均/最大心率、热量 |
| `item_count`、`total_sets`、`total_volume` | 动作数、总组数（Σ 各行 `sets`）、总容量（Σ 各行 重量 × 组数 × 每组个数首段数字） |
| `items[]` | `{id, sort, exercise_name, remark, groups[]{id, sort, weight_kg, sets, reps}}`；`remark` 为动作级一句话备注，可空；`groups` 为多行负荷（每项字段均可空，按 `sort` 升序）；出参不再返回平铺 `weight_kg`/`sets`/`reps`，也不含已删除的部位/目标重量 |
| `note` | `{id, rating, best_movement, notes, next_steps, status_text}` 或 `null`；`status_text` 为旧版自由文本，仅历史数据 |

### A.5 游泳对象 SwimRecord

| 字段 | 说明 |
| --- | --- |
| `id`、`date`、`status`、`remark`、`practice_plan` | 主键、日期、两态、备注、练习计划（≤2000，可换行，计划/记录均可填） |
| `start_time`、`end_time` | 起止时间；兼容历史数据保留，游泳页与详情自 2026-12-05 起不再展示 |
| `distance_m`、`duration_s`、`pace` | 距离、时长（整数秒）、配速（min/100m，派生）；时长由 `duration_min`/`duration_sec` 换算 |
| `total_strokes`、`laps`、`avg_stroke_rate` | 总划水、趟数、平均划频（次/分，未填时派生） |
| `main_stroke`、`main_stroke_label` | 主泳姿 key 与中文名 |
| `avg_heart_rate`、`max_heart_rate`、`calories` | 平均/最高心率、热量 |
| `note` | `{id, rating, stroke_insight, notes}` 或 `null` |

### A.6 舞蹈对象 DanceRecord

| 字段 | 说明 |
| --- | --- |
| `id`、`date`、`status`、`remark` | 主键、日期、两态、备注 |
| `start_time`、`end_time`、`duration_s` | 起止时间、时长（秒） |
| `dance_type`、`stars`、`teacher`、`style` | 舞种、星级、老师、风格 |
| `avg_heart_rate`、`max_heart_rate`、`calories` | 平均/最大心率、热量 |
| `note` | `{id, rating, video_effect, notes}` 或 `null` |

### A.7 状态记录对象 StateRecord

| 字段 | 说明 |
| --- | --- |
| `id`、`date`、`remark` | 主键、日期、描述 |
| `star` | 星级（0~5 或 null），仅肌肉疼痛 / 炎症 / 恢复有值；食欲与情绪恒为 `null` |
| `level` | 食欲五档键（`none`/`low`/`normal`/`slightly_high`/`high` 或 null），仅 `type=appetite` 有值；其余类型为 `null` |
| `level_label` | 食欲中文标签（`无食欲`/`食欲冷淡`/`食欲正常`/`食欲略高`/`食欲亢奋`），未评或非食欲为 `null` |
| `state` | 情绪四象限键数组（可多选、可为空），仅 `type=mood` 有值；其余类型为 `[]` |
| `state_labels` | `state` 对应的中文全文数组，如 `["消极高唤醒（焦虑、易怒、敏感）"]`；其余类型为 `[]` |
| `type`、`type_label` | 类型 key 与中文标签（食欲/肌肉疼痛/炎症/情绪/恢复） |
| `created_at`、`updated_at` | 创建/更新时间 |

### A.8 身材快照 BodySnapshot

| 字段 | 说明 |
| --- | --- |
| 19 个指标 key | 每个为 `{value, record_date, delta, prev_value}`；key 见 3.1 |
| `bmi`、`bmi_state` | BMI 与状态（偏轻/正常/超重/肥胖） |
| `latest_dates` | `{basic, goal, girth, target}` 各组最新日期 |
| `metrics`、`labels` | 指标 key 数组与 key→中文标签映射（仅最新接口返回） |

### A.9 总览聚合 OverviewAggregate

| 字段 | 说明 |
| --- | --- |
| `granularity`、`date`、`start`、`end` | 粒度、锚点日期、窗口起止 |
| `days[]` | `{date, weekday, sports{fitness, swim, dance}}` |
| `sports` 单项 | `{plans, records, minutes, kcal, remarks[], items[]{id, status, tag, main, minutes, remark}}`；`tag` 为「计/记」 |
| `stats` | `{records, plans, minutes, kcal, days, per_sport{fitness, swim, dance}}` |
| `chart` | `{labels[], fitness[], swim[], dance[]}`；`day` 粒度为 `null` |

### A.10 周期月历 CycleCalendar

| 字段 | 说明 |
| --- | --- |
| `year`、`month`、`days[]` | 年月与逐日数据 |
| `days` 单项 | `{date, phase_key, phase_label, phase_source, sport_level, sport_label, hormone_text, is_period, period_state, period_label, pain_level, pain_recorded, note, is_recorded_start, cycle_day, segment_source}`；`hormone_text` 为当前阶段双份文案中的一份（含换行，70 字内）；`pain_level` 可空（仅经期可写）；`note` 为当日 note 或 null |
| `phase_key` 取值 | `menstrual`（经期）/ `follicular`（卵泡期）/ `follicular_pre`（排卵前期）/ `ovulation_day`（排卵日）/ `follicular_post`（排卵后期）/ `luteal_early`（黄体期前期）/ `luteal_mid`（黄体期中期）/ `luteal_late`（黄体期后期） |
| `overview` | `{has_records, reference_cycle_length, reference_period_length, latest_cycle_length, latest_period_length, next_period, overdue_days, ovulation_date, cycle_day_today, cycle_length_today, today_source, progress}` |
| `today` | `{date, phase_key, phase_label, sport_level, sport_label, note}` |

### A.11 会话对象 Conversation

| 字段 | 说明 |
| --- | --- |
| `id`、`title`、`model_name` | 主键、标题、会话级模型（可空） |
| `thread_id` | LangGraph 线程 UUID（checkpointer 键） |
| `kind` | `default` 普通会话 / `persona` 角色会话；由 `persona_id` 派生，不落库 |
| `persona_id` / `persona_name` / `persona_version_no` / `persona_status` | 角色会话绑定的角色、显示名、创建时版本号、角色当前状态；普通会话均为 `null` |
| `last_message_at`、`created_at` | 最近消息时间、创建时间 |
| `pinned` | 是否置顶；置顶会话在列表中优先展示 |

### A.12 AI 导入结果

| 字段 | 说明 |
| --- | --- |
| `ok` | 是否成功 |
| `payload` | 规范化后的识别结果：健身 `{plans:[...]}`，游泳/舞蹈 `{records:[...]}` |
| `ai` | `{model, prompt_version, elapsed_ms, warnings[]}` |
| `imported`、`created_ids[]`、`failed[]` | 导入条数、新建 id、失败明细（A.3） |
| `message` | 无可导入记录或校验未通过时的说明（可选） |
| 健身额外 | `items_imported`（动作数）、`training_ids`（等同 `created_ids`） |

### A.13 批量导入结果

| 变体 | 字段 |
| --- | --- |
| 健身 Excel/JSON | `{ok, imported, created_ids[], items_imported, failed[]}` |
| 游泳/舞蹈 Excel/JSON | `{ok, imported, created_ids[], failed[]}` |
| 身材 Excel | `{ok, imported, failed[]}` |

### A.14 技能对象

| 字段 | 说明 |
| --- | --- |
| `id` | 技能主键 |
| `scope` | `system` 平台 / `user` 用户私有 |
| `key` | 稳定技能键，工具名为 `skill_<key>` |
| `name` / `slash_alias` | 显示名 / 斜杠别名（用户技能可空） |
| `description` / `category` | 能力描述 / 分类 |
| `kind` | `code` 平台代码技能 / `declarative` 平台声明式技能 / `prompt` 平台或用户提示词技能 |
| `status` | `draft` / `active` / `disabled` / `archived` |
| `current_version_no` / `version_no` | 当前发布版本 / 本次返回版本 |
| `published` / `can_edit` / `can_delete` | 是否已发布 / 当前调用方是否可编辑 / 是否可删除；普通用户接口的平台技能均为否；管理员接口平台技能 `can_edit=true`，代码技能仅可编辑元数据、定义只读；平台提示词/声明式可编辑、删除；用户提示词技能可编辑，用户历史声明式技能只可删除 |
| `definition` | 平台声明式 DSL、平台/用户提示词 `{schema_version,prompt}`；平台代码技能为 `{kind:"code", code_key}` 或空 |
| `updated_at` | 更新时间 |

### A.15 技能运行记录

| 字段 | 说明 |
| --- | --- |
| `id` / `skill_id` / `version_no` | 运行主键、技能与版本 |
| `scope` / `name` / `kind` / `version` / `skill` | 试运行结果中的技能元信息 |
| `trigger` / `status` | `slash` / `model` / `test`；`ok` / `insufficient_data` / `invalid_args` / `failed` |
| `args` / `parse` | 归一化参数 / 解析元信息（model、prompt_version、strategy、耗时、warnings） |
| `sample_size` / `duration_ms` | 样本条数 / 执行耗时 |
| `error_code` / `error_message` | 失败错误码与说明 |
| `range` / `outputs` / `facts` / `summary` / `caveats` | 技能结果契约；试运行和运行记录接口返回；提示词技能 `range=null`、`outputs=[]`、`sample_size=0`、`summary` 为提示词指令 |

### A.16 报告视图 ReportView

| 字段 | 说明 |
| --- | --- |
| `type` / `type_label` | `weekly` / `monthly` 与中文「周报 / 月报」 |
| `period{type,label,start,end,as_of,partial,range_label}` | 周期信息；未结束周期 `partial=true`，`as_of` 为事实截止日 |
| `facts` | 事实快照：`metrics`（key → `{key,label,value,unit,display}`）、`cards[]{key,label,value,unit,display,delta_text,delta_dir}`、`totals` / `prev_totals`、`sports{fitness,swim,dance}`、`body{weight,body_fat,waist,hip}`、`state{types,pain_days,mood_low_days,mood_negative_days}`、`cycle`（可空）、`weekly_breakdown`（月报）、`notes`、`completeness`、`kcal_scope` / `kcal_note`；`state.types.mood` 的 `avg` 恒为 `null`，另带 `states{中文状态: 天数}` |
| `report` | 可空；无报告或已删除时为 `null`。含 `id` / `type` / `type_label` / `period_start` / `period_end` / `period_label` / `status` / `mode` / `headline` / `narrative` / `stale` / `generated_at` / `model_name` / `prompt_version` / `attempts` / `error{code,message}` |
| `report.status` / `mode` | `generating` / `ready` / `failed`；`ai` / `rule`（规则文案，未调模型） |
| `report.narrative` | `{headline,summary,highlights[]{title,detail,evidence[]},watchouts[]{...},next_actions[]{...},caveats[],cycle_note}`；`evidence` 为 `facts.metrics` 的真实 key |
| `status` / `stale` / `auto_enabled` | 页面状态（`none` / `generating` / `ready` / `failed` / `deleted`）、数据是否已过期、自动生成是否启用 |

### A.17 定时任务对象 ScheduledJob

| 字段 | 说明 |
| --- | --- |
| `id` / `job_key` / `name` | 主键、代码注册表任务键、显示名 |
| `job_desc` / `available` | 注册表里的任务说明；`available=false` 表示该任务键已从代码中移除 |
| `trigger_type` / `trigger_expr` | `cron` / `date` / `interval` 与原始表达式 |
| `trigger_display` | 中文描述，如「每周一 08:00」「每月 1 日 08:00」「每 10 分钟」 |
| `timezone` | 触发时区 |
| `params` | 任务参数对象（结构由注册表 schema 约束） |
| `enabled` | 是否启用（停用时不注册内存作业） |
| `misfire_grace_seconds` | 错过宽限秒数；`null` 表示用全局默认 |
| `next_run_at` | 下次触发时间；调度器未运行时为 `null` |
| `last_run_at` / `last_status` / `last_status_label` | 上次执行时间与结果（`success` 成功 / `failed` 失败 / `skipped` 已跳过 / `running` 执行中） |
| `last_message` / `last_duration_ms` / `run_count` | 上次结果摘要、耗时、累计执行次数（含手动） |

### A.18 执行记录对象 JobRun

| 字段 | 说明 |
| --- | --- |
| `id` / `job_id` / `job_key` / `job_name` | 记录主键、所属任务（可空）、任务键与显示名 |
| `source` / `source_label` | `schedule` 定时 / `manual` 手动 / `cli` 命令行 |
| `status` / `status_label` | `running` / `success` / `failed` / `skipped` 与中文标签 |
| `started_at` / `duration_ms` | 开始时间与耗时 |
| `message` | 结果摘要或失败原因 |

> 导入语义：失败行/计划只记录错误，不阻断其他行；健身、游泳、舞蹈导入一律落 `recorded`，不覆盖已有数据。

### A.19 每日训练建议 DailyAdviceView

| 字段 | 说明 |
| --- | --- |
| `date` | 建议所属日 |
| `status` / `mode` | `none`（未生成）/ `generating` / `ready` / `failed`；`ai`（模型生成）/ `rule`（无数据规则文案） |
| `verdict` / `focus` / `intensity` | 自由文本（未生成为 `null`）：结论以 `适合` / `适合但收敛` / `克制` / `休息` 开头；训练安排可写动作方向、部位与避让；强度以 `很低` / `低` / `中` / `高` / `很高` 开头，后接 RPE/时长说明 |
| `body_parts` | 建议的健身部位数组，最多 2 个；休息、纯有氧或今日已练力量时为空数组（2026-12-21 起不再按最近训练动作的部位自动移除） |
| `text` | 侧栏五句自然表达：今天练不练与强度 / 按计划或习惯的训练安排 / 最近一次运动播报 / 健康档案与状态提示 / 鼓励；每行以 `- ` 开头、行间用 `\n` 分隔、句末不带句号 |
| `tag` | 标签色语义 `good` / `average` / `rest`：`适合` 为 `good`，`适合但收敛` 与 `克制` 为 `average`，`休息` 为 `rest` |
| `generated_at` | 生成完成时间；未生成为 `null` |
| `viewed_at` | 用户最近查看时间；未查看/未生成为 `null` |
| `unread` | 是否存在当天新生成且未查看的建议；仅 `status="ready"` 且有正文时可能为 `true` |
| `error` | 失败时 `{code, message}`，否则为 `null` |

### A.20 角色对象 Persona

| 字段 | 说明 |
| --- | --- |
| `id` / `scope` / `key` | 主键、`system` 平台内置 / `user` 用户私有、稳定角色键 |
| `name` / `description` | 角色显示名、角色定位 |
| `status` | `active` / `disabled` |
| `sort_order` | 平台角色排序；用户角色为 0 |
| `current_version_no` / `version_no` | 当前生效版本 / 本次返回版本 |
| `published` | 返回版本是否已发布 |
| `can_edit` / `can_delete` | 当前用户是否可编辑/删除；平台角色均为否 |
| `conversation_count` | 当前用户角色被角色会话引用的数量；平台角色固定为 0，供删除前确认是否一并删除会话 |
| `definition` | 角色定义 `{schema_version:1, prompt}`；平台角色只读展示 |
| `updated_at` | 更新时间 |

### A.21 内置角色管理对象 SystemPersona

| 字段 | 说明 |
| --- | --- |
| `id` / `scope` / `key` / `name` / `description` | 主键、固定 `system`、稳定角色键、显示名、角色定位 |
| `status` / `sort_order` | `active` / `disabled`；内置角色排序 |
| `current_version_no` / `version_no` / `published` | 当前生效版本、本次返回版本、是否已发布 |
| `definition` | `{schema_version:1, prompt}` |
| `tool_grants` / `skill_grants` / `knowledge_grants` | 管理员配置的原始白名单；`null` 表示全部已注册工具/平台技能/启用知识库，空数组表示不使用 |
| `default_tools` / `default_skills` / `default_knowledge` | 该角色默认可用（全量）的工具名、技能键与知识库键 |
| `effective_tools` / `effective_skills` / `effective_knowledge` | 当前实际生效的工具名、技能键与知识库键（显式白名单与现存清单取交集） |
| `tool_count` / `skill_count` / `knowledge_count` | 实际生效数量 |
| `conversation_count` | 已绑定该角色的会话数；大于 0 时不可删除 |
| `can_edit` / `can_delete` | 管理员接口固定 `can_edit=true`；`can_delete=conversation_count==0` |
| `updated_at` | 更新时间 |

### A.22 内置技能管理对象 SystemSkill

| 字段 | 说明 |
| --- | --- |
| `id` / `scope` / `key` / `tool_name` | 主键、固定 `system`、稳定技能键、模型工具名 `skill_<key>` |
| `name` / `slash_alias` / `description` / `category` | 显示名、斜杠别名（可空）、能力描述、分类（`body`/`swim`/`fitness`/`dance`/`profile`/`custom`） |
| `kind` / `status` | `code` 平台代码技能 / `declarative` 平台声明式技能 / `prompt` 平台提示词技能；`active` / `disabled` |
| `current_version_no` / `version_no` / `published` | 当前生效版本、本次返回版本、是否已发布 |
| `definition` | 声明式原始 DSL；提示词固定 `{schema_version:1, prompt}`；代码技能固定 `{kind:"code", code_key}` |
| `run_count` | 跨用户累计运行次数（只读审计，不返回用户身份） |
| `can_edit` / `can_edit_definition` / `can_delete` | 平台技能均可编辑元数据；`can_edit_definition` 仅提示词/声明式为 `true`，代码技能定义只读；代码技能不可删除 |
| `updated_at` | 更新时间 |

### A.23 通用对话配置对象 DefaultChat

| 字段 | 说明 |
| --- | --- |
| `id` / `key` / `name` | 固定 `default`、`default_chat`、`通用对话`；不是角色 id/键 |
| `description` | 配置说明；固定“所有未绑定角色的普通会话统一使用本配置” |
| `is_default_chat` | 固定 `true`，页面据此渲染伪条目并隐藏角色字段 |
| `tool_grants` / `skill_grants` / `knowledge_grants` | 原始白名单；`null` 表示全部工具/平台技能/启用知识库，空数组表示不使用 |
| `default_tools` / `default_skills` / `default_knowledge` | 平台当前全部已注册工具名、平台技能键与知识库键 |
| `effective_tools` / `effective_skills` / `effective_knowledge` | 当前实际生效范围（显式白名单与现存清单取交集） |
| `tool_count` / `skill_count` / `knowledge_count` | 实际生效数量 |
| `can_edit` / `can_delete` | 固定 `true` / `false`；通用对话不是角色，不可删除 |
| `updated_at` | 最后保存时间；从未保存时为 `null` |

### A.24 随记对象 Note

| 字段 | 说明 |
| --- | --- |
| `id` | 主键 |
| `note_type` / `type_label` | `sticky` 便签 / `note` 笔记；`type_label` 为中文 |
| `title` | 标题；便签可空，笔记必填 |
| `summary` | 摘要，用户手填，可空（仅笔记使用） |
| `content` | 正文 Markdown 源码；分页列表不返回，仅便签列表、详情与新建/编辑返回 |
| `color` | 便签底色，取值 `paper`/`butter`/`mint`/`sky`/`blossom`/`lilac`/`peach`；笔记恒为 `paper` |
| `pinned` | 是否置顶；便签置顶后单独展示在便签墙顶部一栏，笔记置顶后排在列表最前并带强调底色与「置顶」标识 |
| `sort` | 排序权重，越小越靠前；`null` 表示未排序，落到更新时间倒序 |
| `char_count` | 正文字数（非空白字符） |
| `created_at` / `updated_at` | 创建 / 更新时间 |

### A.25 周视图包 SportWeek

| 字段 | 说明 |
| --- | --- |
| `granularity` | 固定 `week` |
| `date` | 请求传入的锚点日 |
| `start` / `end` | 锚点日所在 ISO 周的周一 / 周日 |
| `days[]` | 固定 7 项，周一起；字段 `date`、`weekday`（周一~周日）、`plans`、`records`、`minutes`、`kcal`、`list[]` |
| `days[].list[]` | 该日全部计划/记录，元素为对应运动对象（训练 A.4 / 游泳 A.5 / 舞蹈 A.6），可直接打开编辑 |
| `stats` | 周合计 `{plans, records, minutes, kcal}`；`plans` 只计数，`minutes` / `kcal` 只累计 `recorded` |

### A.26 用户管理对象 SystemUser

| 字段 | 说明 |
| --- | --- |
| `id` | 用户主键 |
| `username` | 登录名（唯一，创建后不可修改） |
| `display_name` | 昵称 |
| `gender` | 性别：`男` / `女`，可为空 |
| `age` | 年龄 1~120 整数，可为空 |
| `role` | 角色：`管理员` / `普通用户` |
| `status` | 状态：`启用` / `停用` |
| `is_self` | 是否为当前登录管理员本人 |
| `created_at` / `updated_at` | 注册时间 / 更新时间（ISO datetime） |

### A.27 用户详情对象 SystemUserDetail

顶层字段：`{user, summary, access, body, sports, cycle, state_records, health_profile, notes, reports, daily_advice, agent, timeline}`。

| 字段 | 说明 |
| --- | --- |
| `user` | `system_user`（A.26），`is_self` 对当前登录管理员计算 |
| `summary` | `{sport_total, notes_total, conversation_total, access_total, login_count, last_login}` |
| `access` | `{total, login_count, login_failed_count, last_login, page, page_size, pages, logs[]}`；`logs[]` 元素 `{id, action, method, path, query, status_code, ip, user_agent, created_at}`，按时间倒序分页 |
| `body` | `{counts:{basic,basic_goal,dimensions,dimensions_goal}, latest:{basic,basic_goal,dimensions,dimensions_goal}}`；`latest` 各块为该表最新一行字典或 `null` |
| `sports` | `{training, swim, dance}`，每项 `{total, planned, recorded, duration_s, calories, latest_date, recent[]}`；`duration_s`/`calories` 仅累计 `recorded`，`recent` 最多 8 条并含各运动摘要字段（训练 `summary`/`remark`、游泳 `summary`/`distance_m`/`main_stroke`/`laps`、舞蹈 `summary`/`dance_type`/`style`/`teacher`/`stars`） |
| `cycle` | `{setting, record_count, log_count, latest_record, latest_log}`，无数据时对应项为 `null` |
| `state_records[]` | 五类状态数组，元素 `{key, label, count, latest}`；`latest` 为最近一行（情绪含 `state_labels`）或 `null` |
| `health_profile` | `{set_count, skill_count, question_count, answered_count, sets[]}`；`sets[]` 元素 `{set_id, skill_key, skill_name, generated_at, updated_at, questions[]}`，`questions[]` 元素 `{local_key, aspect, label, answer, answered}` |
| `notes` | `{sticky_count, note_count, deleted_count, char_count, chunk_count, revision_count, recent[]}` |
| `reports` | `{total, weekly, monthly, recent[]}` |
| `daily_advice` | `{total, latest}`；`latest` 为 `{advice_date, status, verdict, focus, intensity, text, generated_at, updated_at}` 或 `null` |
| `agent` | `{conversation_count, conversations[], persona_count, personas[], skill_count, skills[], skill_run_count, latest_skill_run_at}` |
| `timeline[]` | 最近 30 条活动时间线，元素 `{time, kind, title, detail}`，`kind` 含 `access`/`training`/`swim`/`dance`/`body`/`notes`/`state`/`report`/`advice`/`agent` |

> `user_id` 不存在时返回 404。账号删除后访问日志随外键/清理逻辑一并移除。

### A.28 知识库对象 KnowledgeBase

| 字段 | 说明 |
| --- | --- |
| `id` / `kb_key` | 主键 / 知识库键（唯一，创建后不可修改） |
| `name` / `description` | 名称 / 描述 |
| `category` / `category_label` | 分类键（`fitness`/`exercise`/`sex_diff`/`nutrition`/`sports_nutrition`/`recovery`/`custom`）与中文标签 |
| `status` / `status_label` | `active` 启用 / `disabled` 停用，及中文标签 |
| `sort_order` | 排序值，小的在前 |
| `doc_count` / `chunk_count` / `char_count` | 文档数 / 知识块数 / 文档原文字符总数 |
| `vector_count` / `vector_ready` | 已写入向量的块数（非 PostgreSQL 恒为 0）/ 是否全部知识块已有向量 |
| `created_at` / `updated_at` | 创建 / 更新时间（ISO datetime） |

### A.29 知识库文档对象 KnowledgeDocument

| 字段 | 说明 |
| --- | --- |
| `id` / `kb_id` | 主键 / 所属知识库 id |
| `title` / `source` | 文档标题（同库唯一）/ 来源文件名（可空） |
| `char_count` / `chunk_count` | 规范化后原文字符数 / 知识块数 |
| `embedding_model` | 最近一次向量化使用的模型别名，未向量化为 `null` |
| `indexed_at` | 最近一次切块重建时间（ISO datetime） |
| `created_at` / `updated_at` | 创建 / 更新时间 |
| `content` / `content_hash` | 仅在详情、创建、上传、更新返回：规范化后的 Markdown 原文与 sha256 |
| `reindexed` | 仅在创建、上传、更新返回：本次是否重建了切块 |

### A.30 知识库检索结果 KnowledgeSearchResult

顶层字段：`{ok, mode, query, limit, kb_keys, count, retrieval, chunks, trace, note, cached}`。

| 字段 | 说明 |
| --- | --- |
| `ok` | 固定 `true` |
| `mode` | `keyword` 纯关键词 / `hybrid` 含向量补位 / `empty` 无结果或无可用范围 |
| `query` / `limit` | 查询原文与服务端收口后的条数上限 |
| `kb_keys` | 本次生效的知识库键列表 |
| `count` | 返回知识块数 |
| `retrieval` | `{mode, order:"keyword_first", prefer_keyword, keyword_hits, vector_hits, fused, truncated, index:"ready"}` |
| `chunks[]` | 命中知识块：`{chunk_id, kb_key, kb_name, document_id, document_title, source, ordinal, heading_path, start_offset, end_offset, text, text_hash, chars, score（仅关键词命中）, matched_by（keyword/vector）, truncated（可选）}`；`text` 按 `knowledge_rag_max_chars`（默认 2500）预算裁剪 |
| `trace[]` | 检索阶段轨迹：`{stage, label, detail, status}`，含 `keyword` / `vector` / `result` |
| `note` | 使用提示或无结果原因 |
| `cached` | 仅在命中短时缓存时出现，固定 `true` |

### A.31 动作库对象 TrainingLibraryItem

| 字段 | 说明 |
| --- | --- |
| `id` / `name` | 主键 / 动作名称（官方动作内唯一；用户自定义动作在同一用户内唯一且不能与官方动作重名，≤100） |
| `alias` | 别名 / 英文名（≤160，可空串） |
| `category` / `popularity` / `body_part` | 分类（`力量` / `热身/康复`）/ 官方动作常用程度 label（`★★★ 最主流` / `★★ 常见` / `★ 小众`，用户自定义为空串）/ 主要部位（胸/背/肩/手臂/下肢/臀部/核心/全身/颈部） |
| `category_code` / `popularity_code` / `body_part_code` / `movement_pattern_code` | 上述字典字段的稳定 code（`popularity_code` 为 `3_star`/`2_star`/`1_star`，用户自定义为空串） |
| `movement_pattern` | 动作模式，可为空串 |
| `target_muscles` / `equipment` | 目标肌群（≤255）/ 所需器械（≤160） |
| `steps` / `cues` / `common_mistakes` / `alternatives` / `notes` | 动作步骤 / 关键要点 / 常见错误 / 替代方案 / 备注（均 ≤5000，可空串） |
| `images` | 有序图片数组 `[{key, url, thumb_url}]`，最多 6 张，第一张为封面；官方动作由管理员维护，自定义动作当前为空数组 |
| `enabled` | 当前用户是否启用（来自 `training_library_user_state`，无记录默认 `true`）；停用后 AI 默认查询不返回，页面仍可见并可重新启用 |
| `favorited` | 当前用户是否收藏（来自 `training_library_user_state`，无记录默认 `false`） |
| `is_official` / `editable` / `deletable` | 是否官方动作（`owner_user_id IS NULL`）/ 当前用户是否可编辑内容 / 是否可删除（官方动作均为 `false`） |
| `source` | 来源：`official` 官方动作 / `user` 页面新建 / `ai` 助手新建 |
| `created_at` / `updated_at` | 创建 / 更新时间（ISO datetime） |

### A.32 饮食对象 DietFoodBrief / DietFoodDetail / DietRecord / DietSupplementRecord / DietDailySummary / DietGoalInfo / DietGoalAiContext / DietGoalAiPreview

**`diet_food_brief`**（搜索结果、浏览列表、餐次明细内食物项）

| 字段 | 说明 |
| --- | --- |
| `id` / `name` | 主键 / 食物名称 |
| `english_name` | 英文名，可空串 |
| `category_l1` / `category_l2` | 一级分类（大类）/ 二级分类（小类），自定义食物为空串 |
| `energy_kcal` / `protein_g` / `fat_g` / `carb_g` / `gi` | 每 100g 营养素与 GI，可空（`null` 表示源数据缺失） |
| `is_custom` | 是否当前用户自定义食物 |
| `is_favorited` | 是否已被当前用户收藏 |
| `matched_by` | 仅搜索返回：命中来源中文标签（`名称`/`英文名`/`拼音`/`首字母`/`别名`），浏览为空串 |

**`diet_food_detail`**（食物详情、新建/修改返回）：在 brief 基础上增加 `food_code`（系统编码，自定义为空串）、`alias`（常用别名，可空串）、`source`（`cn_food_composition_v6` / `cn_food_composition_cdc` / `jp_mext_2020` / `usda_fdc` / `hk_cfs` / `custom` / `official`）、`is_official`（是否官方/系统食物）、`editable`（仅本人自定义为 `true`）、`edible_pct`（可食部 %，可空）、`energy_kj`（可空）、`fiber_g` / `sodium_mg`（可空）、`extra_nutrients`（其余营养素对象，键见 `constants.EXTRA_NUTRIENT_FIELDS`）、`portions[]`（`{id, unit_name, grams}`）。

**`diet_food_browse`**：`{list:[diet_food_brief], total, page, page_size, pages, scope, category_l1, category_l2, categories:[{name,count,children:[{name,count}]}], system_count, custom_count, favorite_count}`；列表系统食物在前、自定义在后，同类按分类与 id 升序；`categories` 按固定大类/小类顺序返回，`children` 为该大类下小类计数。

**`diet_record`**（记录列表与新建/修改返回）

| 字段 | 说明 |
| --- | --- |
| `id` / `record_date` | 主键 / 所属日期（YYYY-MM-DD） |
| `meal_type` / `meal_label` | 餐次键 / 中文标签（早餐/午餐/晚餐/加餐） |
| `food_id` / `food_name` | 关联食物 id（食物被删除后为 `null`）/ 记录时的食物名称快照 |
| `amount_g` / `unit_name` / `unit_count` | 食用克数（1 位小数）/ 份量名（可空串）/ 份数（可空） |
| `energy_kcal` / `protein_g` / `fat_g` / `carb_g` | 本条记录营养快照（1 位小数） |
| `fiber_g` / `sodium_mg` | 膳食纤维 / 钠快照（可空） |
| `note` / `created_at` / `updated_at` | 备注（可空串）/ 创建、更新时间（ISO datetime） |

**`diet_daily_summary`**

| 字段 | 说明 |
| --- | --- |
| `date` | 汇总日期（YYYY-MM-DD） |
| `goal` | `diet_goal_info`（A.32） |
| `intake` | `{energy_kcal, protein_g, fat_g, carb_g, fiber_g, sodium_mg}`：当日已摄入合计（1 位小数） |
| `remaining` | `{energy_kcal, protein_g, fat_g, carb_g}` = 生效目标 − 已摄入；无生效目标时为 `null` |
| `meals[]` | 固定四项（早餐/午餐/晚餐/加餐）：`{meal_type, meal_label, energy_kcal, protein_g, fat_g, carb_g, items:[diet_record]}`，空餐 `items=[]` |
| `record_count` | 当日饮食记录条数 |
| `supplements[]` | 当日营养素/补剂记录（按 id 升序）：`[diet_supplement_record]` |
| `supplement_count` | 当日营养素/补剂记录条数 |
| `supplement_catalog[]` | 预置常用补剂目录（按 `sort_order`、`id` 升序）：`{id, name, category, default_amount, unit, is_favorited}`；`category` 为分组（维生素/矿物质/运动补剂/其他），`is_favorited` 表示当前用户是否已收藏 |

**`diet_supplement_record`**（补剂记录与新建/修改返回）

| 字段 | 说明 |
| --- | --- |
| `id` / `record_date` | 主键 / 服用日期（YYYY-MM-DD） |
| `supplement_id` | 关联预置补剂目录 id，可空（手动填写或改名后为空） |
| `name` / `amount` / `unit` | 补剂名称快照 / 剂量（最多 2 位小数）/ 单位（`mg`/`g`/`μg`/`IU`/`mL`/`粒`/`片`/`袋`/`勺`） |

**`diet_goal_info`**

| 字段 | 说明 |
| --- | --- |
| `saved` | 已保存目标对象，没有则为 `null`：`{mode, goal_type, goal_subtype, goal_type_label, is_split, training:{target_kcal, protein_g, fat_g, carb_g}, rest:{...}或null, day_type, pal, meta}`；`training` 为训练日或单套目标，`rest` 仅在拆分时有值，`day_type` 为默认生效标准（`diet_goals.day_type`，无拆分时为 `null`），`meta` 为推荐快照对象（含 `recommend_mode`）或 `null` |
| `effective` | 指定日期生效四项 `{target_kcal, protein_g, fat_g, carb_g}`（拆分时按该日生效标准取 `training` 或 `rest`，否则取 `training`），没有则为 `null` |
| `is_split` | 是否区分训练日/休息日（布尔） |
| `day_type` | 指定日期生效标准：`training` / `rest`；无拆分或未设置目标时为 `null` |
| `default_day_type` | 默认生效标准（未单独设置日期时沿用）：`training` / `rest`；无拆分或未设置目标时为 `null` |
| `current_target` | 与 `effective` 相同的指定日期生效四项 |
| `date` | 本次查询的日期（YYYY-MM-DD）；未设置目标时为 `null` |

**`diet_goal_ai_context`**

| 字段 | 说明 |
| --- | --- |
| `today` | 服务端当天（YYYY-MM-DD） |
| `basic` | 基础资料：`{gender, age, height_cm, height_date, weight_kg, weight_date, body_fat_pct, body_fat_date, body_fat_ignored, body_fat_raw, missing:[{key,label,kind?,unit?,min?,max?,options?}], optional_missing:[...]}`；每字段取最近一条非空身材记录，异常体脂率置空并标 `body_fat_ignored` |
| `activity` | 近 30 天记录态运动统计：`{window_start, window_end, window_days, has_records, strength:{freq, minutes, record_count, date_count, duration_count}, aerobic:{...}, training_days}`；力量取 `training_records`，有氧合并 `dance_records + swim_records`；`minutes` 与 `training_days` 保留 1 位小数 |
| `bmr` | 基础资料齐全时返回 `{bmr_kcal, bmr_formula, body_fat_ignored}`（`bmr_formula` 为 `mifflin`/`katch_mcardle`），否则 `null` |

**`diet_goal_ai_preview`**

| 字段 | 说明 |
| --- | --- |
| `goal_type` / `goal_type_label` / `goal_subtype` | 目标档位（与入参 `goal_type` 一致）及中文名 |
| `gender` / `age` / `height_cm` / `weight_kg` / `body_fat_pct` / `bmi` | 本次计算采用的基础数据与 BMI（可空项为 `null`） |
| `bmr_kcal` / `bmr_formula` / `body_fat_ignored` | 基础代谢（1 位小数）、公式（`mifflin` / `katch_mcardle`）、是否忽略异常体脂率 |
| `pal` / `pal_rule` / `pal_source` / `pal_fallback` / `pal_estimated` / `pal_reason` | 采用的活动系数、规则值、来源（`rule`/`llm`）、是否兜底、是否步数估算、AI/兜底理由 |
| `pal_detail` | `{pal, steps_base, strength_bonus, aerobic_bonus, steps_estimated}` |
| `tdee_kcal` / `weekly_avg_kcal` | TDEE 与每周平均摄入（1 位小数） |
| `recommend_mode` | 推荐模式：`smart`（智能推荐，纯规则不调 LLM）/ `ai`（AI 推荐） |
| `training_days` / `is_split` | 每周训练天数（支持 1 位小数）；是否拆分训练日/休息日（无运动习惯为 `false`） |
| `training` / `rest` | 各自 `{target_kcal, protein_g, fat_g, carb_g, kcal_check_ok, kcal_diff, raw_kcal, calorie_adjusted}`；`rest` 不拆分时为 `null`，不拆分时 `training` 为单套目标 |
| `adjustments[]` / `meta` | 安全下限、公式与兜底等调整说明列表；与 `diet_goals.meta` 同构的推荐快照对象（含 `recommend_mode`） |

### A.33 文件对象 FileObject

| 字段 | 说明 |
| --- | --- |
| `id` | 文件 id |
| `purpose` | 用途键（`body_photo` / `diet_photo` / `training_photo` / `exercise_photo` / `avatar` / `chat_image` / `other`） |
| `url` | 原图站内地址：`/file/{id}` |
| `thumb_url` | 缩略图站内地址：`/file/{id}/thumb` |
| `width` / `height` | 原图宽高（px，已按最长边 1600 压缩后） |
| `size_bytes` | 原图（WebP）字节数 |
| `created_at` | 上传时间（ISO datetime） |

## 22. 维护

- 本文件人工维护，不由代码自动生成；只增删改与代码一致的内容。
- 新增、删除、改方法、改路径、改入参/出参、改权限或改返回形态时，同步修改对应模块表格与 1.3 的计数。
- 复用度高的响应对象只在响应对象字典（第 21 节）定义一次，模块表格引用对象名，不重复展开。
- 本文件只写接口契约；业务规则、算法口径和实现细节见 `docs/ARCHITECTURE.md` 与各专项文档。
- 完整维护契约见根目录 `AGENTS.md` 第六节。
