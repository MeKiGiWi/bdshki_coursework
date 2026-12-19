import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.core.security import create_access_token
from app.db import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)


STAFF_ROLES = ("employee", "admin")


def require_approval(user: User) -> None:
    if user.approval_status == "pending":
        raise ApiError(403, "FORBIDDEN", "APPROVAL_PENDING", "Заявка ожидает подтверждения администратором")
    if user.approval_status != "approved":
        raise ApiError(403, "FORBIDDEN", "APPROVAL_REJECTED", "Заявка сотрудника отклонена")


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if credentials is None:
        raise ApiError(401, "BAD_REQUEST", "AUTH_REQUIRED", "Требуется вход в систему")
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError, KeyError):
        user = None
    if user is None:
        raise ApiError(401, "BAD_REQUEST", "INVALID_TOKEN", "Сессия недействительна")
    require_approval(user)
    return user


def employee(user: User = Depends(current_user)) -> User:
    if user.role not in STAFF_ROLES:
        raise ApiError(403, "FORBIDDEN", "EMPLOYEE_REQUIRED", "Требуются права сотрудника")
    return user


def administrator(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise ApiError(403, "FORBIDDEN", "ADMIN_REQUIRED", "Требуются права администратора")
    return user


__all__ = ["STAFF_ROLES", "require_approval", "create_access_token", "current_user", "employee", "administrator"]
