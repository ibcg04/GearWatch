"""Logging estructurado y saneado (v0.9, D6, D7, D17)."""
from __future__ import annotations

import contextvars
import json
import logging
import re
import traceback
from datetime import datetime, timezone

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None)

_USERINFO_RE = re.compile(r"(?<=//)[^/\s@]+@")
_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+")
_STD = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message", "asctime"}


def scrub(text: str) -> str:
    """Quita credenciales de URLs y tokens Bearer (D17)."""
    return _BEARER_RE.sub(r"\1[redacted]", _USERINFO_RE.sub("[redacted]@", text))


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": scrub(record.getMessage()),
            "request_id": getattr(record, "request_id", None),
        }
        for key, value in record.__dict__.items():
            if key not in _STD and key not in data and key != "request_id":
                data[key] = value if isinstance(value, (int, float, bool, type(None))) else scrub(str(value))
        if record.exc_info:
            data["exc"] = scrub("".join(traceback.format_exception(*record.exc_info)))
        return json.dumps(data, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return scrub(super().format(record))


def configure_logging(fmt: str = "text", level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    handler.setFormatter(JsonFormatter() if fmt == "json"
                         else TextFormatter("%(levelname)s %(name)s %(message)s"))
    handler._gearwatch = True  # type: ignore[attr-defined]
    root = logging.getLogger()
    # Solo se reemplaza el handler propio; otros (p. ej. de pruebas) se conservan.
    root.handlers[:] = [h for h in root.handlers if not getattr(h, "_gearwatch", False)] + [handler]
    root.setLevel(level.upper())


def init_sentry(dsn: str | None) -> bool:
    """D7: opcional; sin DSN o sin sentry-sdk no hace nada."""
    if not dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        logging.getLogger("gearwatch").warning("SENTRY_DSN definido pero sentry-sdk no está instalado")
        return False

    def before_send(event, hint):
        return json.loads(scrub(json.dumps(event)))

    sentry_sdk.init(dsn=dsn, send_default_pii=False, before_send=before_send)
    return True


def setup_cli_logging() -> None:
    """Logging de los comandos (`app.run`, `app.alerts`) según LOG_FORMAT/LOG_LEVEL."""
    from app.config import get_setting

    configure_logging(get_setting("LOG_FORMAT", "text") or "text",
                      get_setting("LOG_LEVEL", "INFO") or "INFO")
    init_sentry(get_setting("SENTRY_DSN"))
