"""Adaptación a Vercel (v1.7): URL de Neon, punto de entrada, cron, IP del cliente, CSP."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from app.config import normalize_database_url
from app.sources import SOURCES

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("url,expected", [
    ("postgres://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
    ("postgresql://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
])
def test_normalize_database_url(url, expected):
    assert normalize_database_url(url) == expected


def test_unpooled_url_wins_over_the_pooled_one(monkeypatch):
    import app.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@neon-pooler/db?sslmode=require")
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "postgres://u:p@neon/db?sslmode=require")
    assert config.get_database_url() == "postgresql+psycopg://u:p@neon/db?sslmode=require"
    config.validate_settings()  # no falta DATABASE_URL


@pytest.fixture
def vercel_client():
    from api.index import app

    return TestClient(app, raise_server_exceptions=False)


def test_entrypoint_mounts_the_api_under_api(vercel_client):
    assert vercel_client.get("/api/health").json() == {"status": "ok"}
    assert vercel_client.get("/health").status_code == 404


def test_cron_is_hidden_without_secret_and_needs_the_bearer(vercel_client, monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert vercel_client.get("/api/cron/alerts").status_code == 404
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert vercel_client.get("/api/cron/alerts").status_code == 401
    assert vercel_client.get("/api/cron/alerts",
                             headers={"Authorization": "Bearer otro"}).status_code == 401
    r = vercel_client.get("/api/cron/run/nope", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 404


def test_client_ip_header(monkeypatch):
    from starlette.requests import Request

    from app.api.routers.account import client_ip

    req = Request({"type": "http", "headers": [(b"x-real-ip", b"203.0.113.9")],
                   "client": ("10.0.0.1", 1)})
    monkeypatch.delenv("CLIENT_IP_HEADER", raising=False)
    assert client_ip(req) == "10.0.0.1"  # sin configurar no se confía en cabeceras
    monkeypatch.setenv("CLIENT_IP_HEADER", "x-real-ip")
    assert client_ip(req) == "203.0.113.9"


def test_vercel_json_crons_and_csp_cover_enabled_sources():
    conf = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    cron_paths = {c["path"] for c in conf["crons"]}
    csp = next(h["value"] for block in conf["headers"] for h in block["headers"]
               if h["key"] == "Content-Security-Policy")
    img_src = re.search(r"img-src 'self' ([^;]+);", csp).group(1).split()
    for source in SOURCES.values():
        if source.enabled:
            assert f"/api/cron/run/{source.slug}" in cron_paths, source.slug
            assert f"https://{urlsplit(source.website_url).netloc}" in img_src, source.slug
    assert "/api/cron/alerts" in cron_paths
    assert len(conf["crons"]) == len({c["schedule"] for c in conf["crons"]})  # escalonados
