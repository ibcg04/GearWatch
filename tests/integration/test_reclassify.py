"""app.reclassify (v1.2, D9, D11, D14)."""
from sqlalchemy import text

from app.reclassify import reclassify


def seed(db, rows):
    """rows: (producto, [(nombre de oferta, slugs, publicada)])."""
    with db.begin() as c:
        c.execute(text("INSERT INTO stores (slug, name, website_url) VALUES ('s', 's', 'x')"))
        for i, (pname, offers) in enumerate(rows, 1):
            c.execute(text("INSERT INTO products (id, name) VALUES (:i, :n)"), {"i": i, "n": pname})
            for j, (oname, slugs, listed) in enumerate(offers):
                c.execute(text(
                    "INSERT INTO offers (product_id, store_id, external_id, original_name, current_price, "
                    "currency, product_url, in_stock, source_categories, first_seen_at, last_checked_at, "
                    "is_listed) VALUES (:p, 1, :e, :n, 1, 'USD', 'u', true, :c, now(), now(), :l)"),
                    {"p": i, "e": f"{i}-{j}", "n": oname, "c": slugs, "l": listed})


def categories(db):
    with db.connect() as c:
        return [r[0] for r in c.execute(text("SELECT category FROM products ORDER BY id"))]


def test_fill_unclassified_conflict_and_idempotence(db):
    seed(db, [
        ("a", [("Pedal Boss DS-1", [], True)]),
        ("b", [("Cuerdas Ernie Ball 10-46", [], True)]),
        ("c", [("Correa Levy's", [], True), ("Funda Gator", [], True)]),
        ("d", [("Guitarra Fender", [], False)]),           # sin publicadas: usa la no publicada
        ("e", [("Producto raro", ["estuches"], True)]),    # respaldo por slug
    ])
    with db.begin() as c:
        c.execute(text("INSERT INTO products (id, name, category) VALUES (6, 'f', 'cables')"))
    dry = reclassify(db, dry_run=True)
    # v1.5: las cuerdas también son accesorios; «Correa» y «Funda» no chocan.
    assert (dry.filled, dry.unclassified, dry.conflicts) == (5, 0, 0)
    assert categories(db) == [None, None, None, None, None, "cables"]  # dry-run no escribe
    r = reclassify(db)
    assert (r.filled, r.unclassified, r.conflicts) == (5, 0, 0)
    assert categories(db) == ["pedales", "accesorios", "accesorios", "guitarras", "accesorios",
                              "cables"]
    with db.connect() as c:
        subs = [r[0] for r in c.execute(text("SELECT subcategory FROM products ORDER BY id"))]
    assert subs == [None, "cuerdas", "correas", None, "forros", None]
    again = reclassify(db)
    assert (again.filled, again.unclassified, again.conflicts) == (0, 0, 0)


def test_force_recomputes_existing_categories(db):
    seed(db, [("a", [("Boss ME-80 | Pedal multiefecto", [], True)])])
    with db.begin() as c:
        c.execute(text("UPDATE products SET category = 'pedales'"))
    assert reclassify(db).filled == 0  # sin --force no toca lo ya clasificado
    assert reclassify(db, force=True).filled == 1
    assert categories(db) == ["pedaleras"]
    assert reclassify(db, force=True).filled == 0  # idempotente
