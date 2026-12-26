"""官方食物库管理员 API（相对前缀 /diet，由 system 模块挂载为 /api/system/diet）。

全部接口落在 /api/system 下，自动受 AdminGateMiddleware 管理员门禁保护，并显式挂 get_admin_user 依赖。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_admin_user
from app.modules.diet import ai_food, search, service
from app.modules.diet.schemas import AdminDietFoodPayload, DietFoodAiAsk
from database import get_db

router = APIRouter(
    prefix="/diet",
    tags=["system_diet"],
    dependencies=[Depends(get_admin_user)],
)


@router.get("/foods")
def list_official_foods(
    q: str = Query("", max_length=80),
    category_l1: str = Query("", max_length=64),
    category_l2: str = Query("", max_length=64),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """管理员列出官方食物（owner_user_id IS NULL）：支持搜索与分类筛选。"""
    return search.admin_list_official_foods(
        db,
        q=q,
        category_l1=category_l1,
        category_l2=category_l2,
        page=page,
        page_size=page_size,
    )


@router.post("/foods", status_code=201)
def create_official_food(payload: AdminDietFoodPayload, db: Session = Depends(get_db)):
    """新建官方食物（每 100g 营养素 + 两级分类 + 可选别名与常用份量）。"""
    return service.create_official_food(db, payload)


@router.post("/foods/ai")
def ask_official_food_ai(payload: DietFoodAiAsk):
    """官方食物「问问 AI」：单次结构化调用估算表单字段（不落库）。"""
    return ai_food.estimate_food(payload.question)


@router.get("/foods/{food_id}")
def get_official_food(food_id: int, db: Session = Depends(get_db)):
    """官方食物详情（编辑回填用）。"""
    return service.get_official_food_detail(db, food_id)


@router.put("/foods/{food_id}")
def update_official_food(food_id: int, payload: AdminDietFoodPayload, db: Session = Depends(get_db)):
    """整单编辑官方食物。"""
    return service.update_official_food(db, food_id, payload)


@router.delete("/foods/{food_id}")
def delete_official_food(food_id: int, db: Session = Depends(get_db)):
    """删除官方食物：历史饮食记录保留快照，清理关联收藏。"""
    return service.delete_official_food(db, food_id)