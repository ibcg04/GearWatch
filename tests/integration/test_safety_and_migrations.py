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
        assert "price_history" in tables
        assert {"users", "auth_tokens", "login_attempts", "watches", "notifications"} <= tables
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


def test_price_history_backfill(test_url):
    """D4/D13: una fila por oferta existente; downgrade elimina tabla y columnas."""
    url = make_url(test_url).set(database=MIG_DB).render_as_string(hide_password=False)
    create_database(test_url, MIG_DB)
    eng = None
    try:
        cfg = alembic_config(url)
        command.upgrade(cfg, "4c266716ff92")
        eng = create_engine(url)
        with eng.begin() as c:
            c.execute(text("INSERT INTO stores (slug, name, website_url) VALUES ('s', 's', 'x')"))
            c.execute(text("INSERT INTO products (name) VALUES ('p')"))
            for ext, price, stock in (("a", "10.00", True), ("b", "20.50", False)):
                c.execute(text(
                    "INSERT INTO offers (product_id, store_id, external_id, original_name, "
                    "current_price, currency, product_url, in_stock, first_seen_at, last_checked_at) "
                    "VALUES (1, 1, :e, 'n', :p, 'USD', 'u', :s, '2026-01-01Z', '2026-02-01Z')"),
                    {"e": ext, "p": price, "s": stock})
        command.upgrade(cfg, "head")
        with eng.connect() as c:
            rows = c.execute(text(
                "SELECT o.external_id, h.price::text, h.in_stock, h.observed_at = o.last_checked_at "
                "FROM price_history h JOIN offers o ON o.id = h.offer_id ORDER BY 1")).all()
        assert [tuple(r) for r in rows] == [("a", "10.00", True, True), ("b", "20.50", False, True)]
        command.downgrade(cfg, "4c266716ff92")
        insp = inspect(eng)
        assert "price_history" not in insp.get_table_names()
        assert "price_changes" not in {c["name"] for c in insp.get_columns("source_runs")}
    finally:
        if eng is not None:
            eng.dispose()
        drop_database(test_url, MIG_DB)
