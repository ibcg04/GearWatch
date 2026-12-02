"""Lock por fuente y corridas abandonadas (v0.6, D8, D9, D16)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.run import run_source
from app.sources import DITRONICS, IMPORTMUSIC
from tests.integration.test_multistore import A_ROWS, B_ROWS, collector, mk, runs

KEY = "hashtextextended('gearwatch:source:' || :s, 0)"
COL = collector(**{"importmusic-ec": mk("importmusic-ec", A_ROWS),
                   "ditronics-ec": mk("ditronics-ec", B_ROWS)})


def hold(db, slug):
    conn = db.connect()
    assert conn.execute(text(f"SELECT pg_try_advisory_lock({KEY})"), {"s": slug}).scalar()
    conn.commit()
    return conn


def release(conn, slug):
    """Un lock de sesión sobrevive al devolver la conexión al pool: hay que soltarlo."""
    conn.execute(text(f"SELECT pg_advisory_unlock({KEY})"), {"s": slug})
    conn.commit()
    conn.close()


def test_locked_source_is_skipped_without_a_run(db):
    conn = hold(db, "importmusic-ec")
    try:
        result = run_source(db, IMPORTMUSIC, COL)
        assert (result.status, result.detail) == ("skipped", "otra corrida en curso")
        assert runs(db) == []
        assert run_source(db, DITRONICS, COL).status == "ok"  # otra fuente no se bloquea
    finally:
        release(conn, "importmusic-ec")
    assert run_source(db, IMPORTMUSIC, COL).status == "ok"


def test_lock_is_released_after_an_error(db):
    bad = collector(**{"importmusic-ec": RuntimeError("caída")})
    assert run_source(db, IMPORTMUSIC, bad).status == "error"
    release(hold(db, "importmusic-ec"), "importmusic-ec")  # se puede volver a tomar


def test_old_running_rows_are_closed_as_abandoned(db):
    run_source(db, IMPORTMUSIC, COL)
    now = datetime.now(timezone.utc)
    with db.begin() as c:
        for started in (now - timedelta(hours=2), now - timedelta(minutes=5)):
            c.execute(text("INSERT INTO source_runs (store_id, started_at, status) "
                           "SELECT id, :t, 'running' FROM stores WHERE slug = 'importmusic-ec'"),
                      {"t": started})
    assert run_source(db, IMPORTMUSIC, COL).status == "ok"
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT status, error_type, finished_at IS NOT NULL FROM source_runs "
            "WHERE started_at < now() - interval '1 minute' ORDER BY started_at")).all()
    assert [tuple(r) for r in rows] == [("error", "Abandoned", True), ("running", None, False)]


def test_run_records_change_counts(db):
    run_source(db, IMPORTMUSIC, COL)
    later = mk("importmusic-ec", [(1, "PEDAL BOSS DS-1", "80.00")], ts=datetime.now(timezone.utc))
    run_source(db, IMPORTMUSIC, collector(**{"importmusic-ec": later}))
    with db.connect() as c:
        last = c.execute(text("SELECT price_changes, availability_changes FROM source_runs "
                              "ORDER BY id DESC LIMIT 1")).one()
    assert tuple(last) == (1, 0)
