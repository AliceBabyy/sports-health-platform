"""随项目维护的内置知识库源库：约定放在 ``app/ai/knowledge/<kb_key>/``。

目录约定：
- 每个知识库一个子目录，目录名即 ``kb_key``（小写字母、数字、下划线）；
- ``kb.json`` 描述知识库元数据（``kb_key`` / ``name`` / ``description`` / ``category`` /
  ``sort_order``，可选 ``status`` 仅用于新建时）；
- 目录内任意 ``.md`` / ``.markdown`` 为知识库文档，按相对路径作为 ``source`` 幂等导入。

同步脚本 ``scripts/sync_knowledge.py`` 会按目录自动创建/更新知识库与文档；文档更新内容
需要显式传 ``update=True``（CLI ``--update``），避免误覆盖管理员在页面上的修订。
"""
from __future__ import annotations

import json
from pathlib import Path

from app.core.exceptions import AppError
from app.modules.system.dictionaries import service as dict_service

from . import importer, service
from .chunking import ALLOWED_SUFFIXES
from .models import KnowledgeBase

KNOWLEDGE_ROOT = Path(__file__).resolve().parents[2] / "ai" / "knowledge"
META_FILENAME = "kb.json"


def iter_kb_dirs(root: Path = KNOWLEDGE_ROOT) -> list[Path]:
    if not root.exists():
        return []
    return sorted(
        item for item in root.iterdir()
        if item.is_dir() and not item.name.startswith((".", "__"))
    )


def load_kb_meta(directory: Path) -> dict:
    """读取并校验 ``<kb_key>/kb.json``，返回规范化后的元数据字典。"""
    meta_path = directory / META_FILENAME
    if not meta_path.exists():
        raise AppError(400, f"知识库目录缺少 {META_FILENAME}：{directory.name}")
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 不是有效 JSON：{exc}")
    if not isinstance(raw, dict):
        raise AppError(400, f"{directory.name}/{META_FILENAME} 顶层必须是 JSON 对象")
    kb_key = str(raw.get("kb_key") or directory.name).strip().lower().replace("-", "_")
    if kb_key != directory.name:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 kb_key 必须与目录名一致")
    if not service.KB_KEY_RE.match(kb_key):
        raise AppError(400, f"知识库目录名不合法：{directory.name}")
    name = str(raw.get("name") or "").strip()
    if not name:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 缺少 name")
    if len(name) > 48:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 name 超过 48 个字符")
    description = str(raw.get("description") or "").strip()
    if len(description) > 200:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 description 超过 200 个字符")
    category = str(raw.get("category") or "custom").strip()
    if not category:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 category 无效：{category}")
    try:
        sort_order = int(raw.get("sort_order") or 0)
    except (TypeError, ValueError):
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 sort_order 需为整数")
    if sort_order < -9999 or sort_order > 9999:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 sort_order 超出范围")
    status = str(raw.get("status") or "active").strip()
    if status not in service.STATUS_LABELS:
        raise AppError(400, f"{directory.name}/{META_FILENAME} 的 status 只能是 active 或 disabled")
    return {
        "kb_key": kb_key,
        "name": name,
        "description": description,
        "category": category,
        "sort_order": sort_order,
        "status": status,
    }


def sync_sources(
    db,
    root: Path = KNOWLEDGE_ROOT,
    *,
    update: bool = False,
    only: str | None = None,
) -> dict:
    """扫描源库目录，创建/更新知识库并导入其中的 Markdown 文档。

    - 新知识库按 ``kb.json`` 创建；已有知识库同步名称/描述/分类/排序（不改启停状态）；
    - 文档按「知识库 + 相对路径」幂等，内容未变跳过；内容变化需 ``update=True``；
    - 源文件删除不会自动删除库内文档，避免误删管理员通过页面创建的文档。
    """
    result = {
        "bases_created": [],
        "bases_updated": [],
        "created": [],
        "updated": [],
        "skipped": [],
        "failed": [],
        "bases": [],
    }
    dirs = iter_kb_dirs(root)
    if only:
        dirs = [item for item in dirs if item.name == only]
    if not dirs:
        raise AppError(404, f"没有找到知识库源目录：{only or root}")

    for directory in dirs:
        try:
            meta = load_kb_meta(directory)
            category_code = dict_service.resolve_code(
                db, "knowledge.category", meta["category"], allow_disabled=True
            )
            if not category_code:
                raise AppError(400, f"{directory.name}/{META_FILENAME} 的 category 无效：{meta['category']}")
            meta["category"] = category_code
        except AppError as exc:
            result["failed"].append((directory.name, exc.message))
            continue
        files = importer.iter_markdown_files(directory)
        if not any(file.suffix.lower() in ALLOWED_SUFFIXES for file in files):
            result["failed"].append((directory.name, "目录内没有 Markdown 文档"))
            continue

        base = db.query(KnowledgeBase).filter(KnowledgeBase.kb_key == meta["kb_key"]).first()
        if base is None:
            created = service.create_kb(db, meta)
            base = db.get(KnowledgeBase, created["id"])
            result["bases_created"].append(meta["kb_key"])
        else:
            changes = {
                key: meta[key]
                for key in ("name", "description", "category", "sort_order")
                if getattr(base, key) != meta[key]
            }
            if changes:
                service.update_kb(db, base.id, changes)
                db.refresh(base)
                result["bases_updated"].append(meta["kb_key"])

        outcome = importer.import_path(db, base, directory, update=update)
        result["created"].extend(f"{meta['kb_key']}/{name}" for name in outcome["created"])
        result["updated"].extend(f"{meta['kb_key']}/{name}" for name in outcome["updated"])
        result["skipped"].extend(f"{meta['kb_key']}/{name}" for name in outcome["skipped"])
        result["failed"].extend(
            (f"{meta['kb_key']}/{name}", reason) for name, reason in outcome["failed"]
        )
        result["bases"].append(meta["kb_key"])

    # 根目录下没有 kb.json 的子目录提示出来，防止资料放错位置被静默忽略
    for directory in iter_kb_dirs(root):
        if only and directory.name != only:
            continue
        if not (directory / META_FILENAME).exists():
            result["failed"].append((directory.name, f"缺少 {META_FILENAME}，未同步"))
    return result