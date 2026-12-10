from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError


class ApiError(Exception):
    def __init__(self, status: int, code: str, reason: str, message: str, details=None):
        self.status = status
        self.code = code
        self.reason = reason
        self.message = message
        self.details = details


def error_body(code: str, reason: str, message: str, details=None):
    return {"error": {"code": code, "reason": reason, "message": message, "details": details}}


def install_error_handlers(app: FastAPI):
    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        return JSONResponse({"detail": error_body(exc.code, exc.reason, exc.message, exc.details)}, exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        body = error_body("VALIDATION_ERROR", "INVALID_INPUT", "Проверьте входные данные", exc.errors())
        return JSONResponse({"detail": body}, 422)

    @app.exception_handler(IntegrityError)
    async def integrity_error(_: Request, exc: IntegrityError):
        body = error_body("CONFLICT", "DATA_CONFLICT", "Операция нарушает ограничения данных")
        return JSONResponse({"detail": body}, 409)
