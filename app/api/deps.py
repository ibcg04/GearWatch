"""Dependencias de la API: una sesión por petición, solo lectura (D3, D14)."""
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy.orm import Session, sessionmaker

from app.db import make_api_engine, make_session_factory


@lru_cache
def _session_factory() -> sessionmaker:
    return make_session_factory(make_api_engine())


def get_session() -> Iterator[Session]:
    """Cierra siempre la sesión, hace rollback ante error y nunca hace commit."""
    session = _session_factory()()
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
