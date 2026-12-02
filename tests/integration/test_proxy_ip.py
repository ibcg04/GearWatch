"""IP real tras nginx (v0.9, D12): solo se confía en X-Forwarded-For del proxy."""
from fastapi.testclient import TestClient
from sqlalchemy import text
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.api.main import app


def attempts_ip(db):
    with db.connect() as c:
        return c.execute(text("SELECT ip FROM login_attempts ORDER BY id DESC LIMIT 1")).scalar()


def login(client, xff):
    return client.post("/auth/login", json={"email": "x@y.com", "password": "mala-clave"},
                       headers={"X-Forwarded-For": xff})


def test_forwarded_ip_used_only_from_trusted_proxy(client, db):
    # `client` fija la sesión de pruebas; aquí se envuelve la app como lo hace uvicorn.
    trusted = TestClient(ProxyHeadersMiddleware(app, trusted_hosts="testclient"))
    assert login(trusted, "203.0.113.7").status_code == 401
    assert attempts_ip(db) == "203.0.113.7"
    untrusted = TestClient(ProxyHeadersMiddleware(app, trusted_hosts="172.28.0.10"))
    assert login(untrusted, "203.0.113.99").status_code == 401
    assert attempts_ip(db) == "testclient"  # cabecera ignorada: IP del par directo
