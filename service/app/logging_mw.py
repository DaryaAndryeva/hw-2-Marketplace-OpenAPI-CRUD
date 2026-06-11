"""JSON-логирование каждого API-запроса (§8).

На каждый запрос пишем одну JSON-строку с обязательными полями:
request_id, method, endpoint, status_code, duration_ms, user_id, timestamp.
Для мутирующих запросов (POST/PUT/DELETE) логируем тело с маскировкой паролей.
request_id пробрасывается в ответ заголовком `X-Request-Id`.
"""

import json
import logging
import sys
import time
from datetime import datetime, timezone
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.auth import peek_user_id


_SENSITIVE_KEYS = {"password", "refresh_token", "access_token"}

_logger = logging.getLogger("api.access")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))  # message уже готовый JSON
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)
    _logger.propagate = False


def _mask(body: dict) -> dict:
    return {k: ("***" if k in _SENSITIVE_KEYS else v) for k, v in body.items()}


async def _read_body(request: Request):
    if request.method not in ("POST", "PUT", "DELETE"):
        return None
    raw = await request.body()  # кэшируется Starlette, downstream прочитает повторно
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return _mask(parsed) if isinstance(parsed, dict) else parsed
    except json.JSONDecodeError:
        return {"_raw_bytes": len(raw)}


class AccessLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        body = await _read_body(request)
        started = time.perf_counter()

        response = await call_next(request)

        record = {
            "request_id": request_id,
            "method": request.method,
            "endpoint": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "user_id": peek_user_id(request.headers.get("authorization")),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if body is not None:
            record["body"] = body

        _logger.info(json.dumps(record, ensure_ascii=False))
        response.headers["X-Request-Id"] = request_id
        return response
