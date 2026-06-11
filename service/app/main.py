"""FastAPI-приложение hw-2.

Сборка: импортируем реализации (`app.impl.*`) ДО роутеров, чтобы
`Base*Api.subclasses` были заполнены к моменту обработки запросов.
Routes лежат в сгенерированных `openapi_server.apis.*`.

Авторизация: сгенерированные роутеры объявляют `Security(get_token_bearerAuth)`,
но stub ничего не проверяет. Подменяем его реальной проверкой JWT через
`app.dependency_overrides` (§9/§10).
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth import require_auth
from app.db import engine
from app.errors import register_error_handlers
from app.logging_mw import AccessLogMiddleware
from app.impl import auth as _auth_impl  # noqa: F401
from app.impl import meta as _meta_impl  # noqa: F401
from app.impl import orders as _orders_impl  # noqa: F401
from app.impl import products as _products_impl  # noqa: F401
from app.impl import promo_codes as _promo_impl  # noqa: F401
from app.settings import settings
from openapi_server.apis.auth_api import router as auth_router
from openapi_server.apis.meta_api import router as meta_router
from openapi_server.apis.orders_api import router as orders_router
from openapi_server.apis.products_api import router as products_router
from openapi_server.apis.promo_codes_api import router as promo_router
from openapi_server.security_api import get_token_bearerAuth


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.service_name,
    version=settings.service_version,
    lifespan=lifespan,
)

# Реальная JWT-проверка вместо сгенерированного no-op stub.
app.dependency_overrides[get_token_bearerAuth] = require_auth

app.add_middleware(AccessLogMiddleware)

register_error_handlers(app)

app.include_router(meta_router)
app.include_router(auth_router)
app.include_router(products_router)
app.include_router(orders_router)
app.include_router(promo_router)
