"""Реализация /promo-codes (§7/§10): создание (SELLER/ADMIN) и чтение."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import current_user, require_role
from app.converters import promo_to_dto
from app.db import SessionLocal
from app.errors import ApiError
from app.orm import PromoCode
from openapi_server.apis.promo_codes_api_base import BasePromoCodesApi
from openapi_server.models.error_code import ErrorCode
from openapi_server.models.promo_code_create import PromoCodeCreate
from openapi_server.models.promo_code_response import PromoCodeResponse
from openapi_server.models.user_role import UserRole


class PromoCodesApiImpl(BasePromoCodesApi):
    async def create_promo_code(self, promo_code_create: PromoCodeCreate) -> PromoCodeResponse:
        user = current_user()
        require_role(user, UserRole.SELLER, UserRole.ADMIN)

        if promo_code_create.valid_until <= promo_code_create.valid_from:
            raise ApiError(ErrorCode.VALIDATION_ERROR, 400, "valid_until must be after valid_from")

        async with SessionLocal() as session:
            promo = PromoCode(
                code=promo_code_create.code,
                discount_type=promo_code_create.discount_type.value,
                discount_value=Decimal(str(promo_code_create.discount_value)),
                min_order_amount=Decimal(str(promo_code_create.min_order_amount)),
                max_uses=promo_code_create.max_uses,
                valid_from=promo_code_create.valid_from,
                valid_until=promo_code_create.valid_until,
                active=promo_code_create.active if promo_code_create.active is not None else True,
            )
            session.add(promo)
            try:
                await session.flush()
            except IntegrityError:
                raise ApiError(
                    ErrorCode.PROMO_CODE_CONFLICT, 409, "promo code already exists",
                    {"code": promo_code_create.code},
                )
            await session.refresh(promo)
            resp = promo_to_dto(promo)
            await session.commit()
            return resp

    async def get_promo_code(self, code: str) -> PromoCodeResponse:
        async with SessionLocal() as session:
            promo = (
                await session.execute(select(PromoCode).where(PromoCode.code == code))
            ).scalar_one_or_none()
            if promo is None:
                raise ApiError(ErrorCode.PROMO_CODE_INVALID, 404, "promo code not found", {"code": code})
            return promo_to_dto(promo)
