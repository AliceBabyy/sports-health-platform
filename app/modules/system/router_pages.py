"""系统管理区页面命名空间（/system）：管理员页面的统一挂载点。

子模块只声明自身相对前缀的 router，在此聚合注册，保证页面与 API 前缀同构。
"""
from fastapi import APIRouter

from app.modules.system.scheduler.router_pages import router as scheduler_pages
from app.modules.system.users.router_pages import router as users_pages
from app.modules.system.personas.router_pages import router as personas_pages
from app.modules.system.skills.router_pages import router as skills_pages
from app.modules.system.ai_config.router_pages import router as ai_config_pages
from app.modules.knowledge.router_pages import router as knowledge_pages
from app.modules.training_library.router_admin_pages import router as training_library_admin_pages
from app.modules.system.dictionaries.router_pages import router as dictionaries_pages
from app.modules.diet.router_admin_pages import router as diet_admin_pages

router = APIRouter(prefix="/system")
router.include_router(scheduler_pages)
router.include_router(users_pages)
router.include_router(personas_pages)
router.include_router(skills_pages)
router.include_router(ai_config_pages)
router.include_router(knowledge_pages)
router.include_router(training_library_admin_pages)
router.include_router(dictionaries_pages)
router.include_router(diet_admin_pages)
