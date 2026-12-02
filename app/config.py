"""Configuración por variables de entorno (D2)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
_ALLOWED = ("DATABASE_URL", "TEST_DATABASE_URL")


class ConfigError(RuntimeError):
    pass


def get_database_url(name: str = "DATABASE_URL") -> str:
    if name not in _ALLOWED:
        raise ValueError(f"nombre no permitido: {name!r}")
    load_dotenv(ENV_PATH, override=False)
    value = os.environ.get(name)
    if name == "DATABASE_URL" and os.environ.get("DATABASE_URL_UNPOOLED"):
        # v1.7: Vercel + Neon definen DATABASE_URL con el pooler (pgbouncer), donde no
        # funcionan los locks de sesión ni `statement_timeout` al conectar: se prefiere
        # la conexión directa.
        value = os.environ["DATABASE_URL_UNPOOLED"]
    if not value:
        raise ConfigError(
            f"Falta la variable de entorno {name}. "
            f"Defínela en {ENV_PATH} (ver .env.example) o en el entorno."
        )
    return normalize_database_url(value)


def normalize_database_url(url: str) -> str:
    """`postgres://` / `postgresql://` (Neon, Vercel) → driver psycopg 3 de SQLAlchemy."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


# --- v0.9: ajustes generales (D4) --------------------------------------------

SETTINGS = {
    # nombre: obligatorio en producción
    "DATABASE_URL": True,
    "LOG_FORMAT": False,
    "LOG_LEVEL": False,
    "SENTRY_DSN": False,
    "SMTP_HOST": False,
    "SMTP_PORT": False,
    "SMTP_USER": False,
    "SMTP_PASSWORD": False,
    "MAIL_FROM": False,
    "PUBLIC_BASE_URL": False,  # v1.0 D6: obligatoria si hay SMTP real
    "EXPORT_DIR": False,  # v1.7: Vercel solo permite escribir en /tmp
    "CLIENT_IP_HEADER": False,  # v1.7: «x-real-ip» en Vercel (la fija su borde, no el cliente)
    "CRON_SECRET": False,  # v1.7: Vercel Cron lo envía como Bearer
}


def get_setting(name: str, default: str | None = None) -> str | None:
    if name not in SETTINGS:
        raise ValueError(f"ajuste no permitido: {name!r}")
    load_dotenv(ENV_PATH, override=False)
    value = os.environ.get(name)
    return value if value else default


def validate_settings() -> None:
    """Falla con un mensaje claro si falta algo obligatorio; nunca muestra valores."""
    missing = [n for n, required in SETTINGS.items()
               if required and not get_setting(n)
               and not (n == "DATABASE_URL" and os.environ.get("DATABASE_URL_UNPOOLED"))]
    if missing:
        raise ConfigError("Faltan variables de entorno obligatorias: " + ", ".join(missing))
    fmt = get_setting("LOG_FORMAT", "text")
    if fmt not in ("text", "json"):
        raise ConfigError("LOG_FORMAT debe ser 'text' o 'json'")
    if get_setting("SMTP_HOST") and not get_setting("MAIL_FROM"):
        raise ConfigError("MAIL_FROM es obligatoria cuando SMTP_HOST está definida")
    if get_setting("SMTP_HOST") and not get_setting("PUBLIC_BASE_URL"):
        raise ConfigError("PUBLIC_BASE_URL es obligatoria cuando SMTP_HOST está definida")
