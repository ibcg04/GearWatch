"""Configuración, logging JSON, request id y errores (v0.9, D4, D6, D7, D17)."""
import json
import logging

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.api.main import app
from app.config import ConfigError, get_setting, validate_settings
from app.logging_setup import JsonFormatter, RequestIdFilter, request_id_var, scrub

SECRET_URL = "postgresql+psycopg://gw:supersecret@db:5432/gearwatch"


def record(msg, *args, exc_info=None, **extra):
    r = logging.LogRecord("gearwatch.test", logging.ERROR, __file__, 1, msg, args, exc_info)
    r.__dict__.update(extra)
    RequestIdFilter().filter(r)
    return r


def test_scrub_removes_url_credentials_and_bearer_tokens():
    out = scrub(f"fallo {SECRET_URL} con Authorization: Bearer abc.def-123")
    assert "supersecret" not in out and "abc.def-123" not in out
    assert "[redacted]@db:5432" in out


def test_json_formatter_fields_and_request_id():
    token = request_id_var.set("req-1")
    try:
        data = json.loads(JsonFormatter().format(record("hola %s", "mundo", status=200, path="/x")))
    finally:
        request_id_var.reset(token)
    assert data["msg"] == "hola mundo" and data["level"] == "ERROR"
    assert data["request_id"] == "req-1" and data["status"] == 200 and data["path"] == "/x"


def test_json_formatter_scrubs_tracebacks():
    try:
        raise RuntimeError(f"no conecta a {SECRET_URL}")
    except RuntimeError:
        import sys
        line = JsonFormatter().format(record("boom", exc_info=sys.exc_info()))
    assert "supersecret" not in line and "RuntimeError" in json.loads(line)["exc"]


def test_settings_validation(monkeypatch):
    with pytest.raises(ValueError):
        get_setting("OTRA")
    monkeypatch.setenv("LOG_FORMAT", "xml")
    with pytest.raises(ConfigError, match="LOG_FORMAT"):
        validate_settings()
    monkeypatch.setenv("LOG_FORMAT", "json")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.delenv("MAIL_FROM", raising=False)
    with pytest.raises(ConfigError, match="MAIL_FROM") as exc:
        validate_settings()
    assert "smtp.example.com" not in str(exc.value)


def test_missing_required_setting_names_it_without_values(monkeypatch):
    import app.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        validate_settings()


# --- middleware y manejador de errores ----------------------------------------

boom = APIRouter()


@boom.get("/__boom", include_in_schema=False)
def _boom():
    raise RuntimeError(f"fallo con {SECRET_URL}")


app.include_router(boom)


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


def test_request_id_is_kept_when_safe_and_replaced_otherwise(client):
    assert client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"] == "abc-123"
    replaced = client.get("/health", headers={"X-Request-ID": "mal id; <script>"}).headers["x-request-id"]
    assert replaced != "mal id; <script>" and len(replaced) == 32
    assert len(client.get("/health").headers["x-request-id"]) == 32


def test_unhandled_error_is_500_with_request_id_and_logged_scrubbed(client, caplog):
    caplog.set_level(logging.ERROR, logger="gearwatch.api")
    r = client.get("/__boom", headers={"X-Request-ID": "req-boom"})
    assert r.status_code == 500
    assert r.json() == {"detail": "internal error", "request_id": "req-boom"}
    assert "supersecret" not in r.text
    (rec,) = [x for x in caplog.records if x.name == "gearwatch.api"]
    assert "supersecret" not in JsonFormatter().format(rec)


def test_access_log_has_no_headers(client, caplog):
    caplog.set_level(logging.INFO, logger="gearwatch.access")
    client.get("/health", headers={"Authorization": "Bearer secreto-xyz"})
    (rec,) = [x for x in caplog.records if x.name == "gearwatch.access"]
    line = JsonFormatter().format(rec)
    assert "secreto-xyz" not in line and json.loads(line)["status"] == 200
