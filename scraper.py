"""GearWatch v0.1: obtiene productos de Import Music mediante la WooCommerce Store API."""

from __future__ import annotations

import html
import logging
import random
import sys
import time
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests

logger = logging.getLogger("gearwatch")

STORE_API_URL = "https://importmusic.ec/wp-json/wc/store/v1/products"
CATEGORY_ID = 97  # pedaleras-efectos
PER_PAGE = 100
DATA_DIR = Path(__file__).resolve().parent / "data"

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


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    price: str  # Decimal serializado, p. ej. "2972.43"
    currency: str
    url: str
    in_stock: bool
    categories: tuple[str, ...]  # slugs de WooCommerce; se exporta como lista JSON


@dataclass(frozen=True)
class Discarded:
    """Elemento de la API excluido por no cumplir el contrato de Product."""

    id: int | None
    reason: str


class InvalidProduct(ValueError):
    """Un elemento de la API no cumple el contrato de Product."""


def to_price(prices: Any) -> tuple[str, str]:
    """Convierte el bloque `prices` de la Store API en (precio, moneda).

    La API da el precio en unidades menores ("297243") y cuántos decimales
    tiene la moneda (2), así que 297243 / 10**2 = 2972.43. Sin float.
    """
    if not isinstance(prices, dict):
        raise InvalidProduct("falta 'prices'")

    raw = prices.get("price")
    minor_unit = prices.get("currency_minor_unit")
    currency = prices.get("currency_code")

    if not isinstance(raw, str) or not raw.isdigit():
        raise InvalidProduct(f"precio no numérico: {raw!r}")
    if not isinstance(minor_unit, int) or isinstance(minor_unit, bool) or minor_unit < 0:
        raise InvalidProduct(f"currency_minor_unit inválido: {minor_unit!r}")
    if not isinstance(currency, str) or not currency:
        raise InvalidProduct("falta currency_code")

    amount = Decimal(raw) / (Decimal(10) ** minor_unit)
    if amount <= 0:
        raise InvalidProduct(f"precio no positivo: {amount}")

    quantum = Decimal(1).scaleb(-minor_unit)  # 2 -> Decimal("0.01")
    return str(amount.quantize(quantum)), currency


def _valid_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parts = urlsplit(value)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def to_categories(value: Any) -> tuple[str, ...]:
    """Extrae los slugs de `categories`; ignora lo que no tenga forma válida.

    Las categorías son informativas: nunca descartan un producto.
    """
    if not isinstance(value, list):
        return ()
    slugs = (c.get("slug") for c in value if isinstance(c, dict))
    return tuple(s for s in slugs if isinstance(s, str) and s.strip())


def _item_id(item: Any) -> int | None:
    """Id del elemento si es un int real (no bool); si no, None."""
    if isinstance(item, dict):
        value = item.get("id")
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def to_product(item: Any) -> Product:
    """Valida un elemento de la API y lo convierte en Product."""
    if not isinstance(item, dict):
        raise InvalidProduct("el elemento no es un objeto")

    product_id = item.get("id")
    if not isinstance(product_id, int) or isinstance(product_id, bool):
        raise InvalidProduct(f"id inválido: {product_id!r}")

    name = item.get("name")
    if not isinstance(name, str) or not name.strip():
        raise InvalidProduct("nombre vacío")

    url = item.get("permalink")
    if not _valid_url(url):
        raise InvalidProduct(f"URL inválida: {url!r}")

    in_stock = item.get("is_in_stock")
    if not isinstance(in_stock, bool):
        raise InvalidProduct(f"is_in_stock inválido: {in_stock!r}")

    price, currency = to_price(item.get("prices"))

    # WooCommerce devuelve el nombre con entidades HTML (&amp;, &#8211;...).
    categories = to_categories(item.get("categories"))

    return Product(product_id, html.unescape(name).strip(), price, currency, url, in_stock, categories)


def parse_products(data: Any) -> tuple[list[Product], list[Discarded]]:
    """Convierte la respuesta de la API en (productos válidos, descartados).

    Los inválidos no detienen el proceso: se registran y se devuelven aparte.
    """
    if not isinstance(data, list):
        raise InvalidProduct(f"se esperaba una lista, llegó {type(data).__name__}")

    products: list[Product] = []
    discarded: list[Discarded] = []
    for index, item in enumerate(data):
        try:
            products.append(to_product(item))
        except InvalidProduct as exc:
            item_id = _item_id(item)
            logger.warning("Producto descartado (posición %d, id=%s): %s", index, item_id, exc)
            discarded.append(Discarded(item_id, str(exc)))
    return products, discarded


def export_json(products: list[Product], output_dir: Path = DATA_DIR) -> Path:
    """Escribe los productos en data/products_<timestamp>.json y devuelve la ruta."""
    scraped_at = datetime.now(timezone.utc)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Microsegundos en el nombre: dos ejecuciones seguidas no se pisan.
    path = output_dir / f"products_{scraped_at:%Y%m%d_%H%M%S%f}.json"

    payload = {
        "source": STORE_API_URL,
        "category": CATEGORY_ID,
        "scraped_at": scraped_at.isoformat(),
        "count": len(products),
        "products": [asdict(p) for p in products],
    }
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def _warn_if_paginated(headers: Any) -> None:
    """v0.1 no pagina: avisa si la API indica que hay más páginas."""
    total_pages = headers.get("X-WP-TotalPages")  # las cabeceras no distinguen mayúsculas
    if total_pages is not None and total_pages.isdigit() and int(total_pages) > 1:
        logger.warning("La API tiene %s páginas; v0.1 solo lee la primera", total_pages)


def main() -> int:
    # En Windows la consola puede usar cp1252; forzamos UTF-8 para los acentos.
    sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    params = {"category": CATEGORY_ID, "per_page": PER_PAGE}

    try:
        data, headers = fetch_json(STORE_API_URL, params)
    except FetchError as exc:
        logger.error("%s", exc)
        return 1

    _warn_if_paginated(headers)

    try:
        products, _discarded = parse_products(data)
    except InvalidProduct as exc:
        logger.error("Respuesta con forma inesperada: %s", exc)
        return 1

    logger.info("%d productos válidos de %d recibidos", len(products), len(data))
    if not products:
        logger.error("Ningún producto válido")
        return 1

    try:
        path = export_json(products)
    except OSError as exc:
        logger.error("No se pudo escribir el JSON: %s", exc)
        return 1

    logger.info("Exportado en %s", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
