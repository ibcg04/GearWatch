# GearWatch
## Persistencia (v0.3)

Requiere Docker. La app corre en el venv; solo PostgreSQL va en contenedor.

```bash
cp .env.example .env            # ajusta valores si hace falta (.env no se versiona)
docker compose up -d            # PostgreSQL 17 en 127.0.0.1:5432
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head            # crea el esquema (usa DATABASE_URL de .env)

python scraper.py               # exporta data/products_<ts>.json
python -m app.ingest data/products_<ts>.json
```

Reingestar el mismo archivo no cambia nada (`unchanged=N`); un export más viejo no pisa datos más recientes.

### Pruebas

```bash
python -m pytest
```

Las de integración usan la base `gearwatch_test` (la crea el fixture) y se saltan si `TEST_DATABASE_URL` no está definida. Nunca tocan `gearwatch`.

### Verificación real (2026-12-01)

Scraper → ingesta → reingesta del mismo archivo: `created=22` y luego `unchanged=22`; `psql` muestra 1 tienda, 22 productos y 22 ofertas.

## API REST (v0.4)

Solo lectura sobre los datos de PostgreSQL. Con la base levantada y migrada:

```bash
uvicorn app.api.main:app --reload     # http://127.0.0.1:8000/docs
```

| Endpoint | Descripción |
|---|---|
| `GET /health` | `{"status":"ok"}`; `503` si la base no responde |
| `GET /stores` | Tiendas |
| `GET /products` | Productos con su `best_offer`. Filtros: `q`, `store`, `category`, `min_price`, `max_price`, `in_stock`. Orden: `sort` = `price`, `-price`, `name`, `-name`, `newest` |
| `GET /products/{id}` | Detalle de un producto (`404` si no existe) |
| `GET /products/{id}/offers` | Ofertas del producto |
| `GET /offers` | Ofertas, con los mismos filtros y `product_id` |

Paginación: `limit` (1–100, por defecto 20) y `offset` (0–10 000). La respuesta es `{items, total, limit, offset}`. Los precios salen como texto (`"59.90"`). Si cambian los datos entre dos peticiones (por ejemplo, una ingesta), las páginas pueden desplazarse.

### Verificación real (2026-12-01)

Con `uvicorn` levantado sobre los 22 productos ingeridos: `/health` da `ok`; `/products?limit=2&sort=price` devuelve `total=22`; `offset=5&limit=5` devuelve los ids 6 a 10; `/docs` responde `200` y OpenAPI lista las 6 rutas; un id inexistente da `404`.
