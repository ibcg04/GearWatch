"""Tareas programadas para Vercel Cron (v1.7).

Vercel Cron llama por GET con `Authorization: Bearer <CRON_SECRET>`. Sin `CRON_SECRET`
configurado las rutas responden 404 (en Docker el `worker` hace este trabajo).
Una fuente por llamada, para que cada ejecución quepa en el tiempo máximo de la función.
"""
from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from app.api.schemas import ErrorOut
from app.config import get_setting
from app.sources import SOURCES

router = APIRouter(prefix="/cron", tags=["cron"], include_in_schema=False)


def _authorize(authorization: str | None) -> None:
    secret = get_setting("CRON_SECRET")
    if not secret:
        raise HTTPException(status_code=404, detail="Not Found")
    expected = f"Bearer {secret}".encode()
    if not authorization or not hmac.compare_digest(authorization.encode(), expected):
        raise HTTPException(status_code=401, detail="no autorizado")


@router.get("/run/{slug}", responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def cron_run_source(slug: str, authorization: Annotated[str | None, Header()] = None):
    _authorize(authorization)
    source = SOURCES.get(slug)
    if source is None:
        raise HTTPException(status_code=404, detail="fuente desconocida")
    from app.db import make_engine
    from app.run import run_source

    engine = make_engine()
    try:
        result = run_source(engine, source)
    finally:
        engine.dispose()
    report = result.report
    return {
        "source": result.slug, "status": result.status, "detail": result.detail,
        "created": report.created if report else None,
        "updated": report.updated if report else None,
        "delisted": report.delisted if report else None,
    }


@router.get("/alerts", responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def cron_alerts(authorization: Annotated[str | None, Header()] = None):
    _authorize(authorization)
    from app.alerts import run_alerts
    from app.db import make_engine

    engine = make_engine()
    try:
        ev, dl = run_alerts(engine)
    finally:
        engine.dispose()
    return {"triggered": ev.triggered, "sent": dl.sent, "retried": dl.retried, "failed": dl.failed}
