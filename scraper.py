"""GearWatch v0.2: obtiene productos de Import Music mediante la WooCommerce Store API."""

from __future__ import annotations

import argparse
import html
import logging
import random
import sys
import time
import json
import os
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests

from app.sources import DEFAULT_SOURCE, SOURCES, SourceConfig, get_source

logger = logging.getLogger("gearwatch")

PER_PAGE = 100
MAX_PAGES = 20  # tope de seguridad por si la cabecera llega mal
PAGE_DELAY_SECONDS = 1.0  # pausa entre páginas para no cargar la tienda
DATA_DIR = Path(__file__).resolve().parent / "data"

USER_AGENT = "GearWatch/0.2 (+personal learning project)"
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


class IncompleteCatalog(Exception):
    """No se puede demostrar que se leyó el catálogo completo."""


def _header_int(headers: Any, name: str, minimum: int) -> int | None:
    """Lee una cabecera entera; None si falta, no es entera o es menor que `minimum`."""
    value = headers.get(name)  # las cabeceras no distinguen mayúsculas
    if value is None:
        return None
    value = value.strip()
    if not value.isdigit() or int(value) < minimum:
        return None
    return int(value)


def fetch_all_pages(url: str, params: dict[str, Any]) -> tuple[list[Any], int | None]:
    """Recorre todas las páginas de la Store API.

    Devuelve (elementos concatenados, X-WP-Total o None). Lanza IncompleteCatalog
    si no puede demostrar que leyó el catálogo completo, y FetchError si falla una página.
    """
    per_page = params["per_page"]
    items: list[Any] = []
    total_pages = 1
    expected_total = None
    page = 1

    while page <= total_pages:
        if page > 1:
            time.sleep(PAGE_DELAY_SECONDS)

        data, headers = fetch_json(url, {**params, "page": page})
        if not isinstance(data, list):
            raise InvalidProduct(f"página {page}: se esperaba una lista, llegó {type(data).__name__}")
        if page == 1:
            expected_total = _header_int(headers, "X-WP-Total", minimum=0)
            declared = _header_int(headers, "X-WP-TotalPages", minimum=1)
            if declared is not None:
                if declared > MAX_PAGES:
                    raise IncompleteCatalog(f"la API declara {declared} páginas; el tope es {MAX_PAGES}")
                total_pages = declared
            elif len(data) >= per_page:
                raise IncompleteCatalog("falta X-WP-TotalPages y la página 1 está llena")
            else:
                logger.warning("Falta X-WP-TotalPages; la página 1 no está llena, se asume una sola página")
        elif not data:
            raise IncompleteCatalog(f"página {page} vacía antes del total declarado ({total_pages})")

        logger.info("Página %d/%d: %d elementos", page, total_pages, len(data))
        items.extend(data)
        page += 1

    return items, expected_total


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    price: str  # Decimal serializado, p. ej. "2972.43"
    currency: str
    url: str
    in_stock: bool
    categories: tuple[str, ...]  # slugs de WooCommerce; se exporta como lista JSON
    image_url: str | None = None  # v1.1: miniatura de la primera imagen (https)
    category: str | None = None  # v1.2: clase de app.taxonomy
    subcategory: str | None = None  # v1.5: subcategoría de accesorios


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


def to_image_url(value: Any) -> str | None:
    """v1.1: miniatura (o `src`) de la primera imagen; solo https. Nunca invalida el producto."""
    if not isinstance(value, list) or not value or not isinstance(value[0], dict):
        return None
    for key in ("thumbnail", "src"):
        url = value[0].get(key)
        if isinstance(url, str) and len(url) <= 2000 and urlsplit(url).scheme == "https" \
                and urlsplit(url).netloc:
            return url
    return None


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

    return Product(product_id, html.unescape(name).strip(), price, currency, url, in_stock,
                   categories, to_image_url(item.get("images")))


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


def export_json(
    products: list[Product],
    discarded: list[Discarded],
    received: int,
    expected_total: int | None,
    output_dir: Path = DATA_DIR,
    now: datetime | None = None,
    source: SourceConfig = DEFAULT_SOURCE,
    out_of_catalog: list[int] | None = None,
) -> Path:
    """Escribe data/products_<timestamp>.json de forma atómica y devuelve la ruta.

    Se escribe primero en un temporal único del mismo directorio y luego se
    renombra con os.replace: el archivo final nunca queda a medio escribir.
    """
    scraped_at = now or datetime.now(timezone.utc)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Microsegundos en el nombre: dos ejecuciones seguidas no se pisan.
    path = output_dir / f"products_{scraped_at:%Y%m%d_%H%M%S%f}.json"

    payload = {
        "store": source.slug,
        "source": source.api_url,
        "categories": list(source.category_ids),
        "scraped_at": scraped_at.isoformat(),
        "expected_total": expected_total,
        "received": received,
        "count": len(products),
        "discarded": [asdict(d) for d in discarded],
        "out_of_catalog": list(out_of_catalog or []),
        "products": [asdict(p) for p in products],
    }

    fd, tmp_name = tempfile.mkstemp(dir=output_dir, prefix=".products_", suffix=".tmp")
    try:
        # fdopen se encarga de cerrar el descriptor; en Windows hay que cerrarlo antes de os.replace.
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return path


def fetch_catalog(
    source: SourceConfig,
) -> tuple[list[Product], list[Discarded], int, int | None]:
    """Descarga y valida el catálogo de una fuente.

    Devuelve (productos, descartados, recibidos, total declarado). Lanza FetchError,
    IncompleteCatalog o InvalidProduct si la respuesta no es utilizable.
    """
    params = {"category": ",".join(map(str, source.category_ids)), "per_page": PER_PAGE}
    data, expected_total = fetch_all_pages(source.api_url, params)
    products, discarded = parse_products(data)
    products, out_of_catalog = classify_products(products)
    if out_of_catalog:
        logger.info("%s: %d productos fuera del catálogo", source.slug, len(out_of_catalog))
    logger.info("%s: %d productos válidos de %d recibidos", source.slug, len(products), len(data))
    if expected_total is not None and expected_total != len(data):
        logger.warning("La API declaró %d productos y llegaron %d", expected_total, len(data))
    return products, discarded, len(data), expected_total, out_of_catalog


def classify_products(products: list[Product]) -> tuple[list[Product], list[int]]:
    """v1.2 D3/D10: asigna la clase propia; sin clase → ids fuera del catálogo."""
    from app.taxonomy import classify_full

    kept, out = [], []
    for p in products:
        category, subcategory = classify_full(p.name, p.categories)
        if category is None:
            out.append(p.id)
        else:
            kept.append(replace(p, category=category, subcategory=subcategory))
    return kept, out


def main(argv: list[str] | None = None) -> int:
    # En Windows la consola puede usar cp1252; forzamos UTF-8 para los acentos.
    sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Exporta el catálogo de una fuente a JSON.")
    parser.add_argument("--source", default=DEFAULT_SOURCE.slug, choices=sorted(SOURCES))
    args = parser.parse_args(argv)
    source = get_source(args.source)
    if not source.enabled:
        logger.error("La fuente %s está desactivada", source.slug)
        return 1

    try:
        products, discarded, received, expected_total, out_of_catalog = fetch_catalog(source)
    except FetchError as exc:
        logger.error("%s", exc)
        return 1
    except IncompleteCatalog as exc:
        logger.error("Catálogo incompleto: %s", exc)
        return 1
    except InvalidProduct as exc:
        logger.error("Respuesta con forma inesperada: %s", exc)
        return 1

    if not products:
        logger.error("Ningún producto válido")
        return 1

    try:
        path = export_json(products, discarded, received, expected_total, source=source)
    except OSError as exc:
        logger.error("No se pudo escribir el JSON: %s", exc)
        return 1

    logger.info("Exportado en %s", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
