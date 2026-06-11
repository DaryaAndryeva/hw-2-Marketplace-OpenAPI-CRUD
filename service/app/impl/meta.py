from sqlalchemy import text

from app.db import SessionLocal
from app.errors import ApiError
from openapi_server.apis.meta_api_base import BaseMetaApi
from openapi_server.models.error_code import ErrorCode
from openapi_server.models.health_response import HealthResponse


class MetaApiImpl(BaseMetaApi):
    """Реализация /health: пингует Postgres через SELECT 1."""

    async def health(self) -> HealthResponse:
        try:
            async with SessionLocal() as session:
                await session.execute(text("SELECT 1"))
        except Exception as exc:
            raise ApiError(
                ErrorCode.INTERNAL_ERROR,
                503,
                f"db unavailable: {exc.__class__.__name__}",
            )
        return HealthResponse(status="ok", db="ok")
