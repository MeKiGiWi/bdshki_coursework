from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import CategoryRequest, CategoryResponse, EquipmentItemRequest, EquipmentItemResponse, EquipmentTypeRequest, EquipmentTypeResponse
from app.core.auth import employee
from app.core.errors import ApiError
from app.db import get_db
from app.models import Category, EquipmentItem, EquipmentType

router = APIRouter(prefix="/api", tags=["Catalog"])
SORTS = {"name": EquipmentType.name, "hourly_rate": EquipmentType.hourly_rate, "daily_rate": EquipmentType.daily_rate, "id": EquipmentType.id}


@router.get("/categories", response_model=list[CategoryResponse])
def categories(db: Session = Depends(get_db)):
    return list(db.scalars(select(Category).where(Category.is_active.is_(True)).order_by(Category.name)))


@router.post("/categories", response_model=CategoryResponse, status_code=201)
def create_category(data: CategoryRequest, db: Session = Depends(get_db), _: object = Depends(employee)):
    item = Category(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/categories/{item_id}", response_model=CategoryResponse)
def update_category(item_id: int, data: CategoryRequest, db: Session = Depends(get_db), _: object = Depends(employee)):
    item = db.get(Category, item_id) or not_found("Категория")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    db.commit()
    return item


@router.delete("/categories/{item_id}")
def archive_category(item_id: int, db: Session = Depends(get_db), _: object = Depends(employee)):
    item = db.get(Category, item_id) or not_found("Категория")
    item.is_active = False
    db.commit()
    return {"id": item.id, "is_active": False}


@router.get("/equipment-types")
def equipment_types(category_id: int | None = None, search: str = "", include_inactive: bool = False, sort: str = "name", direction: str = "asc", limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    conditions = []
    if category_id is not None:
        conditions.append(EquipmentType.category_id == category_id)
    if search:
        conditions.append(EquipmentType.name.ilike(f"%{search}%"))
    if not include_inactive:
        conditions.append(EquipmentType.is_active.is_(True))
        conditions.append(Category.is_active.is_(True))
    total = db.scalar(select(func.count()).select_from(EquipmentType).join(Category).where(*conditions))
    order = SORTS.get(sort, EquipmentType.id)
    order = order.desc() if direction == "desc" else order.asc()
    items = list(db.scalars(select(EquipmentType).join(Category).where(*conditions).order_by(order, EquipmentType.id).limit(limit).offset(offset)))
    return {"items": [EquipmentTypeResponse.model_validate(x) for x in items], "total": total}


@router.post("/equipment-types", response_model=EquipmentTypeResponse, status_code=201)
def create_equipment_type(data: EquipmentTypeRequest, db: Session = Depends(get_db), _: object = Depends(employee)):
    if not db.get(Category, data.category_id):
        raise ApiError(422, "VALIDATION_ERROR", "CATEGORY_NOT_FOUND", "Категория не существует")
    item = EquipmentType(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/equipment-types/{item_id}", response_model=EquipmentTypeResponse)
def update_equipment_type(item_id: int, data: EquipmentTypeRequest, db: Session = Depends(get_db), _: object = Depends(employee)):
    item = db.get(EquipmentType, item_id) or not_found("Тип инвентаря")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    db.commit()
    return item


@router.delete("/equipment-types/{item_id}")
def archive_equipment_type(item_id: int, db: Session = Depends(get_db), _: object = Depends(employee)):
    item = db.get(EquipmentType, item_id) or not_found("Тип инвентаря")
    item.is_active = False
    db.commit()
    return {"id": item.id, "is_active": False}


@router.get("/equipment-items", response_model=list[EquipmentItemResponse])
def equipment_items(equipment_type_id: int | None = None, db: Session = Depends(get_db), _: object = Depends(employee)):
    query = select(EquipmentItem).order_by(EquipmentItem.id)
    if equipment_type_id:
        query = query.where(EquipmentItem.equipment_type_id == equipment_type_id)
    return list(db.scalars(query))


@router.post("/equipment-items", response_model=EquipmentItemResponse, status_code=201)
def create_equipment_item(data: EquipmentItemRequest, db: Session = Depends(get_db), _: object = Depends(employee)):
    if not db.get(EquipmentType, data.equipment_type_id):
        raise ApiError(422, "VALIDATION_ERROR", "EQUIPMENT_TYPE_NOT_FOUND", "Тип инвентаря не существует")
    if data.status != "available":
        raise ApiError(422, "VALIDATION_ERROR", "INVALID_INITIAL_STATUS", "Новая единица должна быть доступна")
    item = EquipmentItem(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/equipment-items/{item_id}", response_model=EquipmentItemResponse)
def update_equipment_item(item_id: int, data: EquipmentItemRequest, db: Session = Depends(get_db), _: object = Depends(employee)):
    item = db.get(EquipmentItem, item_id, with_for_update=True) or not_found("Единица инвентаря")
    if data.status != item.status:
        raise ApiError(409, "CONFLICT", "STATUS_CHANGE_FORBIDDEN", "Используйте операцию смены статуса инвентаря")
    if data.equipment_type_id != item.equipment_type_id and item.status != "available":
        raise ApiError(409, "CONFLICT", "ITEM_NOT_AVAILABLE", "Тип можно менять только у доступной единицы")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    db.commit()
    return item


def not_found(name: str):
    raise ApiError(404, "NOT_FOUND", "ENTITY_NOT_FOUND", f"{name} не найдена")
