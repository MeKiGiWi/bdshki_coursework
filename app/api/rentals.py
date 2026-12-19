import json
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.api.schemas import validate_availability_interval
from app.core.auth import STAFF_ROLES, current_user, employee
from app.core.errors import ApiError
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/api", tags=["Rentals"])


class Position(BaseModel):
    equipment_type_id: int | None = None
    kit_id: int | None = None
    quantity: int = Field(gt=0)


class DraftRequest(BaseModel):
    start_at: datetime
    end_at: datetime
    pricing_mode: str = Field(pattern="^(hourly|daily)$")
    positions: list[Position] = Field(min_length=1)
    promo_code_id: int | None = None


class ExtensionRequest(BaseModel):
    new_end_at: datetime


class ReplacementRequest(BaseModel):
    assignment_id: int
    new_equipment_item_id: int
    outcome: str = Field(pattern="^(ok|damaged)$")
    comment: str | None = None
    damage_amount: Decimal | None = Field(default=None, ge=0)
    reason: str = Field(min_length=2)


class InspectionInput(BaseModel):
    assignment_id: int
    outcome: str = Field(pattern="^(ok|damaged)$")
    comment: str | None = None
    damage_amount: Decimal | None = Field(default=None, ge=0)


class ReturnRequest(BaseModel):
    inspections: list[InspectionInput]


class MaintenanceRequest(BaseModel):
    reason: str = Field(min_length=2)
    expected_end_at: datetime | None = None


class FinishMaintenanceRequest(BaseModel):
    assignment_id: int | None = Field(default=None, gt=0)


def business_call(db: Session, name: str, parameters: dict):
    try:
        actor = parameters.get("p_client_id") or parameters.get("p_employee_id")
        if actor:
            db.execute(text("SELECT set_config('app.user_id', :actor, true)"), {"actor": str(actor)})
        result = db.scalar(text(f"SELECT {name}({','.join(':' + key for key in parameters)})"), parameters)
        db.commit()
        return result
    except DBAPIError as exc:
        db.rollback()
        reason = (exc.orig.diag.message_primary or "DATABASE_ERROR").split(" at ")[0]
        status = 404 if "NOT_FOUND" in reason else 409
        raise ApiError(status, "NOT_FOUND" if status == 404 else "CONFLICT", reason, reason.replace("_", " ").capitalize()) from exc


def rental_detail(db: Session, rental_id: int, user: User):
    ownership = "" if user.role in STAFF_ROLES else "AND r.client_id = :client_id"
    rental = db.execute(text(f"""
        SELECT r.*,u.full_name AS client_name,u.email AS client_email,
        (SELECT COALESCE(jsonb_agg(jsonb_build_object('id',rp.id,'equipment_type_id',rp.equipment_type_id,'kit_id',rp.kit_id,'kit_name',rp.kit_name_snapshot,'quantity',rp.quantity)),'[]') FROM rental_positions rp WHERE rp.rental_id=r.id) AS positions,
        (SELECT COALESCE(jsonb_agg(jsonb_build_object('id',ea.id,'equipment_item_id',ea.equipment_item_id,'inventory_number',ei.inventory_number,'assigned_from',ea.assigned_from,'assigned_to',ea.assigned_to)),'[]') FROM equipment_assignments ea JOIN required_equipment re ON re.id=ea.required_equipment_id JOIN rental_positions rp ON rp.id=re.rental_position_id JOIN equipment_items ei ON ei.id=ea.equipment_item_id WHERE rp.rental_id=r.id) AS assignments,
        (SELECT COALESCE(jsonb_agg(jsonb_build_object('id',fe.id,'balance_type',fe.balance_type,'entry_type',fe.entry_type,'amount',fe.amount,'created_at',fe.created_at) ORDER BY fe.id),'[]') FROM financial_entries fe WHERE fe.rental_id=r.id) AS financial_entries,
        (SELECT COALESCE(sum(fe.amount),0) FROM financial_entries fe WHERE fe.rental_id=r.id AND fe.balance_type='rental') AS rental_balance,
        (SELECT COALESCE(sum(fe.amount),0) FROM financial_entries fe WHERE fe.rental_id=r.id AND fe.balance_type='deposit') AS deposit_balance
        FROM rentals r JOIN users u ON u.id=r.client_id WHERE r.id=:id {ownership}
    """), {"id": rental_id, "client_id": user.id}).mappings().first()
    if rental is None:
        raise ApiError(404, "NOT_FOUND", "RENTAL_NOT_FOUND", "Аренда не найдена")
    return dict(rental)


@router.get("/availability")
def availability(equipment_type_id: int, start_at: datetime, end_at: datetime, db: Session = Depends(get_db)):
    validate_availability_interval(start_at, end_at)
    quantity = db.scalar(text("SELECT available_quantity(:type,:start,:end)"), {"type": equipment_type_id, "start": start_at, "end": end_at})
    return {"equipment_type_id": equipment_type_id, "available": max(quantity, 0)}


@router.get("/kits")
def kits(db: Session = Depends(get_db)):
    items = db.execute(text("SELECT k.*,(SELECT jsonb_agg(jsonb_build_object('equipment_type_id',ki.equipment_type_id,'quantity',ki.quantity,'name',et.name)) FROM kit_items ki JOIN equipment_types et ON et.id=ki.equipment_type_id WHERE ki.kit_id=k.id) AS items FROM kits k WHERE is_active ORDER BY id")).mappings()
    return [dict(item) for item in items]


@router.get("/promo-codes")
def promo_codes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text("""
        SELECT p.* FROM promo_codes p WHERE p.is_active AND p.valid_from<=now() AND p.valid_until>now()
        AND (p.usage_limit IS NULL OR p.usage_limit>(SELECT count(*) FROM rentals r WHERE r.promo_code_id=p.id AND r.status IN ('confirmed','active','completed')))
        AND NOT EXISTS(SELECT 1 FROM rentals r WHERE r.promo_code_id=p.id AND r.client_id=:client AND r.status IN ('confirmed','active','completed')) ORDER BY p.id
    """), {"client": user.id}).mappings()]


@router.post("/rentals", status_code=201)
def create_draft(data: DraftRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rental_id = business_call(db, "save_draft", {"p_client_id": user.id, "p_start": data.start_at, "p_end": data.end_at, "p_mode": data.pricing_mode, "p_positions": json.dumps([p.model_dump(exclude_none=True) for p in data.positions]), "p_promo_code_id": data.promo_code_id, "p_rental_id": None})
    return rental_detail(db, rental_id, user)


@router.put("/rentals/{rental_id}/draft")
def update_draft(rental_id: int, data: DraftRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    business_call(db, "save_draft", {"p_client_id": user.id, "p_start": data.start_at, "p_end": data.end_at, "p_mode": data.pricing_mode, "p_positions": json.dumps([p.model_dump(exclude_none=True) for p in data.positions]), "p_promo_code_id": data.promo_code_id, "p_rental_id": rental_id})
    return rental_detail(db, rental_id, user)


@router.get("/rentals")
def rentals(
    status: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort: Literal["id", "start_at", "end_at"] = "id",
    direction: Literal["asc", "desc"] = "desc",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    ownership = "" if user.role in STAFF_ROLES else "AND client_id=:client_id"
    condition = "AND status=:status" if status else ""
    order = f"{sort} {direction}"
    if sort != "id":
        order += f", id {direction}"
    rows = db.execute(text(f"""
        SELECT * FROM rentals WHERE true {ownership} {condition}
        ORDER BY {order} LIMIT :limit OFFSET :offset
    """), {"client_id": user.id, "status": status, "limit": limit, "offset": offset}).mappings()
    total = db.scalar(text(f"SELECT count(*) FROM rentals WHERE true {ownership} {condition}"), {"client_id": user.id, "status": status})
    return {"items": [dict(row) for row in rows], "total": total}


@router.get("/rentals/{rental_id}")
def get_rental(rental_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return rental_detail(db, rental_id, user)


@router.post("/rentals/{rental_id}/confirm")
def confirm(rental_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    business_call(db, "confirm_rental", {"p_rental_id": rental_id, "p_client_id": user.id})
    return rental_detail(db, rental_id, user)


@router.post("/rentals/{rental_id}/cancel")
def cancel(rental_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    business_call(db, "cancel_rental", {"p_rental_id": rental_id, "p_client_id": user.id, "p_expired": False})
    return rental_detail(db, rental_id, user)


@router.post("/rentals/{rental_id}/issue")
def issue(rental_id: int, user: User = Depends(employee), db: Session = Depends(get_db)):
    business_call(db, "issue_rental", {"p_rental_id": rental_id, "p_employee_id": user.id})
    return rental_detail(db, rental_id, user)


@router.post("/rentals/{rental_id}/extend")
def extend(rental_id: int, data: ExtensionRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    business_call(db, "extend_rental", {"p_rental_id": rental_id, "p_client_id": user.id, "p_new_end": data.new_end_at})
    return rental_detail(db, rental_id, user)


@router.post("/rentals/{rental_id}/replace-equipment")
def replace(rental_id: int, data: ReplacementRequest, user: User = Depends(employee), db: Session = Depends(get_db)):
    assignment = db.scalar(text("""
        SELECT ea.id FROM equipment_assignments ea
        JOIN required_equipment re ON re.id = ea.required_equipment_id
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE ea.id = :assignment_id AND rp.rental_id = :rental_id
        FOR UPDATE OF ea
    """), {"assignment_id": data.assignment_id, "rental_id": rental_id})
    if assignment is None:
        raise ApiError(404, "NOT_FOUND", "ASSIGNMENT_NOT_FOUND", "Назначение не найдено в этой аренде")
    business_call(db, "replace_equipment", {"p_assignment_id": data.assignment_id, "p_new_item_id": data.new_equipment_item_id, "p_employee_id": user.id, "p_outcome": data.outcome, "p_comment": data.comment, "p_damage": data.damage_amount, "p_reason": data.reason})
    return rental_detail(db, rental_id, user)


@router.post("/rentals/{rental_id}/return")
def return_rental(rental_id: int, data: ReturnRequest, user: User = Depends(employee), db: Session = Depends(get_db)):
    business_call(db, "return_rental", {"p_rental_id": rental_id, "p_employee_id": user.id, "p_inspections": json.dumps([i.model_dump() for i in data.inspections], default=str)})
    return rental_detail(db, rental_id, user)


@router.post("/equipment-items/{item_id}/maintenance", status_code=201)
def open_maintenance(item_id: int, data: MaintenanceRequest, db: Session = Depends(get_db), _: User = Depends(employee)):
    return {"id": business_call(db, "open_maintenance", {"p_item_id": item_id, "p_reason": data.reason, "p_expected": data.expected_end_at})}


@router.post("/maintenance/{maintenance_id}/finish")
def finish_maintenance(maintenance_id: int, data: FinishMaintenanceRequest, user: User = Depends(employee), db: Session = Depends(get_db)):
    return {"id": business_call(db, "finish_maintenance", {"p_maintenance_id": maintenance_id, "p_employee_id": user.id, "p_assignment_id": data.assignment_id})}


@router.post("/equipment-items/{item_id}/retire")
def retire_item(item_id: int, data: MaintenanceRequest, db: Session = Depends(get_db), _: User = Depends(employee)):
    result = db.execute(text("UPDATE equipment_items SET status='retired',retirement_reason=:reason WHERE id=:id AND status='available'"), {"id": item_id, "reason": data.reason})
    if result.rowcount == 0:
        raise ApiError(409, "CONFLICT", "EQUIPMENT_NOT_RETIRABLE", "Единицу нельзя вывести из эксплуатации")
    db.commit()
    return {"status": "retired"}
