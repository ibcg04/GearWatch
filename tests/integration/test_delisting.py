"""Ofertas que desaparecen de la tienda (v1.0, D1, D2, D9, D10, D15, D16)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.ingest import IngestError, ingest, parse_export
from tests.integration.test_multistore import T0

ROWS = [(i, f"Pedal {i}", f"{10 * i}.00") for i in range(1, 5)]


def export(rows, n=0, *, complete=True, discarded=0, expected=None, no_id=False):
    total = len(rows) + discarded if expected is None else expected
    data = {
        "store": "importmusic-ec", "scraped_at": (T0 + timedelta(hours=n)).isoformat(),
        "products": [
            {"id": i, "name": name, "price": p, "currency": "USD", "url": f"https://x/{i}",
             "in_stock": True, "categories": ["pedales"]}
            for i, name, p in rows
        ],
    }
    if complete:
        data.update(expected_total=total, received=len(rows) + discarded,
                    discarded=[{"id": None if no_id else 90 + k, "reason": "x"}
                               for k in range(discarded)])
    return parse_export(data)


def state(db):
    with db.connect() as c:
        return {r[0]: (r[1], r[2]) for r in c.execute(text(
            "SELECT external_id, is_listed, in_stock FROM offers ORDER BY id"))}


def history_count(db):
    with db.connect() as c:
        return c.execute(text("SELECT count(*) FROM price_history")).scalar()


def test_missing_offer_is_delisted_with_a_history_point(db):
    ingest(db, export(ROWS))
    r = ingest(db, export(ROWS[:3], 1))
    assert (r.delisted, r.availability_changes) == (1, 1)
    assert state(db)["4"] == (False, False)
    assert history_count(db) == 5


def test_reappearing_offer_is_relisted(db):
    ingest(db, export(ROWS))
    ingest(db, export(ROWS[:3], 1))
    r = ingest(db, export(ROWS, 2))
    assert r.relisted == 1 and state(db)["4"] == (True, True)


@pytest.mark.parametrize("kwargs", [
    {"complete": False},             # export antiguo sin metadatos
    {"discarded": 1, "no_id": True},  # un descarte sin id: no se sabe qué faltó
    {"expected": 10},                # received < expected
])
def test_incomplete_runs_never_delist(db, kwargs):
    ingest(db, export(ROWS))
    r = ingest(db, export(ROWS[:3], 1, **kwargs))
    assert r.delisted == 0 and r.delist_skipped_reason
    assert state(db)["4"] == (True, True)


def test_less_than_half_never_delists(db):
    ingest(db, export(ROWS))
    r = ingest(db, export(ROWS[:1], 1))
    assert r.delisted == 0 and "50%" in r.delist_skipped_reason
    assert all(v == (True, True) for v in state(db).values())


def test_old_export_after_new_one_does_not_delist(db):
    ingest(db, export(ROWS[:3], 2))  # nuevo, sin la 4 (no existe aún)
    ingest(db, export(ROWS, 3))      # la 4 aparece
    r = ingest(db, export(ROWS[:3], 1))  # export viejo y completo
    assert r.delisted == 0 and state(db)["4"] == (True, True)


def test_same_timestamp_export_does_not_delist_twice(db):
    ingest(db, export(ROWS))
    ingest(db, export(ROWS[:3], 1))
    r = ingest(db, export(ROWS[:2], 1))
    assert r.delisted == 0 and "posterior" in r.delist_skipped_reason


def test_concurrent_ingests_of_the_same_store_are_consistent(db):
    ingest(db, export(ROWS))
    exports = [export(ROWS[:3], 1), export(ROWS[:3], 2)]
    with ThreadPoolExecutor(2) as pool:
        reports = list(pool.map(lambda e: ingest(db, e), exports))
    assert sum(r.delisted for r in reports) == 1
    assert history_count(db) == 5


def test_parse_export_validates_completeness_metadata():
    base = {"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": []}
    for bad in ({"expected_total": -1}, {"received": "3"}, {"discarded": 3}, {"expected_total": True}):
        with pytest.raises(IngestError):
            parse_export({**base, **bad})
    assert parse_export({**base, "expected_total": None}).is_complete is False


def test_discarded_with_id_counts_as_seen_and_does_not_block(db):
    """Las tiendas reales siempre descartan algo (precio 0): no debe impedir deslistar."""
    ingest(db, export(ROWS))
    # La 3 llega descartada (sigue en la tienda) y la 4 ya no está.
    data = export(ROWS[:2], 1, discarded=0)
    data = parse_export({
        "store": "importmusic-ec", "scraped_at": data.scraped_at.isoformat(),
        "expected_total": 3, "received": 3, "discarded": [{"id": 3, "reason": "precio 0"}],
        "products": [{"id": i, "name": n, "price": p, "currency": "USD", "url": f"https://x/{i}",
                      "in_stock": True, "categories": ["pedales"]} for i, n, p in ROWS[:2]],
    })
    r = ingest(db, data)
    assert r.delisted == 1
    assert state(db)["3"] == (True, True) and state(db)["4"] == (False, False)


def _with_out_of_catalog(rows, n, out_ids):
    e = export(rows, n, expected=len(rows) + len(out_ids))
    data = {
        "store": "importmusic-ec", "scraped_at": e.scraped_at.isoformat(),
        "expected_total": len(rows) + len(out_ids), "received": len(rows) + len(out_ids),
        "discarded": [], "out_of_catalog": out_ids,
        "products": [{"id": i, "name": name, "price": p, "currency": "USD", "url": f"https://x/{i}",
                      "in_stock": True, "categories": []} for i, name, p in rows],
    }
    return parse_export(data)


def test_out_of_catalog_counts_for_completeness_but_is_not_seen(db):
    """v1.2 D10: si el clasificador deja fuera una oferta ya ingerida, se deslista."""
    ingest(db, export(ROWS))
    r = ingest(db, _with_out_of_catalog(ROWS[:3], 1, [4]))
    assert r.delist_skipped_reason is None and r.delisted == 1
    assert state(db)["4"] == (False, False)


def test_out_of_catalog_must_be_integer_ids():
    base = {"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": []}
    for bad in ({"out_of_catalog": "1"}, {"out_of_catalog": ["1"]}, {"out_of_catalog": [True]}):
        with pytest.raises(IngestError):
            parse_export({**base, **bad})
