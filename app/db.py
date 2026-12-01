"""Engine y sesión de SQLAlchemy."""
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.config import get_database_url


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or get_database_url("DATABASE_URL"), future=True)


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)
