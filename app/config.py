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
    if not value:
        raise ConfigError(
            f"Falta la variable de entorno {name}. "
            f"Defínela en {ENV_PATH} (ver .env.example) o en el entorno."
        )
    return value
