"""Liveness y readiness (v0.9, D5, D18)."""
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import ErrorOut, HealthOut

router = APIRouter(tags=["health"])

ROOT = Path(__file__).resolve().parents[3]


@lru_cache
def expected_heads() -> frozenset[str]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    return frozenset(ScriptDirectory.from_config(cfg).get_heads())


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    """Liveness: el proceso responde; no toca la base."""
    return HealthOut(status="ok")


@router.get("/health/ready", response_model=HealthOut, responses={503: {"model": ErrorOut}})
def ready(session: Session = Depends(get_session)):
    """Readiness: base accesible y migraciones en `head`."""
    try:
        current = set(session.execute(text("SELECT version_num FROM alembic_version")).scalars())
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"detail": "database unavailable"})
    if current != set(expected_heads()):
        return JSONResponse(status_code=503, content={"detail": "migrations pending"})
    return HealthOut(status="ok")
