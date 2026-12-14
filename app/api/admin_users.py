from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import administrator
from app.core.errors import ApiError
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/api/admin", tags=["Administration"], dependencies=[Depends(administrator)])


class ApprovalInput(BaseModel):
    status: str = Field(pattern="^(approved|rejected)$")


@router.get("/employee-applications")
def applications(status: str | None = None, db: Session = Depends(get_db)):
    query = select(User).where(User.role == "employee").order_by(User.created_at.desc())
    if status:
        query = query.where(User.approval_status == status)
    return [{"id": user.id, "full_name": user.full_name, "email": user.email, "created_at": user.created_at, "approval_status": user.approval_status} for user in db.scalars(query)]


@router.post("/employee-applications/{user_id}")
def approve(user_id: int, data: ApprovalInput, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None or user.role != "employee":
        raise ApiError(404, "NOT_FOUND", "APPLICATION_NOT_FOUND", "Заявка не найдена")
    user.approval_status = data.status
    db.commit()
    return {"id": user.id, "approval_status": user.approval_status}
