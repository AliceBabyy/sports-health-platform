"""AI 模型配置首次初始化（幂等）：只补缺失行，运行时不读取本文件。

用法：
    python scripts/seed_ai_config.py

说明：
- 运行时的唯一事实源是 ai_providers / ai_models / ai_feature_routes 三表；
  本脚本只用于首次建表或空库初始化，之后一律在 /system/ai 维护。
- 只补缺失行，不覆盖已有配置；可重复执行。
- 初始化来源固定 `maas-default`，密钥变量留空，密钥请首次进入管理页写入
  （加密存 api_key_cipher）或后续自行调整。
- 模型别名与上游名一致，能力按初始清单声明；路由给出一套可直接运行的默认值。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from database import engine

PROVIDER_KEY = "maas-default"
DEFAULT_BASE_URL = "https://cn-beijing.maas.qianwenaiapi.com/compatible-mode/v1"
DEFAULT_TIMEOUT = 30.0
DEFAULT_RETRIES = 1
DEFAULT_MODEL = "deepseek-v4.1-flash"
REPORT_MODEL = "qwen4-max"

# 首次初始化用的内置清单；不是运行时回落源。
SEED_MODELS = {
    "deepseek-v4.1-flash": frozenset({"text", "structured_output", "tools"}),
    "qwen3.8-flash": frozenset({"text", "structured_output", "tools"}),
    "qwen3.8-2.4t-a95b": frozenset({"text", "structured_output", "tools"}),
    "qwen4-max": frozenset({"text", "structured_output", "tools"}),
    "kimi-k3.1-pro": frozenset({"text", "structured_output", "tools"}),
    "glm-5.3": frozenset({"text", "structured_output", "tools"}),
    "qwen3-vl-plus": frozenset({"text", "vision", "structured_output", "tools"}),
}


def _insert_provider(conn) -> int:
    conn.execute(text("""
        INSERT INTO ai_providers (provider_key, name, base_url, api_key_env,
                                  timeout_seconds, max_retries, remark)
        VALUES (:key, :name, :base_url, '', :timeout, :retries, :remark)
        ON CONFLICT (provider_key) DO NOTHING
    """), {
        "key": PROVIDER_KEY,
        "name": "默认 OpenAI 兼容网关",
        "base_url": DEFAULT_BASE_URL,
        "timeout": DEFAULT_TIMEOUT,
        "retries": DEFAULT_RETRIES,
        "remark": "首次初始化；密钥与地址请在 /system/ai 维护",
    })
    return conn.execute(text(
        "SELECT id FROM ai_providers WHERE provider_key = :key"
    ), {"key": PROVIDER_KEY}).scalar_one()


def _insert_model(conn, provider_id: int, alias: str, capabilities: frozenset[str],
                  sort_order: int, remark: str = "") -> None:
    conn.execute(text("""
        INSERT INTO ai_models (alias, provider_id, upstream_name, supports_text,
                               supports_vision, supports_tools, supports_structured_output,
                               structured_method, selectable_for_chat, sort_order, remark)
        VALUES (:alias, :provider_id, :upstream, :text, :vision, :tools, :structured,
                'json_schema', true, :sort_order, :remark)
        ON CONFLICT (alias) DO NOTHING
    """), {
        "alias": alias,
        "provider_id": provider_id,
        "upstream": alias,
        "text": "text" in capabilities,
        "vision": "vision" in capabilities,
        "tools": "tools" in capabilities,
        "structured": "structured_output" in capabilities,
        "sort_order": sort_order,
        "remark": remark,
    })


def _insert_route(conn, feature_key: str, alias: str, override: dict, remark: str,
                  timeout: float | None = None) -> None:
    conn.execute(text("""
        INSERT INTO ai_feature_routes (feature_key, model_alias, timeout_seconds,
                                       params_override, remark)
        VALUES (:key, :alias, :timeout, CAST(:override AS jsonb), :remark)
        ON CONFLICT (feature_key) DO NOTHING
    """), {
        "key": feature_key,
        "alias": alias,
        "timeout": timeout,
        "override": json.dumps(override, ensure_ascii=False),
        "remark": remark,
    })


def _report_override(alias: str) -> dict:
    """报告是非流式结构化调用，qwen 系默认关思考；覆盖放路由层，不影响同模型的对话。"""
    if not alias.startswith("qwen"):
        return {}
    return {"extra_body": {"enable_thinking": False}}


def main() -> None:
    routes = [
        ("agent.chat", DEFAULT_MODEL, {}, "AI 对话默认（会话级 model_name 为空时使用）",
         DEFAULT_TIMEOUT),
        ("agent.skill_parse", DEFAULT_MODEL, {}, "斜杠技能参数解析", DEFAULT_TIMEOUT),
        ("import.text", "qwen3.8-flash", {}, "AI 导入·纯文字", 60.0),
        ("import.vision", "qwen3-vl-plus", {}, "AI 导入·带图（需 vision 能力）", 60.0),
        ("report.weekly", REPORT_MODEL, _report_override(REPORT_MODEL), "AI 周报", 60.0),
        ("report.monthly", REPORT_MODEL, _report_override(REPORT_MODEL), "AI 月报", 60.0),
        ("advice.daily", DEFAULT_MODEL, {}, "每日训练建议", DEFAULT_TIMEOUT),
        ("diet.food_ai", DEFAULT_MODEL, {}, "饮食自定义食物 AI 估算", DEFAULT_TIMEOUT),
    ]

    with engine.begin() as conn:
        provider_id = _insert_provider(conn)
        for index, (alias, capabilities) in enumerate(SEED_MODELS.items()):
            _insert_model(conn, provider_id, alias, capabilities, index)

        known = set(SEED_MODELS)
        extra = {alias for _, alias, _, _, _ in routes} - known
        for offset, alias in enumerate(sorted(extra)):
            _insert_model(conn, provider_id, alias, frozenset({"text", "structured_output"}),
                          len(known) + offset, "初始路由引用，能力未声明，请补齐")

        for feature_key, alias, override, remark, timeout in routes:
            _insert_route(conn, feature_key, alias, override, remark, timeout)

        missing = conn.execute(text("""
            SELECT DISTINCT r.model_alias
            FROM ai_feature_routes r
            LEFT JOIN ai_models m ON m.alias = r.model_alias
            WHERE m.id IS NULL
        """)).fetchall()
        counts = conn.execute(text("""
            SELECT
                (SELECT count(*) FROM ai_providers),
                (SELECT count(*) FROM ai_models),
                (SELECT count(*) FROM ai_feature_routes)
        """)).fetchone()

    print(f"来源 {counts[0]} 条 / 模型 {counts[1]} 条 / 路由 {counts[2]} 条")
    if missing:
        raise SystemExit(f"路由指向了不存在的模型别名：{[r[0] for r in missing]}")
    print("AI 模型配置种子完成（只补缺失行，已有配置未改动）")


if __name__ == "__main__":
    main()
