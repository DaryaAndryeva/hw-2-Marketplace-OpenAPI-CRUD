"""JWT-авторизация (§9) и контекст текущего пользователя (§10).

Сгенерированные роутеры объявляют зависимость `Security(get_token_bearerAuth)`,
но НЕ передают результат в impl-методы. Поэтому идентичность пользователя мы
кладём в `contextvar`, который выставляется зависимостью `require_auth`
(она подменяет сгенерированный stub через `app.dependency_overrides`).
"""

from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext

from app.errors import ApiError
from app.settings import settings
from openapi_server.models.error_code import ErrorCode
from openapi_server.models.user_role import UserRole


_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(raw: str) -> str:
    return _pwd.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    return _pwd.verify(raw, hashed)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user_id: int, role: str) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": int(_now().timestamp()),
        "exp": int((_now() + timedelta(seconds=settings.access_token_ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: int) -> tuple[str, str, datetime]:
    """Возвращает (token, jti, expires_at). jti сохраняется в БД для отзыва."""
    jti = str(uuid4())
    expires_at = _now() + timedelta(seconds=settings.refresh_token_ttl_seconds)
    payload = {
        "sub": str(user_id),
        "jti": jti,
        "type": "refresh",
        "iat": int(_now().timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, jti, expires_at


def _decode(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise ApiError(ErrorCode.TOKEN_EXPIRED, 401, "token expired")
    except jwt.PyJWTError:
        raise ApiError(ErrorCode.TOKEN_INVALID, 401, "token invalid")
    if payload.get("type") != expected_type:
        raise ApiError(ErrorCode.TOKEN_INVALID, 401, "wrong token type")
    return payload


def peek_user_id(authorization_header: str | None) -> int | None:
    """Безопасно (без исключений) достаёт user_id из access-токена — для логов (§8)."""
    if not authorization_header or not authorization_header.lower().startswith("bearer "):
        return None
    token = authorization_header[7:].strip()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            return None
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def decode_refresh_token(token: str) -> dict:
    # У refresh-токена свой код ошибки по контракту.
    try:
        return _decode(token, "refresh")
    except ApiError:
        raise ApiError(ErrorCode.REFRESH_TOKEN_INVALID, 401, "refresh token invalid")


@dataclass(frozen=True)
class CurrentUser:
    id: int
    role: UserRole


# Идентичность текущего запроса. Ставится зависимостью require_auth.
current_user_ctx: ContextVar[CurrentUser | None] = ContextVar("current_user", default=None)


_bearer = HTTPBearer(auto_error=False)


async def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    """Подменяет сгенерированный get_token_bearerAuth: реально проверяет JWT."""
    if credentials is None or not credentials.credentials:
        raise ApiError(ErrorCode.TOKEN_INVALID, 401, "missing bearer token")
    payload = _decode(credentials.credentials, "access")
    user = CurrentUser(id=int(payload["sub"]), role=UserRole(payload["role"]))
    current_user_ctx.set(user)
    return user


def current_user() -> CurrentUser:
    """Достаёт пользователя в impl-слое. Вызывается только на защищённых роутах."""
    user = current_user_ctx.get()
    if user is None:
        # Не должно случиться: защищённые роуты проходят require_auth.
        raise ApiError(ErrorCode.ACCESS_DENIED, 403, "no authenticated user in context")
    return user


def require_role(user: CurrentUser, *allowed: UserRole) -> None:
    if user.role not in allowed:
        raise ApiError(
            ErrorCode.ACCESS_DENIED,
            403,
            "role not allowed",
            {"role": user.role.value, "allowed": [r.value for r in allowed]},
        )
