"""Request id, línea de acceso y errores no controlados (v0.9, D6, D7)."""
from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse

from app.logging_setup import request_id_var

access_logger = logging.getLogger("gearwatch.access")
error_logger = logging.getLogger("gearwatch.api")

_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")


def pick_request_id(header: str | None) -> str:
    return header if header and _SAFE_ID.match(header) else uuid.uuid4().hex


class RequestIdMiddleware:
    """ASGI puro: fija el id, lo devuelve en `X-Request-ID` y registra el acceso."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        raw = headers.get(b"x-request-id")
        rid = pick_request_id(raw.decode("latin-1") if raw else None)
        token = request_id_var.set(rid)
        scope.setdefault("state", {})["request_id"] = rid
        start = time.perf_counter()
        status = {"code": 500}

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                message.setdefault("headers", [])
                message["headers"] = [
                    *[(k, v) for k, v in message["headers"] if k.lower() != b"x-request-id"],
                    (b"x-request-id", rid.encode()),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            # Nunca cabeceras ni cuerpos (D6): solo método, ruta, estado y duración.
            access_logger.info(
                "%s %s %s", scope["method"], scope["path"], status["code"],
                extra={"method": scope["method"], "path": scope["path"],
                       "status": status["code"],
                       "duration_ms": round((time.perf_counter() - start) * 1000, 1)},
            )
            request_id_var.reset(token)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Este manejador corre fuera del middleware: el id se lee del scope compartido.
    rid = request.scope.get("state", {}).get("request_id") or pick_request_id(None)
    token = request_id_var.set(rid)
    error_logger.error("Error no controlado en %s %s", request.method, request.url.path,
                       exc_info=exc)
    request_id_var.reset(token)
    return JSONResponse(status_code=500, content={"detail": "internal error", "request_id": rid},
                        headers={"X-Request-ID": rid})
