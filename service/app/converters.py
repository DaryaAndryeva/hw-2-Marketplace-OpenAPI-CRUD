from typing import Sequence

from app.orm import Order, OrderItem, Product, PromoCode, User
from openapi_server.models.order_item_response import OrderItemResponse
from openapi_server.models.order_response import OrderResponse
from openapi_server.models.order_status import OrderStatus
from openapi_server.models.product_response import ProductResponse
from openapi_server.models.product_status import ProductStatus
from openapi_server.models.promo_code_response import PromoCodeResponse
from openapi_server.models.promo_discount_type import PromoDiscountType
from openapi_server.models.user_response import UserResponse
from openapi_server.models.user_role import UserRole


def product_to_dto(product: Product) -> ProductResponse:
    """ORM -> DTO. Цена приводится из Decimal в float — так требует контракт OpenAPI."""
    return ProductResponse(
        id=product.id,
        name=product.name,
        description=product.description,
        price=float(product.price),
        stock=product.stock,
        category=product.category,
        status=ProductStatus(product.status),
        seller_id=product.seller_id,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def user_to_dto(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        role=UserRole(user.role),
        created_at=user.created_at,
    )


def order_to_dto(order: Order, items: Sequence[OrderItem], promo_code: str | None) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        user_id=order.user_id,
        status=OrderStatus(order.status),
        items=[
            OrderItemResponse(
                id=it.id,
                product_id=it.product_id,
                quantity=it.quantity,
                price_at_order=float(it.price_at_order),
            )
            for it in items
        ],
        total_amount=float(order.total_amount),
        discount_amount=float(order.discount_amount),
        promo_code=promo_code,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def promo_to_dto(promo: PromoCode) -> PromoCodeResponse:
    return PromoCodeResponse(
        id=promo.id,
        code=promo.code,
        discount_type=PromoDiscountType(promo.discount_type),
        discount_value=float(promo.discount_value),
        min_order_amount=float(promo.min_order_amount),
        max_uses=promo.max_uses,
        current_uses=promo.current_uses,
        valid_from=promo.valid_from,
        valid_until=promo.valid_until,
        active=promo.active,
    )
