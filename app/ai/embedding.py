"""向量化调用：按 `embed.*` 功能路由选模型，走 OpenAI 兼容的 /embeddings。

配置与密钥仍然只来自 ai_providers / ai_models / ai_feature_routes（见 registry），
这里只负责分批、超时与错误归一：调用方拿不到向量时自行降级，不把异常抛给用户。
"""
import httpx

from app.ai.models.registry import resolve_embedding

EMBEDDING_DIM = 1024          # notes.embedding 的列维度，换维度要同时改库与迁移脚本
EMBED_BATCH = 10              # 单次请求最多几条：兼容 qwen / doubao 常见的 10 条上限
EMBED_RETRIES = 2


class EmbeddingError(RuntimeError):
    """向量化失败（未配置、网络、返回不合法）。调用方应降级到关键词检索。"""


def embedding_ready(feature: str = "embed.notes") -> bool:
    """只判断当前是否可用：路由已配、模型启用且声明向量化能力、密钥可读。"""
    try:
        resolve_embedding(feature)
        return True
    except Exception:
        return False


def _post_once(cfg, texts: list[str]) -> list[list[float]]:
    payload = {
        "model": cfg.upstream_name,
        "input": texts,
        "dimensions": EMBEDDING_DIM,
        "encoding_format": "float",
    }
    headers = {"Authorization": f"Bearer {cfg.api_key}"}
    if cfg.extra_headers:
        headers.update(cfg.extra_headers)
    url = cfg.base_url.rstrip("/") + "/embeddings"
    try:
        resp = httpx.post(url, json=payload, headers=headers, timeout=cfg.timeout)
    except httpx.HTTPError as exc:
        raise EmbeddingError(f"向量化请求失败：{type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise EmbeddingError(f"向量化接口返回 {resp.status_code}：{resp.text[:160]}")
    try:
        items = sorted(resp.json()["data"], key=lambda item: item.get("index", 0))
        vectors = [item["embedding"] for item in items]
    except (KeyError, TypeError, ValueError) as exc:
        raise EmbeddingError("向量化接口返回结构不合法") from exc
    if len(vectors) != len(texts):
        raise EmbeddingError(f"向量化条数不匹配：期望 {len(texts)}，返回 {len(vectors)}")
    for vec in vectors:
        if not isinstance(vec, list) or len(vec) != EMBEDDING_DIM:
            raise EmbeddingError(f"向量维度不是 {EMBEDDING_DIM}")
    return vectors


def embed_texts(texts: list[str], feature: str = "embed.notes") -> list[list[float]]:
    """把一批文本转成向量；空文本转成空串再送，避免个别来源拒绝空 input。"""
    cleaned = [(t or "").strip() or "（空）" for t in texts]
    if not cleaned:
        return []
    cfg = resolve_embedding(feature)
    vectors: list[list[float]] = []
    for start in range(0, len(cleaned), EMBED_BATCH):
        chunk = cleaned[start:start + EMBED_BATCH]
        last_error: Exception | None = None
        for _ in range(EMBED_RETRIES):
            try:
                vectors.extend(_post_once(cfg, chunk))
                last_error = None
                break
            except EmbeddingError as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
    return vectors


def embed_one(text: str, feature: str = "embed.notes") -> list[float]:
    return embed_texts([text], feature)[0]
