# Arquitectura de RiffScout

RiffScout (antes GearWatch) compara precios de equipo musical entre tiendas ecuatorianas, guarda su historial y avisa por correo cuando un producto seguido alcanza el precio objetivo.

## Componentes

```
                 ┌──────────── red interna de Docker (172.28.0.0/24) ──────────────┐
 navegador ──►  web (nginx)  ── /api/* ──►  api (FastAPI)  ──►  db (PostgreSQL 17)   │
   :8080         SPA React                                          ▲  ▲             │
                                     migrate (alembic, una vez) ────┘  │             │
 tiendas (WooCommerce Store API)  ◄── worker (app.run --every) ────────┘             │
                                        └─► alertas ─► SMTP (o log)                  │
                 └───────────────────────────────────────────────────────────────────┘
```

| Componente | Código | Responsabilidad |
|---|---|---|
| Scraper | `scraper.py`, `app/sources.py` | Descarga el catálogo de cada fuente por su Store API pública, valida y deja un export JSON auditable en `data/`. |
| Ingesta | `app/ingest.py` | Ingesta idempotente: tiendas, productos (matching por `match_key`), ofertas e historial, en una transacción con lock global. |
| Matching | `app/normalize.py`, `app/match.py` | Normaliza marca/modelo y une ofertas de distintas tiendas al mismo producto. |
| Orquestación | `app/run.py` | Ejecuta cada fuente aislada (lock por fuente, registro en `source_runs`), en bucle con `--every`, y luego las alertas. |
| Alertas | `app/alerts.py` | Evalúa favoritos con precio objetivo y entrega correos desde una bandeja de salida con reintentos. |
| API | `app/api/` | REST: catálogo, comparación, historial y descuentos (lectura); cuentas y favoritos (escritura con token). |
| Frontend | `frontend/` | SPA React + TypeScript servida por nginx, que también hace de proxy de la API. |

## Flujo de datos

1. `worker` descarga y valida cada fuente y escribe un export JSON.
2. `ingest()` crea o actualiza ofertas; cada cambio de precio, moneda o stock añade un punto a `price_history`.
3. `alerts.evaluate()` genera notificaciones `pending`; `deliver()` las envía fuera de la transacción.
4. La API lee el estado actual y el historial; el frontend lo muestra.

## Modelo de datos

`stores` · `products` (con `match_key`) · `offers` (UNIQUE `store_id, external_id`) · `price_history` · `source_runs` · `users` · `auth_tokens` · `login_attempts` · `watches` · `notifications`. Las migraciones están en `alembic/versions/`.

## Operación

- **Health**: `GET /health` (proceso vivo) y `GET /health/ready` (base accesible y migraciones en `head`).
- **Logs**: JSON, una línea por evento (`LOG_FORMAT=json`), con `request_id` propagado en `X-Request-ID`; credenciales y tokens se ocultan.
- **Errores**: 500 con `request_id`; Sentry opcional con `SENTRY_DSN`.
- **CI**: `.github/workflows/ci.yml` (backend con PostgreSQL, frontend y prueba de humo de Compose).

Las decisiones de fondo están en [`docs/adr/`](adr/) y el detalle de cada versión en [`docs/plans/`](plans/).
