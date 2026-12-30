"""系统字典管理 API（相对前缀 /dictionaries，由 system 模块挂载为 /api/system/dictionaries）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_admin_user
from database import get_db

from . import service
from .schemas import DictItemCreateIn, DictItemUpdateIn

router = APIRouter(
    prefix="/dictionaries",
    tags=["system_dictionaries"],
    dependencies=[Depends(get_admin_user)],
)


@router.get("/types")
def list_types(db: Session = Depends(get_db)):
    return {"list": service.list_types(db)}


@router.get("/{type_key}/items")
def list_items(type_key: str, include_disabled: bool = True, db: Session = Depends(get_db)):
    return {
        "type_key": type_key,
        "list": service.list_items(db, type_key, include_disabled=include_disabled),
        "tree": service.tree(db, type_key, include_disabled=include_disabled),
    }


@router.post("/{type_key}/items", status_code=201)
def create_item(type_key: str, payload: DictItemCreateIn, db: Session = Depends(get_db)):
    return service.create_item(db, type_key, payload.model_dump())


@router.put("/{type_key}/items/{item_id}")
def update_item(
    type_key: str,
    item_id: int,
    payload: DictItemUpdateIn,
    db: Session = Depends(get_db),
):
    return service.update_item(db, type_key, item_id, payload.model_dump(exclude_unset=True))


@router.delete("/{type_key}/items/{item_id}")
def delete_item(type_key: str, item_id: int, db: Session = Depends(get_db)):
    return service.delete_item(db, type_key, item_id)