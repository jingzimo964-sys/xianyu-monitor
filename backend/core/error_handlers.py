from __future__ import annotations

import traceback
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from core.logging_config import get_logger

app_logger = get_logger("app")
api_logger = get_logger("api")


def register_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-Id") or uuid4().hex[:12]
        request.state.request_id = request_id
        api_logger.info(
            "request_started request_id=%s method=%s path=%s",
            request_id,
            request.method,
            request.url.path,
        )
        try:
            response = await call_next(request)
        except Exception:
            api_logger.exception(
                "request_failed request_id=%s method=%s path=%s",
                request_id,
                request.method,
                request.url.path,
            )
            raise
        response.headers["X-Request-Id"] = request_id
        api_logger.info(
            "request_finished request_id=%s method=%s path=%s status=%s",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        request_id = getattr(request.state, "request_id", uuid4().hex[:12])
        trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        app_logger.error(
            "unhandled_exception request_id=%s path=%s error=%s\n%s",
            request_id,
            request.url.path,
            exc,
            trace,
        )
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": "服务器内部错误",
                "requestId": request_id,
            },
        )
