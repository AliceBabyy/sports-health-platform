"""健身动作库（training_library）：官方动作全局一份、用户启用/收藏状态、自定义动作、
管理员官方维护与多图、AI 读写工具与页面接入。"""
import asyncio
import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.core.templating import NAV_GROUPS, templates
from app.modules.agent.tools import action_definitions, catalog, definitions
from app.modules.agent.tools import training_library as library_tools
from app.modules.agent.tools import training_library_actions as action_tools
from app.modules.auth import service as auth_service
from app.modules.auth.models import User
from app.modules.knowledge import source as kb_source
from app.modules.profile.service import delete_account
from app.modules.training_library import media as library_media
from app.modules.training_library import service as library_service
from app.modules.training_library.models import (
    BODY_PARTS,
    CATEGORIES,
    MOVEMENT_PATTERNS,
    TrainingLibraryItem,
    TrainingLibraryUserState,
)
from app.modules.training_library.schemas import (
    AdminTrainingLibraryCreate,
    AdminTrainingLibraryUpdate,
    TrainingLibraryCreate,
    TrainingLibraryUpdate,
)
from app.modules.training_library.seed_data import INITIAL_EXERCISES

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "scripts" / "migrations" / "20261222_training_library.sql"
FULL_MIGRATION = ROOT / "scripts" / "migrations" / "20261222_training_library_full_seed.sql"
OFFICIAL_MIGRATION = ROOT / "scripts" / "migrations" / "20261229_training_library_official.sql"
STRENGTH_MIGRATION = ROOT / "scripts" / "migrations" / "20261241_training_library_strength_only.sql"
WARMUP_MIGRATION = ROOT / "scripts" / "migrations" / "20261242_training_library_warmup_rehab_category.sql"
POPULARITY_MIGRATION = ROOT / "scripts" / "migrations" / "20261251_training_library_popularity.sql"
CLEANUP_MIGRATION = ROOT / "scripts" / "migrations" / "20261252_training_library_cleanup_retag.sql"
ADD_EXERCISES_MIGRATION = ROOT / "scripts" / "migrations" / "20261253_training_library_add_hack_squat_variants.sql"
OLD_SEED_COUNT = 1324
SEED_COUNT = 399
STRENGTH_COUNT = 385
WARMUP_REHAB_COUNT = 14
POPULARITY_COUNTS = {"3_star": 147, "2_star": 120, "1_star": 132}
WARMUP_REHAB_NAMES = {
    "绳索坐姿肩内旋", "绳索站姿肩外旋", "哑铃直立肩外旋", "上斜肩胛骨俯卧撑",
    "肩胛骨臂屈伸", "肩胛骨俯卧撑", "肩胛引体向上", "等长胸部挤压",
    "骨盆倾斜", "骨盆倾斜进入桥式", "站姿骨盆倾斜", "臀桥行军步",
    "怪物行走", "深蹲至过头伸展",
}


class _SessionCtx:
    """把测试 session 包成 with 上下文，避免工具内部关闭共享会话。"""

    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, exc_type, exc, tb):
        return False


def _user(db, username: str, role: str = "普通用户") -> User:
    row = User(username=username, password_hash="x", display_name=username, role=role)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _ctx(db, monkeypatch):
    monkeypatch.setattr(library_tools, "SessionLocal", lambda: _SessionCtx(db))
    monkeypatch.setattr(action_tools, "SessionLocal", lambda: _SessionCtx(db))


def _png_bytes(size=(64, 48), mode="RGB", color=(120, 180, 220)):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_seed_data_complete_and_exercise_kb_removed():
    assert len(INITIAL_EXERCISES) == SEED_COUNT
    names = [item["name"] for item in INITIAL_EXERCISES]
    assert len(set(names)) == SEED_COUNT
    assert {"杠铃卧推", "引体向上", "杠铃深蹲", "臀推与臀桥", "平板支撑"} <= set(names)
    assert {"哈克深蹲", "反哈克深蹲", "蝴蝶飞鸟机", "山羊挺身"} <= set(names)
    assert "超伸" not in set(names) and "器械坐姿飞鸟" not in set(names)
    assert "超伸" in next(item for item in INITIAL_EXERCISES if item["name"] == "山羊挺身")["alias"]
    assert "器械坐姿飞鸟" in next(item for item in INITIAL_EXERCISES if item["name"] == "蝴蝶飞鸟机")["alias"]
    # 已删除的冷门/冗余、有氧/拉伸类动作不再进入种子
    removed = {
        "泡沫轴放松", "后水平", "手腕滚轴", "杠铃泽奇深蹲", "杠铃卧推（版本2）",
        "猩猩式引体", "壶铃海盗晚餐腿", "器械反向超伸", "底部朝上", "冲刺跑",
        "驴式提踵", "单腿驴式提踵", "负重驴式提踵", "器械驴式提踵",
    }
    assert not (removed & set(names))
    assert {"器械跪姿转体", "绳索坐姿肩内旋", "绳索站姿肩外旋"} <= set(names)
    for item in INITIAL_EXERCISES:
        assert item["category"] in CATEGORIES, item
        assert item["body_part"] in BODY_PARTS, item
        assert item["movement_pattern"] in ("", *MOVEMENT_PATTERNS), item
        assert item["steps"] and item["equipment"], item["name"]
        assert len(item["name"]) <= 100 and len(item["alias"]) <= 160, item["name"]
        assert len(item["target_muscles"]) <= 255 and len(item["equipment"]) <= 160, item["name"]
        assert len(item["steps"]) <= 5000, item["name"]
    assert all(item["cues"] for item in INITIAL_EXERCISES[:37])
    assert {item["category"] for item in INITIAL_EXERCISES} == set(CATEGORIES)
    category_counts = {
        category: sum(1 for item in INITIAL_EXERCISES if item["category"] == category)
        for category in CATEGORIES
    }
    assert category_counts == {"力量": STRENGTH_COUNT, "热身/康复": WARMUP_REHAB_COUNT}
    popularity_counts = {}
    for item in INITIAL_EXERCISES:
        assert item["popularity"] in POPULARITY_COUNTS, item["name"]
        popularity_counts[item["popularity"]] = popularity_counts.get(item["popularity"], 0) + 1
    assert popularity_counts == POPULARITY_COUNTS
    assert next(item for item in INITIAL_EXERCISES if item["name"] == "杠铃卧推")["popularity"] == "3_star"
    warmup_names = {item["name"] for item in INITIAL_EXERCISES if item["category"] == "热身/康复"}
    assert warmup_names == WARMUP_REHAB_NAMES
    assert next(item for item in INITIAL_EXERCISES if item["name"] == "器械跪姿转体")["category"] == "力量"
    assert {item["body_part"] for item in INITIAL_EXERCISES} == {
        "胸", "背", "肩", "手臂", "下肢", "臀部", "核心", "全身"
    }
    assert set(library_service.EQUIPMENT_TYPES) == set(library_service.EQUIPMENT_TYPE_ALIASES)
    for item in INITIAL_EXERCISES:
        covered = any(
            alias in item["equipment"]
            for equipment_type in library_service.EQUIPMENT_TYPES
            for alias in library_service.EQUIPMENT_TYPE_ALIASES[equipment_type]
        )
        assert covered, (item["name"], item["equipment"])
    assert not (kb_source.KNOWLEDGE_ROOT / "exercise_library").exists()
    assert "exercise_library" not in {p.name for p in kb_source.iter_kb_dirs(kb_source.KNOWLEDGE_ROOT)}


def test_seed_official_is_idempotent_and_users_share_one_copy(db):
    assert library_service.seed_official(db) == SEED_COUNT
    assert library_service.seed_official(db) == 0
    rows = db.query(TrainingLibraryItem).all()
    assert len(rows) == SEED_COUNT
    assert all(row.owner_user_id is None for row in rows)
    assert all(row.source == "official" for row in rows)
    assert all(row.images == [] for row in rows)

    a = _user(db, "share_a")
    b = _user(db, "share_b")
    # 官方动作全局一份：A 停用/收藏不影响 B，也不复制新行
    target = library_service.list_items(db, a.id, page_size=1)["list"][0]
    updated = library_service.update_item(
        db, a.id, target["id"], TrainingLibraryUpdate(enabled=False, favorited=True)
    )
    assert updated["enabled"] is False and updated["favorited"] is True
    other = library_service.get_item(db, b.id, target["id"])
    assert other["enabled"] is True and other["favorited"] is False
    assert db.query(TrainingLibraryItem).count() == SEED_COUNT
    # A 的列表默认仍包含停用动作（启用项排前），筛选 enabled=true 时不含它
    assert all(i["enabled"] for i in library_service.list_items(db, a.id, enabled=True)["list"])
    assert any(i["id"] == target["id"] for i in library_service.list_items(db, a.id, enabled=False)["list"])
    # 新账号不再复制种子，但立即可见全部官方动作
    c = auth_service.create_user(db, "new_member", "secret123", "新成员")
    assert db.query(TrainingLibraryItem).filter(TrainingLibraryItem.owner_user_id == c.id).count() == 0
    assert library_service.list_items(db, c.id, page_size=1)["total"] == SEED_COUNT


def test_purge_account_removes_custom_items_and_states(db):
    library_service.seed_official(db)
    user = auth_service.create_user(db, "purge_member", "secret123", "待注销")
    db.refresh(user)
    official = library_service.list_items(db, user.id, page_size=1)["list"][0]
    library_service.update_item(db, user.id, official["id"], TrainingLibraryUpdate(favorited=True))
    custom = library_service.create_item(
        db, user.id, TrainingLibraryCreate(name="我的自定义动作", body_part="胸")
    )
    delete_account(db, user, "purge", "secret123")
    assert db.query(TrainingLibraryItem).filter(TrainingLibraryItem.owner_user_id == user.id).count() == 0
    assert db.get(TrainingLibraryItem, custom["id"]) is None
    assert db.query(TrainingLibraryUserState).filter(TrainingLibraryUserState.user_id == user.id).count() == 0
    assert db.query(TrainingLibraryItem).count() == SEED_COUNT


def test_custom_crud_ownership_official_readonly_and_filters(db):
    library_service.seed_official(db)
    a = _user(db, "owner_a")
    b = _user(db, "owner_b")
    created = library_service.create_item(
        db,
        a.id,
        TrainingLibraryCreate(
            name="  我的六角杠铃硬拉  ",
            alias=" Trap Bar Deadlift ",
            body_part="下肢",
            movement_pattern="髋主导",
            target_muscles="臀大肌、股四头肌、腘绳肌",
            equipment="六角杠铃",
            steps="站进杠内，屈髋屈膝握把手，站起。",
            cues="脊柱中立，脚掌均匀发力。",
            common_mistakes="起点塌腰。",
            alternatives="传统硬拉、壶铃硬拉。",
            notes="   ",
        ),
    )
    assert created["name"] == "我的六角杠铃硬拉"
    assert created["alias"] == "Trap Bar Deadlift"
    assert created["enabled"] is True and created["favorited"] is False
    assert created["category"] == "力量"
    assert created["popularity"] == "" and created["popularity_code"] == ""
    assert created["source"] == "user" and created["is_official"] is False
    assert created["editable"] is True and created["deletable"] is True
    assert created["notes"] == "" and created["images"] == []

    with pytest.raises(AppError) as exc:
        library_service.create_item(db, a.id, TrainingLibraryCreate(name="我的六角杠铃硬拉", body_part="下肢"))
    assert exc.value.status == 409
    # 不能与官方动作重名
    with pytest.raises(AppError) as exc:
        library_service.create_item(db, a.id, TrainingLibraryCreate(name="杠铃卧推", body_part="胸"))
    assert exc.value.status == 409

    # 其他用户看不到、改不了、删不掉 A 的自定义动作
    with pytest.raises(AppError) as exc:
        library_service.get_item(db, b.id, created["id"])
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, b.id, created["id"], TrainingLibraryUpdate(enabled=False))
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        library_service.delete_item(db, b.id, created["id"])
    assert exc.value.status == 404

    # 官方动作只读内容/不可删除，但可启停与收藏
    official = next(i for i in library_service.list_items(db, a.id, q="杠铃卧推", page_size=50)["list"] if i["name"] == "杠铃卧推")
    assert official["is_official"] is True and official["editable"] is False and official["deletable"] is False
    assert official["popularity"] == "★★★ 最主流" and official["popularity_code"] == "3_star"
    # 用户自定义动作不接受常用程度字段（只属于官方动作）
    with pytest.raises(ValidationError):
        TrainingLibraryCreate(name="带星级的自定义动作", body_part="胸", popularity="3_star")
    with pytest.raises(ValidationError):
        TrainingLibraryUpdate(popularity="2_star")
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, a.id, official["id"], TrainingLibraryUpdate(cues="改一下"))
    assert exc.value.status == 403
    with pytest.raises(AppError) as exc:
        library_service.delete_item(db, a.id, official["id"])
    assert exc.value.status == 403
    favorited = library_service.update_item(db, a.id, official["id"], TrainingLibraryUpdate(favorited=True))
    assert favorited["favorited"] is True and favorited["name"] == "杠铃卧推"
    # 同时传内容 + 状态：官方动作整体拒绝
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, a.id, official["id"], TrainingLibraryUpdate(favorited=False, notes="x"))
    assert exc.value.status == 403

    updated = library_service.update_item(
        db, a.id, created["id"], TrainingLibraryUpdate(enabled=False, cues="先吸气收紧核心。")
    )
    assert updated["enabled"] is False and updated["cues"] == "先吸气收紧核心。"
    assert updated["name"] == "我的六角杠铃硬拉"

    # 三类视图与计数
    counts = library_service.list_items(db, a.id, page_size=1)["counts"]
    assert counts == {
        "all": SEED_COUNT + 1, "favorites": 1, "mine": 1,
        "enabled": SEED_COUNT, "disabled": 1,
    }
    favs = library_service.list_items(db, a.id, scope="favorites")
    assert favs["total"] == 1 and favs["list"][0]["id"] == official["id"]
    mine = library_service.list_items(db, a.id, scope="mine")
    assert mine["total"] == 1 and mine["list"][0]["id"] == created["id"]
    assert library_service.list_items(db, b.id, scope="favorites")["total"] == 0
    assert library_service.list_items(db, b.id, scope="mine")["total"] == 0
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, a.id, scope="unknown")
    assert exc.value.status == 400

    # 官方动作筛选（分页、部位、分类、器械多选、关键词）
    seed_user = _user(db, "owner_c")
    chest = library_service.list_items(db, seed_user.id, body_part="胸")
    assert chest["total"] >= 6 and all(item["body_part"] == "胸" for item in chest["list"])
    assert library_service.list_items(db, seed_user.id, body_part="颈部")["total"] == 0
    first_page = library_service.list_items(db, seed_user.id, page=1, page_size=50)
    second_page = library_service.list_items(db, seed_user.id, page=2, page_size=50)
    assert first_page["total"] == SEED_COUNT and first_page["pages"] == 8
    assert first_page["options"]["categories"] == ["力量", "热身/康复"]
    strength_list = library_service.list_items(db, seed_user.id, category="力量", page_size=1)
    assert strength_list["total"] == STRENGTH_COUNT
    rehab_list = library_service.list_items(db, seed_user.id, category="热身/康复", page_size=100)
    assert rehab_list["total"] == WARMUP_REHAB_COUNT
    assert all(item["category"] == "热身/康复" for item in rehab_list["list"])
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, seed_user.id, category="有氧")
    assert exc.value.status == 400
    assert len(first_page["list"]) == 50 and len(second_page["list"]) == 50
    assert not ({i["id"] for i in first_page["list"]} & {i["id"] for i in second_page["list"]})
    keyword = library_service.list_items(db, seed_user.id, q="卧推")
    assert keyword["total"] >= 2 and all("卧推" in item["name"] for item in keyword["list"])
    assert library_service.list_items(db, seed_user.id, q="%")["total"] == 0
    assert library_service.list_items(db, seed_user.id, equipment="壶铃")["total"] == 17
    options = library_service.list_items(db, seed_user.id, page_size=1)["options"]
    assert options["equipment_types"] == list(library_service.EQUIPMENT_TYPES)
    assert [o["value"] for o in options["popularity_options"]] == ["3_star", "2_star", "1_star"]
    assert [o["label"] for o in options["popularity_options"]] == ["★★★ 最主流", "★★ 常见", "★ 小众"]
    official_counts = {}
    for page in range(1, first_page["pages"] + 1):
        for item in library_service.list_items(db, seed_user.id, page=page, page_size=50)["list"]:
            if item["is_official"]:
                official_counts[item["popularity_code"]] = official_counts.get(item["popularity_code"], 0) + 1
    assert official_counts == POPULARITY_COUNTS
    # 按主流程度筛选（code 与 label 均可；用户自定义动作不会命中）
    for code, expected in POPULARITY_COUNTS.items():
        filtered = library_service.list_items(db, seed_user.id, popularity=code, page_size=50)
        assert filtered["total"] == expected
        assert all(it["is_official"] and it["popularity_code"] == code for it in filtered["list"])
    assert library_service.list_items(db, seed_user.id, popularity="★★★ 最主流", page_size=1)["total"] == 147
    assert library_service.list_items(db, seed_user.id, popularity="3_star", scope="mine", page_size=1)["total"] == 0
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, seed_user.id, popularity="bad")
    assert exc.value.status == 400
    fixed = library_service.list_items(db, seed_user.id, equipment="固定器械")
    assert fixed["total"] == 42
    assert {"器械推胸", "高位下拉", "腿举"} <= {item["name"] for item in fixed["list"]}
    assert library_service.list_items(db, seed_user.id, equipment="绳索")["total"] == 67
    assert library_service.list_items(db, seed_user.id, equipment="弹力带")["total"] == 19
    assert library_service.list_items(db, seed_user.id, equipment="不存在的器械")["total"] == 0
    assert library_service.list_items(db, seed_user.id, equipment="%")["total"] == 0
    dumbbell = library_service.list_items(db, seed_user.id, equipment="哑铃")
    barbell = library_service.list_items(db, seed_user.id, equipment="杠铃")
    assert dumbbell["total"] == 79 and barbell["total"] == 59
    assert library_service.list_items(db, seed_user.id, equipment=["哑铃", "杠铃"])["total"] == 133
    assert library_service.list_items(db, seed_user.id, equipment=["固定器械", "绳索"])["total"] == 108
    assert library_service.list_items(db, seed_user.id, equipment=["哑铃", "哑铃", " ", ""])["total"] == 79
    assert library_service.list_items(db, seed_user.id, equipment=["六角杠", "战绳"])["total"] == 2
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, seed_user.id, equipment=["哑铃"] * 51)
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, seed_user.id, equipment=["器" * 81])
    assert exc.value.status == 400

    # 重名修改 409 与非法筛选/字段校验
    second = library_service.create_item(db, a.id, TrainingLibraryCreate(name="辅助动作", body_part="核心"))
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, a.id, second["id"], TrainingLibraryUpdate(name="我的六角杠铃硬拉"))
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, a.id, second["id"], TrainingLibraryUpdate(name="杠铃卧推"))
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, a.id, body_part="不存在")
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        library_service.create_item(db, a.id, TrainingLibraryCreate(name="坏分类", category="有氧", body_part="胸"))
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        library_service.create_item(db, a.id, TrainingLibraryCreate(name="坏部位", body_part="不存在"))
    assert exc.value.status == 400
    accepted = TrainingLibraryCreate(name="颈部测试动作", body_part="颈部")
    assert accepted.body_part == "颈部" and accepted.category == "力量"
    accepted_rehab = TrainingLibraryCreate(name="带分类", category="热身/康复", body_part="肩")
    assert accepted_rehab.category == "热身/康复"
    with pytest.raises(ValidationError):
        TrainingLibraryUpdate()
    with pytest.raises(ValidationError):
        TrainingLibraryUpdate(name=None)

    deleted = library_service.delete_item(db, a.id, created["id"])
    assert deleted == {"ok": True, "deleted_id": created["id"]}
    with pytest.raises(AppError) as exc:
        library_service.get_item(db, a.id, created["id"])
    assert exc.value.status == 404


def test_admin_official_crud_and_image_maintenance(db, tmp_path, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    library_service.seed_official(db)
    user = _user(db, "img_user")

    # 上传图片：校验重编码为 WebP 主图 + 缩略图，返回 key 与公开 URL
    up1 = library_service.upload_official_image(_png_bytes((2000, 1000)))
    up2 = library_service.upload_official_image(_png_bytes((640, 480), color=(10, 20, 30)))
    for up in (up1, up2):
        assert up["key"].startswith("exercises/") and up["key"].endswith(".webp")
        assert up["url"] == "/media/" + up["key"]
        assert up["thumb_url"] == "/media/" + up["key"][:-5] + "-thumb.webp"
        assert (tmp_path / up["key"]).is_file()
        assert (tmp_path / ("exercises/" + up["key"].split("/")[1][:-5] + "-thumb.webp")).is_file()
    with pytest.raises(AppError) as exc:
        library_service.upload_official_image(b"not an image")
    assert exc.value.status == 400

    created = library_service.admin_create_item(
        db,
        AdminTrainingLibraryCreate(
            name="官方测试动作", body_part="胸", popularity="2_star", cues="要点", images=[up1["key"]]
        ),
    )
    assert created["is_official"] is True and created["source"] == "official"
    assert created["popularity"] == "★★ 常见" and created["popularity_code"] == "2_star"
    assert [img["key"] for img in created["images"]] == [up1["key"]]
    assert created["images"][0]["url"] == up1["url"]
    with pytest.raises(AppError) as exc:
        library_service.admin_create_item(
            db, AdminTrainingLibraryCreate(name="官方测试动作", body_part="胸", popularity="2_star")
        )
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        library_service.admin_create_item(
            db, AdminTrainingLibraryCreate(name="非法星级动作", body_part="胸", popularity="bad")
        )
    assert exc.value.status == 400
    with pytest.raises(ValidationError):
        AdminTrainingLibraryCreate(name="缺常用程度", body_part="胸")
    with pytest.raises(ValidationError):
        AdminTrainingLibraryCreate(name="坏图", body_part="胸", popularity="2_star", images=["../evil.webp"])
    with pytest.raises(ValidationError):
        AdminTrainingLibraryCreate(
            name="超量图", body_part="胸", popularity="2_star",
            images=[f"exercises/{i:032x}.webp" for i in range(7)],
        )

    # 管理员列表只列官方动作，带图片计数
    listing = library_service.admin_list_items(db, q="官方测试动作")
    assert listing["total"] == 1 and listing["list"][0]["id"] == created["id"]
    assert listing["counts"]["total"] == SEED_COUNT + 1 and listing["counts"]["with_images"] == 1
    for code, expected in POPULARITY_COUNTS.items():
        extra = 1 if code == "2_star" else 0
        filtered = library_service.admin_list_items(db, popularity=code, page_size=50)
        assert filtered["total"] == expected + extra
        assert all(it["popularity_code"] == code for it in filtered["list"])
    assert library_service.admin_list_items(db, popularity="★★ 常见", page_size=1)["total"] == 121
    with pytest.raises(AppError) as exc:
        library_service.admin_list_items(db, popularity="bad")
    assert exc.value.status == 400
    assert all(i["is_official"] for i in library_service.admin_list_items(db, page_size=5)["list"])

    # 用户收藏/停用该官方动作，随后管理员改图（旧图不再引用则清理）与删动作（用户状态一并清理）
    library_service.update_item(
        db, user.id, created["id"], TrainingLibraryUpdate(favorited=True, enabled=False)
    )
    updated = library_service.admin_update_item(
        db,
        created["id"],
        AdminTrainingLibraryUpdate(notes="管理员备注", popularity="3_star", images=[up2["key"]]),
    )
    assert updated["notes"] == "管理员备注"
    assert updated["popularity"] == "★★★ 最主流" and updated["popularity_code"] == "3_star"
    assert [img["key"] for img in updated["images"]] == [up2["key"]]
    assert not (tmp_path / up1["key"]).exists()  # 旧图文件被清理
    assert (tmp_path / up2["key"]).is_file()
    # 仍被其他动作引用的图片不会被误删
    other = library_service.admin_create_item(
        db,
        AdminTrainingLibraryCreate(name="引用同一张图", body_part="背", popularity="1_star", images=[up2["key"]]),
    )
    library_service.admin_update_item(db, other["id"], AdminTrainingLibraryUpdate(images=[]))
    assert (tmp_path / up2["key"]).is_file()

    with pytest.raises(AppError) as exc:
        library_service.admin_update_item(
            db, created["id"], AdminTrainingLibraryUpdate(name="杠铃卧推")
        )
    assert exc.value.status == 409
    deleted = library_service.admin_delete_item(db, created["id"])
    assert deleted == {"ok": True, "deleted_id": created["id"]}
    assert db.query(TrainingLibraryUserState).filter(TrainingLibraryUserState.item_id == created["id"]).count() == 0
    assert not (tmp_path / up2["key"]).exists()
    with pytest.raises(AppError) as exc:
        library_service.admin_get_item(db, created["id"])
    assert exc.value.status == 404


def test_public_media_route_and_admin_routes_registered(db, tmp_path, monkeypatch):
    from config import settings
    from app.core.deps import get_current_user
    from app.modules.training_library import router_admin_api
    from database import get_db
    from main import app

    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    up = library_service.upload_official_image(_png_bytes((320, 240)))
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            resp = client.get(up["url"])
            assert resp.status_code == 200 and resp.headers["content-type"] == "image/webp"
            assert "immutable" in resp.headers.get("cache-control", "")
            thumb = client.get(up["thumb_url"])
            assert thumb.status_code == 200 and Image.open(io.BytesIO(thumb.content)).format == "WEBP"
            assert client.get("/media/exercises/../../etc/passwd").status_code == 404
            assert client.get("/media/exercises/" + "0" * 32 + ".webp").status_code == 404
            denied = client.get("/api/system/training-library")
            assert denied.status_code in (401, 403)
            assert denied.json()["code"] == "UNAUTHORIZED"
    finally:
        app.dependency_overrides.clear()

    paths = set(app.openapi()["paths"])
    assert "/system/training-library" in paths
    assert "/api/system/training-library" in paths
    assert "/api/system/training-library/images" in paths
    assert "/api/system/training-library/{item_id}" in paths
    from app.core.deps import get_admin_user

    deps = [d.dependency for d in router_admin_api.router.dependencies]
    assert get_admin_user in deps
    assert get_current_user is not None


def test_ai_tools_read_scope_and_write_flow(db, monkeypatch):
    _ctx(db, monkeypatch)
    library_service.seed_official(db)
    a = _user(db, "ai_a")
    b = _user(db, "ai_b")

    def run(tool, payload, uid=a.id):
        return asyncio.run(tool.ainvoke(payload, config={"configurable": {"user_id": uid}}))

    # 读：默认只返回启用项；按部位 / 关键词 / 条数过滤；带官方标记
    chest = run(library_tools.get_training_library, {"body_part": "胸", "limit": 3})
    assert chest["ok"] is True and chest["count"] == 3 and chest["enabled_only"] is True
    assert all(item["body_part"] == "胸" and item["enabled"] for item in chest["items"])
    assert "steps" in chest["items"][0] and "cues" in chest["items"][0]
    assert chest["items"][0]["is_official"] is True and "images" in chest["items"][0]
    assert "popularity" in chest["items"][0] and "popularity_code" in chest["items"][0]
    assert [o["value"] for o in chest["options"]["popularity_options"]] == ["3_star", "2_star", "1_star"]
    keyword = run(library_tools.get_training_library, {"keyword": "卧推"})
    assert keyword["ok"] is True and keyword["count"] >= 2
    invalid = run(library_tools.get_training_library, {"body_part": "不存在"})
    assert invalid["ok"] is False and invalid["status"] == "invalid"
    invalid_scope = run(library_tools.get_training_library, {"scope": "bad"})
    assert invalid_scope["ok"] is False and invalid_scope["status"] == "invalid"

    target = next(item for item in keyword["items"] if item["name"] == "杠铃卧推")
    # 收藏官方动作后可用 scope=favorites 查到
    fav = run(action_tools.update_training_library_item_tool, {"item_id": target["id"], "favorited": True})
    assert fav["ok"] is True and fav["changed"] == ["favorited"] and fav["item"]["favorited"] is True
    favs = run(library_tools.get_training_library, {"scope": "favorites"})
    assert favs["ok"] is True and favs["count"] == 1 and favs["items"][0]["id"] == target["id"]
    # 改官方动作内容被拒绝
    forbidden_edit = run(action_tools.update_training_library_item_tool, {"item_id": target["id"], "cues": "乱改"})
    assert forbidden_edit["ok"] is False and forbidden_edit["status"] == "forbidden"
    forbidden_del = run(action_tools.delete_training_library_item_tool, {"item_id": target["id"]})
    assert forbidden_del["ok"] is False and forbidden_del["status"] == "forbidden"

    # 停用后默认读不到，include_disabled=true 才可见
    off = run(action_tools.update_training_library_item_tool, {"item_id": target["id"], "enabled": False})
    assert off["ok"] is True and off["status"] == "updated" and off["changed"] == ["enabled"]
    assert off["item"]["enabled"] is False
    assert all(item["id"] != target["id"] for item in run(library_tools.get_training_library, {"keyword": "杠铃卧推"})["items"])
    shown = run(library_tools.get_training_library, {"keyword": "杠铃卧推", "include_disabled": True})
    assert any(item["id"] == target["id"] and item["enabled"] is False for item in shown["items"])
    assert run(library_tools.get_training_library, {"movement_pattern": "水平推", "limit": 5})["count"] == 5
    rehab = run(library_tools.get_training_library, {"category": "热身/康复", "limit": 50})
    assert rehab["ok"] is True and rehab["total"] == WARMUP_REHAB_COUNT
    assert rehab["options"]["categories"] == ["力量", "热身/康复"]
    assert all(item["category"] == "热身/康复" for item in rehab["items"])
    bad_category = run(library_tools.get_training_library, {"category": "有氧"})
    assert bad_category["ok"] is False and bad_category["status"] == "invalid"
    fixed = run(library_tools.get_training_library, {"equipment": "固定器械", "limit": 5})
    assert fixed["ok"] is True and fixed["count"] == 5 and fixed["total"] == 42
    assert fixed["options"]["equipment_types"] == list(library_service.EQUIPMENT_TYPES)
    multi = run(library_tools.get_training_library, {"equipment": ["哑铃", "杠铃"], "include_disabled": True, "limit": 5})
    assert multi["ok"] is True and multi["count"] == 5 and multi["total"] == 133
    too_many = run(library_tools.get_training_library, {"equipment": ["哑铃"] * 51})
    assert too_many["ok"] is False and too_many["status"] == "invalid"

    # 写：新建自定义动作（默认启用、source=ai），重名冲突
    created = run(
        action_tools.create_training_library_item_tool,
        {
            "name": "绳索面拉",
            "body_part": "肩",
            "category": "热身/康复",
            "movement_pattern": "水平拉",
            "target_muscles": "三角肌后束",
            "equipment": "龙门架",
            "cues": "拉到面部并外旋。",
            "enabled": True,
        },
    )
    assert created["ok"] is True and created["status"] == "created"
    assert created["item"]["category"] == "热身/康复"
    assert created["item"]["source"] == "ai" and created["item"]["enabled"] is True
    assert created["item"]["is_official"] is False and created["item"]["editable"] is True
    assert created["item"]["popularity"] == "" and created["item"]["popularity_code"] == ""
    item_id = created["item_id"]
    assert run(library_tools.get_training_library, {"scope": "mine"})["count"] == 1
    dup = run(action_tools.create_training_library_item_tool, {"name": "绳索面拉", "body_part": "肩"})
    assert dup["ok"] is False and dup["status"] == "conflict"
    dup_official = run(action_tools.create_training_library_item_tool, {"name": "杠铃卧推", "body_part": "胸"})
    assert dup_official["ok"] is False and dup_official["status"] == "conflict"

    # 更新自定义动作只改传入字段；其他用户不可改 / 删
    edited = run(action_tools.update_training_library_item_tool, {"item_id": item_id, "notes": "轻重量控制"})
    assert edited["ok"] is True and edited["item"]["notes"] == "轻重量控制"
    assert edited["item"]["cues"] == "拉到面部并外旋。"
    edited_category = run(action_tools.update_training_library_item_tool, {"item_id": item_id, "category": "力量"})
    assert edited_category["ok"] is True and edited_category["item"]["category"] == "力量"
    forbidden = run(action_tools.update_training_library_item_tool, {"item_id": item_id, "notes": "越权"}, uid=b.id)
    assert forbidden["ok"] is False and forbidden["status"] == "not_found"
    forbidden_del_b = run(action_tools.delete_training_library_item_tool, {"item_id": item_id}, uid=b.id)
    assert forbidden_del_b["ok"] is False and forbidden_del_b["status"] == "not_found"

    # Pydantic 边界：拒绝多余字段（user_id）与空更新
    with pytest.raises(ValidationError):
        action_tools.create_training_library_item_tool.args_schema(
            name="越权动作", body_part="胸", user_id=999
        )
    with pytest.raises(ValidationError):
        action_tools.create_training_library_item_tool.args_schema(
            name="越权动作", body_part="胸", popularity="3_star"
        )
    with pytest.raises(ValidationError):
        action_tools.update_training_library_item_tool.args_schema(item_id=item_id, popularity="2_star")
    with pytest.raises(ValidationError):
        action_tools.update_training_library_item_tool.args_schema(item_id=item_id)
    with pytest.raises(ValidationError):
        action_tools.delete_training_library_item_tool.args_schema(item_id=item_id, user_id=999)

    deleted = run(action_tools.delete_training_library_item_tool, {"item_id": item_id})
    assert deleted["ok"] is True and deleted["status"] == "deleted"
    assert run(library_tools.get_training_library, {"keyword": "绳索面拉"})["count"] == 0


def test_ai_tools_require_identity(db, monkeypatch):
    _ctx(db, monkeypatch)
    with pytest.raises(AppError):
        asyncio.run(library_tools.get_training_library.ainvoke({}, config={"configurable": {}}))
    with pytest.raises(AppError):
        asyncio.run(
            action_tools.create_training_library_item_tool.ainvoke(
                {"name": "无身份动作", "body_part": "胸"}, config={"configurable": {}}
            )
        )


def test_tool_registration_labels_and_prompt_v21():
    read_names = {getattr(t, "name", "") for t in definitions.ALL_TOOLS}
    action_names = {getattr(t, "name", "") for t in action_definitions.ACTION_TOOLS}
    assert "get_training_library" in read_names
    assert {"create_training_library_item", "update_training_library_item", "delete_training_library_item"} <= action_names
    assert "get_training_library" not in action_names
    assert catalog.TOOL_LABELS["get_training_library"] == "查询健身动作库"
    assert catalog.TOOL_LABELS["delete_training_library_item"] == "删除动作库动作"

    from app.ai.prompts import loader
    from app.modules.agent import service as agent_service
    from app.modules.agent.graph import AGENT_CHAT_PROMPT_ID

    assert AGENT_CHAT_PROMPT_ID == "agent_chat.v22"
    assert loader.PROMPTS[AGENT_CHAT_PROMPT_ID] == "agent_chat_v22.txt"
    assert "agent_chat.v21" not in loader.PROMPTS
    assert not (ROOT / "app" / "ai" / "prompts" / "agent_chat_v21.txt").exists()
    assert agent_service.BASE_TOOL_LABELS["update_training_library_item"] == "修改动作库动作"
    prompt_text = (ROOT / "app" / "ai" / "prompts" / "agent_chat_v22.txt").read_text(encoding="utf-8")
    assert "健身动作库：排计划前先查，管理动作先确认" in prompt_text
    assert "get_training_library" in prompt_text
    assert "is_official=true" in prompt_text and "favorited=true / false" in prompt_text
    assert "scope=favorites" in prompt_text and "scope=mine" in prompt_text


def test_migration_sql_contents():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS training_library" in sql
    assert "enabled          boolean      NOT NULL DEFAULT true" in sql
    assert "COMMENT ON TABLE training_library" in sql
    assert "ON CONFLICT (user_id, name) DO NOTHING" in sql
    assert "DELETE FROM knowledge_bases WHERE kb_key = 'exercise_library'" in sql
    assert "knowledge_grants - 'exercise_library'" in sql
    assert "get_training_library" in sql and "delete_training_library_item" in sql
    assert "'杠铃卧推'" in sql and "'泡沫轴放松'" in sql


def test_full_seed_migration_sql_contents():
    sql = FULL_MIGRATION.read_text(encoding="utf-8")
    assert "DROP CONSTRAINT IF EXISTS ck_training_library_category" in sql
    assert "CHECK (category IN ('力量', '有氧', '拉伸与灵活性'))" in sql
    assert "CHECK (body_part IN ('胸', '背', '肩', '手臂', '下肢', '臀部', '核心', '全身', '颈部'))" in sql
    assert "COMMENT ON COLUMN training_library.category" in sql
    assert "ON CONFLICT (user_id, name) DO NOTHING" in sql
    assert sql.count("        ('") == OLD_SEED_COUNT - 45
    assert "'杠铃卧推'" not in sql
    assert "'3/4仰卧起坐'" in sql and "'手腕滚轴'" in sql


def test_official_migration_sql_contents():
    sql = OFFICIAL_MIGRATION.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS public.training_library_user_state" in sql
    assert "uq_training_library_user_state" in sql
    assert "favorited" in sql and "COMMENT ON TABLE public.training_library_user_state" in sql
    assert "ADD COLUMN IF NOT EXISTS images jsonb NOT NULL DEFAULT '[]'::jsonb" in sql
    assert "RENAME COLUMN user_id TO owner_user_id" in sql
    assert "ALTER COLUMN owner_user_id DROP NOT NULL" in sql
    assert "SET owner_user_id = NULL" in sql and "source = 'official'" in sql
    assert "DELETE FROM public.training_library t" in sql
    assert "DROP COLUMN enabled" in sql
    assert "DROP CONSTRAINT IF EXISTS uq_training_library_user_name" in sql
    assert "uq_training_library_official_name" in sql and "uq_training_library_owner_name" in sql
    assert "WHERE owner_user_id IS NULL" in sql and "WHERE owner_user_id IS NOT NULL" in sql


def test_strength_only_migration_sql_contents():
    sql = STRENGTH_MIGRATION.read_text(encoding="utf-8")
    assert "DELETE FROM training_library WHERE category <> '力量'" in sql
    assert "DELETE FROM training_library_user_state s" in sql
    assert "DELETE FROM training_library" in sql and "owner_user_id IS NULL" in sql
    assert "'后水平'" in sql and "'手腕滚轴'" in sql and "'杠铃泽奇深蹲'" in sql
    assert "CHECK (category = '力量')" in sql
    assert "ALTER COLUMN category SET DEFAULT '力量'" in sql
    assert "COMMENT ON COLUMN training_library.category" in sql
    assert "COMMENT ON COLUMN training_library.movement_pattern" in sql
    assert "DROP CONSTRAINT IF EXISTS ck_training_library_category" in sql
    assert "DROP CONSTRAINT IF EXISTS ck_training_library_movement_pattern" in sql
    assert "'拉伸', '活动度', '放松'" in sql


def test_warmup_rehab_migration_sql_contents():
    sql = WARMUP_MIGRATION.read_text(encoding="utf-8")
    assert "DELETE FROM training_library_user_state AS s" in sql
    assert "DELETE FROM training_library" in sql and "owner_user_id IS NULL" in sql
    assert "LIKE '%驴式提踵%'" in sql
    assert "'驴式提踵'" in sql and "'单腿驴式提踵'" in sql and "'负重驴式提踵'" in sql
    assert "'猩猩式引体'" in sql and "'壶铃海盗晚餐腿'" in sql and "'器械反向超伸'" in sql
    assert "'器械跪姿转体'" not in sql and "'绳索站姿肩外旋'" in sql
    assert "UPDATE training_library" in sql and "SET category = '热身/康复'" in sql
    assert "CHECK (category IN ('力量', '热身/康复'))" in sql
    assert "ALTER COLUMN category SET DEFAULT '力量'" in sql
    assert "COMMENT ON COLUMN training_library.category" in sql
    assert "DROP CONSTRAINT IF EXISTS ck_training_library_category" in sql
    # 必须先移除旧的 category='力量' 约束再回填“热身/康复”，否则会触发 CHECK 失败
    assert sql.index("DROP CONSTRAINT IF EXISTS ck_training_library_category") < sql.index("SET category = '热身/康复'")
    assert sql.index("SET category = '热身/康复'") < sql.index("ADD CONSTRAINT ck_training_library_category")
    assert sql.strip().startswith("--") and "BEGIN;" in sql and "COMMIT;" in sql


def test_popularity_migration_sql_contents():
    sql = POPULARITY_MIGRATION.read_text(encoding="utf-8")
    assert "ADD COLUMN IF NOT EXISTS popularity varchar(16)" in sql
    assert "COMMENT ON COLUMN training_library.popularity" in sql
    assert "UPDATE training_library AS t" in sql and "FROM (" in sql and ") AS v(name, popularity)" in sql
    assert "WHERE t.owner_user_id IS NULL" in sql and "t.popularity IS NULL" in sql
    assert "SET popularity = '2_star'" in sql
    assert "WHERE owner_user_id IS NULL" in sql and "popularity IS NULL" in sql
    assert "SET popularity = NULL" in sql and "WHERE owner_user_id IS NOT NULL" in sql
    assert sql.count("('") >= SEED_COUNT
    assert "('杠铃卧推', '3_star')" in sql
    assert "BEGIN;" in sql and "COMMIT;" in sql
    assert "ck_training_library_popularity" not in sql


def test_cleanup_retag_migration_sql_contents():
    sql = CLEANUP_MIGRATION.read_text(encoding="utf-8")
    assert sql.strip().startswith("--") and "BEGIN;" in sql and "COMMIT;" in sql
    assert "DELETE FROM training_library_user_state AS s" in sql
    assert sql.index("-- 1)") < sql.index("-- 2)") < sql.index("-- 3)") < sql.index("-- 4)")
    assert "WHERE owner_user_id IS NULL" in sql
    assert "DELETE FROM training_library\nWHERE owner_user_id IS NULL" in sql
    assert sql.count("t.owner_user_id IS NULL") >= 2
    # 原 1_star 小众 229 条 + 重复/高度重复/疑似重复 233 条 = 462 条删除名单
    delete_block = sql[sql.index("-- 2) 删除官方待清理动作"):sql.index("-- 3) 对保留的")]
    assert delete_block.count("'") == 462 * 2
    # 保留 397 条重新分级
    values_block = sql[sql.index("VALUES"):sql.index("-- 4) 其余既有官方动作兜底")]
    assert values_block.count("('") == 397
    assert values_block.count("'3_star'") == 146
    assert values_block.count("'2_star'") == 119
    assert values_block.count("'1_star'") == 132
    assert "('杠铃卧推', '3_star')" in sql
    assert "('器械跪姿转体', '1_star')" in sql
    assert "('驴式提踵'" not in sql and "('绳索侧卷腹', '2_star')" not in sql
    assert "SET popularity = '2_star'" in sql and "popularity IS NULL" in sql
    assert "popularity NOT IN ('3_star', '2_star', '1_star')" in sql


def test_add_hack_squat_migration_sql_contents():
    sql = ADD_EXERCISES_MIGRATION.read_text(encoding="utf-8")
    assert sql.strip().startswith("--") and "BEGIN;" in sql and "COMMIT;" in sql
    assert sql.count("owner_user_id IS NULL") >= 6
    # 两个原名只更新官方动作并重命名为常用叫法，旧名保留在别名中
    assert "SET name = '蝴蝶飞鸟机'" in sql and "name = '器械坐姿飞鸟'" in sql
    assert "器械坐姿飞鸟 / 蝴蝶机夹胸 / 蝴蝶机飞鸟 / pec deck fly" in sql
    assert "SET name = '山羊挺身'" in sql and "name = '超伸'" in sql
    assert "hyperextension / 超伸 / 背伸展 / back extension" in sql
    # 幂等补充两条新官方动作及各自主流程度
    assert "SELECT NULL,\n       '哈克深蹲'" in sql and "'3_star'" in sql
    assert "SELECT NULL,\n       '反哈克深蹲'" in sql and "'2_star'" in sql
    assert sql.count("NOT EXISTS (") == 4
    assert sql.count("'official'") == 2
    assert "images" in sql and "'[]'::jsonb" in sql
    assert "user_id" not in sql.replace("owner_user_id", "")


def test_templates_navigation_and_static_assets():
    for rel in (
        "training_library/index.html",
        "mobile/training_library/index.html",
        "mobile/profile/home.html",
        "system/training_library.html",
        "mobile/system/training_library.html",
    ):
        templates.env.get_template(rel)
    profile_group = next(g for g in NAV_GROUPS if g["key"] == "profile")
    assert profile_group["label"] == "个人信息与档案"
    entry = next(c for c in profile_group["children"] if c["key"] == "training_library")
    assert entry["url"] == "/training-library"
    assert entry["label"] == "健身动作库管理"
    system_group = next(g for g in NAV_GROUPS if g["key"] == "system")
    admin_entry = next(c for c in system_group["children"] if c["key"] == "system_training_library")
    assert admin_entry["url"] == "/system/training-library"
    assert admin_entry["label"] == "官方动作库"

    hub = (ROOT / "app" / "templates" / "mobile" / "profile" / "home.html").read_text(encoding="utf-8")
    assert 'href="/training-library"' in hub and "健身动作库管理" in hub
    desktop = (ROOT / "app" / "templates" / "training_library" / "index.html").read_text(encoding="utf-8")
    assert "/static/css/pages/training_library.css" in desktop
    assert "/static/js/training_library.js" in desktop
    assert 'id="tlPager"' in desktop and 'id="tlLoadMore"' in desktop
    assert 'id="tlEquipment"' in desktop and 'id="tlEquipmentBtn"' in desktop and 'id="tlEquipmentMenu"' in desktop
    assert 'id="tlTabs"' in desktop and 'data-scope="all"' in desktop
    assert 'data-scope="favorites"' in desktop and 'data-scope="mine"' in desktop
    assert 'id="tlDetailFav"' in desktop and 'id="tlDetailToggle"' in desktop
    assert 'id="tlCategory"' in desktop and 'name="category"' in desktop
    assert 'id="tlPopularity"' in desktop and "主流程度" in desktop
    assert "部位与分类" in desktop
    mobile = (ROOT / "app" / "templates" / "mobile" / "training_library" / "index.html").read_text(encoding="utf-8")
    assert "/static/mobile/css/pages/training_library.css" in mobile
    assert "/static/css/" not in mobile
    assert 'id="tlPager"' in mobile and 'id="tlLoadMore"' in mobile and 'id="tlEquipment"' in mobile
    assert 'id="tlEquipmentBtn"' in mobile and 'id="tlEquipmentMenu"' in mobile
    assert 'id="tlTabs"' in mobile and 'data-scope="mine"' in mobile and 'id="tlDetailFav"' in mobile
    assert 'id="tlCategory"' in mobile and 'name="category"' in mobile
    assert 'id="tlPopularity"' in mobile
    js = (ROOT / "app" / "static" / "js" / "training_library.js").read_text(encoding="utf-8")
    assert "tlCategory" in js and "categories" in js
    assert "tlPopularity" in js and "params.set('popularity'" in js and "starsOnly" in js and "tl-stars" in js
    assert "page_size" in js and "state.pageSize" in js and "refreshLoaded" in js and "tlLoadMore" in js
    assert "equipment_types" in js and "tlEquipmentBtn" in js and "params.append('equipment'" in js
    assert "params.set('scope'" in js and "favorited" in js and "is_official" in js
    assert "data-action=\"favorite\"" in js and "tl-gallery" in js
    assert "tl-tag-star" in js and "popularity" in js and "常用程度" in js
    mobile_css = (ROOT / "app" / "static" / "mobile" / "css" / "pages" / "training_library.css").read_text(encoding="utf-8")
    assert "repeat(2, minmax(0, 1fr))" in mobile_css
    assert ".tl-tabs" in mobile_css and ".tl-fav-btn" in mobile_css and ".tl-gallery" in mobile_css
    assert ".tl-tag-star" in mobile_css

    admin_desktop = (ROOT / "app" / "templates" / "system" / "training_library.html").read_text(encoding="utf-8")
    assert "/static/css/pages/system_training_library.css" in admin_desktop
    assert "/static/js/system_training_library.js" in admin_desktop
    assert 'id="stlImageInput"' in admin_desktop and 'id="stlFormImages"' in admin_desktop
    assert 'id="stlAddBtn"' in admin_desktop and 'id="stlBody"' in admin_desktop
    assert 'id="stlCategory"' in admin_desktop and 'name="category"' in admin_desktop
    assert 'id="stlPopularity"' in admin_desktop and "主流程度" in admin_desktop
    assert 'id="stlFormPopularity"' in admin_desktop and 'name="popularity"' in admin_desktop
    admin_mobile = (ROOT / "app" / "templates" / "mobile" / "system" / "training_library.html").read_text(encoding="utf-8")
    assert "/static/mobile/css/pages/system_training_library.css" in admin_mobile
    assert "/static/css/" not in admin_mobile
    assert 'id="stlImageInput"' in admin_mobile and 'id="stlTabs"' not in admin_mobile
    assert 'id="stlCategory"' in admin_mobile and 'name="category"' in admin_mobile
    assert 'id="stlPopularity"' in admin_mobile and "主流程度" in admin_mobile
    assert 'id="stlFormPopularity"' in admin_mobile and 'name="popularity"' in admin_mobile
    admin_js = (ROOT / "app" / "static" / "js" / "system_training_library.js").read_text(encoding="utf-8")
    assert "stlCategory" in admin_js and "categories" in admin_js
    assert "stlFormPopularity" in admin_js and "popularity_options" in admin_js
    assert "stlPopularity" in admin_js and "params.set('popularity'" in admin_js
    assert "starsOnly" in admin_js and "stl-stars" in admin_js and "stl-tag-star" not in admin_js
    assert "/api/system/training-library" in admin_js and "postMultipart" in admin_js
    assert "MAX_IMAGES" in admin_js and "data-img-action" in admin_js
    admin_mobile_css = (ROOT / "app" / "static" / "mobile" / "css" / "pages" / "system_training_library.css").read_text(encoding="utf-8")
    assert "overflow-x: auto" in admin_mobile_css and "min-width: 640px" in admin_mobile_css
    assert ".stl-stars" in admin_mobile_css and ".stl-tag-star" not in admin_mobile_css
    for rel in (
        "app/static/js/training_library.js",
        "app/static/css/pages/training_library.css",
        "app/static/mobile/css/pages/training_library.css",
        "app/static/js/system_training_library.js",
        "app/static/css/pages/system_training_library.css",
        "app/static/mobile/css/pages/system_training_library.css",
    ):
        assert (ROOT / rel).stat().st_size > 100
    assert "sh-static-v55" in (ROOT / "app/static/sw.js").read_text(encoding="utf-8")