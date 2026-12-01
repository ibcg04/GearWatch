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
