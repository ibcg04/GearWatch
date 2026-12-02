"""Historial de precios escrito por la ingesta (v0.6, D2, D3, D5, D12, D17)."""
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.ingest import ingest, parse_export
from tests.integration.test_multistore import T0

T1, T2 = T0 + timedelta(hours=1), T0 + timedelta(hours=2)


def export(rows, ts=T0):
    """rows: (id, nombre, precio, moneda, stock)."""
    return parse_export({
        "store": "importmusic-ec", "scraped_at": ts.isoformat(),
        "products": [
            {"id": i, "name": n, "price": p, "currency": c, "url": f"https://x/{i}",
             "in_stock": s, "categories": ["pedales"]}
            for i, n, p, c, s in rows
        ],
    })


BASE = [(1, "PEDAL BOSS DS-1", "90.00", "USD", True), (2, "NUX MG-300", "150.00", "USD", True)]


def history(db):
    with db.connect() as c:
        return [tuple(r) for r in c.execute(text(
            "SELECT o.external_id, h.price::text, h.currency, h.in_stock, h.observed_at "
            "FROM price_history h JOIN offers o ON o.id = h.offer_id ORDER BY h.id"))]


def test_first_ingest_writes_one_point_per_offer(db):
    r = ingest(db, export(BASE))
    assert history(db) == [("1", "90.00", "USD", True, T0), ("2", "150.00", "USD", True, T0)]
    assert (r.price_changes, r.availability_changes) == (0, 0)


def test_identical_newer_export_adds_nothing(db):
    ingest(db, export(BASE))
    r = ingest(db, export(BASE, T1))
    assert r.refreshed == 2 and len(history(db)) == 2


@pytest.mark.parametrize("row,price,stock", [
    ((1, "PEDAL BOSS DS-1", "85.00", "USD", True), 1, 0),
    ((1, "PEDAL BOSS DS-1", "90.00", "USD", False), 0, 1),
    ((1, "PEDAL BOSS DS-1", "80.00", "USD", False), 1, 1),
    ((1, "PEDAL BOSS DS-1", "90.00", "EUR", True), 1, 0),
])
def test_each_change_adds_one_point(db, row, price, stock):
    ingest(db, export(BASE))
    r = ingest(db, export([row, BASE[1]], T1))
    assert (r.price_changes, r.availability_changes) == (price, stock)
    h = history(db)
    assert len(h) == 3 and h[-1] == ("1", row[2], row[3], row[4], T1)


def test_name_change_alone_adds_no_point(db):
    ingest(db, export(BASE))
    r = ingest(db, export([(1, "Boss DS-1 nuevo nombre", "90.00", "USD", True), BASE[1]], T1))
    assert r.updated == 1 and r.price_changes == 0 and len(history(db)) == 2


def test_stale_and_same_timestamp_exports_add_nothing(db):
    ingest(db, export(BASE, T1))
    changed = [(1, "PEDAL BOSS DS-1", "10.00", "USD", False), BASE[1]]
    assert ingest(db, export(changed, T1)).unchanged == 2  # D12: instantánea inmutable
    assert ingest(db, export(changed, T0)).stale == 2
    assert len(history(db)) == 2


def test_series_over_several_runs(db):
    ingest(db, export(BASE))
    ingest(db, export([(1, "PEDAL BOSS DS-1", "85.00", "USD", True)], T1))
    ingest(db, export([(1, "PEDAL BOSS DS-1", "85.00", "USD", True)], T2))  # sin cambio
    assert [(p, t) for e, p, _, _, t in history(db) if e == "1"] == [("90.00", T0), ("85.00", T1)]


def test_failure_rolls_back_offer_and_history(db, monkeypatch):
    ingest(db, export(BASE))
    import app.ingest as mod

    real = mod._history_point

    def boom(offer, at):
        if offer.external_id == "2":
            raise RuntimeError("fallo a mitad")
        return real(offer, at)

    monkeypatch.setattr(mod, "_history_point", boom)
    with pytest.raises(RuntimeError):
        ingest(db, export([(1, "PEDAL BOSS DS-1", "70.00", "USD", True),
                           (2, "NUX MG-300", "1.00", "USD", True)], T1))
    with db.connect() as c:
        assert c.execute(text("SELECT current_price::text FROM offers WHERE external_id='1'")).scalar() == "90.00"
    assert len(history(db)) == 2
