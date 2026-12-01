"""Engine y sesión de SQLAlchemy."""
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.config import get_database_url


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or get_database_url("DATABASE_URL"), future=True)


def make_api_engine(
    url: str | None = None,
    *,
    statement_timeout_ms: int = 5000,
    connect_timeout: int = 3,
    pool_timeout: float = 3,
    **pool_kwargs,
) -> Engine:
    """Engine de la API con timeouts acotados (D5 de v0.4)."""
    return create_engine(
        url or get_database_url("DATABASE_URL"),
        future=True,
        pool_timeout=pool_timeout,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": connect_timeout,
            "options": f"-c statement_timeout={int(statement_timeout_ms)}",
        },
        **pool_kwargs,
    )


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)
