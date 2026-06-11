"""Реализация /orders (§7): создание, чтение, обновление, отмена.

Каждая мутация выполняется в ОДНОЙ транзакции (один commit в конце) —
резерв остатков, snapshot цен, промокод и журнал операций либо применяются
целиком, либо откатываются. Товары при резерве блокируются `FOR UPDATE`,
чтобы исключить гонку по остаткам.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import current_user, require_role
from app.converters import order_to_dto
from app.db import SessionLocal
from app.errors import ApiError
from app.orm import Order, OrderItem, Product, PromoCode, UserOperation
from app.settings import settings
from openapi_server.apis.orders_api_base import BaseOrdersApi
from openapi_server.models.error_code import ErrorCode
from openapi_server.models.order_create import OrderCreate
from openapi_server.models.order_response import OrderResponse
from openapi_server.models.order_update import OrderUpdate
from openapi_server.models.user_role import UserRole


_ACTIVE_STATUSES = ("CREATED", "PAYMENT_PENDING")
_CENT = Decimal("0.01")


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _check_rate_limit(session: AsyncSession, user_id: int, op_type: str) -> None:
    last = (
        await session.execute(
            select(UserOperation.created_at)
            .where(UserOperation.user_id == user_id, UserOperation.operation_type == op_type)
            .order_by(UserOperation.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if last is not None:
        delta = _now() - last
        if delta < timedelta(seconds=settings.order_rate_limit_seconds):
            raise ApiError(
                ErrorCode.ORDER_LIMIT_EXCEEDED, 429, "operation rate limit exceeded",
                {"retry_after_seconds": settings.order_rate_limit_seconds - int(delta.total_seconds())},
            )


async def _load_and_check_products(session: AsyncSession, items) -> dict[int, Product]:
    """Проверяет существование, ACTIVE-статус и остатки. Блокирует строки FOR UPDATE.

    Остатки проверяются по суммарному количеству на товар (учёт дублей позиций).
    """
    wanted: dict[int, int] = {}
    for it in items:
        wanted[it.product_id] = wanted.get(it.product_id, 0) + it.quantity

    products: dict[int, Product] = {}
    shortages = []
    for product_id, qty in wanted.items():
        product = (
            await session.execute(
                select(Product).where(Product.id == product_id).with_for_update()
            )
        ).scalar_one_or_none()
        if product is None:
            raise ApiError(ErrorCode.PRODUCT_NOT_FOUND, 404, "product not found", {"product_id": product_id})
        if product.status != "ACTIVE":
            raise ApiError(
                ErrorCode.PRODUCT_INACTIVE, 409, "product is not active",
                {"product_id": product_id, "status": product.status},
            )
        if product.stock < qty:
            shortages.append({"product_id": product_id, "requested": qty, "available": product.stock})
        products[product_id] = product

    if shortages:
        raise ApiError(ErrorCode.INSUFFICIENT_STOCK, 409, "insufficient stock", {"shortages": shortages})
    return products


async def _load_valid_promo(session: AsyncSession, code: str, total: Decimal) -> PromoCode:
    promo = (
        await session.execute(select(PromoCode).where(PromoCode.code == code).with_for_update())
    ).scalar_one_or_none()
    now = _now()
    if (
        promo is None
        or not promo.active
        or promo.current_uses >= promo.max_uses
        or not (promo.valid_from <= now <= promo.valid_until)
    ):
        raise ApiError(ErrorCode.PROMO_CODE_INVALID, 422, "promo code invalid", {"code": code})
    if total < promo.min_order_amount:
        raise ApiError(
            ErrorCode.PROMO_CODE_MIN_AMOUNT, 422, "order total below promo minimum",
            {"code": code, "total": float(total), "min_order_amount": float(promo.min_order_amount)},
        )
    return promo


def _calc_discount(promo: PromoCode, total: Decimal) -> Decimal:
    if promo.discount_type == "PERCENTAGE":
        raw = total * promo.discount_value / Decimal(100)
        cap = total * Decimal("0.70")  # скидка не более 70% от суммы
        return min(raw, cap).quantize(_CENT)
    return min(promo.discount_value, total).quantize(_CENT)  # FIXED_AMOUNT


async def _order_items(session: AsyncSession, order_id: int) -> Sequence[OrderItem]:
    return (
        await session.execute(
            select(OrderItem).where(OrderItem.order_id == order_id).order_by(OrderItem.id)
        )
    ).scalars().all()


async def _promo_code_str(session: AsyncSession, promo_code_id: int | None) -> str | None:
    if promo_code_id is None:
        return None
    return (
        await session.execute(select(PromoCode.code).where(PromoCode.id == promo_code_id))
    ).scalar_one_or_none()


def _ensure_ownership(order: Order, user) -> None:
    if user.role != UserRole.ADMIN and order.user_id != user.id:
        raise ApiError(ErrorCode.ORDER_OWNERSHIP_VIOLATION, 403, "order belongs to another user")


class OrdersApiImpl(BaseOrdersApi):
    async def create_order(self, order_create: OrderCreate) -> OrderResponse:
        user = current_user()
        require_role(user, UserRole.USER, UserRole.ADMIN)
        async with SessionLocal() as session:
            await _check_rate_limit(session, user.id, "CREATE_ORDER")

            active = (
                await session.execute(
                    select(Order.id)
                    .where(Order.user_id == user.id, Order.status.in_(_ACTIVE_STATUSES))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if active is not None:
                raise ApiError(ErrorCode.ORDER_HAS_ACTIVE, 409, "user already has an active order",
                               {"order_id": active})

            products = await _load_and_check_products(session, order_create.items)

            total = Decimal("0")
            order = Order(user_id=user.id, status="CREATED", total_amount=Decimal("0"),
                          discount_amount=Decimal("0"))
            session.add(order)
            await session.flush()  # получаем order.id

            for it in order_create.items:
                product = products[it.product_id]
                product.stock -= it.quantity                      # резерв
                price = product.price                             # snapshot
                total += price * it.quantity
                session.add(OrderItem(order_id=order.id, product_id=it.product_id,
                                      quantity=it.quantity, price_at_order=price))

            discount = Decimal("0")
            if order_create.promo_code:
                promo = await _load_valid_promo(session, order_create.promo_code, total)
                discount = _calc_discount(promo, total)
                promo.current_uses += 1
                order.promo_code_id = promo.id

            order.total_amount = (total - discount).quantize(_CENT)
            order.discount_amount = discount

            session.add(UserOperation(user_id=user.id, operation_type="CREATE_ORDER"))
            await session.flush()
            items = await _order_items(session, order.id)
            code = await _promo_code_str(session, order.promo_code_id)
            resp = order_to_dto(order, items, code)
            await session.commit()
            return resp

    async def get_order(self, id: int) -> OrderResponse:
        user = current_user()
        require_role(user, UserRole.USER, UserRole.ADMIN)
        async with SessionLocal() as session:
            order = await session.get(Order, id)
            if order is None:
                raise ApiError(ErrorCode.ORDER_NOT_FOUND, 404, "order not found", {"order_id": id})
            _ensure_ownership(order, user)
            items = await _order_items(session, order.id)
            code = await _promo_code_str(session, order.promo_code_id)
            return order_to_dto(order, items, code)

    async def update_order(self, id: int, order_update: OrderUpdate) -> OrderResponse:
        user = current_user()
        require_role(user, UserRole.USER, UserRole.ADMIN)
        async with SessionLocal() as session:
            order = await session.get(Order, id)
            if order is None:
                raise ApiError(ErrorCode.ORDER_NOT_FOUND, 404, "order not found", {"order_id": id})
            _ensure_ownership(order, user)
            if order.status != "CREATED":
                raise ApiError(ErrorCode.INVALID_STATE_TRANSITION, 409,
                               "order can be updated only in CREATED", {"status": order.status})
            await _check_rate_limit(session, user.id, "UPDATE_ORDER")

            # 4. Возврат старых остатков и удаление старых позиций.
            old_items = await _order_items(session, order.id)
            for it in old_items:
                product = (
                    await session.execute(
                        select(Product).where(Product.id == it.product_id).with_for_update()
                    )
                ).scalar_one_or_none()
                if product is not None:
                    product.stock += it.quantity
                await session.delete(it)
            await session.flush()

            # 5. Проверка и резерв новых позиций.
            products = await _load_and_check_products(session, order_update.items)
            total = Decimal("0")
            for it in order_update.items:
                product = products[it.product_id]
                product.stock -= it.quantity
                price = product.price
                total += price * it.quantity
                session.add(OrderItem(order_id=order.id, product_id=it.product_id,
                                      quantity=it.quantity, price_at_order=price))

            # 6. Пересчёт скидки, если был промокод.
            discount = Decimal("0")
            if order.promo_code_id is not None:
                promo = (
                    await session.execute(
                        select(PromoCode).where(PromoCode.id == order.promo_code_id).with_for_update()
                    )
                ).scalar_one()
                now = _now()
                still_valid = (
                    promo.active and promo.valid_from <= now <= promo.valid_until
                    and total >= promo.min_order_amount
                )
                if still_valid:
                    discount = _calc_discount(promo, total)
                else:
                    promo.current_uses = max(0, promo.current_uses - 1)  # снимаем применение
                    order.promo_code_id = None

            order.total_amount = (total - discount).quantize(_CENT)
            order.discount_amount = discount

            session.add(UserOperation(user_id=user.id, operation_type="UPDATE_ORDER"))
            await session.flush()
            items = await _order_items(session, order.id)
            code = await _promo_code_str(session, order.promo_code_id)
            resp = order_to_dto(order, items, code)
            await session.commit()
            return resp

    async def cancel_order(self, id: int) -> OrderResponse:
        user = current_user()
        require_role(user, UserRole.USER, UserRole.ADMIN)
        async with SessionLocal() as session:
            order = await session.get(Order, id)
            if order is None:
                raise ApiError(ErrorCode.ORDER_NOT_FOUND, 404, "order not found", {"order_id": id})
            _ensure_ownership(order, user)
            if order.status not in _ACTIVE_STATUSES:
                raise ApiError(ErrorCode.INVALID_STATE_TRANSITION, 409,
                               "order cannot be canceled from current state", {"status": order.status})

            items = await _order_items(session, order.id)
            for it in items:
                product = (
                    await session.execute(
                        select(Product).where(Product.id == it.product_id).with_for_update()
                    )
                ).scalar_one_or_none()
                if product is not None:
                    product.stock += it.quantity  # возврат остатков

            if order.promo_code_id is not None:
                promo = await session.get(PromoCode, order.promo_code_id)
                if promo is not None:
                    promo.current_uses = max(0, promo.current_uses - 1)

            order.status = "CANCELED"
            code = await _promo_code_str(session, order.promo_code_id)
            resp = order_to_dto(order, items, code)
            await session.commit()
            return resp
