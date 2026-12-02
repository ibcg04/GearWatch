"""Idempotencia, orden temporal, rollback y concurrencia de la ingesta (D8-D10)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.ingest import IngestError, IngestReport, ingest, parse_export

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
T1 = T0 + timedelta(hours=1)
N = 5


def product(i: int, price: str = "10.00") -> dict:
    return {
        "id": i, "name": f"Producto {i}", "price": price, "currency": "USD",
        "url": f"https://importmusic.ec/p/{i}", "in_stock": True, "categories": ["a"],
    }


def export(ts: datetime, n: int = N, **prices: str):
    return parse_export({
        "store": "importmusic-ec",
        "scraped_at": ts.isoformat(),
        "products": [product(i, prices.get(str(i), "10.00")) for i in range(1, n + 1)],
    })


def counts(engine) -> tuple[int, int, int]:
    with engine.connect() as c:
        return tuple(
            c.execute(text(f"SELECT count(*) FROM {t}")).scalar()
            for t in ("stores", "products", "offers")
        )


def snapshot(engine):
    with engine.connect() as c:
        return c.execute(text("SELECT * FROM offers ORDER BY id")).all()


def test_first_ingest_creates_everything(db):
    r = ingest(db, export(T0))
    assert r == IngestReport(created=N)
    assert counts(db) == (1, N, N)


def test_same_file_twice_is_noop(db):
    ingest(db, export(T0))
    before = snapshot(db)
    r = ingest(db, export(T0))
    assert r == IngestReport(unchanged=N)
    assert counts(db) == (1, N, N)
    assert snapshot(db) == before


def test_newer_export_updates_price(db):
    ingest(db, export(T0))
    r = ingest(db, export(T1, **{"2": "11.50"}))
    assert (r.updated, r.refreshed) == (1, N - 1)
    with db.connect() as c:
        row = c.execute(text(
            "SELECT current_price, last_checked_at, first_seen_at FROM offers "
            "WHERE external_id = '2'")).one()
    assert row.current_price == Decimal("11.50")
    assert row.last_checked_at == T1
    assert row.first_seen_at == T0


def test_same_scraped_at_different_price_changes_nothing(db):
    ingest(db, export(T0))
    before = snapshot(db)
    r = ingest(db, export(T0, **{"1": "99.00"}))
    assert r == IngestReport(unchanged=N)
    assert snapshot(db) == before


def test_older_export_is_stale(db):
    ingest(db, export(T0))
    before = snapshot(db)
    r = ingest(db, export(T0 - timedelta(hours=1), **{"1": "99.00"}))
    assert r == IngestReport(stale=N)
    assert snapshot(db) == before


def test_new_product_in_newer_export(db):
    ingest(db, export(T0))
    r = ingest(db, export(T1, n=N + 1))
    assert (r.created, r.refreshed) == (1, N)
    assert counts(db) == (1, N + 1, N + 1)


def test_invalid_product_rolls_back_everything(db):
    with pytest.raises(IngestError):
        ingest(db, parse_export({
            "store": "importmusic-ec",
            "scraped_at": T0.isoformat(),
            "products": [product(1), product(2, "1.234")],
        }))
    assert counts(db) == (0, 0, 0)


def test_db_error_mid_ingest_rolls_back_store(db):
    # Fuerza un fallo de la BD (CHECK de moneda) tras crear la tienda.
    bad = export(T0)
    object.__setattr__(bad.offers[-1], "currency", "usd")
    with pytest.raises(Exception):
        ingest(db, bad)
    assert counts(db) == (0, 0, 0)


def test_concurrent_ingests_create_once(db):
    exp = export(T0)
    with ThreadPoolExecutor(2) as pool:
        reports = list(pool.map(lambda _: ingest(db, exp), range(2)))
    assert counts(db) == (1, N, N)
    assert sum(r.created for r in reports) == N
    assert sum(r.unchanged for r in reports) == N
