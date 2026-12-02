"""API REST de solo lectura de GearWatch (v0.4)."""
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.routers import account, catalog, health, history, offers, products, stores

logger = logging.getLogger("gearwatch.api")

DB_UNAVAILABLE = {"detail": "database unavailable"}

app = FastAPI(
    title="GearWatch API",
    version="0.8.0",
    description="Consulta de productos, tiendas y ofertas de equipo musical (solo lectura).",
)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    # D10: se registra internamente y nunca se devuelve str(exc).
    logger.error(
        "Error de base de datos en %s: %s", request.url.path, type(exc).__name__, exc_info=exc
    )
    return JSONResponse(status_code=503, content=DB_UNAVAILABLE)


for module in (health, stores, products, offers, history, catalog, account):
    app.include_router(module.router)
