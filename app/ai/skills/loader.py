"""技能包加载：`SKILL.md`（front matter + 指令正文）与 `references/` 参考文档。

目录约定：

    app/ai/skills/<包目录>/SKILL.md
    app/ai/skills/<包目录>/references/<参考文档>

front matter 字段（YAML）：

- ``name``：稳定键，小写字母开头，允许短横线，落库时统一转下划线（必填）
- ``display_name``：展示名，默认取 ``name``（≤48 字）
- ``description``：能力描述，供模型选择与页面展示（必填，≤200 字）
- ``category``：body / swim / fitness / dance / profile / custom，默认 custom
- ``slash_alias``：斜杠命令，可空（≤24 字）
- ``triggers``：触发词，可空；YAML 列表或逗号分隔，命中即提示模型优先调用该技能
- ``managed_by``：填 ``code`` 表示这是代码技能的指令正文，不单独注册为技能

正文只作为技能指令返回给模型；参考文档不进正文，由模型按需读取，
读取路径受 ``references/`` 白名单限制，不接受任意文件路径。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

SKILLS_ROOT = Path(__file__).resolve().parent
SKILL_FILE = "SKILL.md"
REFERENCE_DIR = "references"

KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
NAME_MAX = 48
DESCRIPTION_MAX = 200
ALIAS_MAX = 24
CATEGORIES = ("body", "swim", "fitness", "dance", "profile", "custom")
TEXT_SUFFIXES = (".md", ".markdown", ".txt", ".json", ".csv")
TRIGGER_MAX = 24
TRIGGER_COUNT_MAX = 40


class InvalidSkillPackage(ValueError):
    """技能包缺失、front matter 非法或引用了未登记的参考文档。"""

    def __init__(self, reason: str, path: Path | str | None = None):
        self.reason = reason
        self.path = str(path) if path is not None else None
        text = f"{reason}：{path}" if path is not None else reason
        super().__init__(text)


@dataclass(frozen=True)
class SkillPackage:
    key: str
    dir_name: str
    name: str
    description: str
    category: str
    slash_alias: str | None
    managed_by: str | None
    body: str
    references: tuple[str, ...]
    triggers: tuple[str, ...] = ()

    @property
    def standalone(self) -> bool:
        """是否作为独立技能注册；代码技能的指令正文包不注册。"""
        return not self.managed_by

    @property
    def tool_name(self) -> str:
        return f"skill_{self.key}"


def _normalise_key(raw: Any, where: str) -> str:
    value = str(raw or "").strip().lower().replace("-", "_")
    if not KEY_RE.fullmatch(value):
        raise InvalidSkillPackage(f"技能键非法（需小写字母开头的 1~48 位字母数字下划线）：{raw!r}", where)
    return value


def _split_front_matter(text: str, where: str) -> tuple[dict, str]:
    stripped = text.lstrip("\ufeff")
    lines = stripped.splitlines()
    if not lines or lines[0].strip() != "---":
        raise InvalidSkillPackage("SKILL.md 缺少 front matter（首行需为 ---）", where)
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end is None:
        raise InvalidSkillPackage("front matter 未闭合（缺少结束的 ---）", where)
    try:
        meta = yaml.safe_load("\n".join(lines[1:end])) or {}
    except yaml.YAMLError as exc:
        raise InvalidSkillPackage(f"front matter 不是合法 YAML：{exc}", where) from exc
    if not isinstance(meta, dict):
        raise InvalidSkillPackage("front matter 必须是键值对象", where)
    body = "\n".join(lines[end + 1:]).strip()
    if not body:
        raise InvalidSkillPackage("技能正文为空", where)
    return meta, body


def _references(package_dir: Path) -> tuple[str, ...]:
    folder = package_dir / REFERENCE_DIR
    if not folder.is_dir():
        return ()
    return tuple(sorted(
        item.name for item in folder.iterdir()
        if item.is_file() and item.suffix.lower() in TEXT_SUFFIXES
    ))


def _triggers(raw: Any, where: Path) -> tuple[str, ...]:
    """触发词：YAML 列表或逗号分隔字符串；去重、小写、限长。"""
    if raw is None or raw == "":
        return ()
    items = raw if isinstance(raw, (list, tuple)) else re.split(r"[,，、]", str(raw))
    ordered: list[str] = []
    seen: set[str] = set()
    for item in items:
        value = str(item or "").strip().lower()
        if not value or value in seen:
            continue
        if len(value) > TRIGGER_MAX:
            raise InvalidSkillPackage(f"触发词最多 {TRIGGER_MAX} 字：{item!r}", where)
        seen.add(value)
        ordered.append(value)
        if len(ordered) >= TRIGGER_COUNT_MAX:
            raise InvalidSkillPackage(f"触发词最多 {TRIGGER_COUNT_MAX} 个", where)
    return tuple(ordered)


def _load_package(package_dir: Path) -> SkillPackage:
    skill_file = package_dir / SKILL_FILE
    if not skill_file.is_file():
        raise InvalidSkillPackage("缺少 SKILL.md", package_dir)
    meta, body = _split_front_matter(skill_file.read_text(encoding="utf-8"), skill_file)

    key = _normalise_key(meta.get("name"), skill_file)
    raw_name = str(meta.get("display_name") or meta.get("name") or "").strip()
    if not 1 <= len(raw_name) <= NAME_MAX:
        raise InvalidSkillPackage(f"展示名需为 1~{NAME_MAX} 字", skill_file)
    description = " ".join(str(meta.get("description") or "").split())
    if not 1 <= len(description) <= DESCRIPTION_MAX:
        raise InvalidSkillPackage(f"description 需为 1~{DESCRIPTION_MAX} 字", skill_file)
    category = str(meta.get("category") or "custom").strip().lower()
    if category not in CATEGORIES:
        raise InvalidSkillPackage(f"分类只能是 {'/'.join(CATEGORIES)}", skill_file)
    alias = str(meta.get("slash_alias") or "").strip() or None
    if alias and len(alias) > ALIAS_MAX:
        raise InvalidSkillPackage(f"斜杠别名最多 {ALIAS_MAX} 字", skill_file)
    managed_by = str(meta.get("managed_by") or "").strip().lower() or None

    return SkillPackage(
        key=key, dir_name=package_dir.name, name=raw_name, description=description,
        category=category, slash_alias=alias, managed_by=managed_by, body=body,
        references=_references(package_dir), triggers=_triggers(meta.get("triggers"), skill_file),
    )


def list_packages(strict: bool = True) -> dict[str, SkillPackage]:
    """扫描技能目录；``strict`` 为真时任何非法包都直接报错（种子与测试用）。"""
    packages: dict[str, SkillPackage] = {}
    if not SKILLS_ROOT.is_dir():
        return packages
    for package_dir in sorted(SKILLS_ROOT.iterdir()):
        if not package_dir.is_dir() or package_dir.name.startswith((".", "_")):
            continue
        if not (package_dir / SKILL_FILE).is_file():
            continue
        try:
            package = _load_package(package_dir)
        except InvalidSkillPackage:
            if strict:
                raise
            continue
        if package.key in packages:
            error = InvalidSkillPackage(f"技能键与 {packages[package.key].dir_name} 重复", package_dir)
            if strict:
                raise error
            continue
        packages[package.key] = package
    return packages


def standalone_packages() -> dict[str, SkillPackage]:
    """需要注册为技能的包；代码技能的指令正文包不在其中。"""
    return {key: item for key, item in list_packages().items() if item.standalone}


def get_package(key: str) -> SkillPackage | None:
    """按键、包目录名或原始 name 查包；运行时不因坏包中断整轮对话。"""
    token = str(key or "").strip().lower()
    if not token:
        return None
    packages = list_packages(strict=False)
    normalised = token.replace("-", "_")
    if normalised in packages:
        return packages[normalised]
    for package in packages.values():
        if package.dir_name.lower() == token:
            return package
    return None


def load_instructions(key: str) -> str:
    """技能指令正文（SKILL.md 去掉 front matter）。"""
    package = get_package(key)
    if package is None:
        raise InvalidSkillPackage(f"技能包不存在：{key}")
    return package.body


def read_source(key: str, source: str) -> str:
    """读取包内已登记的文本源：``SKILL.md`` 或 ``references/`` 下的文件。"""
    package = get_package(key)
    if package is None:
        raise InvalidSkillPackage(f"技能包不存在：{key}")
    name = str(source or "").strip()
    if name == SKILL_FILE:
        return (SKILLS_ROOT / package.dir_name / SKILL_FILE).read_text(encoding="utf-8")
    if name not in package.references:
        raise InvalidSkillPackage(f"参考文档不存在：{source}")
    path = (SKILLS_ROOT / package.dir_name / REFERENCE_DIR / name).resolve()
    folder = (SKILLS_ROOT / package.dir_name / REFERENCE_DIR).resolve()
    if folder not in path.parents:
        raise InvalidSkillPackage("参考文档路径非法")
    return path.read_text(encoding="utf-8")
