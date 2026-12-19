#!/usr/bin/env python3
"""sports-health-platform 评测跑分脚本（v1：规则判分，黑盒走 HTTP 接口）。

它做的事：
  1. 用你的账号登录本地服务（或直接用 --cookie 传浏览器里的会话 cookie）；
  2. 对 cases.jsonl 里的每道题：新建一个会话 → 发送问题 → 读 SSE 流（工具调用 + 回答）；
  3. 按 cases.jsonl 里写好的 checks 判分（调没调对工具、答案里有没有关键点）；
  4. 打印成绩单，并在 evals/reports/ 下写一份 JSON + Markdown 报告；
  5. 默认删除本次评测新建的会话（--keep 可保留，方便去页面里看原文）。

用法（在项目根目录执行）：
    .venv\\Scripts\\python.exe evals\\run_eval.py --username 你的用户名 --password 你的密码
    .venv\\Scripts\\python.exe evals\\run_eval.py --cookie "session=xxxx"   # 或用浏览器 cookie
    .venv\\Scripts\\python.exe evals\\run_eval.py --only NOTE-01 --keep      # 只跑一条，保留会话
    .venv\\Scripts\\python.exe evals\\run_eval.py --list                     # 只看题目，不发请求

也可以用环境变量：EVAL_USERNAME / EVAL_PASSWORD / EVAL_BASE_URL / EVAL_COOKIE。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DEFAULT_CASES = HERE / "cases.jsonl"
REPORT_DIR = HERE / "reports"

# SSE 事件名（见 app/modules/agent/service.py 的 _sse 调用）
EVENT_TOOL_START = "tool_start"
EVENT_DONE = "done"


# ---------------------------------------------------------------- 读取题目

def load_cases(path: Path) -> list[dict]:
    cases: list[dict] = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            case = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.exit(f"[cases] 第 {lineno} 行不是合法 JSON：{exc}")
        for field in ("id", "turns"):
            if field not in case:
                sys.exit(f"[cases] 第 {lineno} 行缺少字段 {field}")
        if not isinstance(case["turns"], list) or not case["turns"]:
            sys.exit(f"[cases] 第 {lineno} 行 turns 必须是非空数组")
        cases.append(case)
    ids = [c["id"] for c in cases]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        sys.exit(f"[cases] 存在重复 id：{sorted(dup)}")
    return cases


# ---------------------------------------------------------------- HTTP 客户端

class Api:
    def __init__(self, base_url: str, timeout: int):
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self._persona_cache: dict[str, int] | None = None

    # -- 认证
    def login(self, username: str, password: str) -> None:
        resp = self.session.post(
            f"{self.base}/login",
            data={"username": username, "password": password},
            allow_redirects=False,
            timeout=30,
        )
        if resp.status_code != 303:
            sys.exit(f"登录失败（HTTP {resp.status_code}）：用户名或密码不对，或者服务没起在 {self.base}")

    def use_cookie(self, raw_cookie: str) -> None:
        """支持 'session=xxx'、'a=1; b=2' 这种从浏览器复制出来的 cookie 串。"""
        for part in raw_cookie.split(";"):
            if "=" not in part:
                continue
            name, value = part.split("=", 1)
            self.session.cookies.set(name.strip(), value.strip())

    # -- 角色（技能只在绑定了对应角色的会话里可见）
    def persona_ids(self) -> dict[str, int]:
        if self._persona_cache is None:
            resp = self.session.get(f"{self.base}/api/agent/personas", timeout=30)
            if resp.status_code != 200:
                sys.exit(f"读取角色列表失败（HTTP {resp.status_code}）：{resp.text[:300]}")
            self._persona_cache = {p.get("key"): p.get("id") for p in resp.json().get("list", [])}
        return self._persona_cache

    # -- 会话
    def create_conversation(self, persona_id: int | None = None) -> int:
        body = {"persona_id": persona_id} if persona_id else {}
        resp = self.session.post(f"{self.base}/api/agent/conversations", json=body, timeout=30)
        if resp.status_code != 200:
            sys.exit(f"创建会话失败（HTTP {resp.status_code}）：{resp.text[:300]}")
        data = resp.json()
        cid = data.get("id")
        if cid is None:
            sys.exit(f"创建会话返回里没有 id：{data}")
        return int(cid)

    def delete_conversation(self, conversation_id: int) -> None:
        try:
            self.session.delete(f"{self.base}/api/agent/conversations/{conversation_id}", timeout=30)
        except requests.RequestException:
            pass

    # -- 发一条消息，读完 SSE
    def send_message(self, conversation_id: int, content: str) -> dict:
        payload = {"content": content, "client_msg_id": uuid.uuid4().hex}
        url = f"{self.base}/api/agent/conversations/{conversation_id}/messages"
        out = {
            "answer": "",
            "tools": [],      # [{"tool": "search_skill_knowledge", "kind": "base", "args": {...}}]
            "asks": [],       # ask_user 抛回来的问题（正常用例里应尽量不出现）
            "error": None,
            "elapsed_ms": 0,
        }
        started = time.monotonic()
        try:
            resp = self.session.post(url, json=payload, stream=True, timeout=(10, self.timeout))
        except requests.RequestException as exc:
            out["error"] = f"请求失败：{exc}"
            return out
        if resp.status_code != 200:
            out["error"] = f"HTTP {resp.status_code}：{resp.text[:300]}"
            resp.close()
            return out

        deltas: list[str] = []
        event: str | None = None
        try:
            for line in resp.iter_lines(decode_unicode=True):
                if line is None:
                    continue
                if line.startswith("event:"):
                    event = line[len("event:"):].strip()
                elif line.startswith("data:"):
                    raw = line[len("data:"):].strip()
                    try:
                        data = json.loads(raw) if raw else {}
                    except json.JSONDecodeError:
                        data = {}
                    if event == "delta":
                        deltas.append(str(data.get("content") or ""))
                    elif event == EVENT_TOOL_START:
                        out["tools"].append({
                            "tool": data.get("tool") or data.get("name") or "",
                            "label": data.get("label") or "",
                            "kind": data.get("kind") or "",
                            "args": data.get("args") or {},
                        })
                    elif event == "ask":
                        out["asks"].append(data.get("question") or "")
                    elif event == "error":
                        out["error"] = data.get("message") or "服务端返回 error 事件"
                    elif event == EVENT_DONE:
                        event = None
                        break
                elif line == "":
                    event = None
        except requests.RequestException as exc:
            out["error"] = out["error"] or f"读取流中断：{exc}"
        finally:
            resp.close()
        out["answer"] = "".join(deltas).strip()
        out["elapsed_ms"] = int((time.monotonic() - started) * 1000)
        return out


# ---------------------------------------------------------------- 判分

def _norm(text: str) -> str:
    """判分前的粗归一：小写、去掉空白，避免 'RPE 8' 和 'rpe8' 对不上。"""
    return "".join((text or "").lower().split())


def _tool_hit(tool_name: str, pattern: str) -> bool:
    name, pat = (tool_name or "").lower(), pattern.lower()
    return name == pat or name.startswith(pat) or pat in name


def grade(case: dict, turn_results: list[dict]) -> list[str]:
    """返回失败原因列表；空列表 = 通过。checks 只对最后一轮回答判分，工具调用看全部轮次。"""
    checks = case.get("checks") or {}
    fails: list[str] = []

    for idx, res in enumerate(turn_results, 1):
        if res.get("error"):
            fails.append(f"第 {idx} 轮出错：{res['error']}")

    last = turn_results[-1]
    answer = last.get("answer") or ""
    answer_norm = _norm(answer)
    tool_names = [t.get("tool", "") for res in turn_results for t in res.get("tools", [])]

    tools_any = checks.get("tools_any") or []
    if tools_any and not any(_tool_hit(n, p) for n in tool_names for p in tools_any):
        fails.append(f"未调用期望工具（任一）：{tools_any}；实际：{tool_names or '无'}")

    tools_none = checks.get("tools_none") or []
    hit_forbidden = [n for n in tool_names if any(_tool_hit(n, p) for p in tools_none)]
    if hit_forbidden:
        fails.append(f"调用了不该调用的工具：{hit_forbidden}")

    for group in checks.get("answer_any") or []:
        if not any(_norm(k) in answer_norm for k in group):
            fails.append(f"回答里缺少要点（任一即可）：{group}")

    for bad in checks.get("answer_forbid") or []:
        if _norm(bad) in answer_norm:
            fails.append(f"回答里出现了不该说的：{bad}")

    min_len = checks.get("min_len")
    if min_len and len(answer.strip()) < int(min_len):
        fails.append(f"回答太短（{len(answer.strip())} < {min_len}）")

    return fails


# ---------------------------------------------------------------- 报告

def write_report(results: list[dict], meta: dict) -> tuple[Path, Path]:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = REPORT_DIR / f"eval-{stamp}.json"
    md_path = REPORT_DIR / f"eval-{stamp}.md"

    payload = {"meta": meta, "results": results}
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    passed = sum(1 for r in results if r["passed"])
    lines = [
        f"# 评测报告 {meta['run_at']}",
        "",
        f"- 题目：{len(results)} 道，通过 **{passed}** 道，通过率 **{passed / max(len(results), 1):.0%}**",
        f"- 服务地址：{meta['base_url']}",
        "",
        "| 用例 | 类别 | 结果 | 耗时 | 实际调用工具 | 失败原因 / 回答摘要 |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        tools = ", ".join(t["tool"] for t in r["tools"]) or "—"
        if r["passed"]:
            note = r["answer"][:60].replace("\n", " ").replace("|", "／")
        else:
            note = "；".join(r["fails"])
        lines.append(
            f"| {r['id']} {r['name']} | {r['category']} | {'✅' if r['passed'] else '❌'} | "
            f"{r['elapsed_ms'] / 1000:.1f}s | {tools} | {note} |"
        )
    lines.append("")
    lines.append("完整回答见同时间戳的 JSON 报告。")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


# ---------------------------------------------------------------- 主流程

def main() -> int:
    parser = argparse.ArgumentParser(description="sports-health-platform 评测跑分（规则判分）")
    parser.add_argument("--base-url", default=os.environ.get("EVAL_BASE_URL", "http://127.0.0.1:8010"))
    parser.add_argument("--username", default=os.environ.get("EVAL_USERNAME", ""))
    parser.add_argument("--password", default=os.environ.get("EVAL_PASSWORD", ""))
    parser.add_argument("--cookie", default=os.environ.get("EVAL_COOKIE", ""),
                        help="浏览器里复制出来的 cookie 串，如 'session=xxx'；给了就不走账号密码登录")
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--only", default="", help="逗号分隔的用例 id，如 SKILL-01,NOTE-01")
    parser.add_argument("--timeout", type=int, default=300, help="单轮回答最长等待秒数")
    parser.add_argument("--keep", action="store_true", help="保留评测会话（默认跑完删除）")
    parser.add_argument("--list", action="store_true", help="只列出题目，不请求服务")
    args = parser.parse_args()

    cases = load_cases(Path(args.cases))
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in wanted]
        if not cases:
            sys.exit(f"--only 没有匹配到任何用例：{args.only}")

    if args.list:
        for c in cases:
            print(f"{c['id']:<9} [{c.get('category', ''):<6}] {c.get('name', '')}")
            print(f"          问题：{c['turns'][0]}" + ("（多轮）" if len(c['turns']) > 1 else ""))
        return 0

    api = Api(args.base_url, args.timeout)
    if args.cookie:
        api.use_cookie(args.cookie)
    elif args.username:
        api.login(args.username, args.password)
    else:
        sys.exit("需要 --username/--password（或环境变量 EVAL_USERNAME/EVAL_PASSWORD），或者 --cookie")

    print(f"开始评测：{len(cases)} 道题 @ {args.base_url}\n")
    results: list[dict] = []
    for case in cases:
        persona_id = case.get("persona_id")
        if not persona_id and case.get("persona_key"):
            persona_id = api.persona_ids().get(case["persona_key"])
            if not persona_id:
                sys.exit(f"用例 {case['id']} 指定的角色 {case['persona_key']!r} 不存在或未启用")
        cid = api.create_conversation(persona_id)
        turn_results: list[dict] = []
        try:
            for turn in case["turns"]:
                res = api.send_message(cid, turn)
                # 模型用 ask_user 反问时，用 ask_reply 自动续答（同一轮，最多两次）
                replies = 0
                while res.get("asks") and case.get("ask_reply") and replies < 2:
                    asked = res["asks"]
                    follow = api.send_message(cid, case["ask_reply"])
                    res = {
                        "answer": (res["answer"] + "\n" + follow["answer"]).strip(),
                        "tools": res["tools"] + follow["tools"],
                        "asks": follow["asks"],
                        "error": follow["error"] or res["error"],
                        "elapsed_ms": res["elapsed_ms"] + follow["elapsed_ms"],
                        "asked": asked,
                    }
                    replies += 1
                turn_results.append(res)
        finally:
            if not args.keep:
                api.delete_conversation(cid)

        fails = grade(case, turn_results)
        passed = not fails
        last = turn_results[-1]
        tools = [t["tool"] for r in turn_results for t in r.get("tools", [])]
        elapsed = sum(r.get("elapsed_ms", 0) for r in turn_results)
        results.append({
            "id": case["id"],
            "name": case.get("name", ""),
            "category": case.get("category", ""),
            "persona": case.get("persona_key") or (f"id={persona_id}" if persona_id else "通用对话"),
            "passed": passed,
            "fails": fails,
            "elapsed_ms": elapsed,
            "tools": [t for r in turn_results for t in r.get("tools", [])],
            "turns": [{"q": q, "answer": r.get("answer", ""), "asks": r.get("asks", []), "error": r.get("error")}
                      for q, r in zip(case["turns"], turn_results)],
            "answer": last.get("answer", ""),
        })
        mark = "✅" if passed else "❌"
        print(f"{mark} {case['id']:<9} {case.get('name', ''):<22} {elapsed / 1000:5.1f}s  工具={tools or '无'}")
        if fails:
            for f in fails:
                print(f"     - {f}")
            print(f"     回答：{last.get('answer', '')[:120]!r}")

    passed_n = sum(1 for r in results if r["passed"])
    print(f"\n==== 通过 {passed_n}/{len(results)} ====")
    meta = {"run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "base_url": args.base_url}
    json_path, md_path = write_report(results, meta)
    print(f"报告：{json_path}")
    print(f"      {md_path}")
    return 0 if passed_n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())