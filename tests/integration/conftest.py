"""Fixtures de integración con PostgreSQL real (D13, D14, D15)."""
import os
import re
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL, Engine, make_url

from app.config import ConfigError, get_database_url

ROOT = Path(__file__).resolve().parents[2]
_NAME_RE = re.compile(r"^[a-z0-9_]+$")


def check_safety_barrier(test_url: str, dev_url: str) -> None:
    """D14: valida nombres de base, no el texto de las URLs. Lanza RuntimeError."""
    test_db = make_url(test_url).database or ""
    dev_db = make_url(dev_url).database or ""
    if not test_db.endswith("_test"):
        raise RuntimeError(f"la base de pruebas {test_db!r} no termina en _test")
    if dev_db.endswith("_test"):
        raise RuntimeError(f"la base de desarrollo {dev_db!r} termina en _test")
    if test_db == dev_db:
        raise RuntimeError("las bases de desarrollo y de pruebas son la misma")


def admin_engine(url: URL | str) -> Engine:
    """Conexión administrativa a la base 'postgres' en AUTOCOMMIT."""
    admin_url = make_url(url).set(database="postgres")
    return create_engine(admin_url, isolation_level="AUTOCOMMIT")


def create_database(url: URL | str, name: str) -> None:
    assert _NAME_RE.match(name), name
    admin = admin_engine(url)
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}
            ).scalar()
            if not exists:
                quoted = conn.dialect.identifier_preparer.quote(name)
                conn.execute(text(f"CREATE DATABASE {quoted}"))
    finally:
        admin.dispose()


def drop_database(url: URL | str, name: str) -> None:
    assert _NAME_RE.match(name), name
    admin = admin_engine(url)
    try:
        with admin.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": name},
            )
            quoted = conn.dialect.identifier_preparer.quote(name)
            conn.execute(text(f"DROP DATABASE IF EXISTS {quoted}"))
    finally:
        admin.dispose()


def alembic_config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["url"] = url
    return cfg


@pytest.fixture(scope="session")
def test_url() -> str:
    try:
        return get_database_url("TEST_DATABASE_URL")
    except ConfigError:
        # v0.9 D15: en CI la falta de base es un fallo, no un salto.
        if os.environ.get("GEARWATCH_REQUIRE_DB") == "1":
            pytest.fail("TEST_DATABASE_URL es obligatoria (GEARWATCH_REQUIRE_DB=1)")
        pytest.skip("TEST_DATABASE_URL no definida: pruebas de integración omitidas")


@pytest.fixture(scope="session")
def engine(test_url: str):
    # D14: la barrera va antes de crear o vaciar nada.
    try:
        dev_url = get_database_url("DATABASE_URL")
        check_safety_barrier(test_url, dev_url)
    except (RuntimeError, ConfigError) as exc:
        pytest.exit(f"Barrera de seguridad: {exc}", returncode=2)
    # D13: si está definida y la base no responde, esto falla (no skip).
    create_database(test_url, make_url(test_url).database)
    command.upgrade(alembic_config(test_url), "head")
    eng = create_engine(test_url, future=True)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE offers, products, stores, users, login_attempts, email_verifications RESTART IDENTITY CASCADE"))
    return engine


# --- API (v0.4): D14 y D15 ---------------------------------------------------

_READ_ONLY_RE = re.compile(r"^\s*(SELECT\b|SHOW\b|SET\s+statement_timeout\b)", re.IGNORECASE)


def is_read_only(sql: str) -> bool:
    """D15: lista cerrada de sentencias permitidas a la API."""
    return bool(_READ_ONLY_RE.match(sql))


@contextmanager
def read_only_guard(engine: Engine):
    """Falla ante cualquier sentencia que no sea de lectura. Se instala después del
    sembrado y se retira siempre al salir."""

    def guard(conn, cursor, statement, parameters, context, executemany):
        if not is_read_only(statement):
            raise AssertionError(f"sentencia no permitida en la API: {statement[:60]}")

    event.listen(engine, "before_cursor_execute", guard)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", guard)


@contextmanager
def count_statements(engine: Engine):
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


@contextmanager
def api_client(engine: Engine):
    """TestClient con get_session apuntando a `engine`; el override se limpia en finally."""
    from fastapi.testclient import TestClient

    from app.api.deps import get_session
    from app.api.main import app
    from app.db import make_session_factory

    factory = make_session_factory(engine)

    def override():
        session = factory()
        try:
            yield session
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = override
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def client(db: Engine):
    with api_client(db) as c:
        yield c
