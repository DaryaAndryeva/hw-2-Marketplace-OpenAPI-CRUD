"""Контрактная обработка ошибок (§5).

Любая ошибка наружу отдаётся в едином формате `ErrorResponse`
`{ error_code, message, details? }` из сгенерированного DTO. Каталог кодов —
сгенерированный enum `ErrorCode` (источник правды — OpenAPI-спека).
"""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from openapi_server.models.error_code import ErrorCode
from openapi_server.models.error_response import ErrorResponse


class ApiError(Exception):
    """Доменная ошибка с явным кодом из каталога и HTTP-статусом."""

    def __init__(
        self,
        error_code: ErrorCode,
        http_status: int,
        message: str,
        details: dict | None = None,
    ) -> None:
        self.error_code = error_code
        self.http_status = http_status
        self.message = message
        self.details = details
        super().__init__(message)


def _render(error_code: ErrorCode, http_status: int, message: str, details: dict | None) -> JSONResponse:
    body = ErrorResponse(error_code=error_code, message=message, details=details)
    return JSONResponse(status_code=http_status, content=body.model_dump(mode="json", exclude_none=True))


# HTTP-статус -> код каталога для ошибок, которые приходят не от нас (framework).
_STATUS_TO_CODE = {
    status.HTTP_400_BAD_REQUEST: ErrorCode.VALIDATION_ERROR,
    status.HTTP_403_FORBIDDEN: ErrorCode.ACCESS_DENIED,
    status.HTTP_404_NOT_FOUND: ErrorCode.PRODUCT_NOT_FOUND,
    status.HTTP_409_CONFLICT: ErrorCode.INVALID_STATE_TRANSITION,
}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _render(exc.error_code, exc.http_status, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # §6: VALIDATION_ERROR (400) с перечислением полей и нарушений в details.
        errors = [
            {
                # Первый значимый сегмент loc — имя поля. Префикс источника
                # (body/query/path) и внутренние union-теги pydantic отбрасываем.
                "field": next(
                    (str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")),
                    "",
                ),
                "message": err.get("msg", ""),
                "type": err.get("type", ""),
            }
            for err in exc.errors()
        ]
        return _render(
            ErrorCode.VALIDATION_ERROR,
            status.HTTP_400_BAD_REQUEST,
            "request validation failed",
            {"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _STATUS_TO_CODE.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
        return _render(code, exc.status_code, str(exc.detail), None)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        # Последний рубеж: ни одна ошибка не утекает наружу мимо контракта.
        return _render(
            ErrorCode.INTERNAL_ERROR,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal server error",
            None,
        )
