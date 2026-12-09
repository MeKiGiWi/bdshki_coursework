from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20), default="client")
    approval_status: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (CheckConstraint("role IN ('client', 'employee', 'admin')", name="users_role_check"),)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True)
    types: Mapped[list["EquipmentType"]] = relationship(back_populates="category")


class EquipmentType(Base):
    __tablename__ = "equipment_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    daily_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    late_fee_per_hour: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    deposit: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    category: Mapped[Category] = relationship(back_populates="types")
    items: Mapped[list["EquipmentItem"]] = relationship(back_populates="equipment_type")

    __table_args__ = (
        UniqueConstraint("category_id", "name", name="equipment_types_category_name_key"),
        CheckConstraint("hourly_rate > 0 AND daily_rate > 0", name="equipment_types_rates_positive"),
        CheckConstraint("late_fee_per_hour >= 0 AND deposit >= 0", name="equipment_types_fees_nonnegative"),
    )


class EquipmentItem(Base):
    __tablename__ = "equipment_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_type_id: Mapped[int] = mapped_column(ForeignKey("equipment_types.id", ondelete="RESTRICT"), index=True)
    inventory_number: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="available")
    equipment_type: Mapped[EquipmentType] = relationship(back_populates="items")

    __table_args__ = (CheckConstraint("status IN ('available', 'rented', 'maintenance', 'retired')", name="equipment_items_status_check"),)
