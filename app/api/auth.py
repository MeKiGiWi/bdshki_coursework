from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import create_access_token, require_approval
from app.core.errors import ApiError
from app.core.security import hash_password, verify_password
from app.db import get_db
from app.models import User
from app.api.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def auth_response(user: User) -> AuthResponse:
    return AuthResponse(access_token=create_access_token(user.id, user.role), user=UserResponse.model_validate(user))


@router.post("/register", status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise ApiError(409, "CONFLICT", "EMAIL_EXISTS", "Этот email уже зарегистрирован")
    user = User(email=email, full_name=data.full_name, password_hash=hash_password(data.password), role=data.requested_role, approval_status="pending" if data.requested_role == "employee" else "approved")
    db.add(user)
    db.commit()
    db.refresh(user)
    if user.approval_status == "pending":
        return {"user": UserResponse.model_validate(user), "message": "Заявка сотрудника ожидает подтверждения администратором"}
    return auth_response(user)


@router.post("/login", response_model=AuthResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(data.email).lower()))
    if user is None or not verify_password(data.password, user.password_hash):
        raise ApiError(401, "BAD_REQUEST", "INVALID_CREDENTIALS", "Неверный email или пароль")
    require_approval(user)
    return auth_response(user)
