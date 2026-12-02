"""API REST de RiffScout (antes GearWatch; v0.4+, observabilidad v0.9)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.observability import RequestIdMiddleware, unhandled_error_handler
from app.api.routers import account, catalog, cron, health, history, offers, products, stores

logger = logging.getLogger("gearwatch.api")

DB_UNAVAILABLE = {"detail": "database unavailable"}



@asynccontextmanager
async def lifespan(_app: FastAPI):
    """v0.9 D4/D6/D7: configuración validada, logging y Sentry opcional al arrancar."""
    from app.config import get_setting, validate_settings
    from app.logging_setup import configure_logging, init_sentry

    validate_settings()
    configure_logging(get_setting("LOG_FORMAT", "text"), get_setting("LOG_LEVEL", "INFO"))
    init_sentry(get_setting("SENTRY_DSN"))
    yield


app = FastAPI(
    title="RiffScout API",
    version="1.0.0",
    description="Productos, tiendas, ofertas, historial y alertas de equipo musical.",
    lifespan=lifespan,
)
app.add_middleware(RequestIdMiddleware)
app.add_exception_handler(Exception, unhandled_error_handler)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    # D10: se registra internamente y nunca se devuelve str(exc).
    logger.error(
        "Error de base de datos en %s: %s", request.url.path, type(exc).__name__, exc_info=exc
    )
    return JSONResponse(status_code=503, content=DB_UNAVAILABLE)


for module in (health, stores, products, offers, history, catalog, account, cron):
    app.include_router(module.router)
