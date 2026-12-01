"""Barrera D14 y prueba de migraciones D15."""
import pytest
from alembic import command
from sqlalchemy import create_engine, inspect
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
        assert {"stores", "products", "offers"} <= set(inspect(eng).get_table_names())
        command.downgrade(cfg, "base")
        assert not {"stores", "products", "offers"} & set(inspect(eng).get_table_names())
    finally:
        if eng is not None:
            eng.dispose()
        drop_database(test_url, MIG_DB)
