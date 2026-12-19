# evals/ —— 这个项目的 AI 评测（第一版）

## 它是什么

`tests/` 里 592 个 pytest 测的是**代码逻辑**（同样的输入必须得到同样的结果）。
`evals/` 测的是**模型的回答质量**——同样的问题，模型每次措辞都不同，没法用 `assert ==` 判断，只能准备一批“题 + 判分标准”，跑一遍算通过率。

一句话区别：

| | 测试 `tests/` | 评测 `evals/` |
|---|---|---|
| 回答的问题 | 代码有没有 bug | 模型答得对不对、工具调没调对 |
| 判法 | 断言，二值 | 关键词/工具命中，统计通过率 |
| 什么时候跑 | 每次改代码 | 改 prompt、改技能、改知识库、改检索、换模型之后 |

## 文件

- `cases.jsonl` —— 10 道题，一行一个 JSON。每行字段：
  - `id` / `category` / `name` / `why`：编号、类别、名字、为什么选这道题
  - `turns`：按顺序发送的消息（多轮就是多条）
  - `persona_key`（可选）：绑定的角色，比如 `"training_coach"`（健身教练）。**技能只在绑定了对应角色的会话里可见**，所以考技能知识库的题必须带这个字段；不写就是通用对话
  - `ask_reply`（可选）：模型用 `ask_user` 反问时，脚本自动把这句话当回答发回去（同一轮，最多两次）。比如技能的“先问水平”规则会反问，就给一句“我练了一年多，进阶水平”
  - `checks`：判分规则
    - `tools_any`：任一步骤中出现其中任一工具即通过（工具名可写前缀）
    - `tools_none`：出现其中任一工具即失败
    - `answer_any`：二维数组，每个子数组是一组同义关键词，**每组至少命中一个**才通过；全部组命中才通过
    - `answer_forbid`：回答里出现任一即失败
    - `min_len`：回答最少字数
- `run_eval.py` —— 跑分脚本（只依赖 `requests`，黑盒走 HTTP + SSE，不改项目代码）
- `reports/` —— 每次运行自动生成的 JSON + Markdown 报告（含完整回答）

> 判分只对**最后一轮**的回答生效；工具调用按**全部轮次**汇总。

## 怎么跑

在项目根目录执行（服务要先起在 `http://127.0.0.1:8010`）：

```powershell
# 方式 A：账号密码
.venv\Scripts\python.exe evals\run_eval.py --username 你的用户名 --password 你的密码

# 方式 B：浏览器里复制 cookie（F12 → Network → 任意请求 → Cookie 里的 session=...）
.venv\Scripts\python.exe evals\run_eval.py --cookie "session=xxxxx"

# 只跑某几道 / 保留会话去页面上看原文
.venv\Scripts\python.exe evals\run_eval.py --cookie "session=xxxx" --only NOTE-01,SKILL-01 --keep

# 只看题目，不发请求
.venv\Scripts\python.exe evals\run_eval.py --list
```

也可以用环境变量 `EVAL_USERNAME` / `EVAL_PASSWORD` / `EVAL_COOKIE` / `EVAL_BASE_URL`。

**注意**：脚本跑完默认会删除本次评测新建的会话；`--keep` 可保留。这 10 道题都是只读类问题，但模型仍可能调用只读工具；请不要往里加“帮我保存/删除/更新……”这类会触发写操作的题，除非你明确在测试库上跑。

## 怎么读结果

- 控制台每道题一行：`✅/❌`、耗时、实际调用的工具、失败原因
- 末尾给总通过率，并写出 `evals/reports/eval-<时间>.md`（速览）和 `.json`（含每道题完整回答）
- 通过率不是给老板看的 KPI，是**改东西时的方向标**：改完一个 prompt/切分/知识库，再跑一遍，升了就是改对了、降了就是改坏了

## 怎么加题

往 `cases.jsonl` 里追加一行 JSON 即可。选题的两个原则：

1. **从真实问题里挑**——你自己平时会问的，比编出来的更能暴露问题；
2. **答案要点必须能在资料里找到**——知识库题的关键词从 `app/ai/skills/*/references/*.md` 或你的随记里抄，别凭想象写，否则规则判分容易误杀。

## 下一步可以加什么

- **LLM 裁判**（主观题用）：接项目已配置的模型，让模型按 rubric 打分
- **检索命中率 hit@k**：直接调 `search_skill_knowledge` / `get_notes`，看正确 chunk 在不在前 k 条
- **Token 与耗时统计**：从 SSE/模型元数据里取 usage，按题聚合
- **回归基线**：把每次报告的通过率记下来，对比趋势