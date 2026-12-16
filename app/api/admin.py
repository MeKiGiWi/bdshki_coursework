from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import employee
from app.core.errors import ApiError
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/api", tags=["Catalog administration"], dependencies=[Depends(employee)])


class KitItemInput(BaseModel):
    equipment_type_id: int
    quantity: int = Field(gt=0)


class KitInput(BaseModel):
    name: str = Field(min_length=2)
    description: str | None = None
    discount_percent: Decimal = Field(ge=0, le=100)
    is_active: bool = True
    items: list[KitItemInput] = Field(min_length=1)


class PromoInput(BaseModel):
    code: str = Field(min_length=2)
    description: str = Field(min_length=2)
    discount_type: str = Field(pattern="^(percent|fixed)$")
    discount_value: Decimal = Field(gt=0)
    valid_from: datetime
    valid_until: datetime
    usage_limit: int | None = Field(default=None, gt=0)
    is_active: bool = True


@router.post("/kits", status_code=201)
def create_kit(data: KitInput, db: Session = Depends(get_db)):
    kit_id = db.scalar(text("INSERT INTO kits(name,description,discount_percent,is_active) VALUES(:name,:description,:discount,:active) RETURNING id"), {"name": data.name, "description": data.description, "discount": data.discount_percent, "active": data.is_active})
    for item in data.items:
        db.execute(text("INSERT INTO kit_items(kit_id,equipment_type_id,quantity) VALUES(:kit,:type,:quantity)"), {"kit": kit_id, "type": item.equipment_type_id, "quantity": item.quantity})
    db.commit()
    return {"id": kit_id}


@router.put("/kits/{kit_id}")
def update_kit(kit_id: int, data: KitInput, db: Session = Depends(get_db)):
    result = db.execute(text("UPDATE kits SET name=:name,description=:description,discount_percent=:discount,is_active=:active WHERE id=:id"), {"id": kit_id, "name": data.name, "description": data.description, "discount": data.discount_percent, "active": data.is_active})
    if result.rowcount == 0:
        raise ApiError(404, "NOT_FOUND", "KIT_NOT_FOUND", "Комплект не найден")
    db.execute(text("DELETE FROM kit_items WHERE kit_id=:id"), {"id": kit_id})
    for item in data.items:
        db.execute(text("INSERT INTO kit_items(kit_id,equipment_type_id,quantity) VALUES(:kit,:type,:quantity)"), {"kit": kit_id, "type": item.equipment_type_id, "quantity": item.quantity})
    db.commit()
    return {"id": kit_id}


@router.delete("/kits/{kit_id}")
def archive_kit(kit_id: int, db: Session = Depends(get_db)):
    result = db.execute(text("UPDATE kits SET is_active=false WHERE id=:id"), {"id": kit_id})
    if result.rowcount == 0:
        raise ApiError(404, "NOT_FOUND", "KIT_NOT_FOUND", "Комплект не найден")
    db.commit()
    return {"id": kit_id, "is_active": False}


@router.post("/promo-codes", status_code=201)
def create_promo(data: PromoInput, db: Session = Depends(get_db)):
    promo_id = db.scalar(text("INSERT INTO promo_codes(code,description,discount_type,discount_value,valid_from,valid_until,usage_limit,is_active) VALUES(:code,:description,:type,:value,:from,:until,:limit,:active) RETURNING id"), {"code": data.code, "description": data.description, "type": data.discount_type, "value": data.discount_value, "from": data.valid_from, "until": data.valid_until, "limit": data.usage_limit, "active": data.is_active})
    db.commit()
    return {"id": promo_id}


@router.put("/promo-codes/{promo_id}")
def update_promo(promo_id: int, data: PromoInput, db: Session = Depends(get_db)):
    result = db.execute(text("UPDATE promo_codes SET code=:code,description=:description,discount_type=:type,discount_value=:value,valid_from=:from,valid_until=:until,usage_limit=:limit,is_active=:active WHERE id=:id"), {"id": promo_id, "code": data.code, "description": data.description, "type": data.discount_type, "value": data.discount_value, "from": data.valid_from, "until": data.valid_until, "limit": data.usage_limit, "active": data.is_active})
    if result.rowcount == 0:
        raise ApiError(404, "NOT_FOUND", "PROMO_NOT_FOUND", "Промокод не найден")
    db.commit()
    return {"id": promo_id}


@router.delete("/promo-codes/{promo_id}")
def archive_promo(promo_id: int, db: Session = Depends(get_db)):
    result = db.execute(text("UPDATE promo_codes SET is_active=false WHERE id=:id"), {"id": promo_id})
    if result.rowcount == 0:
        raise ApiError(404, "NOT_FOUND", "PROMO_NOT_FOUND", "Промокод не найден")
    db.commit()
    return {"id": promo_id, "is_active": False}
