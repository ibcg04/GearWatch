"""Multi-tienda: matching al ingerir, app.match y app.run (D4, D8-D10, D13)."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

import app.match as match_module
from app.ingest import IngestError, ingest, parse_export
from app.match import match_products
from app.run import run_all, run_source, sanitize_error
from app.sources import DITRONICS, IMPORTMUSIC

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
T1 = T0 + timedelta(hours=1)

# (id, nombre, precio) por tienda: 3 compartidos, 1 propio y 1 sin clave cada una.
A_ROWS = [
    (1, "PEDAL BOSS DS-1", "90.00"), (2, "NUX MG-300 PEDAL", "150.00"),
    (3, "MXR M77 PEDAL", "190.00"), (4, "ORANGE FS-1 MINI PEDAL", "28.24"),
    (5, "LINE 6 HX STOMP XL", "911.00"),
]
B_ROWS = [
    (11, "Boss Distortion DS-1", "99.00"), (12, "Nux MG-300", "149.98"),
    (13, "Dunlop MXR M77 | Pedal de Overdrive", "193.99"), (14, "Boss GT-1", "314.00"),
    (15, "PS901 On Stage | Banco de Energía", "59.40"),
]


def mk(store, rows, ts=T0, **extra):
    return parse_export({
        "store": store, "scraped_at": ts.isoformat(),
        "products": [
            {"id": i, "name": n, "price": p, "currency": "USD", "url": f"https://x/{i}",
             "in_stock": True, "categories": ["pedales"]}
            for i, n, p in rows
        ], **extra,
    })


def snapshot(engine):
    with engine.connect() as c:
        return [c.execute(text(f"SELECT * FROM {t} ORDER BY id")).all()
                for t in ("stores", "products", "offers")]


def scalar(engine, sql):
    with engine.connect() as c:
        return c.execute(text(sql)).scalar()


def offers_per_product(engine):
    with engine.connect() as c:
        return sorted(r[0] for r in c.execute(text(
            "SELECT count(*) FROM offers GROUP BY product_id")).all())


# --- Matching al ingerir (D8) ------------------------------------------------


def test_two_stores_share_products_by_match_key(db):
    ingest(db, mk("importmusic-ec", A_ROWS))
    r = ingest(db, mk("ditronics-ec", B_ROWS))
    assert r.created == 5 and r.unmatched_same_store == 0
    assert scalar(db, "SELECT count(*) FROM stores") == 2
    assert scalar(db, "SELECT count(*) FROM offers") == 10
    # 3 compartidos + 1 propio y 1 sin clave por tienda = 7 productos.
    assert scalar(db, "SELECT count(*) FROM products") == 7
    assert offers_per_product(db) == [1, 1, 1, 1, 2, 2, 2]
    with db.connect() as c:
        keys = {r[0] for r in c.execute(text(
            "SELECT match_key FROM products WHERE match_key IS NOT NULL"))}
    assert {"boss:ds1", "nux:mg300", "dunlop:m77"} <= keys


def test_reingesting_both_stores_is_a_noop(db):
    ingest(db, mk("importmusic-ec", A_ROWS))
    ingest(db, mk("ditronics-ec", B_ROWS))
    before = snapshot(db)
    assert ingest(db, mk("importmusic-ec", A_ROWS)).unchanged == 5
    assert ingest(db, mk("ditronics-ec", B_ROWS)).unchanged == 5
    assert snapshot(db) == before


def test_same_store_never_gets_two_offers_in_one_product(db):
    rows = [(1, "PEDAL BOSS DS-1", "90.00"), (2, "BOSS DS-1 PEDAL", "95.00")]
    r = ingest(db, mk("importmusic-ec", rows))
    assert (r.created, r.unmatched_same_store) == (2, 1)
    assert offers_per_product(db) == [1, 1]
    assert scalar(db, "SELECT count(*) FROM products WHERE match_locked") == 1
    # La otra tienda se une al producto con clave, no al bloqueado.
    ingest(db, mk("ditronics-ec", [(11, "Boss DS-1", "99.00")]))
    assert offers_per_product(db) == [1, 2]
    assert scalar(db, "SELECT count(*) FROM products WHERE match_key IS NOT NULL") == 1


def test_rename_does_not_change_identity(db):
    ingest(db, mk("importmusic-ec", [(1, "PEDAL BOSS DS-1", "90.00")]))
    before = scalar(db, "SELECT match_key FROM products")
    ingest(db, mk("importmusic-ec", [(1, "PEDAL NUX MG-300", "90.00")], ts=T1))
    assert scalar(db, "SELECT match_key FROM products") == before == "boss:ds1"
    assert scalar(db, "SELECT original_name FROM offers") == "PEDAL NUX MG-300"
    assert scalar(db, "SELECT count(*) FROM products") == 1
    again = snapshot(db)
    ingest(db, mk("importmusic-ec", [(1, "PEDAL NUX MG-300", "90.00")], ts=T1))
    assert snapshot(db) == again


# --- Resolución de la tienda del export (D3) ---------------------------------


def test_export_store_resolution(db):
    old = mk("importmusic-ec", A_ROWS[:1])
    legacy = replace(old, store=None, source=IMPORTMUSIC.api_url)  # export de v0.2/v0.3
    assert ingest(db, legacy).created == 1
    for bad in (replace(old, store=None, source=None),
                replace(old, store="nope"),
                replace(old, store="ditronics-ec", source=IMPORTMUSIC.api_url),
                replace(old, store=None, source="https://otra.tienda/api")):
        with pytest.raises(IngestError):
            ingest(db, bad)
    assert scalar(db, "SELECT count(*) FROM stores") == 1


# --- app.match (D9) ----------------------------------------------------------


def seed_unkeyed(engine, spec):
    """spec: [(nombre, tienda_slug, locked)] -> productos sin clave, cada uno con una oferta."""
    with engine.begin() as c:
        for slug in {s for _, s, _ in spec}:
            c.execute(text("INSERT INTO stores (slug, name, website_url) VALUES (:s, :s, 'x') "
                           "ON CONFLICT DO NOTHING"), {"s": slug})
        for i, (name, slug, locked) in enumerate(spec, 1):
            pid = c.execute(text("INSERT INTO products (name, match_locked) VALUES (:n, :l) "
                                 "RETURNING id"), {"n": name, "l": locked}).scalar()
            c.execute(text(
                "INSERT INTO offers (product_id, store_id, external_id, original_name, "
                "current_price, currency, product_url, in_stock, source_categories, "
                "first_seen_at, last_checked_at) SELECT :p, id, :e, :n, 10, 'USD', 'u', true, "
                "'{}', now(), now() FROM stores WHERE slug = :s"),
                {"p": pid, "e": str(i), "n": name, "s": slug})


def test_match_merges_and_is_idempotent(db):
    seed_unkeyed(db, [("Boss DS-1", "s1", False), ("Boss Distortion DS-1", "s2", False),
                      ("Nux MG-300", "s1", False), ("Cable", "s1", False)])
    dry = match_products(db, dry_run=True)
    assert len(dry.merges) == 1 and dry.filled == 2
    assert scalar(db, "SELECT count(*) FROM products WHERE match_key IS NOT NULL") == 0
    assert scalar(db, "SELECT count(*) FROM products") == 4  # dry-run no escribe

    report = match_products(db)
    assert report.merges[0].match_key == "boss:ds1" and report.deleted == 1
    assert scalar(db, "SELECT count(*) FROM products") == 3
    assert scalar(db, "SELECT count(*) FROM offers") == 4
    assert offers_per_product(db) == [1, 1, 2]
    after = snapshot(db)
    again = match_products(db)
    assert (again.filled, again.merges, again.conflicts, again.deleted) == (0, [], [], 0)
    assert snapshot(db) == after


def test_match_rejects_groups_with_same_store_duplicates(db):
    seed_unkeyed(db, [("Boss DS-1", "s1", False), ("BOSS DS-1 PEDAL", "s1", False)])
    before = snapshot(db)
    report = match_products(db)
    assert len(report.conflicts) == 1 and report.merges == []
    assert snapshot(db) == before


def test_match_rejects_whole_group_of_three(db):
    # Los dos primeros no chocan entre sí, pero el tercero repite la tienda s2.
    seed_unkeyed(db, [("Boss DS-1", "s1", False), ("Boss DS-1 PEDAL", "s2", False),
                      ("PEDAL BOSS DS-1", "s2", False)])
    before = snapshot(db)
    report = match_products(db)
    assert len(report.conflicts) == 1 and report.merges == []
    assert snapshot(db) == before


def test_match_skips_locked_products(db):
    seed_unkeyed(db, [("Boss DS-1", "s1", False), ("Boss Distortion DS-1", "s2", True)])
    report = match_products(db)
    assert report.merges == [] and report.filled == 1
    assert scalar(db, "SELECT count(*) FROM products") == 2


def test_match_attaches_to_existing_keyed_product(db):
    ingest(db, mk("importmusic-ec", [(1, "PEDAL BOSS DS-1", "90.00")]))
    seed_unkeyed(db, [("Boss Distortion DS-1", "s2", False)])
    report = match_products(db)
    assert len(report.merges) == 1 and scalar(db, "SELECT count(*) FROM products") == 1
    assert offers_per_product(db) == [2]


def test_match_rolls_back_completely_on_error(db, monkeypatch):
    seed_unkeyed(db, [("Boss DS-1", "s1", False), ("Boss Distortion DS-1", "s2", False),
                      ("Nux MG-300", "s1", False), ("Nux MG-300 PEDAL", "s2", False)])
    before = snapshot(db)
    real = match_module.normalize
    calls = {"n": 0}

    def flaky(name):
        calls["n"] += 1
        if calls["n"] > 4:  # tras la primera pasada y ya hecha la primera fusión
            raise RuntimeError("fallo simulado")
        return real(name)

    monkeypatch.setattr(match_module, "normalize", flaky)
    with pytest.raises(RuntimeError):
        match_products(db)
    assert snapshot(db) == before


def test_match_and_ingest_can_run_concurrently(db):
    seed_unkeyed(db, [("Boss DS-1", "s1", False), ("Boss Distortion DS-1", "s2", False)])
    with ThreadPoolExecutor(2) as pool:
        f1 = pool.submit(match_products, db)
        f2 = pool.submit(ingest, db, mk("importmusic-ec", A_ROWS))
        f1.result(), f2.result()
    assert scalar(db, "SELECT count(*) FROM offers") == 2 + len(A_ROWS)
    assert scalar(db, "SELECT count(*) FROM (SELECT match_key FROM products "
                      "WHERE match_key IS NOT NULL GROUP BY match_key HAVING count(*) > 1) d") == 0
    assert scalar(db, "SELECT count(*) FROM (SELECT product_id, store_id FROM offers "
                      "GROUP BY 1, 2 HAVING count(*) > 1) d") == 0


# --- app.run (D10) -----------------------------------------------------------


def collector(**by_slug):
    def collect(source):
        value = by_slug[source.slug]
        if isinstance(value, Exception):
            raise value
        return value
    return collect


def runs(engine):
    with engine.connect() as c:
        return c.execute(text(
            "SELECT s.slug, r.status, r.error_type, r.error_message, r.finished_at, "
            "r.received, r.created FROM source_runs r JOIN stores s ON s.id = r.store_id "
            "ORDER BY r.id")).all()


def test_one_failing_source_does_not_stop_the_other(db):
    col = collector(**{
        "importmusic-ec": RuntimeError("falló https://user:pw@importmusic.ec/api?key=SECRET"),
        "ditronics-ec": mk("ditronics-ec", B_ROWS),
    })
    results = run_all(db, [IMPORTMUSIC, DITRONICS], col)
    assert [(r.slug, r.status) for r in results] == [
        ("importmusic-ec", "error"), ("ditronics-ec", "ok")]
    rows = {r.slug: r for r in runs(db)}
    assert rows["importmusic-ec"].status == "error"
    assert rows["importmusic-ec"].error_type == "RuntimeError"
    assert "pw" not in rows["importmusic-ec"].error_message
    assert "SECRET" not in rows["importmusic-ec"].error_message
    assert rows["importmusic-ec"].finished_at is not None
    assert rows["ditronics-ec"].status == "ok" and rows["ditronics-ec"].created == 5
    assert scalar(db, "SELECT count(*) FROM offers") == 5


def test_failed_ingest_rolls_back_but_the_run_is_recorded(db):
    bad = mk("importmusic-ec", A_ROWS)
    object.__setattr__(bad.offers[-1], "currency", "usd")  # la base lo rechaza (CHECK)
    result = run_source(db, IMPORTMUSIC, collector(**{"importmusic-ec": bad}))
    assert result.status == "error"
    assert scalar(db, "SELECT count(*) FROM offers") == 0
    assert scalar(db, "SELECT count(*) FROM products") == 0
    (row,) = runs(db)
    assert row.status == "error" and row.finished_at is not None


def test_invalid_export_is_recorded_as_error(db):
    exc = IngestError("producto #1: precio con más de 2 decimales")
    result = run_source(db, DITRONICS, collector(**{"ditronics-ec": exc}))
    assert result.status == "error"
    (row,) = runs(db)
    assert (row.status, row.error_type) == ("error", "IngestError")


def test_disabled_source_is_skipped_without_a_run(db):
    off = replace(IMPORTMUSIC, enabled=False)
    assert run_source(db, off, collector()).status == "skipped"
    assert runs(db) == []


def test_inactive_store_is_skipped(db):
    ingest(db, mk("importmusic-ec", A_ROWS[:1]))
    with db.begin() as c:
        c.execute(text("UPDATE stores SET is_active = false"))
    assert run_source(db, IMPORTMUSIC, collector(**{"importmusic-ec": mk("importmusic-ec", A_ROWS)})
                      ).status == "skipped"
    assert runs(db) == []


def test_failure_to_open_the_run_is_reported(test_url, db):
    from app.db import make_api_engine
    dead = make_api_engine("postgresql+psycopg://u:p@127.0.0.1:1/nope", connect_timeout=1)
    try:
        result = run_source(dead, IMPORTMUSIC, collector())
        assert result.status == "error" and result.detail.startswith("registro:")
    finally:
        dead.dispose()


def test_two_complete_runs_in_parallel_are_consistent(db):
    col = collector(**{"importmusic-ec": mk("importmusic-ec", A_ROWS),
                       "ditronics-ec": mk("ditronics-ec", B_ROWS)})
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(run_all, db, [IMPORTMUSIC, DITRONICS], col) for _ in range(2)]
        results = [r for f in futures for r in f.result()]
    # v0.6 D8: una corrida solapada de la misma fuente se salta.
    assert all(r.status in ("ok", "skipped") for r in results)
    ok = sum(r.status == "ok" for r in results)
    assert 2 <= ok <= 4
    assert scalar(db, "SELECT count(*) FROM offers") == 10
    assert scalar(db, "SELECT count(*) FROM products") == 7
    assert scalar(db, "SELECT count(*) FROM source_runs WHERE status = 'ok'") == ok
    assert scalar(db, "SELECT count(*) FROM source_runs") == ok
    assert scalar(db, "SELECT sum(created) FROM source_runs") == 10


def test_sanitize_error():
    msg = "GET https://user:pw@host.ec/x?token=abc&y=1 falló " + "x" * 500
    out = sanitize_error(msg)
    assert "pw" not in out and "token" not in out and len(out) <= 300
    assert "host.ec/x" in out
