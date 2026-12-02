"""Evaluación de alertas, rearmado y bandeja de salida (v0.8, D7, D8, D13, D14, D19-D21)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import text

from app.alerts import MAX_ATTEMPTS, ConsoleMailer, Mail, deliver, evaluate
from app.ingest import ingest
from tests.integration.test_history_ingest import export
from tests.integration.test_multistore import T0


def sql(db, stmt, **params):
    with db.begin() as c:
        return c.execute(text(stmt), params)


class Step:
    """Ingesta sucesiva de la oferta 1 con marcas de tiempo crecientes."""

    def __init__(self, db):
        self.db, self.n = db, 0

    def __call__(self, price, stock=True, currency="USD"):
        self.n += 1
        ingest(self.db, export([(1, "PEDAL BOSS DS-1", price, currency, stock)], T0 + timedelta(hours=self.n)))


@pytest.fixture
def step(db):
    s = Step(db)
    s("100.00")
    sql(db, "INSERT INTO users (email, password_hash, email_verified_at) "
            "VALUES ('ana@example.com', 'x', now())")
    sql(db, "INSERT INTO watches (user_id, product_id, target_price, currency) "
            "SELECT 1, product_id, 80, 'USD' FROM offers")
    return s


def notes(db):
    return [tuple(r) for r in sql(db, "SELECT alert_cycle, price::text, status FROM notifications ORDER BY id")]


def test_crossing_triggers_once(db, step):
    assert evaluate(db).triggered == 0
    step("79.00")
    assert evaluate(db).triggered == 1
    assert evaluate(db).triggered == 0  # sin cambios: nada nuevo
    step("79.00", stock=True)
    assert evaluate(db).triggered == 0
    assert notes(db) == [(0, "79.00", "pending")]


def test_further_drop_triggers_again_but_rise_within_target_does_not(db, step):
    step("79.00"); evaluate(db)
    step("75.00"); assert evaluate(db).triggered == 1
    step("78.00"); assert evaluate(db).triggered == 0
    assert [n[1] for n in notes(db)] == ["79.00", "75.00"]


def test_rearm_allows_same_price_again(db, step):
    step("79.00"); evaluate(db)
    step("90.00"); r = evaluate(db)
    assert (r.triggered, r.rearmed) == (0, 1)
    step("79.00"); assert evaluate(db).triggered == 1
    assert notes(db) == [(0, "79.00", "pending"), (1, "79.00", "pending")]


def test_out_of_stock_and_other_currency_do_not_trigger(db, step):
    step("50.00", stock=False); assert evaluate(db).triggered == 0
    step("50.00", currency="EUR"); assert evaluate(db).triggered == 0


def test_watch_without_target_is_ignored(db, step):
    sql(db, "UPDATE watches SET target_price = NULL, currency = NULL")
    step("10.00")
    assert evaluate(db).triggered == 0


def test_concurrent_evaluations_do_not_duplicate(db, step):
    step("70.00")
    with ThreadPoolExecutor(4) as pool:
        total = sum(r.triggered for r in pool.map(lambda _: evaluate(db), range(4)))
    assert total == 1 and len(notes(db)) == 1


# --- envío ------------------------------------------------------------------------

def test_delivery_sends_and_marks(db, step):
    step("79.00"); evaluate(db)
    mailer = ConsoleMailer()
    r = deliver(db, mailer)
    assert r.sent == 1 and notes(db) == [(0, "79.00", "sent")]
    (mail,) = mailer.outbox
    assert mail.to == "ana@example.com" and "79.00 USD" in mail.body and "80.00" in mail.body
    assert deliver(db, mailer).sent == 0


class Failing:
    def send(self, mail: Mail) -> None:
        raise ConnectionError("smtp://user:secret@host?x=1 caído")


def test_failures_retry_then_fail_without_duplicates(db, step):
    step("79.00"); evaluate(db)
    for i in range(MAX_ATTEMPTS):
        r = deliver(db, Failing())
        assert (r.retried, r.failed) == ((1, 0) if i < MAX_ATTEMPTS - 1 else (0, 1))
    row = sql(db, "SELECT status, attempts, last_error FROM notifications").one()
    assert row[0] == "failed" and row[1] == MAX_ATTEMPTS and "secret" not in row[2]
    assert deliver(db, ConsoleMailer()).sent == 0
    assert len(notes(db)) == 1


def test_two_workers_send_each_row_once(db, step):
    step("79.00"); evaluate(db)
    barrier = Barrier(2)

    class Slow(ConsoleMailer):
        def send(self, mail):
            super().send(mail)

    mailers = [Slow(), Slow()]

    def work(m):
        barrier.wait()
        return deliver(db, m).sent

    with ThreadPoolExecutor(2) as pool:
        sent = sum(pool.map(work, mailers))
    assert sent == 1 and sum(len(m.outbox) for m in mailers) == 1


def test_stale_sending_rows_are_recovered(db, step):
    step("79.00"); evaluate(db)
    sql(db, "UPDATE notifications SET status = 'sending', claimed_at = now() - interval '20 minutes'")
    r = deliver(db, ConsoleMailer())
    assert (r.recovered, r.sent) == (1, 1)
    sql(db, "UPDATE notifications SET status = 'sending', claimed_at = now()")
    assert deliver(db, ConsoleMailer()).sent == 0  # reclamo reciente: se respeta
