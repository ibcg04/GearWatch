"""Punto de entrada de la API en Vercel (v1.7).

Vercel reenvía `/api/*` a esta función con la ruta completa; la app de FastAPI se monta
bajo `/api` para que sus rutas (`/products`, `/health`…) no cambien respecto a Docker.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402

from app.api.main import app as gearwatch_app  # noqa: E402
from app.config import get_setting  # noqa: E402
from app.logging_setup import configure_logging, init_sentry  # noqa: E402

# Los sub-apps montados no ejecutan su `lifespan`: se configura aquí una sola vez.
configure_logging(get_setting("LOG_FORMAT", "json") or "json", get_setting("LOG_LEVEL", "INFO") or "INFO")
init_sentry(get_setting("SENTRY_DSN"))
os.environ.setdefault("EXPORT_DIR", "/tmp/riffscout-exports")

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
app.mount("/api", gearwatch_app)
