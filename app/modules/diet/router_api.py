"""饮食管理 API 路由（/api/diet）：食物搜索/浏览、自定义食物、饮食记录、当日汇总、目标设定。"""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.diet import ai_food, search, service
from app.modules.diet.schemas import (
    DietDayTypeUpdate,
    DietFoodAiAsk,
    DietFoodCustomCreate,
    DietFoodCustomUpdate,
    DietGoalAiRequest,
    DietGoalUpdate,
    DietRecordCreate,
    DietRecordUpdate,
    DietSupplementCreate,
    DietSupplementUpdate,
)
from database import get_db

router = APIRouter(prefix="/api/diet", tags=["diet"])


@router.get("/foods/search")
def search_foods(
    q: str = Query("", max_length=60),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """搜索可见食物（系统 + 本人自定义）：名称、英文名、全拼、首字母、俗称。"""
    return search.search_foods(db, user.id, q, limit=limit)


@router.get("/foods")
def browse_foods(
    category_l1: str = Query("", max_length=64),
    category_l2: str = Query("", max_length=64),
    scope: str = Query("all", pattern="^(all|system|custom|favorite)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """按分类或范围分页浏览食物库，同时返回一级分类计数。"""
    return search.browse_foods(
        db,
        user.id,
        category_l1=category_l1,
        category_l2=category_l2,
        scope=scope,
        page=page,
        page_size=page_size,
    )


@router.post("/foods", status_code=201)
def create_custom_food(
    payload: DietFoodCustomCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """新建用户自定义食物（每 100g 营养素 + 可选别名与常用份量）。"""
    return service.create_custom_food(db, user.id, payload)


@router.post("/foods/ai")
def ask_food_ai(
    payload: DietFoodAiAsk,
    user: User = Depends(get_current_user),
):
    """自定义食物「问问 AI」：单次结构化调用估算每 100g 营养与份量字段（不落库）。"""
    return ai_food.estimate_food(payload.question)


@router.post("/foods/{food_id}/favorite")
def favorite_food(
    food_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """收藏一个可见食物（幂等）。"""
    return service.add_food_favorite(db, user.id, food_id)


@router.delete("/foods/{food_id}/favorite")
def unfavorite_food(
    food_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """取消收藏一个可见食物（幂等）。"""
    return service.remove_food_favorite(db, user.id, food_id)


@router.get("/foods/{food_id}")
def get_food_detail(
    food_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """食物详情：全部核心营养素、GI、其余营养素与常用份量。"""
    return service.get_food_detail(db, user.id, food_id)


@router.put("/foods/{food_id}")
def update_custom_food(
    food_id: int,
    payload: DietFoodCustomUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """修改本人自定义食物；系统食物只读返回 403。"""
    return service.update_custom_food(db, user.id, food_id, payload)


@router.delete("/foods/{food_id}")
def delete_custom_food(
    food_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除本人自定义食物；历史饮食记录保留快照，仅解除关联。"""
    return service.delete_custom_food(db, user.id, food_id)


@router.get("/daily")
def get_daily_summary(
    target_date: date | None = Query(None, alias="date"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """某日饮食汇总：目标、已摄入、剩余、三大营养素与按餐次分组的明细。"""
    return service.daily_summary(db, user, target_date or date.today())


@router.get("/records")
def list_records(
    target_date: date | None = Query(None, alias="date"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """饮食记录分页列表（可按日期过滤；不传日期为全部记录归档）。"""
    return service.list_records(db, user.id, record_date=target_date, page=page, page_size=page_size)


@router.post("/records", status_code=201)
def create_record(
    payload: DietRecordCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """新增一条饮食记录，营养值按食物库每 100g 数据 × 克数快照写入。"""
    return service.create_record(db, user.id, payload)


@router.put("/records/{record_id}")
def update_record(
    record_id: int,
    payload: DietRecordUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """修改饮食记录（日期/餐次/食物/克数/份量/备注），重算营养快照。"""
    return service.update_record(db, user.id, record_id, payload)


@router.delete("/records/{record_id}")
def delete_record(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除本人饮食记录。"""
    return service.delete_record(db, user.id, record_id)


@router.post("/supplements/catalog/{supplement_id}/favorite")
def favorite_supplement(
    supplement_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """收藏一个常用营养素/补剂目录条目（幂等）。"""
    return service.add_supplement_favorite(db, user.id, supplement_id)


@router.delete("/supplements/catalog/{supplement_id}/favorite")
def unfavorite_supplement(
    supplement_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """取消收藏一个常用营养素/补剂目录条目（幂等）。"""
    return service.remove_supplement_favorite(db, user.id, supplement_id)


@router.post("/supplements", status_code=201)
def create_supplement(
    payload: DietSupplementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """新增营养素/补剂记录（名称 + 剂量 + 单位，不参与热量统计）。"""
    return service.create_supplement(db, user.id, payload)


@router.put("/supplements/{record_id}")
def update_supplement(
    record_id: int,
    payload: DietSupplementUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """修改本人营养素/补剂记录的名称、剂量或单位（不改日期）。"""
    return service.update_supplement(db, user.id, record_id, payload)


@router.delete("/supplements/{record_id}")
def delete_supplement(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除本人营养素/补剂记录。"""
    return service.delete_supplement(db, user.id, record_id)


@router.get("/goal")
def get_goal(
    target_date: date | None = Query(None, alias="date"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """读取目标设定：已保存结构、指定日期生效标准与生效四项数值。"""
    return service.goal_info(db, user, target_date or date.today())


@router.get("/goal/ai/context")
def get_goal_ai_context(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """智能/AI 推荐前置数据：基础资料、缺失项与近 30 天运动记录统计（只读，不保存）。"""
    return service.goal_ai_context(db, user)


@router.post("/goal/ai/preview")
def preview_goal_ai(
    payload: DietGoalAiRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """计算推荐目标并返回完整预览（llm_enhance=false 为纯规则智能推荐），不落库。"""
    return service.preview_goal_ai(db, user, payload)


@router.post("/goal/ai/apply")
def apply_goal_ai(
    payload: DietGoalAiRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """重新计算校验并保存推荐目标；有拆分时写入默认生效标准（默认休息日）。"""
    return service.apply_goal_ai(db, user, payload)


@router.put("/goal/day-type")
def update_day_type(
    payload: DietDayTypeUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """设置某日期生效标准（训练日/休息日），写入 diet_day_types。"""
    return service.set_day_type(db, user, payload)


@router.put("/goal")
def save_goal(
    payload: DietGoalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """保存目标设定（手动填写热量、蛋白质、脂肪与碳水四项）。"""
    return service.save_goal(db, user, payload)