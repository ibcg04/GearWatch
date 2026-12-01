"""GearWatch v0.1: obtiene productos de Import Music mediante la WooCommerce Store API."""

from __future__ import annotations

import logging
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests

logger = logging.getLogger("gearwatch")

STORE_API_URL = "https://importmusic.ec/wp-json/wc/store/v1/products"
CATEGORY_ID = 97  # pedaleras-efectos
PER_PAGE = 100

USER_AGENT = "GearWatch/0.1 (+personal learning project)"
TIMEOUT = (10, 30)  # (conexión, lectura) en segundos
MAX_ATTEMPTS = 4
MAX_WAIT_SECONDS = 60.0


class FetchError(Exception):
    """No se pudo obtener una respuesta válida de la fuente."""

    def __init__(self, url: str, message: str, status: int | None = None) -> None:
        self.url = url
        self.status = status
        detail = f" (HTTP {status})" if status is not None else ""
        super().__init__(f"{message}{detail}: {url}")


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Convierte la cabecera Retry-After en segundos de espera.

    Acepta segundos ("120") o una fecha HTTP. Una fecha pasada devuelve 0.
    Un valor ausente o inválido devuelve None (el llamador usará backoff).
    """
    if not value:
        return None
    value = value.strip()

    if value.isdigit():
        return min(float(value), MAX_WAIT_SECONDS)

    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:  # Las fechas HTTP son siempre GMT.
        when = when.replace(tzinfo=timezone.utc)

    now = now or datetime.now(timezone.utc)
    seconds = (when - now).total_seconds()
    return min(max(seconds, 0.0), MAX_WAIT_SECONDS)


def _backoff(attempt: int) -> float:
    """Backoff exponencial con jitter: 1s, 2s, 4s... más hasta 1s aleatorio."""
    return min(2**attempt + random.uniform(0, 1), MAX_WAIT_SECONDS)


def fetch_json(url: str, params: dict[str, Any] | None = None) -> tuple[Any, requests.structures.CaseInsensitiveDict]:
    """Hace GET y devuelve (json, headers). Reintenta solo errores transitorios."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}

    for attempt in range(MAX_ATTEMPTS):
        is_last = attempt == MAX_ATTEMPTS - 1

        try:
            response = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            if is_last:
                raise FetchError(url, f"Error de red tras {MAX_ATTEMPTS} intentos") from exc
            wait = _backoff(attempt)
            logger.warning("Intento %d: %s. Reintentando en %.1fs", attempt + 1, type(exc).__name__, wait)
            time.sleep(wait)
            continue

        status = response.status_code

        if status == 200:
            try:
                return response.json(), response.headers
            except ValueError as exc:
                raise FetchError(url, "La respuesta no es JSON válido", status) from exc

        if status == 429 or status >= 500:
            response.close()
            if is_last:
                raise FetchError(url, f"Sin éxito tras {MAX_ATTEMPTS} intentos", status)
            wait = parse_retry_after(response.headers.get("Retry-After")) if status == 429 else None
            if wait is None:
                wait = _backoff(attempt)
            logger.warning("Intento %d: HTTP %d. Reintentando en %.1fs", attempt + 1, status, wait)
            time.sleep(wait)
            continue

        # Cualquier otro código (4xx, 3xx no seguido) no es transitorio.
        response.close()
        raise FetchError(url, "Respuesta no esperada", status)

    raise AssertionError("unreachable")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    params = {"category": CATEGORY_ID, "per_page": PER_PAGE}

    try:
        data, headers = fetch_json(STORE_API_URL, params)
    except FetchError as exc:
        logger.error("%s", exc)
        return 1

    count = len(data) if isinstance(data, list) else 0
    logger.info("Recibidos %d elementos (X-WP-Total=%s)", count, headers.get("X-WP-Total"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
