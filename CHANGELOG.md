# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones según [SemVer](https://semver.org/lang/es/). El detalle de cada versión está en `docs/plans/`.

## [Sin publicar]

### Cambiado
- **La marca pasa a llamarse RiffScout — «Explorador de instrumentos y ofertas»**, con logo nuevo: una lupa cuyo mango es el mástil de una guitarra y cuyo lente guarda una púa. El repositorio, el User-Agent y los nombres internos conservan «gearwatch».
- Categorías propias: guitarras, amplificadores, pedales, pedaleras y accesorios. Accesorios es «todo lo demás» de guitarra, con subcategorías filtrables (cables, correas, forros, soportes, cuerdas, púas, afinadores, capos, limpieza, interfaces, ecualizadores, fuentes de poder, inalámbricos, repuestos, otros). **Cambio incompatible**: `category=cables` deja de existir; usar `category=accesorios&subcategory=cables`.
- Tiendas activas: Import Music, Ditronics, EcMusika, Mas Musika y EQMusic.

## [1.0.0] — 2026-12-02

### Añadido
- Las ofertas que desaparecen de una tienda se marcan como **no publicadas** (`is_listed=false`, sin stock, con punto de historial) tras una corrida completa y más reciente; reaparecen solas si vuelven. Salvaguarda: no se retira nada si la corrida trae menos del 50 % del catálogo.
- **Verificación de correo**: el registro envía un enlace (válido 48 h, un solo uso); `POST /auth/verify`, `POST /auth/verify/resend` (máx. 3 por hora) y `email_verified` en `/me`. Página `/verify` y aviso en el frontend.
- `unlisted_offers` en `/products/{id}/comparison`; `include_unlisted` en `/offers` y `/products/{id}/offers`; `is_listed` y `last_seen_at` en las ofertas.
- `PUBLIC_BASE_URL` (obligatoria con `SMTP_HOST`) para los enlaces de los correos.

### Cambiado
- La mejor oferta, los conteos, los filtros, las facetas de categoría, `/deals` y las alertas ignoran ofertas no publicadas.
- **Las alertas de precio solo se generan para correos verificados.** Los usuarios creados antes de 1.0 deben verificar su correo (desde el aviso de la web) para seguir recibiéndolas.

## [0.9.0]
- Docker (backend y nginx + SPA), `docker-compose.prod.yml`, CI en GitHub Actions con prueba de humo, `/health` y `/health/ready`, logs JSON con `X-Request-ID` y saneado de secretos, Sentry opcional, arquitectura, ADRs y guía de despliegue.

## [0.8.0]
- Cuentas con scrypt y tokens opacos, límite de intentos por correo e IP, favoritos con precio objetivo, alertas por correo con bandeja de salida y reintentos, páginas de login y favoritos.

## [0.7.0]
- Frontend React + TypeScript + Vite: catálogo con filtros, detalle con comparador y gráfico histórico, descuentos. API: `brand`, `/facets`, `/deals`, `/products/{id}/history`.

## [0.6.0]
- Historial de precios por cambios, `/offers/{id}/history`, `/products/{id}/price-stats`, `/price-changes`, lock por fuente y ejecución periódica (`--every`).

## [0.5.0]
- Segunda tienda (Ditronics), matching por marca/modelo, comparación entre tiendas y registro de corridas.

## [0.4.0]
- API REST de solo lectura con FastAPI.

## [0.3.0]
- Persistencia en PostgreSQL con migraciones e ingesta idempotente.

## [0.2.0] y [0.1.0]
- Scraper de Import Music por la Store API de WooCommerce y export JSON.
