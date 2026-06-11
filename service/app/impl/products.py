from typing import Optional

from app.auth import CurrentUser, current_user, require_role
from app.converters import product_to_dto
from app.db import SessionLocal
from app.errors import ApiError
from app.orm import Product
from app.repository import ProductRepository
from openapi_server.apis.products_api_base import BaseProductsApi
from openapi_server.models.error_code import ErrorCode
from openapi_server.models.product_create import ProductCreate
from openapi_server.models.product_page import ProductPage
from openapi_server.models.product_response import ProductResponse
from openapi_server.models.product_status import ProductStatus
from openapi_server.models.product_update import ProductUpdate
from openapi_server.models.user_role import UserRole


def _not_found(product_id: int) -> ApiError:
    return ApiError(
        ErrorCode.PRODUCT_NOT_FOUND,
        404,
        "product not found",
        {"product_id": product_id},
    )


def _ensure_can_modify(product: Product, user: CurrentUser) -> None:
    """SELLER правит только свои товары, ADMIN — любые (§10)."""
    if user.role == UserRole.ADMIN:
        return
    if product.seller_id != user.id:
        raise ApiError(
            ErrorCode.ACCESS_DENIED, 403, "product belongs to another seller",
            {"product_id": product.id},
        )


class ProductsApiImpl(BaseProductsApi):
    """Реализация контроллеров /products.

    Класс автоматически регистрируется в `BaseProductsApi.subclasses`
    через `__init_subclass__` из generated `products_api_base`. Сами
    маршруты определены в сгенерированном `products_api.py` и делегируют
    вызов в этот класс.
    """

    async def list_products(
        self,
        page: Optional[int],
        size: Optional[int],
        status: Optional[ProductStatus],
        category: Optional[str],
    ) -> ProductPage:
        page = page if page is not None else 0
        size = size if size is not None else 20
        async with SessionLocal() as session:
            repo = ProductRepository(session)
            items, total = await repo.list(page=page, size=size, status=status, category=category)
            return ProductPage(
                content=[product_to_dto(p) for p in items],
                total_elements=total,
                page=page,
                size=size,
            )

    async def get_product(self, id: int) -> ProductResponse:
        async with SessionLocal() as session:
            repo = ProductRepository(session)
            product = await repo.get(id)
            if product is None:
                raise _not_found(id)
            return product_to_dto(product)

    async def create_product(self, product_create: ProductCreate) -> ProductResponse:
        user = current_user()
        require_role(user, UserRole.SELLER, UserRole.ADMIN)
        # SELLER всегда становится владельцем; ADMIN может указать seller_id.
        seller_id = user.id if user.role == UserRole.SELLER else product_create.seller_id
        async with SessionLocal() as session:
            repo = ProductRepository(session)
            product = await repo.create(product_create, seller_id)
            return product_to_dto(product)

    async def update_product(self, id: int, product_update: ProductUpdate) -> ProductResponse:
        user = current_user()
        require_role(user, UserRole.SELLER, UserRole.ADMIN)
        async with SessionLocal() as session:
            repo = ProductRepository(session)
            product = await repo.get(id)
            if product is None:
                raise _not_found(id)
            _ensure_can_modify(product, user)
            if product.status == ProductStatus.ARCHIVED.value:
                raise ApiError(
                    ErrorCode.INVALID_STATE_TRANSITION,
                    409,
                    "cannot edit archived product",
                    {"product_id": id, "status": product.status},
                )
            updated = await repo.update(product, product_update)
            return product_to_dto(updated)

    async def delete_product(self, id: int) -> None:
        user = current_user()
        require_role(user, UserRole.SELLER, UserRole.ADMIN)
        async with SessionLocal() as session:
            repo = ProductRepository(session)
            product = await repo.get(id)
            if product is None:
                raise _not_found(id)
            _ensure_can_modify(product, user)
            await repo.archive(product)
            return None
