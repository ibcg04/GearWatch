"""Verificación de correo y bandeja mixta (v1.0, D4-D6, D11, D12, D15)."""
import re
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text

from app.alerts import ConsoleMailer, deliver, evaluate
from app.auth import token_hash
from app.ingest import ingest
from tests.integration.test_account import auth, login, register
from tests.integration.test_history_ingest import export


def sql(db, stmt, **params):
    with db.begin() as c:
        return c.execute(text(stmt), params)


def sent_token(db) -> str:
    """Entrega la bandeja y extrae el token del enlace del correo."""
    mailer = ConsoleMailer()
    deliver(db, mailer)
    (mail,) = [m for m in mailer.outbox if "Confirma" in m.subject]
    return re.search(r"/verify\?token=(\S+)", mail.body).group(1)


def test_register_queues_a_verification_mail_without_storing_the_token(client, db):
    assert register(client).json()["email_verified"] is False
    row = sql(db, "SELECT kind, payload->>'token', verification_id FROM notifications").one()
    assert row[0] == "verify" and row[2] is not None
    stored = sql(db, "SELECT token_hash FROM email_verifications").scalar()
    assert stored == token_hash(row[1])
    token = sent_token(db)
    assert token == row[1]
    # Tras el envío, el token en claro ya no está en la base.
    assert sql(db, "SELECT payload IS NULL FROM notifications").scalar() is True  # SQL NULL, no JSON null


def test_verify_once_and_uniform_errors(client, db):
    register(client)
    token = sent_token(db)
    r = client.post("/auth/verify", json={"token": token})
    assert r.status_code == 200 and r.json()["email_verified"] is True
    for bad in (token, "otro", "x" * 150):
        r = client.post("/auth/verify", json={"token": bad})
        assert r.status_code == 400 and r.json() == {"detail": "token inválido o caducado"}


def test_expired_token_is_rejected(client, db):
    register(client)
    token = sent_token(db)
    sql(db, "UPDATE email_verifications SET expires_at = now()")
    assert client.post("/auth/verify", json={"token": token}).status_code == 400


def test_concurrent_verifications_accept_the_token_once(client, db):
    register(client)
    token = sent_token(db)
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(
            lambda _: client.post("/auth/verify", json={"token": token}).status_code, range(4)))
    assert sorted(codes) == [200, 400, 400, 400]


def test_resend_is_limited_and_noop_when_verified(client, db):
    register(client)
    tok = login(client).json()["token"]
    codes = [client.post("/auth/verify/resend", headers=auth(tok)).status_code for _ in range(3)]
    assert codes == [204, 204, 429]  # el registro ya creó 1 de los 3 por hora
    assert client.post("/auth/verify/resend").status_code == 401
    sql(db, "UPDATE users SET email_verified_at = now()")
    assert client.post("/auth/verify/resend", headers=auth(tok)).status_code == 204
    assert sql(db, "SELECT count(*) FROM email_verifications").scalar() == 3


def test_only_verified_users_get_price_alerts_and_mixed_outbox(client, db):
    register(client)
    ingest(db, export([(1, "PEDAL BOSS DS-1", "70.00", "USD", True)]))
    sql(db, "INSERT INTO watches (user_id, product_id, target_price, currency) "
            "SELECT 1, product_id, 80, 'USD' FROM offers")
    assert evaluate(db).triggered == 0  # sin verificar
    sql(db, "UPDATE users SET email_verified_at = now()")
    assert evaluate(db).triggered == 1
    mailer = ConsoleMailer()
    assert deliver(db, mailer).sent == 2  # verify + price_alert en la misma pasada
    assert sorted(m.subject.split(":")[0] for m in mailer.outbox) == [
        "Bajó de precio", "Confirma tu correo en RiffScout"]


def test_kind_check_constraints(db):
    sql(db, "INSERT INTO users (email, password_hash) VALUES ('a@b.co', 'x')")
    import pytest
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        sql(db, "INSERT INTO notifications (kind, user_id) VALUES ('verify', 1)")
    with pytest.raises(IntegrityError):
        sql(db, "INSERT INTO notifications (kind, user_id) VALUES ('price_alert', 1)")


def test_failed_verification_mail_drops_the_token(client, db):
    from app.alerts import MAX_ATTEMPTS
    from tests.integration.test_alerts import Failing

    register(client)
    for _ in range(MAX_ATTEMPTS):
        deliver(db, Failing())
    assert sql(db, "SELECT status, payload IS NULL FROM notifications").one() == ("failed", True)
