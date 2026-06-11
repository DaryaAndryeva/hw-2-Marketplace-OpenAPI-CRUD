"""Реализация /auth/* (§9): регистрация, логин, ротация refresh-токена."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from app.converters import user_to_dto
from app.db import SessionLocal
from app.errors import ApiError
from app.orm import RefreshToken, User
from app.settings import settings
from openapi_server.apis.auth_api_base import BaseAuthApi
from openapi_server.models.auth_response import AuthResponse
from openapi_server.models.error_code import ErrorCode
from openapi_server.models.refresh_request import RefreshRequest
from openapi_server.models.user_login import UserLogin
from openapi_server.models.user_register import UserRegister


async def _issue_tokens(session, user: User) -> AuthResponse:
    access = create_access_token(user.id, user.role)
    refresh, jti, expires_at = create_refresh_token(user.id)
    session.add(RefreshToken(jti=UUID(jti), user_id=user.id, expires_at=expires_at))
    return AuthResponse(
        access_token=access,
        refresh_token=refresh,
        token_type="Bearer",
        expires_in=settings.access_token_ttl_seconds,
        user=user_to_dto(user),
    )


class AuthApiImpl(BaseAuthApi):
    async def register(self, user_register: UserRegister) -> AuthResponse:
        role = user_register.role.value if user_register.role is not None else "USER"
        async with SessionLocal() as session:
            user = User(
                email=user_register.email,
                password_hash=hash_password(user_register.password),
                role=role,
            )
            session.add(user)
            try:
                await session.flush()  # ловим конфликт уникальности email
            except IntegrityError:
                raise ApiError(
                    ErrorCode.USER_ALREADY_EXISTS, 409, "user already exists",
                    {"email": user_register.email},
                )
            await session.refresh(user)
            resp = await _issue_tokens(session, user)
            await session.commit()
            return resp

    async def login(self, user_login: UserLogin) -> AuthResponse:
        async with SessionLocal() as session:
            user = (
                await session.execute(select(User).where(User.email == user_login.email))
            ).scalar_one_or_none()
            if user is None or not verify_password(user_login.password, user.password_hash):
                raise ApiError(ErrorCode.INVALID_CREDENTIALS, 401, "invalid email or password")
            resp = await _issue_tokens(session, user)
            await session.commit()
            return resp

    async def refresh(self, refresh_request: RefreshRequest) -> AuthResponse:
        payload = decode_refresh_token(refresh_request.refresh_token)
        jti = UUID(payload["jti"])
        async with SessionLocal() as session:
            row = (
                await session.execute(select(RefreshToken).where(RefreshToken.jti == jti))
            ).scalar_one_or_none()
            now = datetime.now(timezone.utc)
            if row is None or row.revoked or row.expires_at <= now:
                raise ApiError(ErrorCode.REFRESH_TOKEN_INVALID, 401, "refresh token invalid or expired")
            user = await session.get(User, row.user_id)
            if user is None:
                raise ApiError(ErrorCode.REFRESH_TOKEN_INVALID, 401, "user no longer exists")
            row.revoked = True  # ротация: старый refresh инвалидируется
            resp = await _issue_tokens(session, user)
            await session.commit()
            return resp
