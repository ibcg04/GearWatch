"""Registro, sesiones, límite de intentos y favoritos (v0.8, D1-D6, D15-D18, D20)."""
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import text

from app.auth import hash_password, token_hash, verify_password
from app.ingest import ingest
from tests.integration.test_history_ingest import export

EMAIL, PASSWORD = "Ana@Example.com ", "una-clave-larga"


def register(client, email=EMAIL, password=PASSWORD):
    return client.post("/auth/register", json={"email": email, "password": password})


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def token(client):
    assert register(client).status_code == 201
    return login(client).json()["token"]


def sql(db, stmt, **params):
    with db.begin() as c:
        return c.execute(text(stmt), params)


# --- contraseñas (D2) -----------------------------------------------------------

def test_password_hash_format_and_salt():
    a, b = hash_password("x" * 12), hash_password("x" * 12)
    assert a.startswith("scrypt$16384$8$1$") and a != b
    assert verify_password("x" * 12, a) and not verify_password("y" * 12, a)
    assert not verify_password("x", "basura") and not verify_password("x", "md5$1$1$1$a$b")


# --- registro y login (D1, D4, D15, D16) ----------------------------------------

def test_register_normalizes_email_and_rejects_duplicates(client, db):
    r = register(client)
    assert r.status_code == 201 and r.json()["email"] == "ana@example.com"
    assert register(client, email="  ANA@example.COM").status_code == 409
    stored = sql(db, "SELECT password_hash FROM users").scalar()
    assert PASSWORD not in stored


@pytest.mark.parametrize("email,password", [
    ("sin-arroba", PASSWORD), ("a@b.c", "corta"), ("a@b.c", "x" * 129), ("x" * 250 + "@b.cc", PASSWORD),
])
def test_register_validation(client, db, email, password):
    assert register(client, email, password).status_code == 422


def test_login_failures_are_identical(client, db):
    register(client)
    wrong = login(client, password="otra-clave-mala")
    missing = login(client, email="nadie@example.com")
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json() == {"detail": "credenciales inválidas"}


def test_token_is_stored_hashed_and_me_works(client, db, token):
    assert sql(db, "SELECT token_hash FROM auth_tokens").scalar() == token_hash(token)
    assert sql(db, "SELECT count(*) FROM auth_tokens WHERE token_hash = :t", t=token).scalar() == 0
    assert client.get("/me", headers=auth(token)).json()["email"] == "ana@example.com"


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer ", "Basic abc", "Bearer nope"])
def test_bad_or_missing_bearer_is_401(client, db, header):
    headers = {} if header is None else {"Authorization": header}
    r = client.get("/me", headers=headers)
    assert r.status_code == 401 and r.json() == {"detail": "no autenticado"}
    assert r.headers["www-authenticate"] == "Bearer"


def test_expired_token_and_logout(client, db, token):
    other = login(client).json()["token"]
    sql(db, "UPDATE auth_tokens SET expires_at = now() WHERE token_hash = :h", h=token_hash(other))
    assert client.get("/me", headers=auth(other)).status_code == 401
    assert client.post("/auth/logout", headers=auth(token)).status_code == 204
    assert client.get("/me", headers=auth(token)).status_code == 401
    assert client.post("/auth/logout", headers=auth(token)).status_code == 401


def test_sixth_failed_login_is_429(client, db):
    register(client)
    codes = [login(client, password="incorrecta-1").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert login(client).status_code == 429  # ni con la contraseña correcta
    sql(db, "UPDATE login_attempts SET attempted_at = now() - interval '16 minutes'")
    assert login(client).status_code == 200


def test_concurrent_failed_logins_never_exceed_the_limit(client, db):
    register(client)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: login(client, password="incorrecta-1").status_code, range(8)))
    assert codes.count(401) == 5 and codes.count(429) == 3


def test_ip_limit_across_emails(client, db):
    sql(db, "INSERT INTO login_attempts (email, ip) "
            "SELECT 'u' || g || '@x.com', 'testclient' FROM generate_series(1, 30) g")
    assert login(client, email="otra@example.com").status_code == 429


# --- favoritos (D6, D18) --------------------------------------------------------

def product(db):
    ingest(db, export([(1, "PEDAL BOSS DS-1", "90.00", "USD", True)]))
    return sql(db, "SELECT product_id FROM offers").scalar()


def test_watch_crud_and_isolation(client, db, token):
    pid = product(db)
    r = client.put(f"/me/watches/{pid}", json={"target_price": "80.5", "currency": "usd"},
                   headers=auth(token))
    assert r.status_code == 200
    body = r.json()
    assert (body["target_price"], body["currency"], body["best_offer"]["current_price"]) == (
        "80.50", "USD", "90.00")
    register(client, email="beto@example.com")
    other = login(client, email="beto@example.com").json()["token"]
    assert client.get("/me/watches", headers=auth(other)).json()["total"] == 0
    assert client.delete(f"/me/watches/{pid}", headers=auth(other)).status_code == 404
    assert client.get("/me/watches", headers=auth(token)).json()["total"] == 1
    assert client.delete(f"/me/watches/{pid}", headers=auth(token)).status_code == 204
    assert client.get("/me/watches", headers=auth(token)).json()["total"] == 0


def test_watch_without_target_and_validation(client, db, token):
    pid = product(db)
    assert client.put(f"/me/watches/{pid}", json={}, headers=auth(token)).json()["target_price"] is None
    for body in ({"target_price": "10"}, {"currency": "USD"}, {"target_price": "0", "currency": "USD"},
                 {"target_price": "10", "currency": "US1"}):
        assert client.put(f"/me/watches/{pid}", json=body, headers=auth(token)).status_code == 422
    assert client.put("/me/watches/999", json={}, headers=auth(token)).status_code == 404
    assert client.put(f"/me/watches/{pid}", json={}).status_code == 401


def test_changing_target_rearms(client, db, token):
    pid = product(db)
    client.put(f"/me/watches/{pid}", json={"target_price": "80", "currency": "USD"}, headers=auth(token))
    sql(db, "UPDATE watches SET notified_price = 79")
    client.put(f"/me/watches/{pid}", json={"target_price": "80", "currency": "USD"}, headers=auth(token))
    assert sql(db, "SELECT alert_cycle, notified_price FROM watches").one() == (0, 79)
    client.put(f"/me/watches/{pid}", json={"target_price": "70", "currency": "USD"}, headers=auth(token))
    assert tuple(sql(db, "SELECT alert_cycle, notified_price FROM watches").one()) == (1, None)


def test_currency_check_in_database(db):
    product(db)
    sql(db, "INSERT INTO users (email, password_hash) VALUES ('a@b.c', 'x')")
    with pytest.raises(Exception):
        sql(db, "INSERT INTO watches (user_id, product_id, target_price, currency) VALUES (1, 1, 5, 'usd')")
    with pytest.raises(Exception):
        sql(db, "INSERT INTO watches (user_id, product_id, target_price) VALUES (1, 1, 5)")
