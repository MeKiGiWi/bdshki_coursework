from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


from app.core.errors import ApiError


def validate_availability_interval(start_at: datetime, end_at: datetime) -> None:
    if (start_at.utcoffset() is None) != (end_at.utcoffset() is None):
        raise ApiError(422, "VALIDATION_ERROR", "INVALID_INTERVAL", "Укажите часовой пояс для обеих дат или опустите его в обеих датах")
    if end_at <= start_at:
        raise ApiError(422, "VALIDATION_ERROR", "INVALID_INTERVAL", "Конец интервала должен быть позже начала")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    requested_role: str = Field(default="client", pattern="^(client|employee)$")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    role: str
    approval_status: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class CategoryRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    is_active: bool = True


class CategoryResponse(CategoryRequest):
    model_config = ConfigDict(from_attributes=True)
    id: int


class EquipmentTypeRequest(BaseModel):
    category_id: int
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    hourly_rate: Decimal = Field(gt=0)
    daily_rate: Decimal = Field(gt=0)
    late_fee_per_hour: Decimal = Field(ge=0)
    deposit: Decimal = Field(ge=0)
    is_active: bool = True


class EquipmentTypeResponse(EquipmentTypeRequest):
    model_config = ConfigDict(from_attributes=True)
    id: int


class EquipmentItemRequest(BaseModel):
    equipment_type_id: int = Field(gt=0, description="ID типа инвентаря из GET /api/equipment-types", examples=[1])
    inventory_number: str = Field(min_length=2, max_length=80, description="Уникальный инвентарный номер", examples=["SKI-006"])
    status: str = Field(pattern="^(available|rented|maintenance|retired)$", description="При создании — available, при редактировании — текущий статус", examples=["available"])


class EquipmentItemResponse(EquipmentItemRequest):
    model_config = ConfigDict(from_attributes=True)
    id: int
