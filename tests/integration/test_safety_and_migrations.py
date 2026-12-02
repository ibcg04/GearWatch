"""Barrera D14 y prueba de migraciones D15."""
import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from tests.integration.conftest import (
    alembic_config, check_safety_barrier, create_database, drop_database,
)

DEV = "postgresql+psycopg://u:p@127.0.0.1:5432/gearwatch"
TEST = "postgresql+psycopg://u:p@127.0.0.1:5432/gearwatch_test"
MIG_DB = "gearwatch_migrations_test"


def test_barrier_accepts_valid_pair():
    check_safety_barrier(TEST, DEV)


@pytest.mark.parametrize("test,dev", [
    ("postgresql+psycopg://u:p@127.0.0.1/gearwatch", DEV),
    (TEST, "postgresql+psycopg://u:p@127.0.0.1/gearwatch_test"),
    ("postgresql+psycopg://x:y@localhost:5433/gw_test",
     "postgresql+psycopg://a:b@db.local:5432/gw_test"),
])
def test_barrier_rejects(test, dev):
    with pytest.raises(RuntimeError):
        check_safety_barrier(test, dev)


def test_upgrade_and_downgrade(test_url):
    url = make_url(test_url).set(database=MIG_DB).render_as_string(hide_password=False)
    create_database(test_url, MIG_DB)
    eng = None
    try:
        cfg = alembic_config(url)
        command.upgrade(cfg, "head")
        eng = create_engine(url)
        tables = set(inspect(eng).get_table_names())
        assert {"stores", "products", "offers", "source_runs"} <= tables
        check_v05_schema(eng)
        command.downgrade(cfg, "base")
        assert not {"stores", "products", "offers", "source_runs"} & set(
            inspect(eng).get_table_names())
        with eng.connect() as conn:
            assert conn.execute(text(
                "SELECT count(*) FROM pg_indexes WHERE indexname = 'uq_products_match_key'"
            )).scalar() == 0
    finally:
        if eng is not None:
            eng.dispose()
        drop_database(test_url, MIG_DB)


def check_v05_schema(eng):
    """D7: columnas, índice parcial, FK y CHECK de la migración de v0.5."""
    insp = inspect(eng)
    cols = {c["name"]: c for c in insp.get_columns("products")}
    assert cols["match_key"]["nullable"] is True
    assert cols["match_locked"]["nullable"] is False
    runs = {c["name"]: c for c in insp.get_columns("source_runs")}
    assert runs["status"]["nullable"] is False and runs["finished_at"]["nullable"] is True
    assert [fk["referred_table"] for fk in insp.get_foreign_keys("source_runs")] == ["stores"]
    with eng.connect() as conn:
        indexdef = conn.execute(text(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'uq_products_match_key'"
        )).scalar()
        assert "UNIQUE" in indexdef and "WHERE (match_key IS NOT NULL)" in indexdef
        check = conn.execute(text(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'ck_source_runs_status'")).scalar()
        assert "running" in check and "ok" in check and "error" in check
