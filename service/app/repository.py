from decimal import Decimal
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.orm import Product
from openapi_server.models.product_create import ProductCreate
from openapi_server.models.product_status import ProductStatus
from openapi_server.models.product_update import ProductUpdate


class ProductRepository:
    """Доступ к таблице products. Слой между ORM и бизнес-логикой."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(
        self,
        *,
        page: int,
        size: int,
        status: ProductStatus | None,
        category: str | None,
    ) -> tuple[Sequence[Product], int]:
        filters = []
        if status is not None:
            filters.append(Product.status == status.value)
        if category is not None:
            filters.append(Product.category == category)

        base = select(Product)
        if filters:
            base = base.where(*filters)

        total_q = select(func.count()).select_from(base.subquery())
        total = (await self._session.execute(total_q)).scalar_one()

        items_q = base.order_by(Product.id).offset(page * size).limit(size)
        items = (await self._session.execute(items_q)).scalars().all()
        return items, total

    async def get(self, product_id: int) -> Product | None:
        return await self._session.get(Product, product_id)

    async def create(self, data: ProductCreate, seller_id: int | None) -> Product:
        product = Product(
            name=data.name,
            description=data.description,
            price=Decimal(str(data.price)),
            stock=data.stock,
            category=data.category,
            status=data.status.value,
            seller_id=seller_id,
        )
        self._session.add(product)
        await self._session.commit()
        await self._session.refresh(product)
        return product

    async def update(self, product: Product, data: ProductUpdate) -> Product:
        product.name = data.name
        product.description = data.description
        product.price = Decimal(str(data.price))
        product.stock = data.stock
        product.category = data.category
        product.status = data.status.value
        await self._session.commit()
        await self._session.refresh(product)
        return product

    async def archive(self, product: Product) -> None:
        product.status = ProductStatus.ARCHIVED.value
        await self._session.commit()
